# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""@plan: bars over periods ("over:") or over real dates ("from:" and "unit:")."""
import re
from datetime import date, timedelta

from .page import STARTER, bad, cells, esc, inline, period

UNITS = ('day', 'week', 'month')
MONTHS = {k: v.split() for k, v in {
    'en': 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec', 'id': 'Jan Feb Mar Apr Mei Jun Jul Agu Sep Okt Nov Des',
    'es': 'ene feb mar abr may jun jul ago sep oct nov dic', 'pt': 'jan fev mar abr mai jun jul ago set out nov dez',
    'fr': 'janv. f\u00e9vr. mars avr. mai juin juil. ao\u00fbt sept. oct. nov. d\u00e9c.',
    'de': 'Jan. Feb. M\u00e4rz Apr. Mai Juni Juli Aug. Sept. Okt. Nov. Dez.'}.items()}
_NUMBERS = re.compile(r'([1-9]\d?\d?)(?:-([1-9]\d?\d?))?$')


def _date(s):
    m = re.match(r'\s*(\d{4})-(\d\d?)-(\d\d?)\s*$', s)
    try:
        return date(*map(int, m.groups())) if m else None
    except ValueError:
        return None


def _span(value):
    """(first, last, is a marker) for "date", "date..date" or "date to date", else None."""
    got = [_date(e) for e in re.split(r'\s*\.\.\s*|\s+to\s+', value.strip())]
    if len(got) > 2 or None in got or got[-1] < got[0]:
        return None
    return got[0], got[-1], len(got) == 1


def _group(item):
    return not item['detail'] and not item['more']


_NAMED = re.compile(r'([^\W\d_]+)\s*([1-9]\d?)(?:\s*(?:\.\.|\u2013|-|\bto\b)\s*(?:\1\s*)?([1-9]\d?))?\s*$', re.I)


def _infer(b):
    """Without "from:" and "over:" the rows say it: "Week 1..Week 3" gives the weeks, dates give the first day."""
    o = b['opts']
    if 'from' in o or o.get('over'):
        return
    values = [i['detail'].strip() for i in b['items'] if not _group(i)]
    named = [_NAMED.match(v) for v in values]
    if values and all(named) and len({m.group(1).lower() for m in named}) == 1:
        last = max(int(m.group(3) or m.group(2)) for m in named)
        if last <= 24:
            o['over'] = ' | '.join('%s %d' % (named[0].group(1), n + 1) for n in range(last))
        return
    spans = [_span(v) for v in values]
    if values and all(spans):
        o['from'] = min(s[0] for s in spans).isoformat()


def _next(d, unit):
    if unit == 'month':
        return date(d.year + d.month // 12, d.month % 12 + 1, 1)
    return d + timedelta(days=7 if unit == 'week' else 1)


def _start(o):
    d = _date(o.get('from', ''))
    return d.replace(day=1) if d and o.get('unit') == 'month' else d


def _columns(b):
    """Start dates of the columns, plus the end of the last one."""
    o = b['opts']
    start, unit = _start(o), o.get('unit', 'week')
    last = max([s[1] for s in (_span(i['detail']) for i in b['items']) if s] + [_date(o.get('today', '')) or start, start])
    want = max([int(m.group(2) or m.group(1)) for m in (_NUMBERS.match(i['detail']) for i in b['items']) if m] + [1])
    out = [start]
    while (out[-1] <= last or len(out) <= want) and len(out) <= 400:
        out.append(_next(out[-1], unit))
    return out


def problems(b):
    _infer(b)
    o, out = b['opts'], []
    over = cells(o.get('over', ''))
    if 'from' not in o and not over:
        return [bad(b['line'], '@plan needs "from: 2026-01-05" (with dates) or "over: Week 1 | Week 2"')]
    for key in ('from', 'today'):
        if o.get(key) and not STARTER.search(o[key]) and not _date(o[key]):
            out.append(bad(b['line'], '"%s: %s" is not a date. Write it like 2026-01-05' % (key, o[key])))
    if o.get('now') and over and period(o['now'], over) is None:
        out.append(bad(b['line'], '"now: %s" is not a period. Write a number or a name from "over:"' % o['now']))
    if o.get('unit', 'week') not in UNITS:
        out.append(bad(b['line'], '"unit:" is day, week or month'))
    for it in b['items']:
        v = it['detail']
        if _group(it) or STARTER.search(v):
            continue
        if 'from' in o:
            s = _span(v)
            if not s and not _NUMBERS.match(v):
                out.append(bad(it['line'], '"%s" is not a date or a span. Write 2026-01-05..2026-01-20' % v))
            elif s and _start(o) and s[0] < _start(o):
                out.append(bad(it['line'], '"%s" starts before "from:"' % v))
        elif period(v, over) is None:
            out.append(bad(it['line'], '"%s" is not a period. Write 2, 1-3, or a name from "over:"' % v))
    return out


def render(ctx, b):
    _infer(b)
    o = b['opts']
    today = now = None
    if _start(o):
        cols = _columns(b)
        unit, start = o.get('unit', 'week'), cols[0]
        total = (cols[-1] - start).days
        widths = [(z - a).days for a, z in zip(cols, cols[1:])]

        def day(d, column=False):
            if unit == 'month' and column:
                return '%s %d' % (MONTHS[ctx.lang][d.month - 1], d.year) if ctx.lang in MONTHS else '%02d/%d' % (d.month, d.year)
            return '%d%s %s' % (d.day, '.' if ctx.lang == 'de' else '', MONTHS[ctx.lang][d.month - 1]) if ctx.lang in MONTHS else '%d/%d' % (d.day, d.month)

        names = [day(d, True) for d in cols[:-1]]
        step = -(-len(names) // 6)
        head = ''.join('<span%s>%s</span>' % (' style="grid-column:span %d"' % min(step, len(names) - k) if step > 1 else '', esc(names[k]))
                       for k in range(0, len(names), step))      # a label may use the columns it speaks for
        t = _date(o.get('today', ''))
        if t and start <= t < cols[-1]:
            today, now = ((t - start).days + 0.5) * 100.0 / total, day(t)

        def place(value):
            s = _span(value)
            if s:
                left = (s[0] - start).days
                if s[2]:
                    return (left + 0.5) * 100.0 / total, None, day(s[0])
                return left * 100.0 / total, ((s[1] - start).days + 1 - left) * 100.0 / total, '%s - %s' % (day(s[0]), day(s[1]))
            m = _NUMBERS.match(value)
            if not m:
                return 0, 0, ''
            first, last = int(m.group(1)) - 1, int(m.group(2) or m.group(1)) - 1
            return (sum(widths[:first]) * 100.0 / total, sum(widths[first:last + 1]) * 100.0 / total,
                    ' - '.join(names[k] for k in sorted({first, last}) if k < len(names)))
        kind = ' class="dated"'
    else:
        over = cells(o.get('over', ''))
        n = len(over) or 1
        widths = [1] * n
        cur = period(o['now'], over) if o.get('now') else None
        head = ''.join('<span%s>%s</span>' % (' class="now"' if cur and cur[0] == k else '', inline(ctx, v))
                       for k, v in enumerate(over))

        def place(value):
            s = period(value, over)
            if not s:
                return 0, 0, ''
            return s[0] * 100.0 / n, (s[1] - s[0] + 1) * 100.0 / n, ' - '.join(over[k] for k in sorted(set(s)))
        kind = ''
    line = '<u style="inset-inline-start:%.3f%%" aria-hidden="true"></u>' % today if today is not None else ''
    rows = ''
    for i in b['items']:
        if _group(i):
            rows += '<li class="p-group" data-line="%d">%s</li>' % (i['line'], inline(ctx, i['text']))
            continue
        left, width, when = place(i['detail'])
        tone = i['attrs'].get('tone', '')
        cls = ' '.join(x for x in ('t-' + tone if tone else '', 'mark' if width is None else '') if x)
        rows += ('<li class="p-row" data-line="%d"><div class="p-k"><b>%s</b>%s</div><div class="p-lane">'
                 '<i class="%s" style="inset-inline-start:%.3f%%%s" title="%s"></i>%s<span class="p-sr">%s</span></div></li>') % (
            i['line'], inline(ctx, i['text']), '<span>%s</span>' % inline(ctx, i['more'][0]) if i['more'] else '',
            esc(cls), left, '' if width is None else ';width:%.3f%%' % width, esc(when), line, esc(when))
    foot = '<p class="p-today">%s: %s</p>' % (esc(ctx.w['today']), esc(now)) if now else ''
    return ('<figure class="p-plan p-panel" style="--cols:%s"><div class="p-over" aria-hidden="true"><span></span>'
            '<div%s>%s</div></div><ul>%s</ul>%s</figure>') % (
        ' '.join('minmax(0,%dfr)' % w for w in widths), kind, head, rows, foot)
