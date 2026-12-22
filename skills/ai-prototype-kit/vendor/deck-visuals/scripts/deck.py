#!/usr/bin/env python3
# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""Turn a short text file into an HTML slide deck, and check it.

    deck.py build deck.md [-o deck.html] [--open] [--no-check] [--json]
    deck.py check deck.html|deck.md [--json]
    deck.py new [--for pitch|update|teaching|decision] [-o deck.md]
    deck.py scenes [name ...] [--write]
    deck.py unpack deck.html [-o deck.md]

Exit codes: 0 done, 1 check found problems, 2 bad input, 3 no browser for check.
"""
import argparse
import base64
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import outline  # noqa: E402

VERSION = '2.0.0'
ASSETS = Path(__file__).resolve().parent.parent / 'assets'
REFERENCE = ASSETS.parent / 'references' / 'scenes.md'
TONES = ('bad', 'accent', 'good', 'planned', 'mute')
SAME_TONE = {'muted': 'mute', 'info': 'accent', 'note': 'accent', 'success': 'good', 'ok': 'good', 'error': 'bad', 'danger': 'bad'}
OWN_CELLS = ('table', 'compare', 'plan', 'code', 'custom')     # cells that may hold a tone or an = of their own
STYLES = ('clean', 'ink', 'bold', 'soft', 'terminal', 'blueprint')
WORD_KEYS = ('before', 'after', 'planned', 'lower', 'higher', 'step', 'week', 'now', 'na', 'notes', 'slide')
ART = ('icon', 'clock', 'dots', 'crowd', 'bubble', 'list', 'bar', 'number', 'doc', 'phone', 'window', 'voice')
MIME = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.gif': 'image/gif', '.webp': 'image/webp',
        '.svg': 'image/svg+xml', '.avif': 'image/avif', '.mp4': 'video/mp4', '.webm': 'video/webm'}


QR_BYTES = 213  # versions 1 to 10, error level M


class Problem(Exception):
    """Bad input. The message has the line and the fix."""


def asset(name):
    return (ASSETS / name).read_text(encoding='utf-8')


def catalog():
    return json.loads(asset('scenes.json'))


def read(path):
    try:
        return Path(path).read_text(encoding='utf-8-sig')
    except (OSError, UnicodeDecodeError) as exc:
        raise Problem('cannot read %s (%s). Give a UTF-8 text file.' % (path, type(exc).__name__))


def number(text):
    """The number in "1,100", "$4", "-3" or "25 min", or None."""
    m = re.match(r'^\s*(?:[$€£¥]|Rp)?\s*(-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)\s*(?:%|[A-Za-z/]{1,6})?\s*$', text or '')
    return float(m.group(1).replace(',', '')) if m else None


def named(items, name):
    plain = lambda t: re.sub(r'\*\*|[*`]', '', t).strip().lower()
    return [i for i, it in enumerate(items) if plain(it['text']) == plain(name)]


def scene_rules(n, b):
    """What the catalog cannot say: numbers, matching counts, names that must exist."""
    out, kind, opts, items = [], b['kind'], b['opts'], b['items']
    here = 'slide %d (line %d)' % (n, b['line'])

    def need(ok, line, msg):
        if not ok:
            out.append('line %d: %s' % (line, msg))
        return ok

    def amount(text, line):
        v = number(text)
        good = v is not None and v >= 0 and not re.match(r'^\s*\d{1,3}(\.\d{3})+\s*$', text)
        need(good, line, '"%s" is not a number this chart can draw: 0 or more, like 1100, 1,100 or 2.5' % text)
        return v if good else 0

    if kind in ('bars', 'lines', 'share') and opts.get('mark') and not named(items, opts['mark']):
        out.append('%s: mark: "%s" is not one of the names' % (here, opts['mark']))
    if kind == 'numbers':
        for it in items:
            a = it['attrs']
            need(('value' in a) != ('from' in a or 'to' in a) and ('from' in a) == ('to' in a), it['line'],
                 'a number wants value=, or from= and to=')
            for k in ('from', 'to'):
                if k in a:
                    need(number(a[k]) is not None, it['line'], '%s="%s" is not a number' % (k, a[k]))
            need(a.get('good', 'up') in ('up', 'down'), it['line'], 'good= is up or down')
    elif kind == 'bars':
        for it in items:
            amount(it['detail'], it['line'])
    elif kind == 'lines' and opts.get('x'):
        xs = [x for x in opts['x'].split('|') if x.strip()]
        if not 2 <= len(xs) <= 12:
            out.append('%s: x: wants 2 to 12 labels split by |' % here)
        for it in items:
            values = it['detail'].split()
            need(len(values) == len(xs), it['line'], 'this series has %d numbers, x: has %d labels' % (len(values), len(xs)))
            for v in values:
                amount(v, it['line'])
    elif kind == 'share':
        if opts.get('as', 'bar') not in ('bar', 'dots'):
            out.append('%s: as: is bar or dots' % here)
        total = sum(amount(it['detail'], it['line']) for it in items)
        want = number(opts['total']) if opts.get('total') else (100 if opts.get('unit', '%') == '%' else None)
        if opts.get('total') and want is None:
            out.append('%s: total: wants a number' % here)
        elif want is not None and abs(total - want) > max(.5 if want == 100 else 0, want * 1e-9):
            out.append('%s: the parts add up to %g, not %g. Fix a number or set total:' % (here, total, want))
        elif total <= 0:
            out.append('%s: the parts add up to nothing' % here)
    elif kind == 'timeline' and opts.get('now') and not named(items, opts['now']):
        out.append('%s: now: "%s" is not one of the dates' % (here, opts['now']))
    elif kind == 'plan':
        cols = [x.strip().lower() for x in opts.get('over', '').split('|') if x.strip()]
        last = len(cols) or 16
        for it in items:
            m = re.match(r'^\s*(\d+)(?:\s*-\s*(\d+))?\s*$', it['detail'])
            first, to = (int(m.group(1)), int(m.group(2) or m.group(1))) if m else (0, 0)
            need(1 <= first <= to <= last, it['line'], '"%s" is not a column or range inside 1-%d, like 1-2' % (it['detail'], last))
        now = opts.get('now', '').strip().lower()
        if now and now not in cols and not (now.isdigit() and 1 <= int(now) <= last):
            out.append('%s: now: wants a column name or number' % here)
    elif kind == 'system' and b['code']:
        need(len(b['code']) == 1 and len(b['code'][0]['text'].split('\n')) <= 7, b['code'][0]['line'],
             '@system takes one ``` block of at most 7 lines')
    elif kind == 'hub' and len([x for x in opts.get('rows', '').split('|') if x.strip()]) > 4:
        out.append('%s: rows: at most 4, split by |' % here)
    elif kind in ('code', 'custom') and b['code']:
        if need(len(b['code']) == 1, b['code'][-1]['line'], '@%s takes one ``` block, this is number %d: move it to its own slide' % (kind, len(b['code']))) and kind == 'code':
            code = b['code'][0]
            count = len(code['text'].split('\n'))
            need(count <= 14, code['line'], '@code shows 14 lines at most, this block has %d: cut it or use two slides' % count)
            for part in opts.get('lines', '').split(',') if opts.get('lines') else []:
                m = re.match(r'^\s*(\d+)(?:\s*-\s*(\d+))?\s*$', part)
                first, to = (int(m.group(1)), int(m.group(2) or m.group(1))) if m else (0, 0)
                need(1 <= first <= to <= count, b['line'], 'lines: "%s" is not a line or range inside 1-%d, like 2-4' % (part.strip(), count))
    elif kind == 'end' and len(opts.get('qr', '').encode('utf-8')) > QR_BYTES:
        out.append('%s: qr: is %d bytes, the code holds %d at most: use a shorter link' % (here, len(opts['qr'].encode('utf-8')), QR_BYTES))
    elif kind == 'split':
        need(b['images'] or opts.get('art'), b['line'], '@split needs a picture line ![what it shows](file.png) or "art: ..."')
    elif kind == 'agenda' and opts.get('now') and not named(items, opts['now']):
        out.append('%s: now: "%s" is not one of the parts' % (here, opts['now']))
    elif kind == 'matrix':
        for it in items:
            for k in ('x', 'y'):
                v = number(it['attrs'].get(k, ''))
                need(v is not None and 0 <= v <= 100, it['line'], 'a point wants x= and y=, each 0 to 100')
        if opts.get('mark') and not named(items, opts['mark']):
            out.append('%s: mark: "%s" is not one of the names' % (here, opts['mark']))
        for k in ('across', 'up'):
            if opts.get(k):
                need(len(opts[k].split('|')) == 2, b['line'], '%s: wants two ends split by |' % k)
    elif kind == 'funnel':
        last = None
        for it in items:
            v = amount(it['detail'], it['line'])
            need(last is None or v <= last, it['line'], 'a funnel stage cannot be bigger than the one before, use @bars')
            last = v
    elif kind == 'layers' and opts.get('mark') and not named(items, opts['mark']):
        out.append('%s: mark: "%s" is not one of the names' % (here, opts['mark']))
    elif kind == 'tree':
        def walk(nodes, depth):
            return [(n, depth) for n in nodes] + [p for n in nodes for p in walk(n['kids'], depth + 1)]
        nodes = walk(items, 1)
        need(2 <= len(nodes) <= 12, b['line'], '@tree wants 2 to 12 nodes, it has %d' % len(nodes))
        need(all(d <= 3 for n, d in nodes), b['line'], '@tree goes 3 levels deep at most')
    elif kind == 'table' and opts.get('columns'):
        cols = [c.strip() for c in opts['columns'].split('|')]
        if not 2 <= len(cols) <= 6:
            out.append('%s: table wants 2 to 6 columns, split by |' % here)
        for it in items:
            have = 1 + len(([it['detail']] if it['detail'] or it['more'] else []) + it['more'])
            need(have == len(cols), it['line'], 'this row has %d cells, columns: names %d' % (have, len(cols)))
        pick = opts.get('pick', '').lower()
        if pick and pick not in [c.lower() for c in cols] and not named(items, pick):
            out.append('%s: pick: "%s" is not a column or a row name' % (here, opts['pick']))
    return out


def parse(text):
    """The parsed deck with every slide given its scene, or Problem."""
    cat = catalog()
    try:
        doc = outline.parse(text)
    except outline.OutlineError as exc:
        raise Problem(str(exc))
    for b in doc['blocks']:
        b['kind'] = b['kind'] or ('points' if b['items'] else 'statement')
        if b['kind'] not in OWN_CELLS:
            keys = {*cat['all']['attrs'], *(cat['kinds'].get(b['kind'], {}).get('attrs') or {})}
            for it in b['items'] + b['plus']:
                outline.loose_attrs(it, keys)
    bad = outline.validate(doc, cat)
    meta = doc['meta']
    if meta.get('type', 'deck') != 'deck':
        bad.append('header: "type: %s" is not a deck. ai-prototype-kit builds mockups and pages' % meta['type'])
    if meta.get('style', 'clean') not in STYLES:
        bad.append('header: style "%s" is not known.%s Use: %s' % (meta['style'], outline._near(meta['style'], STYLES), ', '.join(STYLES)))
    for pair in re.split(r',(?=\s*[a-z]+\s*=)', meta.get('words', '')) if meta.get('words') else []:
        key, eq, word = pair.partition('=')
        if not eq or key.strip() not in WORD_KEYS or not word.strip():
            bad.append('header: words: wants key=word pairs split by commas, keys are %s; this is "%s"' % (
                ', '.join(WORD_KEYS), pair.strip()))
    if meta.get('theme', 'light') not in ('light', 'dark'):
        bad.append('header: theme is light or dark')
    if meta.get('accent') and not re.match(r'^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$', meta['accent']):
        bad.append('header: accent is a hex colour, like accent: #7a3ff2')
    for n, b in enumerate(doc['blocks'], 1):
        for it in [k for i in b['items'] + b['plus'] for k in outline._walk(i)]:
            a, where = it['attrs'], 'slide %d (line %d)' % (n, it['line'])
            if a.get('tone'):
                a['tone'] = SAME_TONE.get(a['tone'], a['tone'])
            if a.get('tone') and a['tone'] not in TONES:
                bad.append('%s: tone="%s" is not known.%s Use: %s' % (where, a['tone'], outline._near(a['tone'], TONES), ', '.join(TONES)))
            if a.get('mark') and not re.match(r'^\s*[\d.]+([ ,]+[\d.]+){3}\s*$', a['mark']):
                bad.append('%s: mark wants four numbers in percent: mark="x y w h"' % where)
        for spec in [it['attrs'].get('art') for it in b['items']] + [b['opts'].get('art')]:
            if spec and spec.split(':')[0] not in ART:
                bad.append('slide %d (line %d): art "%s" is not known. Use: %s' % (n, b['line'], spec, ', '.join(ART)))
        if b['kind'] == 'compare' and b['opts'].get('columns'):
            cols = [c for c in b['opts']['columns'].split('|') if c.strip()]
            if not 2 <= len(cols) <= 4:
                bad.append('slide %d (line %d): compare wants 2 to 4 columns, split by |' % (n, b['line']))
            for it in b['items']:
                if len(cols) != len([it['detail']] + it['more']):
                    bad.append('line %d: this row needs %d cells after its name' % (it['line'], len(cols)))
        bad += scene_rules(n, b)
    if bad:
        raise Problem('\n'.join(bad[:20] + (['and %d more' % (len(bad) - 20)] if len(bad) > 20 else []) + how(doc, bad, cat)))
    return doc


def how(doc, bad, cat):
    """The rules of the scenes these problems are about, two at most: the answer to the next question."""
    names = []
    for msg in bad:
        m = re.match(r'(slide|line) (\d+)', msg)
        n = int(m.group(2)) if m else 0
        block = (doc['blocks'][n - 1] if m.group(1) == 'slide' else
                 next((b for b in reversed(doc['blocks']) if b['line'] <= n), None)) if m else None
        kind = block and block['kind']
        if kind and kind not in cat['kinds']:
            kind = outline.meant(kind, cat['kinds'])
        if kind and kind not in names:
            names.append(kind)
    rows = outline.reference(cat, names[:2]).split('\n') if names else []
    return [x for x in rows if x and not x.startswith('**')]


def data_uri(src, base, line):
    if src.startswith('data:'):
        return src
    if '://' in src:
        raise Problem('line %d: a deck works offline. Save %s next to the deck and name the file.' % (line, src[:60]))
    path = base / src
    mime = MIME.get(path.suffix.lower())
    if not mime:
        raise Problem('line %d: %s is not a picture or video this builder knows (%s)' % (line, src, ', '.join(sorted(MIME))))
    if not path.is_file():
        raise Problem('line %d: no file %s. Fix the path, it is relative to the deck file.' % (line, src))
    return 'data:%s;base64,%s' % (mime, base64.b64encode(path.read_bytes()).decode('ascii'))


def icons_used(doc):
    lib = json.loads(asset('icons.json'))
    out = {}
    for b in doc['blocks']:
        specs = [(it['attrs'].get('icon'), it['line']) for it in b['items'] + b['plus']]
        arts = [(it['attrs'].get('art'), it['line']) for it in b['items'] + b['plus']] + [(b['opts'].get('art'), b['line'])]
        specs += [(a[5:], line) for a, line in arts if a and a.startswith('icon:')]
        for name, line in specs:
            if not name:
                continue
            real = lib['alias'].get(name, name)
            if real not in lib['icons']:
                near = outline._near(name, list(lib['icons']) + list(lib['alias']))
                raise Problem('line %d: there is no icon "%s".%s' % (line, name, near or ' Try: check, mic, clock, users.'))
            out[name] = lib['icons'][real]
    return out


def escape_source(text):
    return text.replace('&', '&amp;').replace('<', '&lt;')


def unescape_source(text):
    return text.replace('&lt;', '<').replace('&amp;', '&')


def html_text(text):
    return escape_source(text).replace('"', '&quot;').replace('>', '&gt;')


def render(text, base):
    """(html, doc) for the source text; media paths are relative to base."""
    doc = parse(text)
    meta = doc['meta']
    if meta.get('style') == 'terminal':
        meta.setdefault('theme', 'dark')
    media, slides = {}, []
    for b in doc['blocks']:
        images = []
        for im in b['images']:
            media[im['src']] = data_uri(im['src'], base, im['line'])
            images.append({'src': im['src'], 'alt': im['alt'], 'video': media[im['src']].startswith('data:video')})
        for it in b['items']:
            src = it['attrs'].get('image')
            if src:
                media[src] = data_uri(src, base, it['line'])
        slides.append(dict({k: b[k] for k in ('kind', 'title', 'opts', 'items', 'plus', 'notes', 'text', 'code', 'line')},
                           images=images))
    data = {'meta': meta, 'slides': slides, 'media': media, 'icons': icons_used(doc),
            'logo': data_uri(meta['logo'], base, 1) if meta.get('logo') else ''}
    lang = meta.get('lang', 'en')
    attrs = 'lang="%s" data-style="%s"' % (html_text(lang), meta.get('style', 'clean'))
    if lang.split('-')[0] in ('ar', 'he', 'fa', 'ur'):
        attrs += ' dir="rtl"'
    if meta.get('accent'):
        attrs += ' data-accent style="--user-accent:%s"' % meta['accent']
    title = meta.get('title') or re.sub(r'\*\*|[*`]', '', doc['blocks'][0]['title'])
    blob = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
    page = ('<!doctype html>\n<html %s>\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            '<meta name="generator" content="deck-visuals %s">\n<title>%s</title>\n<style>\n%s</style>\n</head>\n'
            '<body class="laying">\n<div id="stage"><div id="deck"></div></div>\n<div id="bar"></div>\n'
            '<aside id="notes" aria-label="Speaker notes"></aside>\n'
            '<!-- Built by deck.py. Do not edit: run "deck.py unpack", change the text, build again.\n'
            '     Icons: Lucide, ISC License, Copyright (c) Lucide Icons and Contributors. -->\n'
            '<script type="text/plain" id="deck-source">%s</script>\n'
            '<script type="application/json" id="deck-data">%s</script>\n<script>\n%s</script>\n</body>\n</html>\n'
            ) % (attrs, VERSION, html_text(title), asset('engine.css'), escape_source(text), blob, asset('engine.js'))
    return page, doc


def words(*parts):
    return sum(len(re.findall(r'\w+(?:[\'.,:]\w+)*', p or '')) for p in parts)


def lint(doc):
    """What the text alone shows: ([{n, line, msg}], slides with a number and no source)."""
    out, hints, seen, total = [], [], [], 0.0
    for n, b in enumerate(doc['blocks'], 1):
        def say(msg, line=b['line']):
            out.append({'n': n, 'line': line, 'msg': msg})
        count = words(b['title'])
        if b['kind'] not in ('title', 'end', 'quote'):
            if count > 14:
                say('title is %d words, keep it to 14 or fewer' % count)
            elif count <= 2:
                say('title "%s" is only a topic, say what the slide shows' % b['title'][:40])
        seen.append(b['kind'])
        if len(seen) >= 3 and len(set(seen[-3:])) == 1:
            say('@%s three times in a row, change the scene of one' % b['kind'])
        cells = []
        for it in b['items'] + b['plus']:
            cells += [it['text'], it['detail']] + it['more'] + [it['attrs'].get('value', '')]
        body = words(*cells, *b['text'], *[b['opts'].get(k, '') for k in
                     ('number', 'label', 'detail', 'ask', 'columns', 'back', 'before', 'after', 'by',
                      'x', 'center', 'rows', 'over')])
        if body > (60 if b['kind'] in ('compare', 'table', 'lines') else 40):
            say('%d words besides title and notes, the room reads 40 at most: move words to the notes' % body)
        everything = ' '.join([b['title'], b['notes']] + cells + b['text'] + list(b['opts'].values()))
        left = re.search(r'\b(lorem|todo|tbd|xxx)\b', everything, re.I)
        if left:
            say('"%s" is still in the text, write the real words' % left.group(1))
        if '\u2014' in everything:
            say('em-dash in the text, use a comma, a colon or a full stop')
        for im in b['images']:
            if not im['alt'].strip():
                say('the picture %s has no description: ![what it shows](file)' % im['src'], im['line'])
        shown = ' '.join([b['title'], b['opts'].get('number', '')] + cells + b['text'])
        if re.search(r'\d', shown) and not b['opts'].get('source') and 'source' not in b['notes'].lower():
            hints.append(n)
        try:
            total += float(b['opts'].get('time') or 0)
        except ValueError:
            say('time: wants seconds, like time: 45')
    try:
        minutes = float(doc['meta'].get('minutes') or 0)
    except ValueError:
        minutes = 0
    if minutes and total and abs(total / 60 - minutes) > minutes * .15:
        out.append({'n': 0, 'line': 1, 'msg': 'time: adds up to %.1f min, the plan says %g' % (total / 60, minutes)})
    return out, hints


def browser_check(html, sheet, sheet_theme='light'):
    """Problems measured in the page, in both themes; writes the contact sheet when asked."""
    import chrome
    with chrome.Browser(timeout=30) as br:
        tab = br.tab(1280, 720)
        tab.goto(html.resolve().as_uri() + '?still')
        tab.eval('DECK.ready')
        found = tab.eval('DECK.check()')
        theme = tab.eval('document.documentElement.dataset.theme')
        tab.eval('document.documentElement.dataset.theme="%s"' % ('light' if theme == 'dark' else 'dark'))
        found += tab.eval('DECK.check({contrast:true})')
        tab.eval('document.documentElement.dataset.theme="%s"' % theme)
        if sheet:
            tab.eval('document.documentElement.dataset.theme="%s"' % sheet_theme)
            tab.size(1368, 720)
            tab.eval('DECK.mode("grid")')
            tab.shot(sheet, full=True)
        found += [{'n': 0, 'line': 1, 'msg': 'page ' + line[:160]} for line in tab.logs]
    return found


def report(doc, html, sheet, as_json=False, no_check=False, name=None):
    """Run both checks and print the few lines. -> number of problems, or None when the page was not checked."""
    found, hints = lint(doc)
    skipped = ''
    if no_check:
        skipped = 'layout check off (--no-check)'
    else:
        import chrome
        try:
            found += browser_check(html, sheet, doc['meta'].get('theme', 'light'))
        except chrome.NoBrowser as exc:
            skipped = 'the layout was not checked, text checks ran. %s' % str(exc)[:200]
        except chrome.PageError as exc:
            skipped = 'the browser check failed: %s' % str(exc)[:200]
    if skipped:
        sheet = None
    seen, rows = set(), []
    for p in sorted(found, key=lambda p: p['n']):
        if (p['n'], p['msg']) not in seen:
            seen.add((p['n'], p['msg']))
            rows.append(p)
    seconds = 0.0
    for b in doc['blocks']:
        try:
            seconds += float(b['opts'].get('time') or 0)
        except ValueError:
            pass
    minutes = doc['meta'].get('minutes') or (round(seconds / 60) if seconds else '')
    size = html.stat().st_size / 1024
    name = name or html
    if as_json:
        print(json.dumps({'html': str(name), 'slides': len(doc['blocks']), 'kb': round(size), 'problems': rows,
                          'hints': hints, 'skipped': skipped, 'sheet': str(sheet) if sheet else None},
                         separators=(',', ':')))
    else:
        print('%s  %d slides, %d KB%s' % (name, len(doc['blocks']), round(size),
                                          ', about %s min' % minutes if minutes else ''))
        print('check: %s' % ('%d to fix' % len(rows) if rows else skipped or 'clean'))
        for p in rows[:20]:
            print('  slide %d (line %d): %s' % (p['n'], p['line'], p['msg']) if p['n'] else '  deck: %s' % p['msg'])
        if len(rows) > 20:
            print('  and %d more, --json lists all' % (len(rows) - 20))
        if rows and skipped:
            print('  ' + skipped)
        if hints:
            print('hint: numbers without "source:" on slide %s' % ', '.join(map(str, hints[:12])))
        if sheet:
            print('sheet: %s (look once)' % sheet)
    return None if skipped and not no_check else len(rows)


def build(a):
    src = Path(a.file)
    text = read(src)
    out = Path(a.out) if a.out else src.with_suffix('.html')
    if out.resolve() == src.resolve():
        raise Problem('the output would overwrite the text. Name another file with -o deck.html')
    page, doc = render(text, src.resolve().parent)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(page.encode('utf-8'))
    report(doc, out, out.with_name(out.stem + '-sheet.png'), a.json, a.no_check)
    if a.open:
        import webbrowser
        webbrowser.open(out.resolve().as_uri())
    return 0


def source_of(path):
    m = re.search(r'<script type="text/plain" id="deck-source">(.*?)</script>', read(path), re.S)
    if not m:
        raise Problem('%s has no deck text inside: it was not built by deck.py. Write it as deck.md (deck.py new).' % path)
    return unescape_source(m.group(1))


def check(a):
    path = Path(a.file)
    if path.suffix.lower() in ('.html', '.htm'):
        n = report(parse(source_of(path)), path, path.with_name(path.stem + '-sheet.png'), a.json)
    else:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            page, doc = render(read(path), path.resolve().parent)
            out = Path(tmp) / (path.stem + '.html')
            out.write_bytes(page.encode('utf-8'))
            n = report(doc, out, None, a.json, name=path)
    return 3 if n is None else 1 if n else 0


def unpack(a):
    path = Path(a.file)
    text, out = source_of(path), Path(a.out) if a.out else path.with_suffix('.md')
    if out.exists() and out.read_text(encoding='utf-8-sig') != text:
        raise Problem('%s exists and is different. Name another file with -o.' % out)
    out.write_bytes(text.encode('utf-8'))
    print('%s  the text of the deck. Change it, then: deck.py build %s' % (out, out))
    return 0


STORIES = {
    'pitch': [('title', 'Your product in one promise'), ('pictures', 'The problem costs someone time every day'),
              ('loop', 'The same problem comes back again and again'), ('flow', 'Our product solves it in three steps'),
              ('compare', 'The other choices miss what matters'), ('people', 'We ask for one decision today')],
    'update': [('title', 'Where the project stands this month'), ('statement', 'The one change you must know about'),
               ('before-after', 'The work is simpler than a month ago'), ('flow', 'Three things happen next'),
               ('people', 'We need one decision from you')],
    'teaching': [('title', 'What you can do after this hour'), ('pictures', 'You have met this problem before'),
                 ('flow', 'The method has three steps'), ('before-after', 'The same task looks different after practice'),
                 ('points', 'Three things to remember tomorrow')],
    'decision': [('title', 'The decision we need today'), ('statement', 'Waiting has a price every week'),
                 ('compare', 'Three options, one clear choice'), ('flow', 'The chosen option starts small'),
                 ('people', 'Approve it today and it starts Monday')],
}


def new(a):
    out = Path(a.out or 'deck.md')
    if out.exists():
        raise Problem('%s exists. Name another file with -o.' % out)
    kinds = catalog()['kinds']
    style = 'style: %s\n' % a.style if a.style else ''
    parts = ['---\ntitle: My deck\nminutes: 10\n' + style + '---\n<!-- One "# Title" per slide. The titles alone should tell the story.\n'
             '     Replace every example with your own facts. Fields: deck.py scenes <name> -->\n']
    for kind, title in STORIES[a.story]:
        example = [line for line in kinds[kind]['example'].split('\n')
                   if not line.startswith(('# ', '@', 'art:', '!['))]
        parts.append('# %s\n@%s\n%s\n> What you say on this slide.\n' % (title, kind, '\n'.join(example)))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes('\n'.join(parts).encode('utf-8'))
    print('%s  %s %s story, %d slides. Edit it, then: deck.py build %s' % (out, 'an' if a.story[0] in 'aeiou' else 'a', a.story, len(STORIES[a.story]), out))
    return 0


def reference():
    return ('# Scenes\n\nMade from `assets/scenes.json` by `deck.py scenes --write`. Do not edit by hand.\n\n'
            + outline.reference(catalog()))


def scenes(a):
    cat = catalog()
    if a.write:
        REFERENCE.parent.mkdir(parents=True, exist_ok=True)
        REFERENCE.write_bytes(reference().encode('utf-8'))
        print('%s  %d scenes' % (REFERENCE, len(cat['kinds'])))
        return 0
    if not a.names:
        for name, spec in cat['kinds'].items():
            print('@%-13s %s' % (name, spec['use']))
        print('fields of one scene: deck.py scenes <name>')
        return 0
    unknown = [n for n in a.names if n not in cat['kinds']]
    if unknown:
        other = outline.meant(unknown[0], cat['kinds'])
        raise Problem('no scene "%s".%s Run: deck.py scenes' % (unknown[0], ' Did you mean "%s"?' % other if other else ''))
    print(outline.reference(cat, a.names))
    return 0


def export_commands(sub):
    """png, pdf, pptx and notes. export.py is loaded only when one of them runs."""
    def run(a):
        import export
        return export.run(a, sys.modules[__name__])
    for name, about in (('png', 'slides as pictures'), ('pdf', 'one page per slide'),
                        ('pptx', 'PowerPoint with notes'), ('notes', 'speaker script as markdown')):
        p = sub.add_parser(name, help=about)
        p.add_argument('file', help='a built deck.html, or deck.md')
        p.add_argument('-o', '--out')
        if name == 'png':
            p.add_argument('--slides', help='like 2,5-7')
            p.add_argument('--sheet', action='store_true', help='one picture of all slides')
            p.add_argument('--size', default='1920x1080')
        if name == 'pdf':
            p.add_argument('--notes', action='store_true', help='speaker notes under each slide')
        if name == 'notes':
            p.add_argument('--force', action='store_true', help='write over a file you changed by hand')
        p.set_defaults(run=run)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser(prog='deck.py', description='Write a short text, get a slide deck.')
    ap.add_argument('--version', action='version', version=VERSION)
    sub = ap.add_subparsers(dest='do', required=True)
    p = sub.add_parser('build', help='text to HTML, with a check and a contact sheet')
    p.add_argument('file')
    p.add_argument('-o', '--out')
    p.add_argument('--open', action='store_true')
    p.add_argument('--no-check', action='store_true')
    p.add_argument('--json', action='store_true')
    p.set_defaults(run=build)
    p = sub.add_parser('check', help='check a built deck or a text file')
    p.add_argument('file')
    p.add_argument('--json', action='store_true')
    p.set_defaults(run=check)
    p = sub.add_parser('new', help='start a deck.md with a story')
    p.add_argument('--for', dest='story', choices=sorted(STORIES), default='pitch')
    p.add_argument('--style', choices=STYLES)
    p.add_argument('-o', '--out')
    p.set_defaults(run=new)
    p = sub.add_parser('scenes', help='list scenes and their fields')
    p.add_argument('names', nargs='*')
    p.add_argument('--write', action='store_true')
    p.set_defaults(run=scenes)
    p = sub.add_parser('unpack', help='get the text back from a built deck')
    p.add_argument('file')
    p.add_argument('-o', '--out')
    p.set_defaults(run=unpack)
    export_commands(sub)
    a = ap.parse_args(argv)
    try:
        return a.run(a)
    except Problem as exc:
        print('[ERROR] %s' % exc, file=sys.stderr)
        return 2
    except OSError as exc:
        print('[ERROR] %s: %s. Check the path and try again.' % (exc.filename, exc.strerror), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
