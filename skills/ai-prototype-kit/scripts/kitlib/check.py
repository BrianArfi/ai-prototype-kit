# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""What is wrong with a mockup: first from the text, then in a real browser."""
import re

import outline

from . import render, widgets

# Words of the starter text. A line that still has one of them is not finished.
STARTER_WORDS = ('Your app', 'First thing', 'Second thing', 'Do the main thing', 'Lorem ipsum', 'TODO')
QUESTIONS = ('field', 'select', 'search', 'chips', 'toggle', 'check', 'radio', 'slider', 'stepper', 'rating', 'code',
             'calendar')
_NET = re.compile(r'''(?:\bsrc|\bhref)\s*=\s*["']?\s*(?:https?:|//)|url\(\s*["']?\s*(?:https?:|//)|@import\b|'''
                  r'''\bfetch\s*\(|XMLHttpRequest|WebSocket\s*\(|EventSource\s*\(|sendBeacon|\bimport\s*\(''', re.I)


def _gos(screen):
    """Every (component, piece) of a screen that can carry a target."""
    for c in screen['comps']:
        if c.get('go'):
            yield c, c
        for it in c['items'] + c['rows']:
            if it.get('go'):
                yield c, it


def _conditions(doc, add):
    """A part that waits for a key nobody sets would stay hidden for good."""
    blocks, given = doc['screens'] + doc['overlays'], {}
    for s in blocks:
        for _, piece in _gos(s):
            for k, v in piece['go']['set'].items():
                given.setdefault(k, []).append(v)
    code = ' '.join(c['code'] for s in blocks for c in s['comps'] if c['kind'] in ('html', 'script'))
    for s in blocks:
        for c in s['comps']:
            waits = [(c['line'], c['when'], 'this')] + [
                (p['line'], p['attrs'].get('when', ''), '"%s"' % p['text']) for p in c['items'] + c['rows']]
            waits += [(r['line'], r['attrs'].get('done', ''), 'the tick of "%s"' % r['text']) for r in c['rows']]
            waits += [(c['line'], k, 'the count of ' + k) for k in c['attrs'].get('count', '').split(',')]
            for line, expr, what in waits:
                for part in filter(None, (x.strip() for x in expr.split(','))):
                    m = re.match(r'(!?)([^!=]+)(!?=)?(.*)$', part)
                    if not m:
                        add(line, '"%s" is not a condition. Write key, !key, key=value or key!=value' % part)
                        continue
                    key, value = m.group(2).strip(), m.group(4).strip()
                    if key in given and (m.group(3) != '=' or not value or value in given[key]) or \
                            re.search(r'kit\.set\(\s*.%s\b' % re.escape(key), code):
                        continue
                    never = 'always shows' if m.group(1) or m.group(3) == '!=' else 'never shows'
                    if key in given:
                        add(line, 'nothing sets %s to "%s", so %s %s. It is set to: %s' % (
                            key, value, what, never, ', '.join(sorted(set(given[key])))))
                    else:
                        add(line, 'nothing sets "%s", so %s %s.%s Set it with a target: "-> Screen set %s=%s"' % (
                            key, what, never, outline._near(key, given), key, value or '1'))


def static(doc, source):
    """-> list of {'line', 'msg'}."""
    out = []

    def add(line, msg):
        out.append({'line': line, 'msg': msg})

    screens = {s['id']: s for s in doc['screens']}
    order = [s['id'] for s in doc['screens']]
    overlays = {s['id']: s for s in doc['overlays']}
    for s in doc['screens'] + doc['overlays']:
        for _, piece in _gos(s):
            go = piece['go']
            if go['kind'] == 'screen' and go['to'] not in screens:
                near = render.esc(', '.join(order))
                add(go['line'], 'there is no screen "%s". Screens: %s' % (go['to'], near))
            elif go['kind'] in ('sheet', 'dialog') and go['to'] not in overlays:
                add(go['line'], 'there is no %s "%s". Add a "# %s:%s" block' % (go['kind'], go['to'], go['kind'], go['to']))
        for c in s['comps']:
            for piece in [c] + c['items'] + c['rows']:
                missing = render.no_icon(piece['attrs'].get('icon'))
                if missing:
                    add(piece['line'], missing)
            if c['kind'] == 'button' and not c['go']:
                add(c['line'], 'button "%s" does nothing. Add "-> target", or "-> off" when that is meant' % c['text'])
            if c['kind'] == 'buttons':
                for it in c['items']:
                    if not it['go'] and 'off' not in it['flags']:
                        add(it['line'], 'button "%s" does nothing. Add "-> target" or "-> off"' % it['text'])
            if c['kind'] == 'bar' and c['attrs'].get('icon') and not c['go']:
                add(c['line'], 'the bar icon does nothing. Add "-> target" or "-> off"')
            if c['kind'] == 'nav':
                tabs = c['items'] + c['rows']
                dead = [it for it in tabs if not it['go'] and not it['on']]
                if dead:
                    line = ' | '.join(it['text'] + ('*' if it['on'] else ' -> %s' % (
                        it['go']['raw'] if it['go'] else 'SCREEN')) for it in tabs)
                    add(dead[0]['line'], 'nav: %s %s nowhere. Every tab has its own target: "nav: %s". '
                        'SCREEN is a screen name, or off' % (' and '.join('"%s"' % it['text'] for it in dead),
                                                             'goes' if len(dead) == 1 else 'go', line))
            if c['kind'] in ('html', 'script') and _NET.search(c['code']):
                add(c['line'], 'this block loads from the network. Put the content in the file')

    _conditions(doc, add)
    device = doc['meta'].get('device', 'phone')
    for s in doc['screens']:
        if (s['device'] or device) != 'kiosk':
            continue
        asked, last = [], None
        for c in s['comps']:
            if c['kind'] in QUESTIONS and c['kind'] != last:     # a run of one kind is one question
                asked.append(c)
            last = c['kind']
        if len(asked) > 1:
            add(asked[1]['line'], 'a kiosk screen asks one question. Move this %s to its own screen' % asked[1]['kind'])

    # which screens can be reached from the first one
    seen, todo = set(), [order[0]]
    while todo:
        cur = todo.pop()
        if cur in seen:
            continue
        seen.add(cur)
        s = screens.get(cur) or overlays.get(cur)
        if not s:
            continue
        for _, piece in _gos(s):
            go = piece['go']
            if go['kind'] in ('screen', 'sheet', 'dialog'):
                todo.append(go['to'])
            elif go['kind'] == 'next':
                base = cur
                if base in overlays:        # next inside a sheet: the screen after the one that opens it
                    base = next((o for o in order if any(p['go']['to'] == cur for _, p in _gos(screens[o]))), order[0])
                i = order.index(base)
                if i + 1 < len(order):
                    todo.append(order[i + 1])
    for s in doc['screens'] + doc['overlays']:
        if s['id'] not in seen:
            add(s['line'], '"%s" cannot be reached from the first screen. Point a "-> %s" at it' % (s['name'], s['id']))

    for s in doc['screens'] + doc['overlays']:
        for c in s['comps']:
            if c['kind'] == 'receipt':
                for msg in widgets.receipt_warnings(c):
                    add(c['line'], msg)

    for n, line in enumerate(source.split('\n'), 1):
        for word in STARTER_WORDS:
            if re.search(r'\b%s\b' % re.escape(word), line, re.I):
                add(n, 'starter words are left: "%s". Write the real text' % word)
                break
    return out


def browser(path, sheet_path=None, size=(1400, 1400)):
    """Open the built file once: check every screen and, if asked, draw the contact sheet.
    -> list of {'line', 'msg'}. Raises chrome.NoBrowser when there is none."""
    import chrome
    with chrome.Browser() as b:
        tab = b.tab(*size)
        tab.goto(str(path))
        out = tab.eval('window.kit ? window.kit.check() : [{line: 0, msg: "the engine did not start"}]')
        if sheet_path:
            w, h = tab.eval('window.kit.sheet()')
            tab.size(max(w, 320), max(h, 320))
            tab.shot(str(sheet_path), clip=(0, 0, w, h))
    return out
