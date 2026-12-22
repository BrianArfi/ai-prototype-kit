# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""One function per @kind of a page. Charts and drawings are HTML and SVG made here, to scale."""
import math
import re

from . import tone_word
from .page import STARTER, TONES, cells, codebox, esc, inline, markdown, number, period, row_cells, unknown_tone
from .render import icon

TONE_ICON = {'note': 'info', 'risk': 'triangle-alert', 'good': 'circle-check'}


_CELL_TONE = re.compile(r'^(.*?)\s*\btone=(\w+)$')
_UNIT = re.compile(r'^([^\sA-Za-z\[\]]*\d[\d.,]*)\s*([^\W\d_]{2,}(?:/[^\W\d_]+)?)$')


def tone(item):
    t = item['attrs'].get('tone', '')
    return ' t-%s' % t if t in TONES else ''


def pill(ctx, text, t=''):
    return '<span class="p-pill t-%s">%s</span>' % (t if t in TONES else 'mute', inline(ctx, text))


def figure(ctx, value):
    """A big number; its unit, when it is a word, stands after a space and smaller."""
    m = _UNIT.match(value.strip())
    if not m or m.group(2).lower() in ('st', 'nd', 'rd', 'th', 'bn'):
        return inline(ctx, value)
    return '%s <u>%s</u>' % (inline(ctx, m.group(1)), inline(ctx, m.group(2)))


def words(ctx, b):
    """The plain lines of a block, one paragraph each."""
    return ''.join('<p class="p-say">%s</p>' % inline(ctx, t) for t in b['text'])


def source(ctx, value):
    return '<p class="p-source">%s: %s</p>' % (esc(ctx.w['source']), inline(ctx, value)) if value else ''


def pictures(ctx, b):
    return ''.join('<figure>%s</figure>' % ctx.image(i['src'], i['alt'], i['line']) for i in b['images'])


def code(ctx, b):
    return ''.join(codebox(c['text'], c['lang'], c['line'], b['opts'].get('lines', '')) for c in b['code'])


def section(ctx, b, anchor, body, label):
    o, kind = b['opts'], b['kind']
    head = '%s<h2>%s<a class="p-anchor" href="#%s" aria-label="%s">#</a></h2>%s' % (
        '<p class="p-tag">%s</p>' % inline(ctx, o['tag']) if o.get('tag') else '',
        inline(ctx, b['head']), anchor, esc(ctx.w['link']),
        '<p class="p-sub">%s</p>' % inline(ctx, b['detail']) if b['detail'] else '')
    if kind not in ('text', 'quote', 'callout', 'cta', 'image', 'html', 'code'):
        body += words(ctx, b) + pictures(ctx, b) + code(ctx, b)
    extra = ''
    if kind == 'callout':
        t = o.get('tone', 'note')
        t = t if t in TONE_ICON else 'note'
        head = '<span class="p-mark">%s</span><div>%s' % (icon(TONE_ICON[t]), head)
        body += source(ctx, o.get('source')) + '</div>'
        extra = ' c-%s' % t
    else:
        body += source(ctx, o.get('source'))
    return '<section class="p-sec s-%s%s" id="%s" data-line="%d" data-label="%s">%s%s</section>' % (
        kind, extra, anchor, b['line'], esc(label), head, body)


def buttons(ctx, b, keys):
    out = ''
    for n, key in enumerate(keys):
        value = b['opts'].get(key)
        if value:
            label, _, target = value.partition('->')
            if not target.strip():
                ctx.problem('"%s:" needs a target: "%s: %s -> #section"' % (key, key, label.strip()))
            out += '<a class="p-btn%s" href="%s">%s</a>' % (
                ' quiet' if n else '', esc(ctx.link(target.strip() or '#')), inline(ctx, label.strip()))
    return '<p class="p-actions">%s</p>' % out if out else ''


# ------------------------------------------------------------------ the blocks

def hero(ctx, b):
    o = b['opts']
    out = '<p class="p-tag">%s</p>' % inline(ctx, o['tag']) if o.get('tag') else ''
    out += '<h1>%s</h1>' % inline(ctx, b['head'])
    if b['detail']:
        out += '<p class="p-lede">%s</p>' % inline(ctx, b['detail'])
    out += words(ctx, b)
    act = buttons(ctx, b, ['button'])
    if o.get('ask'):
        out += '<div class="p-ask"><div><p class="p-tag">%s</p><p>%s</p></div>%s</div>' % (esc(ctx.w['ask']), inline(ctx, o['ask']), act)
    else:
        out += act
    if b['items']:
        out += '<ul class="p-facts">%s</ul>' % ''.join(
            '<li class="p-fact%s" data-line="%d"><b>%s</b><span>%s</span>%s</li>' % (
                tone(i), i['line'], figure(ctx, i['text']), inline(ctx, i['detail']),
                '<small>%s</small>' % inline(ctx, i['attrs']['source']) if i['attrs'].get('source') else '')
            for i in b['items'])
    return out + pictures(ctx, b) + source(ctx, o.get('source'))


def text(ctx, b):
    return '<div class="p-md">%s</div>' % markdown(ctx, b['md'])


def stats(ctx, b):
    out = ''
    for i in b['items']:
        a = i['attrs']
        was = ''
        if a.get('from'):
            old, new = number(a['from']), number(a.get('to', ''))
            cls, arrow = '', 'arrow-right'
            if old is not None and new is not None and old != new:
                arrow = 'arrow-down' if new < old else 'arrow-up'
                if a.get('good') in ('up', 'down'):
                    cls = ' t-good' if (a['good'] == 'down') == (new < old) else ' t-bad'
            was = '<span class="p-was%s">%s%s %s</span>' % (cls, icon(arrow), esc(ctx.w['was']), inline(ctx, a['from']))
        out += '<li class="p-stat%s" data-line="%d"><span>%s</span><b>%s</b>%s<small>%s</small>%s</li>' % (
            tone(i), i['line'], inline(ctx, i['text']), figure(ctx, a.get('to', '')), was, inline(ctx, i['detail']),
            '<small class="p-source">%s: %s</small>' % (esc(ctx.w['source']), inline(ctx, a['source'])) if a.get('source') else '')
    n = len(b['items'])
    return '<ul class="p-stats n%d">%s</ul>' % (2 if n in (2, 4) else 1 if n == 1 else 3, out)


def _mark(n, item):
    return '<i aria-hidden="true">%s</i>' % (icon(item['attrs']['icon']) if item['attrs'].get('icon') else n)


def _rows(ctx, items, cls):
    out = ''
    for n, i in enumerate(items, 1):
        out += '<li class="%s" data-line="%d">%s<div><b>%s</b>%s</div></li>' % (
            tone(i).strip(), i['line'], _mark(n, i), inline(ctx, i['text']),
            '<span>%s</span>' % inline(ctx, i['detail']) if i['detail'] else '')
    return '<ol class="%s">%s</ol>' % (cls, out)


def steps(ctx, b):
    return _rows(ctx, b['items'], 'p-steps')


def flow(ctx, b):
    return _rows(ctx, b['items'], 'p-flow %s' % ('row' if len(b['items']) <= 4 else 'col'))


def _cell(ctx, value, status=False, line=None):
    m = _CELL_TONE.match(value.strip())
    if m:
        known = tone_word(m.group(2), TONES)
        if not known:
            ctx.problem(unknown_tone(m.group(2), TONES), line)
        return pill(ctx, m.group(1) or m.group(2), known or '')
    low = value.strip().lower()
    if low in ('yes', 'no'):
        return '<span class="p-yn %s">%s%s</span>' % (low, icon('check' if low == 'yes' else 'x'), esc(ctx.w[low]))
    return pill(ctx, value) if status and value.strip() else inline(ctx, value)


def _table(ctx, b, head, pick_col=None, pick_row='', cls=''):
    rows = [(row_cells(i), i['line']) for i in b['items']]
    status = [c.lower() for c in cells(b['opts'].get('status', ''))]
    widths = [number(c) or 0 for c in cells(b['opts'].get('widths', ''))]

    def is_numbers(k):
        got = [r[k] for r, _ in rows if k < len(r) and r[k]]
        return bool(got) and all(len(v) < 16 and number(v) is not None for v in got)

    pills = [h.lower() in status for h in head]
    numeric = [k > 0 and cls != 'p-compare' and not pills[k] and is_numbers(k) for k in range(len(head))]

    def attr(k):
        c = ('n ' if k < len(numeric) and numeric[k] else '') + ('pick' if k == pick_col else '')
        return ' class="%s"' % c.strip() if c.strip() else ''

    stacked = cls == 'p-compare'            # on a phone every option stays in view, one line each
    body = ''
    for r, line in rows:
        picked = pick_row and r[0].strip().lower() == pick_row.strip().lower()
        out = ''
        for k, v in enumerate(r):
            more = attr(k)
            if stacked:
                more += ' role="%s"' % ('rowheader' if k == 0 else 'cell')
                more += ' data-h="%s"' % esc(head[k]) if 0 < k < len(head) else ''
            out += ('<th scope="row"%s>%s</th>' if k == 0 else '<td%s>%s</td>') % (
                more, '<span>%s</span>' % _cell(ctx, v, k < len(pills) and pills[k], line) if stacked and k
                else _cell(ctx, v, k < len(pills) and pills[k], line))
        body += '<tr data-line="%d"%s%s>%s</tr>' % (
            line, ' role="row"' if stacked else '', ' class="pick"' if picked else '', out)
    cols = ''
    if widths:
        total = sum(widths) or 1
        cols = '<colgroup>%s</colgroup>' % ''.join('<col style="width:%.1f%%">' % (w * 100.0 / total) for w in widths)
    return ('<div class="p-scroll p-panel"><table class="%s"%s style="--cols:%d">%s<thead><tr>%s</tr></thead>'
            '<tbody>%s</tbody></table></div>') % (
        (cls + (' wide' if len(head) > 3 and not stacked else '')).strip(), ' role="table"' if stacked else '', len(head), cols,
        ''.join('<th scope="col"%s>%s</th>' % (
            attr(k), inline(ctx, h) if h else '<span class="p-sr">%s</span>' % esc(ctx.w['criterion']))
            for k, h in enumerate(head)), body)


def table(ctx, b):
    return _table(ctx, b, cells(b['opts']['columns']), pick_row=b['opts'].get('pick', ''))


def compare(ctx, b):
    head = [''] + cells(b['opts']['columns'])
    pick = b['opts'].get('pick', '').strip().lower()
    col = next((k for k, h in enumerate(head) if k and h.lower() == pick), None)
    if pick and col is None:
        ctx.problem('"pick: %s" is not one of the columns: %s' % (b['opts']['pick'], ' | '.join(head[1:])))
    return _table(ctx, b, head, pick_col=col, cls='p-compare')


def before_after(ctx, b):
    def side(cls, title, items, mark):
        return '<div class="p-side %s"><h3>%s</h3><ul>%s</ul></div>' % (cls, inline(ctx, title), ''.join(
            '<li class="%s" data-line="%d">%s<div>%s%s</div></li>' % (
                tone(i).strip(), i['line'], icon(i['attrs'].get('icon') or mark), inline(ctx, i['text']),
                '<span>%s</span>' % inline(ctx, i['detail']) if i['detail'] else '') for i in items))
    o = b['opts']
    return '<div class="p-ba">%s<span class="p-arrow" aria-hidden="true">%s</span>%s</div>' % (
        side('old', o.get('before', ctx.w['before']), b['items'], 'minus'), icon('arrow-right'),
        side('new', o.get('after', ctx.w['after']), b['plus'], 'check'))


def _shown(value, unit, lang='en'):
    if re.fullmatch(r'\d{5,}', value.strip()):                # 35000 is hard to read: 35,000 or 35.000
        mark = {'en': ',', 'ja': ',', 'ko': ',', 'zh': ',', 'th': ',', 'fr': '\u202f', 'pl': '\u202f', 'ru': '\u202f', 'uk': '\u202f', 'sv': '\u202f'}
        value = '{:,}'.format(int(value)).replace(',', mark.get(lang, '.'))
    if not unit or STARTER.search(value) or value.rstrip().endswith(unit):
        return value
    return value + (unit if unit in ('%', 'x') else ' ' + unit)


def bars(ctx, b):
    o = b['opts']
    values = [number(i['detail']) or 0 for i in b['items']]
    top = max(values + [0]) or 1
    mark = o.get('mark', '').strip().lower()
    rows, room = '', 0
    for i, v in zip(b['items'], values):
        label = _shown(i['detail'], o.get('unit', ''), ctx.lang)
        room = max(room, len(label))
        on = not mark or i['text'].lower() == mark
        rows += ('<li class="%s" data-line="%d"><span class="p-k">%s</span><span class="p-track">'
                 '<i aria-hidden="true" style="--v:%.4f"></i><b>%s</b></span></li>') % (
            ('on' if on else 'off') + tone(i), i['line'], inline(ctx, i['text']), v / top,
            inline(ctx, label))
    return '<ul class="p-bars p-panel" style="--lab:%dch">%s</ul>' % (room + 2, rows)


def nice_top(value):
    """The first round number at or above value, so the four grid lines are round too."""
    if value <= 0:
        return 4
    base = 10 ** math.floor(math.log10(value / 4.0))
    for step in (1, 2, 2.5, 5, 10):
        if step * base * 4 >= value - 1e-9:
            return step * base * 4


def fmt(v):
    return '{:,}'.format(int(v)) if float(v).is_integer() else ('%.2f' % v).rstrip('0')


def lines(ctx, b):
    o = b['opts']
    xs, unit = cells(o.get('x', '')), o.get('unit', '')
    series = [(i, [number(v) or 0 for v in i['detail'].split()]) for i in b['items']]
    top = nice_top(max([v for _, s in series for v in s] + [0]))
    mark = o.get('mark', '').strip().lower()
    n = max(len(xs), 1)

    def at(j):
        return j * 100.0 / (n - 1) if n > 1 else 50.0
    grid = ''.join('<span style="top:%d%%"><em>%s</em></span>' % (100 - q * 25, fmt(top * q / 4.0)) for q in range(5))
    svg, dots, ends = '', '', []
    for k, (i, s) in enumerate(series):
        cls = 's%d%s' % (k + 1, ' off' if mark and i['text'].lower() != mark else '')
        pts = [(at(j), 100 - v * 100.0 / top) for j, v in enumerate(s)]
        svg += '<polyline class="%s" points="%s"/>' % (cls, ' '.join('%.2f,%.2f' % p for p in pts))
        dots += ''.join('<i class="%s" style="left:%.2f%%;top:%.2f%%"></i>' % (cls, p, q) for p, q in pts)
        if pts:
            ends.append([pts[-1][1], cls, i, s[-1]])
    ends.sort(key=lambda e: e[0])
    for k in range(1, len(ends)):                       # labels keep apart
        ends[k][0] = max(ends[k][0], ends[k - 1][0] + 16)
    floor = 100
    for e in reversed(ends):                            # and stay inside the plot
        e[0] = min(e[0], floor)
        floor = e[0] - 16
    tags = ''.join('<span class="%s" style="top:%.2f%%" data-line="%d"><b>%s</b>%s</span>' % (
        cls, y, i['line'], esc(_shown(fmt(v), unit)), inline(ctx, i['text'])) for y, cls, i, v in ends)
    alt = '<table class="p-sr"><caption>%s</caption><tr><th>%s</th>%s</tr>%s</table>' % (
        esc(b['head']), esc(ctx.w['series']), ''.join('<th>%s</th>' % esc(v) for v in xs), ''.join(
            '<tr><th>%s</th>%s</tr>' % (esc(i['text']), ''.join('<td>%s</td>' % esc(_shown(fmt(v), unit)) for v in s))
            for i, s in series))
    return ('<figure class="p-lines p-panel" dir="ltr"><div class="p-plot" aria-hidden="true"><div class="p-grid">%s</div>'
            '<div class="p-draw"><svg viewBox="0 0 100 100" preserveAspectRatio="none">%s</svg>%s</div>'
            '<div class="p-ends">%s</div></div><div class="p-x" aria-hidden="true"><div>%s</div></div>%s</figure>') % (
        grid, svg, dots, tags, ''.join('<span style="left:%.2f%%;width:%.2f%%">%s</span>' % (at(j), 100.0 / n, inline(ctx, v))
                                       for j, v in enumerate(xs)), alt)


def share(ctx, b):
    values = [number(i['detail']) or 0 for i in b['items']]
    total = sum(values) or 1
    bar, key = '', ''
    for k, (i, v) in enumerate(zip(b['items'], values), 1):
        pct = v * 100.0 / total
        bar += '<i class="s%d" style="width:%.3f%%"></i>' % (k, pct)
        key += ('<li data-line="%d"><i class="s%d" aria-hidden="true"></i><div><b>%s</b>%s</div>'
                '<em>%s</em><strong>%.0f%%</strong></li>') % (
            i['line'], k, inline(ctx, i['text']),
            '<span>%s</span>' % inline(ctx, i['more'][0]) if i['more'] else '', inline(ctx, i['detail']), pct)
    return '<figure class="p-share p-panel"><div class="p-stack" aria-hidden="true">%s</div><ul>%s</ul></figure>' % (bar, key)


def timeline(ctx, b):
    rows = ''
    for i in b['items']:
        status = i['attrs'].get('status')
        rows += '<li class="%s" data-line="%d"><time>%s</time><b>%s%s</b><span>%s</span></li>' % (
            tone(i).strip(), i['line'], inline(ctx, i['text']), inline(ctx, i['detail']),
            ' ' + pill(ctx, status, i['attrs'].get('tone', '')) if status else '',
            inline(ctx, ' | '.join(i['more'])))
    return '<ol class="p-time">%s</ol>' % rows


def plan(ctx, b):
    from . import plan as bars_of_time
    return bars_of_time.render(ctx, b)


def board(ctx, b):
    out = ''
    for name in cells(b['opts']['columns']):
        mine = [i for i in b['items'] if i['detail'].strip().lower() == name.lower()]
        rows = ''
        for i in mine:
            foot = ''.join('<span>%s</span>' % inline(ctx, i['attrs'][k]) for k in ('owner', 'date') if i['attrs'].get(k))
            rows += '<li class="%s" data-line="%d"><b>%s</b>%s%s</li>' % (
                tone(i).strip(), i['line'], inline(ctx, i['text']),
                '<p>%s</p>' % inline(ctx, ' | '.join(i['more'])) if i['more'] else '',
                '<small>%s</small>' % foot if foot else '')
        out += '<div class="p-col"><h3>%s <em>%d</em></h3><ul>%s</ul></div>' % (inline(ctx, name), len(mine), rows)
    return '<div class="p-board" style="--n:%d">%s</div>' % (min(4, len(cells(b['opts']['columns']))), out)


def quote(ctx, b):
    o = b['opts']
    who = '<b>%s</b>%s' % (inline(ctx, o['by']), ', ' + inline(ctx, o['role']) if o.get('role') else '') if o.get('by') else ''
    return '<figure class="p-quote"><blockquote>%s</blockquote>%s</figure>' % (
        ''.join('<p>%s</p>' % inline(ctx, t) for t in b['text']), '<figcaption>%s</figcaption>' % who if who else '')


def callout(ctx, b):
    out = words(ctx, b)
    if b['items']:
        out += '<ul>%s</ul>' % ''.join('<li data-line="%d">%s%s</li>' % (
            i['line'], inline(ctx, i['text']), ': ' + inline(ctx, i['detail']) if i['detail'] else '') for i in b['items'])
    return out


def decision(ctx, b):
    o = b['opts']
    rows = ''.join('<div class="%s"><dt>%s</dt><dd>%s</dd></div>' % (key, label, inline(ctx, o[key]))
                   for key, label in ((k, esc(ctx.w[k])) for k in ('why', 'owner', 'date')) if o.get(key))
    ask = ('<p class="p-question">%s<span>%s</span></p>' % (icon('message-circle'), inline(ctx, o['question']))
           if o.get('question') else '')
    return '<div class="p-decision"><p class="p-tag">%s</p><p class="p-rec">%s</p><dl>%s</dl>%s</div>' % (
        esc(ctx.w['rec']), inline(ctx, o['recommend']), rows, ask)


def faq(ctx, b):
    out = ''
    for i in b['items']:
        answer = ' | '.join(c for c in [i['detail']] + i['more'] if c)
        extra = ''.join('<p>%s</p>' % inline(ctx, ' | '.join(c for c in [k['text'], k['detail']] + k['more'] if c)) for k in i['kids'])
        out += '<details id="q%d" data-line="%d"><summary>%s</summary><div><p>%s</p>%s</div></details>' % (
            i['line'], i['line'], inline(ctx, i['text']), inline(ctx, answer), extra)
    return '<div class="p-faq">%s</div>' % out


def checklist(ctx, b):
    out = ''
    for i in b['items']:
        done = i['attrs'].get('done') == 'yes'
        out += '<li class="%s%s" data-line="%d"><i aria-hidden="true">%s</i><div><b>%s</b>%s</div><span class="p-sr">%s</span></li>' % (
            'done' if done else '', tone(i), i['line'], icon('check') if done else '', inline(ctx, i['text']),
            '<span>%s</span>' % inline(ctx, i['detail']) if i['detail'] else '', esc(ctx.w['done' if done else 'open']))
    return '<ul class="p-check">%s</ul>' % out


def people(ctx, b):
    def initials(name):
        return ''.join(p[0] for p in STARTER.sub('?', name).split()[:2]).upper()
    return '<ul class="p-people">%s</ul>' % ''.join(
        '<li data-line="%d"><i aria-hidden="true">%s</i><div><b>%s</b><span>%s</span></div></li>' % (
            i['line'], esc(initials(i['text'])), inline(ctx, i['text']), inline(ctx, i['detail'])) for i in b['items'])


def image(ctx, b):
    cap = ''.join('<figcaption>%s</figcaption>' % inline(ctx, t) for t in b['text'])
    return ''.join('<figure class="p-img" data-line="%d">%s%s</figure>' % (
        i['line'], ctx.image(i['src'], i['alt'], i['line']), cap) for i in b['images'])


def cards(ctx, b):
    out = ''
    for i in b['items']:
        a = i['attrs']
        title = inline(ctx, i['text'])
        if a.get('href'):
            title = '<a href="%s">%s</a>' % (esc(ctx.link(a['href'])), title)
        top = ''
        if a.get('image'):
            top = ctx.image(a['image'], i['text'], i['line'])
        elif a.get('icon'):
            top = icon(a['icon'])
        status = a.get('status') or a.get('badge')
        out += '<li class="p-card%s%s" data-line="%d">%s%s<h3>%s</h3><p>%s</p></li>' % (
            tone(i), ' linked' if a.get('href') else '', i['line'], top,
            pill(ctx, status, a.get('tone') or 'accent') if status else '', title,
            inline(ctx, ' | '.join(c for c in [i['detail']] + i['more'] if c)))
    return '<ul class="p-cards c%d">%s</ul>' % (2 if len(b['items']) in (2, 4) else 3, out)


def code_block(ctx, b):
    return words(ctx, b) + code(ctx, b)


def sources(ctx, b):
    out = ''
    for n, i in enumerate(b['items'], 1):
        title = inline(ctx, i['text'])
        if i['attrs'].get('url'):
            title = '<a href="%s">%s</a>' % (esc(ctx.link(i['attrs']['url'])), title)
        out += '<li id="src-%d" data-line="%d">%s%s</li>' % (
            n, i['line'], title, ' <span>%s</span>' % inline(ctx, i['detail']) if i['detail'] else '')
    return '<ol class="p-sources">%s</ol>' % out


def cta(ctx, b):
    out = words(ctx, b)
    if b['items']:
        out += '<ul>%s</ul>' % ''.join('<li data-line="%d">%s%s</li>' % (
            i['line'], inline(ctx, i['text']), ': ' + inline(ctx, i['detail']) if i['detail'] else '') for i in b['items'])
    return out + buttons(ctx, b, ['button', 'second'])


def html(ctx, b):
    return ''.join('<div class="p-html" data-line="%d">%s</div>' % (c['line'], c['text']) for c in b['code'])


KINDS = {'hero': hero, 'text': text, 'stats': stats, 'steps': steps, 'flow': flow, 'compare': compare,
         'before-after': before_after, 'table': table, 'bars': bars, 'lines': lines, 'share': share,
         'timeline': timeline, 'plan': plan, 'board': board, 'quote': quote, 'callout': callout, 'decision': decision, 'faq': faq,
         'checklist': checklist, 'people': people, 'image': image, 'cards': cards, 'code': code_block,
         'sources': sources, 'cta': cta, 'html': html}
