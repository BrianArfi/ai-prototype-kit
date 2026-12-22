# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""One message per new comment. Same rules and message as assets/server/server.mjs.

The receiver gets {"text", "content", "allowed_mentions"}: a shape Slack, Discord,
Teams and plain receivers accept. Sending never blocks or fails the comment.
"""
import threading
from urllib.parse import quote, urlsplit

from store import dumps, u16cut


def allowed(url):
    """Only https:, or http: on this machine."""
    try:
        u = urlsplit(url)
        u.port  # raises on a bad port
    except (ValueError, TypeError):
        return False
    if not u.hostname:
        return False
    return u.scheme == 'https' or (u.scheme == 'http' and u.hostname in ('localhost', '127.0.0.1', '::1'))


def page_url(referer, origin):
    """The page the comment was made on, without its query (it can hold the owner key)."""
    for value, whole in ((referer, True), (origin, False)):
        try:
            u = urlsplit(value or '')
            port = u.port
        except ValueError:
            continue
        if u.scheme not in ('http', 'https') or not u.hostname:
            continue
        host = '[%s]' % u.hostname if ':' in u.hostname else u.hostname
        if port and port != (80 if u.scheme == 'http' else 443):
            host += ':%d' % port
        path = quote(u.path or '/', safe="/%:@!$&'()*+,;=-._~[]|^") if whole else '/'
        return '%s://%s%s' % (u.scheme, host, path)
    return ''


def message(slug, c, page):
    def safe(s):
        return str(s).replace('<', '\u2039').replace('>', '\u203a')

    text = 'New %s on %s by %s: %s' % ('reply' if c.get('parent') else 'comment', slug, safe(c['name']), safe(c['text']))
    if c.get('suggest'):
        text += '\nCHANGE "%s" -> "%s"' % (safe(c['suggest']['from']), safe(c['suggest']['to']))
    if page:
        text += '\n%s#ac-%s' % (page, c.get('parent') or c['id'])
    text = u16cut(text, 1900)
    return {'text': text, 'content': text, 'allowed_mentions': {'parse': []}}


def _send(url, data):
    import urllib.request

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    try:
        req = urllib.request.Request(url, data=data, method='POST',
                                     headers={'content-type': 'application/json', 'user-agent': 'artifact-comments'})
        urllib.request.build_opener(NoRedirect).open(req, timeout=5).close()
    except Exception:  # a broken receiver never costs the reader
        pass


def notify(url, slug, c, page):
    t = threading.Thread(target=_send, args=(url, dumps(message(slug, c, page)).encode('utf-8')), daemon=True)
    t.start()
    return t
