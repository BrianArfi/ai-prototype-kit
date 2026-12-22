# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""The HTTP comments API on top of store.py: the same routes, answers and errors
as assets/server/server.mjs. server.py (`comments.py open`) serves it.
"""
import re
import secrets
import sys
from urllib.parse import parse_qs

import webhook as hooks
from store import MAX_BODY_BYTES, SLUG_RE, Bad, dumps, parse_json

VERSION = '2.0.0'


class Api:
    def __init__(self, store, token='', origins=(), webhook=''):
        self.store, self.token, self.webhook = store, token or '', webhook or ''
        self.origins = [o.strip() for item in origins for o in item.split(',') if o.strip()]

    def cors(self, headers):
        origin = headers.get('Origin')
        if not origin or not self.origins:
            return {}
        if '*' in self.origins:
            return {'access-control-allow-origin': '*'}
        if origin in self.origins:
            return {'access-control-allow-origin': origin, 'vary': 'Origin'}
        return {}

    def authorized(self, headers):
        m = re.match(r'Bearer\s+(.+)\Z', headers.get('Authorization') or '', re.I)
        if not self.token or not m:
            return False
        return secrets.compare_digest(m.group(1).strip().encode('utf-8', 'replace'),
                                      self.token.encode('utf-8', 'replace'))


def send(h, status, data, extra=None):
    body = dumps(data).encode('utf-8')
    h.send_response(status)
    h.send_header('content-type', 'application/json; charset=utf-8')
    h.send_header('cache-control', 'no-store')
    h.send_header('content-length', str(len(body)))
    for k, v in (extra or {}).items():
        h.send_header(k, v)
    h.end_headers()
    if h.command != 'HEAD':
        h.wfile.write(body)


def empty(h, status, headers=None):
    h.send_response(status)
    for k, v in (headers or {}).items():
        h.send_header(k, v)
    h.send_header('content-length', '0')
    h.end_headers()


def read_body(h, maximum):
    """The request body, or None when it is larger than `maximum` (None = no limit)."""
    if 'chunked' in (h.headers.get('Transfer-Encoding') or '').lower():
        parts, size = [], 0
        while True:
            n = int(h.rfile.readline(64).split(b';')[0].strip() or b'0', 16)
            if not n:
                while h.rfile.readline(1024).strip():
                    pass
                return b''.join(parts)
            size += n
            if maximum is not None and size > maximum:
                return None
            parts.append(h.rfile.read(n))
            h.rfile.read(2)
    length = max(0, int(h.headers.get('Content-Length') or 0))
    if maximum is not None and length > maximum:
        return None
    return h.rfile.read(length) if length else b''


def _read_json(h, cors):
    raw = read_body(h, MAX_BODY_BYTES)
    if raw is None:
        h.close_connection = True
        _drain(h)
        raise Bad(413, 'comment too large')
    try:
        body = parse_json(raw)
    except (ValueError, RecursionError):
        raise Bad(400, 'bad json')
    if not isinstance(body, (dict, list)):
        raise Bad(400, 'bad json')
    return body


def _drain(h):
    """Read away a refused body, so the client can read the answer."""
    try:
        left = min(int(h.headers.get('Content-Length') or 0), 1 << 20)
        h.connection.settimeout(2)
        while left > 0:
            chunk = h.rfile.read(min(left, 65536))
            if not chunk:
                break
            left -= len(chunk)
    except (OSError, ValueError):
        pass


def handle(h, api, path, query):
    """Serve `path` if it belongs to the API (/api/comments...). Returns False otherwise."""
    p = path.rstrip('/')
    if p != '/api/comments' and p != '/api/comments/admin' and not p.startswith('/api/comments/admin/'):
        return False
    args = {k: v[0] for k, v in parse_qs(query, keep_blank_values=True).items()}
    cors = api.cors(h.headers) if p == '/api/comments' else {}
    try:
        _route(h, api, p, args, cors)
    except Bad as e:
        extra = dict(cors, connection='close') if e.status == 413 else cors
        send(h, e.status, {'error': e.message}, extra)
    except (ConnectionError, TimeoutError):
        h.close_connection = True
    except Exception as e:  # never a traceback to the reader
        sys.stderr.write('server error: %r\n' % e)
        h.close_connection = True
        send(h, 500, {'error': 'server error'}, cors)
    return True


def _route(h, api, p, args, cors):
    method = h.command
    if p == '/api/comments':
        if method == 'OPTIONS':
            if not cors:
                return empty(h, 204)
            return empty(h, 204, dict(cors, **{
                'access-control-allow-methods': 'GET, POST, DELETE, OPTIONS',
                'access-control-allow-headers': 'content-type, authorization',
                'access-control-max-age': '86400'}))
        if method == 'GET':
            if args.get('info'):
                return send(h, 200, {'info': {'version': VERSION, 'owner': bool(api.token),
                                              'webhook': bool(api.webhook)}}, cors)
            slug = args.get('slug', '')
            if not SLUG_RE.match(slug):
                raise Bad(400, 'bad slug')
            return send(h, 200, {'comments': api.store.get(slug)}, cors)
        if method == 'POST':
            slug, c, key = api.store.post(_read_json(h, cors))
            if api.webhook:
                hooks.notify(api.webhook, slug, c,
                             hooks.page_url(h.headers.get('Referer'), h.headers.get('Origin')))
            return send(h, 200, {'comment': c, 'key': key}, cors)
        if method == 'DELETE':
            body = _read_json(h, cors)
            return send(h, 200, {'deleted': api.store.delete(body, owner=api.authorized(h.headers))}, cors)
        return send(h, 405, {'error': 'method not allowed'}, cors)

    if not api.token:
        raise Bad(403, 'owner endpoints are off: start the server with --token or ARTIFACT_COMMENTS_TOKEN')
    if not api.authorized(h.headers):
        raise Bad(401, 'bad or missing token')
    if p == '/api/comments/admin' and method == 'GET':
        slug = args.get('slug', '')
        if slug and not SLUG_RE.match(slug):
            raise Bad(400, 'bad slug')
        return send(h, 200, api.store.admin_list(slug))
    if p in ('/api/comments/admin/delete', '/api/comments/admin/restore') and method == 'POST':
        return send(h, 200, api.store.admin_action(p.rsplit('/', 1)[1], _read_json(h, None)))
    return send(h, 404, {'error': 'unknown owner endpoint'})
