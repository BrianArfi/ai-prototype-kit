# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""add, remove, doctor: the script tag in a page, and a check of a published page."""
import argparse
import codecs
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

import page
import store

CLIENT_JS = Path(__file__).resolve().parents[1] / 'assets' / 'artifact-comments.js'
VERSION = '2.0.0'
DEFAULT_SRC = '/artifact-comments.js'
DEFAULT_API = '/api/comments'
UA = 'artifact-comments-cli/2.0'
OURS = ('src', 'defer', 'async', 'data-api', 'data-slug', 'data-version', page.MARKER)


class Problem(Exception):
    """An expected problem: the message says what to type next."""


# ---------------------------------------------------------------- add, remove
def read_page(name):
    path = Path(name)
    if path.suffix.lower() not in ('.html', '.htm') or not path.is_file():
        raise Problem('needs an .html file, not: %s' % name)
    raw = path.read_bytes()
    bom = codecs.BOM_UTF8 if raw.startswith(codecs.BOM_UTF8) else b''
    # surrogateescape: bytes that are not UTF-8 are written back as they were
    return path, bom, raw[len(bom):].decode('utf-8', 'surrogateescape')


def write_page(path, bom, source):
    tmp = path.with_name(path.name + '.ac-tmp')
    tmp.write_bytes(bom + source.encode('utf-8', 'surrogateescape'))
    os.replace(tmp, path)


def inline_code(newline):
    code = CLIENT_JS.read_text('utf-8')
    # Both would end or swallow the script element (references/file-mode.md).
    code = re.sub(r'</(?=script)', r'<\\/', code, flags=re.I).replace('<!--', '<\\!--')
    return newline + code.rstrip('\n').replace('\n', newline) + newline


def default_slug(path):
    try:
        relative = path.resolve().relative_to(Path.cwd().resolve())
    except ValueError:
        relative = Path(path.name)
    return page.slug_of(str(relative))


def add(args):
    path, bom, source = read_page(args.page)
    newline = '\r\n' if '\r\n' in source else '\n'
    found = page.client_tags(source)
    old = dict(found[0][2]) if found else {}
    slug = args.slug or old.get('data-slug') or default_slug(path)
    if not store.SLUG_RE.match(slug):
        raise Problem('bad slug "%s": small letters, digits and "-" only. Add --slug NAME' % slug)
    kept = [a for a in (found[0][2] if found else []) if a[0] not in OURS]
    old_api = old.get('data-api')
    if args.inline:
        if args.src:
            raise Problem('use --inline or --src, not both')
        api = args.api or (old_api if old_api and old_api != 'off' else 'off')
        attrs = [(page.MARKER, None), ('data-slug', slug), ('data-api', api), ('data-version', VERSION)]
        new = page.tag(attrs + kept, inline_code(newline))
        how = 'inline, ' + ('file mode (comments stay in the reader\'s browser)' if api == 'off' else 'API ' + api)
    else:
        api = args.api or (old_api if old_api != 'off' else None)
        src = args.src or old.get('src') or DEFAULT_SRC
        attrs = [(page.MARKER, None), ('src', src), ('data-slug', slug)] + ([('data-api', api)] if api else [])
        new = page.tag(attrs + kept + [('defer', None)])
        how = 'src ' + src
    if found:
        out = source
        for start, end, _ in reversed(found[1:]):
            out = page.without(out, start, end)
        start, end, _ = found[0]
        out = out[:start] + new + out[end:]
    else:
        out = page.before_body_end(source, new)
    if out == source:
        print('already there: %s (slug %s)' % (path, slug))
        return 0
    write_page(path, bom, out)
    print('%s %s: slug %s, %s' % ('updated' if found else 'added to', path, slug, how))
    if not args.inline:
        first = '' if re.match(r'(https?:)?//', src, re.I) else ' with %s next to it' % CLIENT_JS
        print('next: publish the page%s, then: comments.py doctor --base URL' % first)
    return 0


def remove(args):
    path, bom, source = read_page(args.page)
    found = page.client_tags(source)
    if not found:
        print('no comment tag in %s' % path)
        return 0
    for start, end, _ in reversed(found):
        source = page.without(source, start, end)
    write_page(path, bom, source)
    print('removed from %s (saved comments in the page are kept)' % path)
    return 0


# ---------------------------------------------------------------- doctor
def fetch(url, method='GET', headers=None):
    """(status, headers, text). Status 0: the server was not reached."""
    import urllib.error
    import urllib.request
    req = urllib.request.Request(url, method=method, headers=dict({'User-Agent': UA}, **(headers or {})))
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.headers, r.read(4 * 1024 * 1024).decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read(65536).decode('utf-8', 'replace')
    except (OSError, ValueError) as e:
        return 0, {}, str(getattr(e, 'reason', e))


def origin(url):
    u = urlsplit(url)
    return '%s://%s' % (u.scheme, u.netloc.lower())


def as_json(text):
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def check(base, slug=''):
    """(facts, problem, next step). `problem` is '' when the page works."""
    facts = {'page': base}
    status, _, body = fetch(base)
    if status != 200:
        return facts, 'the page answers %s' % (status or 'nothing (%s)' % body), \
            'check the address, or publish the page again'
    found = page.client_tags(body)
    if not found:
        return facts, 'no comment tag in the page', 'comments.py add PAGE.html, then publish it again'
    attrs = dict(found[0][2])
    inline = page.MARKER in attrs and not attrs.get('src')
    last = [p for p in urlsplit(base).path.split('/') if p]
    facts['slug'] = slug or attrs.get('data-slug') or page.slug_of(last[-1] if last else '')
    if len(found) > 1:
        return facts, '%d comment tags in the page' % len(found), 'comments.py add PAGE.html (keeps one), then publish'
    if not inline:
        script = urljoin(base, attrs.get('src') or DEFAULT_SRC)
        status, _, code = fetch(script)
        facts['script'] = script
        if status != 200 or 'ArtifactComments' not in code:
            return facts, 'the script %s answers %s' % (script, status if status != 200 else 'something else'), \
                'publish %s at that address' % CLIENT_JS
    if not store.SLUG_RE.match(facts['slug']):
        return facts, 'bad slug "%s"' % facts['slug'], 'comments.py add PAGE.html --slug NAME, then publish'
    if attrs.get('data-api') == 'off':
        facts['api'] = 'off'
        return facts, '', ''
    api = urljoin(base, attrs.get('data-api') or DEFAULT_API)
    facts['api'] = api
    setup = 'set up the backend (references/backends.md), or comments.py add PAGE.html --api URL'
    join = '&' if '?' in api else '?'
    cross = origin(api) != origin(base)
    status, headers, text = fetch(api + join + 'slug=' + quote(facts['slug']),
                                  headers={'Origin': origin(base)} if cross else None)
    data = as_json(text)
    if status != 200 or not isinstance(data.get('comments'), list):
        why = data.get('error') or (status if status != 200 else 'something that is not comment data')
        return facts, 'the API %s answers %s' % (api, why), setup
    facts['comments'] = len(data['comments'])
    if cross:
        allow = 'set the allowed origin of the backend to %s (references/backends.md)' % origin(base)
        if headers.get('Access-Control-Allow-Origin') not in ('*', origin(base)):
            return facts, 'the API does not allow this page to read it (CORS)', allow
        status, headers, _ = fetch(api, 'OPTIONS', {'Origin': origin(base), 'Access-Control-Request-Method': 'POST',
                                                    'Access-Control-Request-Headers': 'content-type'})
        if status not in (200, 204) or headers.get('Access-Control-Allow-Origin') not in ('*', origin(base)):
            return facts, 'the API does not allow this page to post (CORS preflight %s)' % status, allow
    info = as_json(fetch(api + join + 'info=1')[2]).get('info')
    if info:
        facts['owner_key'], facts['version'] = bool(info.get('owner')), info.get('version')
    return facts, '', ''


def doctor(args):
    base = args.base
    if not re.match(r'https?://', base, re.I):
        raise Problem('--base needs the full address of the page, with http:// or https://')
    facts, problem, step = check(base, args.slug)
    if args.json:
        print(store.dumps(dict(facts, ok=not problem, problem=problem, next=step)))
    elif problem:
        print('problem: %s\nnext: %s' % (problem, step))
    else:
        if facts['api'] == 'off':
            print('ok: file mode, slug %s (comments stay in the reader\'s browser)' % facts['slug'])
        else:
            owner = {True: ', owner key set', False: ', no owner key'}.get(facts.get('owner_key'), '')
            print('ok: page, script and API work. slug %s, %d comments%s' % (facts['slug'], facts['comments'], owner))
    return 1 if problem else 0


# ---------------------------------------------------------------- command line
def parser(cmd):
    ap = argparse.ArgumentParser(prog='comments.py ' + cmd)
    if cmd == 'doctor':
        ap.add_argument('--base', required=True, help='address of the published page')
        ap.add_argument('--slug', default='', help='when the page sets it in code')
        ap.add_argument('--json', action='store_true')
        return ap
    ap.add_argument('page', help='an .html file')
    if cmd == 'add':
        ap.add_argument('--slug', default='', help='default: kept, else made from the file path')
        ap.add_argument('--api', help='address of the comments API (default /api/comments)')
        ap.add_argument('--src', help='address of the script (default %s)' % DEFAULT_SRC)
        ap.add_argument('--inline', action='store_true', help='put the whole script into the file')
    return ap


def main(cmd, argv):
    args = parser(cmd).parse_args(argv)
    try:
        return {'add': add, 'remove': remove, 'doctor': doctor}[cmd](args)
    except (Problem, OSError) as e:
        print(e, file=sys.stderr)
        return 1
