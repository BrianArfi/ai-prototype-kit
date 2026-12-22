# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""The script tag of the comment layer inside an HTML page. Used by open and add."""
import html
import re

_TAGS = re.compile(r'<!--.*?-->|<script\b((?:"[^"]*"|\'[^\']*\'|[^>"\'])*)>(.*?)</script\s*>', re.I | re.S)
_ATTR = re.compile(r'([^\s"\'=<>/]+)(?:\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s"\'>]+)))?')
MARKER = 'data-artifact-comments-client'


def attributes(text):
    """[(lower-case name, value or None)] in the order of the tag."""
    out = []
    for m in _ATTR.finditer(text):
        value = next((g for g in m.groups()[1:] if g is not None), None)
        out.append((m.group(1).lower(), None if value is None else html.unescape(value)))
    return out


def client_tags(source):
    """[(start, end, attributes)] of every artifact-comments script tag."""
    found = []
    for m in _TAGS.finditer(source):
        if m.group(1) is None:
            continue  # an HTML comment
        attrs = attributes(m.group(1))
        d = dict(attrs)
        if MARKER in d or re.search(r'artifact-comments(\.min)?\.js([?#]|$)', d.get('src') or ''):
            found.append((m.start(), m.end(), attrs))
    return found


def tag(attrs, body=''):
    parts = ['<script']
    for name, value in attrs:
        if value is None:
            parts.append(name)
        else:
            value = html.escape(value, quote=True).encode('ascii', 'xmlcharrefreplace').decode('ascii')
            parts.append('%s="%s"' % (name, value))
    return ' '.join(parts) + '>' + body + '</script>'


def before_body_end(source, text):
    """`text` before the last </body>, or at the end."""
    last = None
    for last in re.finditer(r'</body\s*>', source, re.I):
        pass
    newline = '\r\n' if '\r\n' in source else '\n'
    if last:
        return source[:last.start()] + text + newline + source[last.start():]
    return source + ('' if source.endswith('\n') or not source else newline) + text + newline


def without(source, start, end):
    """`source` without source[start:end], and without the line it leaves empty."""
    at_line_start = start == 0 or source[start - 1] == '\n'
    for newline in ('\r\n', '\n'):
        if at_line_start and source.startswith(newline, end):
            end += len(newline)
            break
    return source[:start] + source[end:]


def slug_of(path):
    """A page path to its slug: docs/Plan v2.html -> docs-plan-v2, docs/index.html -> docs."""
    parts = [p for p in path.replace('\\', '/').split('/') if p]
    if parts:
        parts[-1] = re.sub(r'\.html?\Z', '', parts[-1], flags=re.I)
        if parts[-1].lower() == 'index':
            parts.pop()
    slug = re.sub(r'[^a-z0-9-]+', '-', '-'.join(parts).lower())
    return slug.strip('-')[:80].strip('-') or 'index'
