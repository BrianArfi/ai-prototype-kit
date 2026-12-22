#!/usr/bin/env python3
# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""kit.py: a short text file in, a clickable prototype out."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kitlib import ASSETS, __version__, catalog  # noqa: E402

ME = 'python "%s"' % Path(__file__).resolve()
LIMIT = 20


class Stop(Exception):
    """An expected problem. The message says what is wrong and what to type next."""

    def __init__(self, msg, code=2):
        super().__init__(msg)
        self.code = code


def read(path):
    try:
        return Path(path).read_text(encoding='utf-8-sig')
    except FileNotFoundError:
        raise Stop('no such file: %s. Make one: %s new mockup %s' % (path, ME, path))
    except (UnicodeDecodeError, OSError) as e:
        raise Stop('cannot read %s: %s' % (path, e))


def write(path, text):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def source_of(html_text):
    """The text file that is stored inside a built page, or None."""
    import base64
    import re
    m = re.search(r'<script type="text/plain" id="kit-source">([A-Za-z0-9+/=]*)</script>', html_text)
    return base64.b64decode(m.group(1)).decode('utf-8') if m else None


def parsed(path):
    from kitlib import screens
    text = read(path)
    if str(path).lower().endswith(('.html', '.htm')):
        text = source_of(text)
        if text is None:
            raise Stop('%s was not built by kit.py, so it holds no text to check' % path)
    head = text.lstrip().split('\n---', 1)[0]
    for kind in ('page', 'deck'):
        if '\ntype: %s' % kind in head:
            raise Stop('type: %s is not built yet. Only type: mockup works in this version' % kind)
    try:
        return text, screens.parse(text)
    except screens.ScreenError as e:
        more = ['and %d more' % (len(e.problems) - LIMIT)] if len(e.problems) > LIMIT else []
        raise Stop('\n'.join(['%s: %s' % (Path(path).name, p) for p in e.problems[:LIMIT]] + more))


def report(problems, as_json, show_all=False, **extra):
    problems = sorted(problems, key=lambda p: (p['line'], p['msg']))
    if as_json:
        print(json.dumps(dict(extra, ok=not problems, problems=problems), separators=(',', ':')))
        return
    shown = problems if show_all else problems[:LIMIT]
    for p in shown:
        print(('line %d: %s' % (p['line'], p['msg'])) if p['line'] else p['msg'])
    if len(problems) > len(shown):
        print('and %d more, --all to see them' % (len(problems) - len(shown)))


def cmd_new(a):
    if a.type != 'mockup':
        raise Stop('new %s is not built yet. Only: %s new mockup FILE' % (a.type, ME))
    out = Path(a.file or 'mockup.md')
    if out.exists():
        raise Stop('%s is already there. Pick another name: %s new mockup NAME.md' % (out, ME))
    write(out, read(ASSETS / 'starter-mockup.md'))
    print('wrote %s\nnext: write your screens in it, then %s build %s' % (out, ME, out))
    return 0


def cmd_build(a):
    from kitlib import check, render, screens
    text, doc = parsed(a.file)
    if a.style and a.style not in screens.STYLES and not a.style.endswith('.css'):
        raise Stop('style "%s" is not built yet. Use: %s' % (a.style, ', '.join(screens.STYLES)))
    src = Path(a.file)
    out = Path(a.out) if a.out else src.with_suffix('.html')
    if out.resolve() == src.resolve():
        raise Stop('the output would overwrite the text file. Add --out NAME.html')
    page, drawn = render.page(doc, text, src.resolve().parent, a.style)
    write(out, page)
    problems = check.static(doc, text) + [_split(p) for p in drawn]
    sheet = None
    note = ''
    if not a.no_check:
        sheet = out.with_name(out.stem + '-sheet.png')
        try:
            problems += check.browser(out.resolve(), sheet.resolve())
        except Exception as e:                       # no browser, or it failed: the HTML is still good
            sheet, note = None, 'not checked in a browser: %s' % str(e).split('\n')[0][:200]
    info = {'html': str(out.resolve()), 'sheet': str(sheet.resolve()) if sheet else None,
            'screens': len(doc['screens'])}
    if note:
        info['note'] = note
    if not a.json:
        print('built %s (%d screens, %d KB)' % (out.resolve(), len(doc['screens']), (out.stat().st_size + 512) // 1024))
        if sheet:
            print('sheet %s' % sheet.resolve())
        if note:
            print(note)
        if problems:
            print('%d problem(s). Fix the text file and build again:' % len(problems))
        elif not a.no_check and not note:
            print('check: no problems')
    report(problems, a.json, a.all, **info)
    return 1 if problems else 0


def _split(msg):
    head, _, rest = msg.partition(': ')
    return {'line': int(head[5:]), 'msg': rest} if head.startswith('line ') else {'line': 0, 'msg': msg}


def cmd_check(a):
    from kitlib import check, render
    text, doc = parsed(a.file)
    path = Path(a.file)
    base = path.resolve().parent
    import tempfile
    with tempfile.TemporaryDirectory(prefix='kit-check-') as tmp:
        if path.suffix.lower() in ('.html', '.htm'):
            target, problems = path.resolve(), []
        else:
            page, drawn = render.page(doc, text, base)
            target, problems = Path(tmp) / 'check.html', [_split(p) for p in drawn]
            write(target, page)
        problems += check.static(doc, text)
        note = ''
        try:
            problems += check.browser(target)
        except Exception as e:
            note = 'not checked in a browser: %s' % str(e).split('\n')[0][:200]
    if not a.json:
        if note:
            print(note)
        print('%d problem(s)' % len(problems) if problems else 'check: no problems')
    report(problems, a.json, a.all, **({'note': note} if note else {}))
    return 1 if problems else 0


def cmd_unpack(a):
    text = source_of(read(a.file))
    if text is None:
        raise Stop('%s was not built by kit.py, so there is no text inside it' % a.file)
    out = Path(a.out) if a.out else Path(a.file).with_suffix('.md')
    if out.exists() and not a.force and read(out) != text:
        raise Stop('%s is there and differs. Add --out NAME.md, or --force to replace it' % out)
    write(out, text)
    print('wrote %s\nnext: edit it, then %s build %s' % (out, ME, out))
    return 0


def cmd_parts(a):
    if a.type != 'mockup':
        raise Stop('parts %s is not built yet. Only: %s parts mockup' % (a.type, ME))
    cat = catalog()
    comps = cat['components']
    if a.name:
        if a.name not in comps:
            import difflib
            near = difflib.get_close_matches(a.name, list(comps), 1)
            raise Stop('there is no component "%s".%s List: %s parts mockup' % (
                a.name, ' Did you mean "%s"?' % near[0] if near else '', ME))
        c = comps[a.name]
        if a.json:
            print(json.dumps(dict(c, name=a.name), separators=(',', ':')))
        else:
            print('%s: %s.\nfields: %s\n```\n%s\n```' % (a.name, c['use'], c['fields'], c['example']))
        return 0
    if a.json:
        print(json.dumps(cat, separators=(',', ':')))
        return 0
    print('Header keys: ' + '; '.join('%s: %s' % kv for kv in cat['meta'].items()))
    print('Screens: ' + cat['screen'])
    print('Targets: ' + cat['targets'])
    print('When: ' + cat['when'])
    print('One component per line, `kind: label | detail | key=value -> target`, `- ` lines are its rows.')
    for name, c in comps.items():
        print('  %-9s %s' % (name, c['use']))
    print('One in detail: %s parts mockup NAME' % ME)
    return 0


def cmd_styles(a):
    from kitlib import screens
    if a.json:
        print(json.dumps(screens.STYLES, separators=(',', ':')))
        return 0
    for name, what in screens.STYLES.items():
        print('%-12s %s' % (name, what))
    print('Use one: %s build FILE.md --style NAME' % ME)
    return 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    p = argparse.ArgumentParser(prog='kit.py', description=__doc__,
                                epilog='Exit codes: 0 fine, 1 the check found problems, 2 cannot do it.')
    p.add_argument('--version', action='version', version=__version__)
    sub = p.add_subparsers(dest='cmd', metavar='COMMAND')

    def add(name, fn, help_):
        s = sub.add_parser(name, help=help_)
        s.set_defaults(fn=fn)
        return s

    s = add('new', cmd_new, 'write a starter text file')
    s.add_argument('type', choices=('mockup', 'page', 'deck'))
    s.add_argument('file', nargs='?')
    s.add_argument('--for', dest='preset', help='page preset', choices=(
        'proposal', 'report', 'onepager', 'explainer', 'decision', 'spec', 'status', 'faq', 'landing'))
    s = add('build', cmd_build, 'text file to HTML, check it, draw the sheet')
    s.add_argument('file')
    s.add_argument('--out')
    s.add_argument('--style')
    s.add_argument('--no-check', action='store_true', help='skip the browser check and the sheet')
    s.add_argument('--json', action='store_true')
    s.add_argument('--all', action='store_true')
    s = add('check', cmd_check, 'check a text file or a built HTML file')
    s.add_argument('file')
    s.add_argument('--json', action='store_true')
    s.add_argument('--all', action='store_true')
    s = add('unpack', cmd_unpack, 'get the text back out of a built HTML file')
    s.add_argument('file')
    s.add_argument('--out')
    s.add_argument('--force', action='store_true')
    s = add('styles', cmd_styles, 'the looks a prototype can have')
    s.add_argument('--json', action='store_true')
    s = add('parts', cmd_parts, 'short reference of the components')
    s.add_argument('type', choices=('mockup', 'page'))
    s.add_argument('name', nargs='?')
    s.add_argument('--json', action='store_true')
    a = p.parse_args(argv)
    if not a.cmd:
        p.print_help()
        return 2
    try:
        from kitlib import pagecli                  # type: page is handled there
        code = pagecli.route(a, sys.modules[__name__])
        if code is not None:
            return code
        return a.fn(a)
    except Stop as e:
        print(e, file=sys.stderr)
        return e.code


if __name__ == '__main__':
    sys.exit(main())
