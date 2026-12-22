# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""`comments.py open TARGET`: serve a page with comments switched on.

TARGET is an HTML file, a folder, or the address of a running web app (which is
then passed through). Standard library only.
"""
import argparse
import html
import ipaddress
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

import api as apilib
import page
import webhook as hooks
from store import Store

ASSETS = Path(__file__).resolve().parents[1] / 'assets'
CLIENT_JS = ASSETS / 'artifact-comments.js'
CLIENT_PATH = '/__ac/artifact-comments.js'
API_PATH = '/__ac/api/comments'
STORE_DIR = '.artifact-comments'
TYPES = {
    '.html': 'text/html; charset=utf-8', '.htm': 'text/html; charset=utf-8',
    '.js': 'text/javascript; charset=utf-8', '.mjs': 'text/javascript; charset=utf-8',
    '.css': 'text/css; charset=utf-8', '.json': 'application/json; charset=utf-8',
    '.txt': 'text/plain; charset=utf-8', '.md': 'text/plain; charset=utf-8',
    '.svg': 'image/svg+xml', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
    '.gif': 'image/gif', '.webp': 'image/webp', '.ico': 'image/x-icon', '.avif': 'image/avif',
    '.woff': 'font/woff', '.woff2': 'font/woff2', '.ttf': 'font/ttf', '.otf': 'font/otf',
    '.mp4': 'video/mp4', '.webm': 'video/webm', '.mp3': 'audio/mpeg', '.wav': 'audio/wav',
    '.ogg': 'audio/ogg', '.pdf': 'application/pdf', '.map': 'application/json', '.wasm': 'application/wasm',
}
# What a single-file target serves from its folder without the page naming it.
ASSET_TYPES = {ext for ext, t in TYPES.items()
               if t.split('/')[0] in ('image', 'font', 'video', 'audio')} | {'.css', '.js', '.mjs'}
HOP = {'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization', 'te', 'trailer',
       'transfer-encoding', 'upgrade', 'proxy-connection'}
LOOPBACK = ('localhost', '127.0.0.1', '::1')


def host_name(value):
    """The host of a Host header, without port and brackets, lower case."""
    try:
        return (urlsplit('//' + (value or '')).hostname or '').rstrip('.')
    except ValueError:
        return ''


class Site:
    """What is served, and who may ask."""

    def __init__(self, target, slug='', hosts=()):
        self.slug, self.upstream, self.root, self.file, self.start = slug, None, None, None, '/'
        if re.match(r'https?://', target, re.I):
            u = urlsplit(target)
            if not u.hostname:
                raise ValueError(target)
            u.port  # a bad port is an error now, not on the first request
            self.upstream = u
            self.start = (u.path or '/') + ('?' + u.query if u.query else '')
        else:
            path = Path(os.path.realpath(target))
            if path.is_dir():
                self.root = path
            elif path.is_file() and path.suffix.lower() in ('.html', '.htm'):
                self.root, self.file, self.start = path.parent, path, '/' + quote(path.name)
            else:
                raise SystemExit('open needs an .html file, a folder or an http:// address, not: %s' % target)
        name = socket.gethostname().lower()
        self.hosts = {'localhost', name, name + '.local'} | {host_name(h) or h.lower() for h in hosts}
        self.private = set()  # files that are never served (the database)
        self.api, self.store, self.seen_urls = None, None, {}

    def host_allowed(self, name):
        if name in self.hosts:
            return True
        try:
            ipaddress.ip_address(name)
            return True
        except ValueError:
            return False

    def may_write(self, origin, host):
        """This server's own pages and the allowed origins. Not just any IP address:
        a web page opened by its address must not write here."""
        netloc = origin.partition('://')[2]
        name = host_name(netloc)
        return '*' in self.api.origins or origin in self.api.origins or bool(netloc) and (
            netloc.lower() == host.lower() or name in self.hosts or name in LOOPBACK)

    def resolve(self, relative):
        """A path under the root for a decoded URL path, or None. Never a dot file."""
        if '\0' in relative:
            return None
        parts = [p for p in relative.replace('\\', '/').split('/') if p]
        if any(p.startswith('.') or (os.name == 'nt' and (':' in p or p[-1] in '. ')) for p in parts):
            return None
        try:
            full = Path(os.path.realpath(self.root.joinpath(*parts)))
            inside = full.relative_to(self.root).parts
        except (ValueError, OSError):
            return None
        if any(p.startswith('.') for p in inside) or os.path.normcase(str(full)) in self.private:
            return None
        return full

    def named(self):
        """Files the single target page names in src, href, srcset or url()."""
        try:
            source = self.file.read_text('utf-8', 'replace')
        except OSError:
            return set()
        refs = [m.group(2) for m in re.finditer(r'\b(?:src|href|poster|data)\s*=\s*(["\'])(.*?)\1', source, re.I | re.S)]
        refs += re.findall(r'url\(\s*["\']?([^"\')]+)', source, re.I)
        for m in re.finditer(r'srcset\s*=\s*(["\'])(.*?)\1', source, re.I | re.S):
            refs += [item.split()[0] for item in m.group(2).split(',') if item.split()]
        out = set()
        for ref in refs:
            try:
                u = urlsplit(html.unescape(ref.strip()))
            except ValueError:
                continue
            if u.scheme or u.netloc or not u.path:
                continue
            full = self.resolve(os.path.normpath(unquote(u.path).lstrip('/')))
            if full:
                out.add(full)
        return out

    def find(self, path):
        """The file for a URL path (percent encoded), or None."""
        p = unquote(path)
        tries = [p + 'index.html'] if p.endswith('/') else [p, p + '.html']
        for t in tries:
            full = self.resolve(t)
            if full and full.is_file():
                if self.file and full != self.file and full.suffix.lower() not in ASSET_TYPES \
                        and full not in self.named():
                    continue
                return full
        return None

    def inject(self, data, slug_path, host):
        """Put the comment layer into an HTML answer. Returns bytes."""
        source = data.decode('utf-8', 'surrogateescape')
        found = page.client_tags(source)
        for _, _, attrs in found:
            remote = urlsplit(dict(attrs).get('data-api') or '')
            if remote.netloc and remote.netloc.lower() != (host or '').lower():
                return data  # this page keeps its comments on another server
        old = dict(found[0][2]) if found else {}
        slug = self.slug or old.get('data-slug') or page.slug_of(slug_path)
        dropped = ('src', 'data-api', 'data-slug', 'data-version', page.MARKER, 'integrity', 'crossorigin')
        attrs = [('src', CLIENT_PATH), ('data-api', API_PATH), ('data-slug', slug)]
        attrs += [a for a in (found[0][2] if found else []) if a[0] not in dropped]
        new = page.tag(attrs)
        if found:
            for start, end, _ in reversed(found[1:]):
                source = page.without(source, start, end)
            start, end, _ = found[0]
            source = source[:start] + new + source[end:]
        else:
            source = page.before_body_end(source, new)
        self.remember(slug, host, slug_path)
        return source.encode('utf-8', 'surrogateescape')

    def remember(self, slug, host, path):
        """The page address of a slug, for links in export."""
        url = 'http://%s/%s' % (host, quote(path.lstrip('/')))
        if self.store and self.seen_urls.get(slug) != url:
            self.seen_urls[slug] = url
            try:
                self.store.set_page_url(slug, url)
            except Exception:  # a link for export is not worth a failed page
                pass


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    server_version = 'artifact-comments'
    timeout = 60

    def log_message(self, *args):
        pass

    def reply(self, status, body, kind='text/plain; charset=utf-8', headers=()):
        self.send_response(status)
        self.send_header('content-type', kind)
        self.send_header('content-length', str(len(body)))
        self.send_header('cache-control', 'no-cache')
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def refuse(self, status, message):
        self.close_connection = True  # an unread body would be taken for the next request
        self.reply(status, message.encode('utf-8'), headers=[('connection', 'close')])

    def handle_any(self):
        try:
            self.route()
        except (ConnectionError, TimeoutError, socket.timeout):
            self.close_connection = True

    do_GET = do_HEAD = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = handle_any

    def route(self):
        site = self.server.site
        host = self.headers.get('Host') or ''
        if not site.host_allowed(host_name(host)):
            return self.refuse(403, 'unknown host name. Start with --allow-host %s to accept it.' % host_name(host))
        origin = self.headers.get('Origin')
        if origin is not None and self.command not in ('GET', 'HEAD', 'OPTIONS'):
            if not site.may_write(origin, host):
                return self.refuse(403, 'this origin may not write. Start with --allow-origin %s' % origin)
        path, _, query = self.path.partition('?')
        if path.startswith('/__ac/'):
            if path == CLIENT_PATH and self.command in ('GET', 'HEAD'):
                return self.reply(200, CLIENT_JS.read_bytes(), TYPES['.js'])
            if apilib.handle(self, site.api, path[len('/__ac'):], query):
                return
            return self.refuse(404, 'not found')
        if site.upstream:
            return self.proxy(host)
        if apilib.handle(self, site.api, path, query):
            return
        if self.command not in ('GET', 'HEAD'):
            self.close_connection = True
            return apilib.send(self, 405, {'error': 'method not allowed'}, {'connection': 'close'})
        self.static(path or '/', query, host)

    # ------------------------------------------------------------ files
    def static(self, path, query, host):
        site = self.server.site
        if path == '/' and site.file:
            return self.reply(302, b'', headers=[('location', site.start + ('?' + query if query else ''))])
        full = site.find(path)
        if full is None and path == '/artifact-comments.js':
            full = CLIENT_JS
        if full is None:
            folder = site.resolve(unquote(path))
            if folder and folder.is_dir() and (not site.file or site.find(path.rstrip('/') + '/')):
                if not path.endswith('/'):  # or the page's relative links would break
                    return self.reply(302, b'', headers=[('location', '/' + path.strip('/') + '/'
                                                          + ('?' + query if query else ''))])
                if not site.file:
                    return self.reply(200, self.listing(folder), TYPES['.html'])
            return self.reply(404, b'not found')
        kind = TYPES.get(full.suffix.lower(), 'application/octet-stream')
        if full.suffix.lower() in ('.html', '.htm'):
            relative = full.relative_to(site.root).as_posix()
            return self.reply(200, site.inject(full.read_bytes(), relative, host), kind)
        with full.open('rb') as fh:
            self.send_response(200)
            self.send_header('content-type', kind)
            self.send_header('content-length', str(os.fstat(fh.fileno()).st_size))
            self.send_header('cache-control', 'no-cache')
            self.end_headers()
            if self.command != 'HEAD':
                shutil.copyfileobj(fh, self.wfile)

    def listing(self, folder):
        items = []
        for p in sorted(folder.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())):
            if not p.name.startswith('.') and (p.is_dir() or p.suffix.lower() in ('.html', '.htm')):
                name = p.name + ('/' if p.is_dir() else '')
                items.append('<li><a href="%s">%s</a></li>' % (quote(name), html.escape(name)))
        return ('<!doctype html><meta charset="utf-8"><title>Pages</title><h1>Pages</h1><ul>%s</ul>'
                % ''.join(items)).encode('utf-8', 'replace')

    # ------------------------------------------------------------ a running app
    def upgrade(self, host):
        """A websocket to the app: send the request on, then copy bytes both ways."""
        up = self.server.site.upstream
        secure = up.scheme == 'https'
        self.close_connection = True
        try:
            app = socket.create_connection((up.hostname, up.port or (443 if secure else 80)), 30)
            if secure:
                import ssl
                app = ssl.create_default_context().wrap_socket(app, server_hostname=up.hostname)
        except OSError:
            return self.reply(502, b'artifact-comments: the app is not answering')
        head = ['%s %s HTTP/1.1' % (self.command, self.path), 'Host: ' + up.netloc]
        for name, value in self.headers.items():
            low = name.lower()
            if low == 'host':
                continue
            if low in ('origin', 'referer'):
                value = self.upstream_address(value, host)
            head.append('%s: %s' % (name, value))

        def to_app():
            try:
                while True:
                    data = self.rfile.read1(65536)
                    if not data:
                        break
                    app.sendall(data)
            except (OSError, ValueError):
                pass
            finally:
                hang_up(app)

        def hang_up(sock):
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        with app:
            app.settimeout(None)
            self.connection.settimeout(None)  # a quiet socket is not a dead one
            app.sendall(('\r\n'.join(head) + '\r\n\r\n').encode('latin-1'))
            pump = threading.Thread(target=to_app, daemon=True)
            pump.start()
            try:
                while True:
                    data = app.recv(65536)
                    if not data:
                        break
                    self.wfile.write(data)
            except OSError:
                pass
            hang_up(self.connection)
            pump.join(5)

    def upstream_address(self, value, host):
        """An Origin or Referer of this server, as the app knows itself."""
        up = self.server.site.upstream
        u = urlsplit(value)
        if u.netloc.lower() != host.lower():
            return value
        return '%s://%s%s' % (up.scheme, up.netloc, value[len(u.scheme) + 3 + len(u.netloc):])

    def proxy(self, host):
        if (self.headers.get('Upgrade') or '').lower() == 'websocket':
            return self.upgrade(host)
        import http.client
        up = self.server.site.upstream
        upstream = '%s://%s' % (up.scheme, up.netloc)
        headers, wants_html = {}, 'text/html' in (self.headers.get('Accept') or '')
        for name, value in self.headers.items():
            low = name.lower()
            if low in HOP or low in ('host', 'content-length', 'expect') \
                    or (wants_html and low in ('if-none-match', 'if-modified-since', 'range')):
                continue
            if low == 'accept-encoding':
                value = ', '.join(e for e in ('gzip', 'deflate') if e in value.lower()) or 'identity'
            elif low in ('origin', 'referer'):
                value = self.upstream_address(value, host)
            headers[name] = headers[name] + ', ' + value if name in headers else value
        headers['Host'] = up.netloc
        body = apilib.read_body(self, None)
        if body or self.command in ('POST', 'PUT', 'PATCH'):
            headers['Content-Length'] = str(len(body))
        cls = http.client.HTTPSConnection if up.scheme == 'https' else http.client.HTTPConnection
        conn = cls(up.hostname, up.port, timeout=120)
        try:
            try:
                conn.request(self.command, self.path, body=body or None, headers=headers)
                sock = conn.sock  # getresponse may let go of it
                answer = conn.getresponse()
                if (answer.headers.get('content-type') or '').startswith('text/event-stream') and sock:
                    sock.settimeout(None)  # events may be minutes apart
            except (OSError, http.client.HTTPException):
                return self.reply(502, ('artifact-comments: the app at %s is not answering. Start it, then reload.'
                                        % upstream).encode('utf-8'))
            self.relay(answer, host)
        finally:
            conn.close()

    def relay(self, answer, host):
        kind = (answer.headers.get('content-type') or '').lower()
        is_html = kind.startswith('text/html') and self.command != 'HEAD' and answer.status not in (204, 206, 304)
        body = None
        if is_html:
            body = answer.read()
            encoding = (answer.headers.get('content-encoding') or '').strip().lower()
            try:
                if encoding in ('gzip', 'x-gzip'):
                    body, encoding = zlib.decompress(body, 47), ''
                elif encoding == 'deflate':
                    body, encoding = zlib.decompress(body), ''
            except zlib.error:
                pass
            if encoding in ('', 'identity'):
                body = re.sub(rb'<meta\b[^>]*http-equiv\s*=\s*["\']?content-security-policy[^>]*>', b'', body, flags=re.I)
                body = self.server.site.inject(body, urlsplit('http://x' + self.path).path, host)
            else:
                is_html = False  # an encoding we cannot read: pass it on unchanged
        self.send_response_only(answer.status, answer.reason)
        dropped = HOP | {'content-security-policy', 'content-security-policy-report-only'}
        if body is not None:
            dropped = dropped | {'content-length'}
            if is_html:
                dropped |= {'content-encoding', 'etag', 'accept-ranges'}
        for name, value in answer.getheaders():
            low = name.lower()
            if low in dropped:
                continue
            if low == 'set-cookie':
                value = re.sub(r';\s*domain=[^;]*', '', value, flags=re.I)
            elif low == 'location':
                value = self.local(value)
            self.send_header(name, value)
        if body is not None:
            self.send_header('content-length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        empty = self.command == 'HEAD' or answer.status in (204, 304) or answer.status < 200
        if not empty and answer.headers.get('content-length') is None:
            self.close_connection = True  # the end of the body is the end of the connection
            self.send_header('connection', 'close')
        self.end_headers()
        while not empty:
            chunk = answer.read1(65536)
            if not chunk:
                break
            self.wfile.write(chunk)
            self.wfile.flush()

    def local(self, location):
        """A redirect to the app itself stays on this server."""
        up = self.server.site.upstream
        u = urlsplit(location)
        same = u.netloc.lower() == up.netloc.lower() or (
            u.hostname in LOOPBACK and up.hostname in LOOPBACK and u.port == up.port)
        if not u.netloc or not same:
            return location
        return (u.path or '/') + ('?' + u.query if u.query else '') + ('#' + u.fragment if u.fragment else '')


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows, "reuse" lets two servers take one port.
    allow_reuse_address = os.name != 'nt'

    def handle_error(self, request, client_address):
        sys.stderr.write('request failed: %r\n' % (sys.exc_info()[1],))


def bind(host, port, site):
    cls = Server
    if ':' in host:
        cls = type('Server6', (Server,), {'address_family': socket.AF_INET6})
    try:
        srv = cls((host, 8787 if port is None else port), Handler)
    except OSError as e:
        if port is not None:
            raise SystemExit('cannot listen on port %s (%s). Try another --port.' % (port, e.strerror or e))
        srv = cls((host, 0), Handler)
    srv.site = site
    return srv


def lan_address():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(('10.255.255.255', 1))  # picks the network card; sends nothing
            return s.getsockname()[0]
        except OSError:
            return '127.0.0.1'


def store_path(site, db):
    if db:
        path = Path(db).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        return path
    folder = (site.root or Path.cwd()) / STORE_DIR
    folder.mkdir(exist_ok=True)
    ignore = folder / '.gitignore'
    if not ignore.exists():
        ignore.write_bytes(b'*\n')  # comments are never committed by accident
    return folder / 'comments.db'


class Tunnel:
    """cloudflared, when it is installed. The address comes from its log."""

    def __init__(self, local_url, wait=30):
        exe = shutil.which('cloudflared')
        if not exe:
            raise SystemExit('--share needs cloudflared on PATH. Install it (developers.cloudflare.com/tunnel), '
                             'or use --lan for your own Wi-Fi.')
        group = {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == 'nt' \
            else {'start_new_session': True}
        self.proc = subprocess.Popen([exe, 'tunnel', '--url', local_url], stdin=subprocess.DEVNULL,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, **group)
        self.url, found = None, threading.Event()

        def read():  # keeps draining, so cloudflared never blocks on its log
            for line in self.proc.stderr:
                m = re.search(rb'https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com', line)
                if m and not self.url:
                    self.url = m.group().decode('ascii')
                    found.set()
            found.set()

        threading.Thread(target=read, daemon=True).start()
        found.wait(wait)
        if not self.url:
            self.stop()
            raise SystemExit('cloudflared gave no address. Run `cloudflared tunnel --url %s` to see why.' % local_url)

    def stop(self):
        if self.proc.poll() is not None:
            return
        try:
            if os.name == 'nt':
                subprocess.run(['taskkill', '/T', '/F', '/PID', str(self.proc.pid)], capture_output=True, timeout=10)
            else:
                os.killpg(self.proc.pid, signal.SIGKILL)
            self.proc.wait(10)
        except (OSError, subprocess.TimeoutExpired):
            self.proc.kill()


def parser():
    ap = argparse.ArgumentParser(prog='comments.py open', description='Serve a page with comments switched on.')
    ap.add_argument('target', help='an .html file, a folder, or the address of a running app')
    ap.add_argument('--port', type=int, help='default 8787, or any free port when that one is taken')
    ap.add_argument('--host', default=None, help='listen address (default 127.0.0.1)')
    ap.add_argument('--lan', action='store_true', help='let devices on the same Wi-Fi in')
    ap.add_argument('--share', action='store_true', help='public address through cloudflared, until you stop it')
    ap.add_argument('--db', help='comments file (default .artifact-comments/comments.db next to the target)')
    ap.add_argument('--slug', default='', help='one slug for every page')
    ap.add_argument('--token', default=os.environ.get('ARTIFACT_COMMENTS_TOKEN', ''), help='switch on the owner endpoints')
    ap.add_argument('--allow-origin', action='append', default=[], help='let pages on this origin call the API')
    ap.add_argument('--allow-host', action='append', default=[], help='accept this host name too')
    ap.add_argument('--webhook', default=os.environ.get('ARTIFACT_COMMENTS_WEBHOOK', ''),
                    help='post each new comment there')
    return ap


def _stop(*_):
    raise KeyboardInterrupt


def main(argv=None):
    a = parser().parse_args(argv)
    if a.webhook and not hooks.allowed(a.webhook):
        print('--webhook must be an https: address, or http: on localhost', file=sys.stderr)
        return 2
    if a.slug and page.slug_of(a.slug) != a.slug:
        print('--slug takes a-z, 0-9 and -, for example --slug %s' % page.slug_of(a.slug), file=sys.stderr)
        return 2
    try:
        site = Site(a.target, a.slug, a.allow_host)
    except ValueError:
        raise SystemExit('not an address: %s' % a.target)
    db = store_path(site, a.db)
    site.private = {os.path.normcase(os.path.realpath(str(db)) + s) for s in ('', '-wal', '-shm', '-journal')}
    site.store = Store(db)
    site.api = apilib.Api(site.store, a.token, a.allow_origin, a.webhook)
    host = a.host or ('0.0.0.0' if a.lan else '127.0.0.1')
    srv = bind(host, a.port, site)
    port = srv.server_address[1]
    tunnel = None
    for name in ('SIGTERM', 'SIGBREAK'):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), _stop)
    try:
        local = '[%s]' % host if ':' in host else ('127.0.0.1' if host == '0.0.0.0' else host)
        print('open: http://%s:%d%s%s' % (local, port, site.start,
                                          '  (app: %s)' % a.target if site.upstream else ''))
        if a.lan:
            print('same Wi-Fi: http://%s:%d%s' % (lan_address(), port, site.start))
        if a.share:
            tunnel = Tunnel('http://%s:%d' % (local, port))
            site.hosts.add(host_name(tunnel.url.partition('://')[2]))
            print('public: %s%s' % (tunnel.url, site.start))
            print('WARNING: this page is on the internet until you stop it. '
                  'Anyone with the address can read and comment.')
        print('comments: %s' % db)
        print('read them: comments.py todo --db "%s"   (stop the server with Ctrl+C)' % db, flush=True)
        srv.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        print('stopped')
    finally:
        if tunnel:
            tunnel.stop()
        srv.server_close()
        site.store.close()
    return 0
