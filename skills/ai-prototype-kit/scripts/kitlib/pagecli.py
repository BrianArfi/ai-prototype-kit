# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""The page side of kit.py. route() answers None when the command is not about a page."""
import json
import re
import tempfile
from pathlib import Path


def is_page(text):
    head = re.match(r'\s*---\n(.*?)\n---', text.lstrip('\ufeff').replace('\r\n', '\n'), re.S)
    return bool(head and re.search(r'^type:\s*"?page"?\s*$', head.group(1), re.M))


def route(a, kit):
    """kit is the kit.py module: Stop, read, write, source_of, report, ME."""
    if a.cmd == 'new' and a.type == 'page':
        return new(a, kit)
    if a.cmd == 'parts' and a.type == 'page':
        return parts(a, kit)
    if a.cmd in ('build', 'check'):
        text = kit.read(a.file)
        if a.file.lower().endswith(('.html', '.htm')):
            text = kit.source_of(text) or ''
        if is_page(text):
            return (build if a.cmd == 'build' else check)(a, kit, text)
    return None


def new(a, kit):
    from kitlib import presets
    name = getattr(a, 'preset', None) or 'explainer'
    if name in ('pitch', 'update', 'teaching') or getattr(a, 'style', None):
        raise kit.Stop('--for %s and --style are for decks. Type: %s new deck FILE' % (name, kit.ME))
    out = Path(a.file or getattr(a, 'out', None) or '%s.md' % name)
    if out.exists():
        raise kit.Stop('%s is already there. Pick another name: %s new page NAME.md' % (out, kit.ME))
    kit.write(out, presets.starter(name))
    print('wrote %s (%s)\nnext: replace every [[question]] with your words, then %s build %s' % (out, name, kit.ME, out))
    return 0


def _fields(cat, name, short=False):
    """What a block takes, with its example. short leaves out what every block has."""
    import outline
    rows = outline.reference(cat, [name]).split('\n')
    rows = [x for x in rows if not x.startswith(('**Header', '**Every') if short else '**Header')]
    out = '\n'.join(rows)[:1200].strip()
    return out if '```' in out else out + '\n' + cat['kinds'][name]['example']


def _how(text, lines):
    """The rules of the blocks these lines stand in, two at most: the answer to the next question."""
    import outline
    from kitlib import page
    cat, out, kind, at = page.catalog(), [], None, {}
    for n, row in reversed(list(enumerate(text.split('\n'), 1))):       # a heading belongs to the @kind under it
        m = re.match(r'@([\w-]+)', row.strip())
        kind = m.group(1) if m else kind
        at[n] = kind
        kind = None if row.startswith('# ') else kind
    seen = None
    for n, row in enumerate(text.split('\n'), 1):                       # and the lines under it too
        seen = at[n] if row.startswith('# ') else seen
        at[n] = seen
    for n in lines:
        name = at.get(n) and (at[n] if at[n] in cat['kinds'] else outline.meant(at[n], cat['kinds']))
        if name and name not in out:
            out.append(name)
    return [_fields(cat, name, True) for name in out[:2]]


def parts(a, kit):
    from kitlib import page
    cat = page.catalog()
    kinds = cat['kinds']
    if a.name:
        if a.name not in kinds:
            import outline
            other = outline.meant(a.name, kinds)
            raise kit.Stop('there is no block "%s".%s List: %s parts page' % (
                a.name, ' Did you mean "%s"?' % other if other else '', kit.ME))
        if a.json:
            print(json.dumps(dict(kinds[a.name], name=a.name), separators=(',', ':')))
        else:
            print(_fields(cat, a.name))
        return 0
    if a.json:
        print(json.dumps(cat, separators=(',', ':')))
        return 0
    print('Header keys: ' + ', '.join(cat['meta']))
    print('One block per "# Statement | detail" heading, then "@kind". "- " lines are its items. Keys of every block: '
          + ', '.join(cat['all']['opts']))
    for name, spec in kinds.items():
        print('  %-12s %s' % (name, spec['use']))
    print('One in detail: %s parts page NAME' % kit.ME)
    return 0


def _parse(a, kit, text):
    from kitlib import page
    try:
        return page.parse(text)
    except page.PageError as e:
        e.problems.sort(key=lambda p: p['line'])
        rows = ['%s: line %d: %s' % (Path(a.file).name, p['line'], p['msg']) for p in e.problems[:20]]
        if len(e.problems) > 20:
            rows.append('and %d more' % (len(e.problems) - 20))
        raise kit.Stop('\n'.join(rows + _how(text, [p['line'] for p in e.problems])))


def _say(a, kit, problems, hints, **info):
    if not a.json and hints:
        for h in (hints if a.all else hints[:5]):
            print('hint: line %d: %s' % (h['line'], h['msg']))
        if len(hints) > 5 and not a.all:
            print('and %d more hints, --all to see them' % (len(hints) - 5))
    if a.json:
        info['hints'] = hints
    kit.report(problems, a.json, a.all, **info)
    return 1 if problems else 0


def _browse(pagecheck, target, sheet=None):
    try:
        return pagecheck.browser(target, sheet) + ('',)
    except Exception as e:                       # no browser, or it failed: the HTML is still good
        return [], [], 'not checked in a browser: %s' % str(e).split('\n')[0][:200]


def build(a, kit, text):
    from kitlib import page, pagecheck
    src = Path(a.file)
    out = Path(a.out) if a.out else src.with_suffix('.html')
    if out.resolve() == src.resolve():
        raise kit.Stop('the output would overwrite the text file. Add --out NAME.html')
    doc = _parse(a, kit, text)
    html, problems = page.render(doc, text, src.resolve().parent, a.style)
    kit.write(out, html)
    found, hints = pagecheck.static(doc, text, html, src.resolve().parent, out.name)
    problems += found
    sheet, note = None, ''
    if not a.no_check:
        sheet = out.with_name(out.stem + '-sheet.png')
        found, more, note = _browse(pagecheck, out.resolve(), sheet.resolve())
        problems, hints = problems + found, hints + more
        if note:
            sheet = None
    info = {'html': str(out.resolve()), 'sheet': str(sheet.resolve()) if sheet else None, 'sections': len(doc['blocks'])}
    if note:
        info['note'] = note
    if not a.json:
        print('built %s (%d sections, %d KB)' % (out.resolve(), len(doc['blocks']), (out.stat().st_size + 512) // 1024))
        if sheet:
            print('sheet %s' % sheet.resolve())
        if note:
            print(note)
        if problems:
            print('%d problem(s). Fix the text file and build again:' % len(problems))
        elif not a.no_check and not note:
            print('check: no problems')
    return _say(a, kit, problems, hints, **info)


def check(a, kit, text):
    from kitlib import page, pagecheck
    path = Path(a.file).resolve()
    doc = _parse(a, kit, text)
    with tempfile.TemporaryDirectory(prefix='kit-check-') as tmp:
        if path.suffix.lower() in ('.html', '.htm'):
            target, html, problems = path, kit.read(path), []
        else:
            html, problems = page.render(doc, text, path.parent)
            target = Path(tmp) / 'check.html'
            kit.write(target, html)
        found, hints = pagecheck.static(doc, text, html, path.parent, path.with_suffix('.html').name)
        found2, more, note = _browse(pagecheck, target)
    problems += found + found2
    if not a.json:
        if note:
            print(note)
        print('%d problem(s)' % len(problems) if problems else 'check: no problems')
    return _say(a, kit, problems, hints + more, **({'note': note} if note else {}))
