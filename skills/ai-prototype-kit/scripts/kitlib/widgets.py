# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""The data and layout components. Each has c_<name>(c, ctx) to draw it and, when its
fields can be wrong, rule_<name>(c, bad) that says what to fix."""
import re

from . import render as R

_NUM = re.compile(r'^[\s$€£¥]*[+-]?(?:Rp\s*)?\d[\d.,:\s]*(?:%|[A-Za-z]{0,3})?$')


def _number(text):
    """'1,200' -> 1200.0, or None."""
    try:
        return float(text.replace(',', '').strip())
    except ValueError:
        return None


def reads_number(text):
    """Is this a number or an amount? A chart, a slider or a sum may write it in another way."""
    return _number(text) is not None or bool(_NUM.match(text))


def whole(c, bad, key, default, low, high, raw=None):
    """A whole number field between low and high."""
    raw = c['attrs'].get(key, default) if raw is None else raw
    try:
        value = int(str(raw).strip())
    except ValueError:
        value = None
    if value is None or not low <= value <= high:
        bad('%s: %s is a whole number from %d to %d, not "%s"' % (c['kind'], key, low, high, raw), c['line'])
        return int(default)
    return value


def need_rows(c, bad, example, low=1, high=99):
    if not low <= len(c['rows']) <= high:
        bad('%s needs %d to %d "- " rows under it, it has %d. For example "%s"' % (
            c['kind'], low, high, len(c['rows']), example), c['line'])


def _block(c, name, inner, extra=''):
    return '<div%s%s>%s</div>' % (R.common(c, 'c c-' + name), extra, inner)


# ---------- grid

def rule_grid(c, bad):
    whole(c, bad, 'cols', 2, 2, 3)
    need_rows(c, bad, '- Plumbing | from $20 | icon=wrench -> pick')


def rule_select(c, bad):
    names = [r['text'] for r in c['rows']]
    if names and c['detail'] and c['detail'] not in names:
        bad('select: "%s" is not one of the choices: %s' % (c['detail'], ', '.join(names)), c['line'])


def c_grid(c, ctx):
    tiles = []
    for r in c['rows']:
        a, go = r['attrs'], R.go_attrs(r['go'])
        if a.get('image'):
            art = '<span class="art">%s</span>' % R.picture(a['image'], r['text'], r['line'], ctx)
        elif a.get('icon'):
            art = '<span class="lead%s">%s</span>' % (R.tone(a), R.icon(a['icon']))
        else:
            art = ''
        sub = '<span class="sub">%s</span>' % R.inline(r['detail']) if r['detail'] else ''
        name = 'button' if go else 'div'
        tiles.append('<%s%s class="gtile%s%s"%s%s>%s<b>%s</b>%s%s</%s>' % (
            name, ' type="button"' if go else '', ' tap' if go else '', R.tone(a), R.row_attrs(r), go, art,
            R.inline(r['text']), sub, R.tag(a), name))
    return _block(c, 'grid', R.label(c['text']) + '<div class="gtiles n%s">%s</div>' % (
        c['attrs'].get('cols', 2), ''.join(tiles)))


# ---------- table

def rule_table(c, bad):
    head = c['cells']
    if len(head) < 2:
        bad('table needs a label and two or more column names: "table: Orders | Order | Total". '
            'Leave the label empty with "table: | Order | Total"', c['line'])
        return
    need_rows(c, bad, '- #214 | $48', 1, 200)
    for r in c['rows']:
        got = 1 + len(r['cells'])
        if got != len(head) and not (r['attrs'].get('tag') and got == len(head) - 1):
            bad('table row has %d cells and the header has %d columns. Write one cell per column '
                '(tag= may fill the last one)' % (got, len(head)), r['line'])


def c_table(c, ctx):
    head = c['cells']
    rows = []
    for r in c['rows']:
        cells = [R.inline(x) for x in [r['text']] + r['cells']]
        if r['attrs'].get('tag'):
            if len(cells) < len(head):
                cells.append(R.tag(r['attrs']))
            else:
                cells[-1] += ' ' + R.tag(r['attrs'])
        rows.append([r, cells, [r['text']] + r['cells']])
    right = set()
    for i in range(1, len(head)):
        values = [raw[i] for _, _, raw in rows if i < len(raw)]
        if values and len(values) == len(rows) and all(_NUM.match(v) for v in values):
            right.add(i)
    cls = lambda i: ' class="num"' if i in right else ''
    body = ''
    for r, cells, _ in rows:
        go = R.go_attrs(r['go'])
        body += '<tr%s%s%s>%s</tr>' % (
            ' class="tap" tabindex="0"' if go else '', R.row_attrs(r), go,
            ''.join('<td%s data-label="%s">%s</td>' % (cls(i), R.esc(head[i]), x) for i, x in enumerate(cells)))
    th = ''.join('<th%s scope="col">%s</th>' % (cls(i), R.inline(h)) for i, h in enumerate(head))
    return _block(c, 'table', R.label(c['text']) + '<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>' % (th, body))


# ---------- chart

def rule_chart(c, bad):
    ring = 'ring' in c['flags']
    need_rows(c, bad, '- Mon | 42', 2, 5 if ring else 12)
    for r in c['rows']:
        value = _number(r['detail'])
        if value is None or value < 0:
            bad('chart row is "- label | number" with a number of 0 or more, not "%s". '
                'Put the unit in unit=' % r['detail'], r['line'])
    for f in c['cells']:
        bad('chart kind is bars, line or ring, not "%s"' % f, c['line'])


def _fmt(value):
    return '{:,.0f}'.format(value) if value == int(value) else '{:,.1f}'.format(value)


def c_chart(c, ctx):
    unit = c['attrs'].get('unit', '')
    money = unit in ('$', '€', '£', '¥', 'Rp')
    show = lambda v: (unit + _fmt(v)) if money else _fmt(v)
    data = [(r, _number(r['detail']) or 0) for r in c['rows']]
    top = max(v for _, v in data) or 1
    head = '<div class="chart-head"><b>%s</b><span>%s</span></div>' % (
        R.inline(c['text']), R.esc('in ' + unit) if unit and not money else '')
    alt = R.esc('%s: %s' % (c['text'] or 'Chart', ', '.join('%s %s' % (r['text'], show(v)) for r, v in data)))
    n = len(data)
    if 'ring' in c['flags']:
        total = sum(v for _, v in data) or 1
        at, arcs, legend = 0.0, '', ''
        for i, (r, v) in enumerate(data):
            part = 100 * v / total
            arcs += ('<circle class="s%d" cx="20" cy="20" r="15.9155" stroke-dasharray="%.2f %.2f" '
                     'stroke-dashoffset="%.2f"/>' % (i + 1, max(part - 0.6, 0), 100 - max(part - 0.6, 0), 25 - at))
            at += part
            legend += '<li%s><i class="s%d"></i><span>%s</span><b>%s</b><em>%.0f%%</em></li>' % (
                R.row_attrs(r), i + 1, R.inline(r['text']), show(v), part)
        body = ('<div class="ring-row"><div class="ring"><svg viewBox="0 0 40 40" role="img" aria-label="%s">%s</svg>'
                '<div class="ring-total"><b>%s</b><span>total</span></div></div><ul class="legend">%s</ul></div>'
                % (alt, arcs, show(total), legend))
    elif 'line' in c['flags']:
        pts = [((i + .5) * 100 / n, 100 - 100 * v / top) for i, (_, v) in enumerate(data)]
        path = ' '.join('%.2f,%.2f' % p for p in pts)
        dots = ''.join('<span class="pt" style="left:%.2f%%;top:%.2f%%"><b>%s</b></span>' % (x, y, show(v))
                       for (x, y), (_, v) in zip(pts, data))
        body = ('<div class="plot line" role="img" aria-label="%s"><div class="area"><svg viewBox="0 0 100 100" '
                'preserveAspectRatio="none"><polyline points="%s"/></svg>%s</div></div><div class="xs">%s</div>'
                % (alt, path, dots, ''.join('<span>%s</span>' % R.esc(r['text']) for r, _ in data)))
    else:
        bars = ''.join('<div class="bar-col%s"%s><div class="col-area"><div class="col-fill" style="height:%.1f%%">'
                       '<b>%s</b></div></div><span>%s</span></div>' % (
                           R.tone(r['attrs']), R.row_attrs(r), 100 * v / top, show(v), R.esc(r['text']))
                       for r, v in data)
        body = '<div class="plot bars" role="img" aria-label="%s">%s</div>' % (alt, bars)
    return _block(c, 'chart', head + body)


# ---------- progress, steps, timeline, empty, footer, cols

def rule_progress(c, bad):
    if not c['attrs'].get('count') and not R.share_of(c):
        bad('progress needs how far it is: "progress: Confirmed | 60%", "| 2 of 4", or count=a,b,c for keys', c['line'])


def rule_steps(c, bad):
    if not 2 <= len(c['items'] + c['rows']) <= 5:
        bad('steps needs 2 to 5 labels, * on the current one: "steps: Address | Time* | Pay"', c['line'])


def c_steps(c, ctx):
    steps = c['items'] + c['rows']
    now = next((i for i, it in enumerate(steps) if it['on']), 0)
    out = ''
    for i, it in enumerate(steps):
        small = '<small>%s</small>' % R.inline(it['detail']) if it['detail'] else ''
        state = 'done' if i < now else 'now' if i == now else 'next'
        go = R.go_attrs(it['go'])
        name = 'button' if go else 'div'
        out += '<%s%s class="step %s%s" data-line="%d"%s><i>%s</i><span>%s%s</span></%s>' % (
            name, ' type="button"' if go else '', state, ' tap' if go else '', it['line'], go,
            R.icon('check') if state == 'done' else i + 1, R.inline(it['text']), small, name)
    return _block(c, 'steps', out)


def rule_timeline(c, bad):
    need_rows(c, bad, '- Booked | Tue 09:10 | done')


def c_timeline(c, ctx):
    out = ''
    for r in c['rows']:
        a, go = r['attrs'], R.go_attrs(r['go'])
        state = 'now' if 'now' in r['flags'] else 'past' if 'done' in r['flags'] else 'later'
        sub = '<span class="sub">%s</span>' % R.inline(r['detail']) if r['detail'] else ''
        meta = '<span class="meta">%s</span>' % R.esc(a['meta']) if a.get('meta') else ''
        name = 'button' if go else 'div'
        out += '<%s%s class="event %s%s%s"%s%s><i></i><span class="main"><b>%s</b>%s</span>%s</%s>' % (
            name, ' type="button"' if go else '', state, ' tap' if go else '', R.tone(a), R.row_attrs(r), go,
            R.inline(r['text']), sub, meta, name)
    return _block(c, 'timeline', R.label(c['text']) + '<div class="events">%s</div>' % out)


def rule_empty(c, bad):
    action, go = c['attrs'].get('action'), c['go']
    if action and not go:
        bad('empty: the action "%s" does nothing. Add "-> target"' % action, c['line'])
    if go and not action:
        bad('empty: a target needs a button. Add action="Words on the button"', c['line'])


def c_empty(c, ctx):
    a = c['attrs']
    sub = '<p>%s</p>' % R.inline(c['detail']) if c['detail'] else ''
    button = ('<button type="button" class="btn secondary" data-line="%d"%s><span>%s</span></button>'
              % (c['line'], R.go_attrs(c['go']), R.inline(a['action']))) if a.get('action') else ''
    return _block(c, 'empty', '<span class="lead">%s</span><b>%s</b>%s%s' % (
        R.icon(a.get('icon', 'inbox'), 'ic big'), R.inline(c['text']), sub, button))


def c_footer(c, ctx):
    sub = '<span>%s</span>' % R.inline(c['detail']) if c['detail'] else ''
    return R._wrap('div', c, 'c c-footer', '<b>%s</b>%s' % (R.inline(c['text']), sub))


def rule_cols(c, bad):
    if c['text'] != 'next':
        whole(c, bad, 'the number', 1, 1, 4, raw=c['text'])
    ratio = c['attrs'].get('ratio')
    if ratio and (not re.match(r'^[1-4](:[1-4]){1,3}$', ratio) or str(len(ratio.split(':'))) != c['text']):
        bad('cols: ratio= has one number (1 to 4) per column, for example "cols: 2 | ratio=2:1"', c['line'])


def cols(comps, draw):
    """Draw a list of components, putting those between "cols: N" and "cols: 1" side by side.
    Each component takes the next cell, unless "cols: next" says where the next column starts."""
    out, block, inside = [], None, []

    def close():
        if block is None:
            return
        stacked = any(c['kind'] == 'cols' for c in inside)
        cells = [[]] if stacked else []
        for c in inside:
            if c['kind'] == 'cols':
                cells.append([])
            elif stacked:
                cells[-1].append(draw(c))
            else:
                cells.append([draw(c)])
        ratio = block['attrs'].get('ratio') or ':'.join(['1'] * int(block['text']))
        track = ' '.join('minmax(0,%sfr)' % x for x in ratio.split(':'))
        out.append('<div%s style="--cols:%s">%s</div>' % (
            R.common(block, 'c c-cols'), track, ''.join('<div class="col">%s</div>' % ''.join(x) for x in cells)))

    for c in comps:
        if c['kind'] == 'cols' and c['text'] != 'next':
            close()
            block, inside = (c if c['text'] != '1' else None), []
        elif block is not None:
            inside.append(c)
        elif c['kind'] != 'cols':
            out.append(draw(c))
    close()
    return ''.join(out)


# the controls, the map and the receipt live in their own file and are looked up here
from .controls import (c_calendar, c_code, c_map, c_rating, c_receipt, c_slider, c_stepper,  # noqa: E402,F401
                       receipt_warnings, rule_calendar, rule_code, rule_map,
                       rule_rating, rule_receipt, rule_slider, rule_stepper)
