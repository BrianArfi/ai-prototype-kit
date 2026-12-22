# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""The components a person sets (slider, stepper, rating, code, calendar), and the drawn map
and receipt. Same shape as widgets.py: c_<name> draws, rule_<name> says what to fix."""
import calendar as cal
import random
import re
import zlib

from . import render as R
from .widgets import _block, need_rows, whole


def _quiet(*args):
    """Drawing reads the fields again; the rule already reported what was wrong."""


def _float(c, bad, key, default):
    raw = c['attrs'].get(key, default)
    try:
        return float(str(raw).replace(',', ''))
    except ValueError:
        bad('%s: %s is a number, not "%s"' % (c['kind'], key, raw), c['line'])
        return float(default)


def _plain(v):
    return str(int(v)) if v == int(v) else ('%.4f' % v).rstrip('0')


def _with_unit(v, unit):
    if unit in ('$', '€', '£', '¥', 'Rp'):
        return unit + _plain(v)
    return '%s %s' % (_plain(v), unit) if unit else _plain(v)


def _next_go(c):
    """A target that the script follows when the control is complete, not on a tap."""
    go = R.go_attrs(c['go'])
    return '<span class="next-go" hidden%s></span>' % go if go else ''


# ---------- slider, stepper, rating, code

def _range(c, bad, high):
    """(value, min, max, step) of a slider or stepper."""
    lo, hi = _float(c, bad, 'min', 0), _float(c, bad, 'max', high)
    step = _float(c, bad, 'step', 1)
    if hi <= lo or step <= 0:
        bad('%s: max is above min and step is above 0' % c['kind'], c['line'])
        lo, hi, step = 0.0, 100.0, 1.0
    raw = c['detail'] or _plain(lo)
    try:
        value = float(raw.replace(',', ''))
    except ValueError:
        value = None
    if value is None or not lo <= value <= hi:
        bad('%s: the start value is a number from %s to %s, not "%s". Write "%s: Label | %s"' % (
            c['kind'], _plain(lo), _plain(hi), raw, c['kind'], _plain(lo)), c['line'])
        value = lo
    return value, lo, hi, step


def rule_slider(c, bad):
    _range(c, bad, 100)


def c_slider(c, ctx):
    value, lo, hi, step = _range(c, _quiet, 100)
    unit = c['attrs'].get('unit', '')
    return _block(c, 'slider', (
        '<div class="ctl-head"><span>%s</span><output>%s</output></div>'
        '<input type="range" min="%s" max="%s" step="%s" value="%s" aria-label="%s">'
        '<div class="ends"><span>%s</span><span>%s</span></div>') % (
        R.inline(c['text']), R.esc(_with_unit(value, unit)), _plain(lo), _plain(hi), _plain(step), _plain(value),
        R.esc(c['text']), R.esc(_with_unit(lo, unit)), R.esc(_with_unit(hi, unit))), ' data-unit="%s"' % R.esc(unit))


def rule_stepper(c, bad):
    _range(c, bad, 99)


def c_stepper(c, ctx):
    value, lo, hi, step = _range(c, _quiet, 99)

    def button(d, name, word):
        return '<button type="button" data-step="%d" aria-label="%s"%s>%s</button>' % (
            d, word, ' disabled' if value == (lo if d < 0 else hi) else '', R.icon(name))

    return _block(c, 'stepper', '<span class="name">%s</span><span class="ctl">%s<output aria-live="polite">%s</output>%s</span>' % (
        R.inline(c['text']), button(-1, 'minus', 'Less'), _plain(value), button(1, 'plus', 'More')),
        ' data-min="%s" data-max="%s" data-inc="%s"' % (_plain(lo), _plain(hi), _plain(step)))


def rule_rating(c, bad):
    top = whole(c, bad, 'max', 5, 3, 7)
    whole(c, bad, 'the start value', 0, 0, top, raw=c['detail'] or '0')


def c_rating(c, ctx):
    top = whole(c, _quiet, 'max', 5, 3, 7)
    value = whole(c, _quiet, 'value', 0, 0, top, raw=c['detail'] or '0')
    stars = ''.join(
        '<button type="button" role="radio" data-star="%d" aria-checked="%s" aria-label="%d of %d" tabindex="%d"%s>%s</button>'
        % (i, str(i == value).lower(), i, top, 0 if i == max(value, 1) else -1,
           ' class="on"' if i <= value else '', R.icon('star')) for i in range(1, top + 1))
    return _block(c, 'rating', R.label(c['text']) + '<div class="stars" role="radiogroup" aria-label="%s">%s</div>%s' % (
        R.esc(c['text'] or 'Rating'), stars, _next_go(c)))


def rule_code(c, bad):
    whole(c, bad, 'the number of digits', 4, 4, 6, raw=c['detail'] or '4')


def c_code(c, ctx):
    n = whole(c, _quiet, 'digits', 4, 4, 6, raw=c['detail'] or '4')
    boxes = ''.join('<input type="text" inputmode="numeric" autocomplete="%s" aria-label="Digit %d">'
                    % ('one-time-code' if i == 0 else 'off', i + 1) for i in range(n))
    return _block(c, 'code', R.label(c['text']) + '<div class="boxes">%s</div>%s' % (boxes, _next_go(c)))


# ---------- calendar

MONTHS = {
    'en': 'January February March April May June July August September October November December',
    'id': 'Januari Februari Maret April Mei Juni Juli Agustus September Oktober November Desember',
    'es': 'enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre',
    'fr': 'janvier février mars avril mai juin juillet août septembre octobre novembre décembre',
    'de': 'Januar Februar März April Mai Juni Juli August September Oktober November Dezember',
    'pt': 'janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro',
    'it': 'gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre',
    'nl': 'januari februari maart april mei juni juli augustus september oktober november december'}
DAYS = {  # Monday first
    'en': 'Mon Tue Wed Thu Fri Sat Sun', 'id': 'Sen Sel Rab Kam Jum Sab Min',
    'es': 'lun mar mié jue vie sáb dom', 'fr': 'lun mar mer jeu ven sam dim',
    'de': 'Mo Di Mi Do Fr Sa So', 'pt': 'seg ter qua qui sex sáb dom',
    'it': 'lun mar mer gio ven sab dom', 'nl': 'ma di wo do vr za zo'}
_WEEK = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']


def _month(c, bad):
    """(year, month, picked days, marked days, closed days) of a calendar."""
    m = re.match(r'^(\d{4})-(\d{1,2})$', c['text'])
    if not m or not (1 <= int(m.group(2)) <= 12 and int(m.group(1)) >= 1):
        bad('calendar needs a month as year-month: "calendar: 2027-01", not "%s"' % c['text'], c['line'])
        return 2027, 1, [], set(), set()
    year, month = int(m.group(1)), int(m.group(2))
    first, last = cal.monthrange(year, month)
    a = c['attrs']

    def days(key, words):
        out = []
        for part in filter(None, (p.strip().lower() for p in a.get(key, '').split(','))):
            span = re.match(r'^(\d+)(?:-(\d+))?$', part)
            lo, hi = (int(span.group(1)), int(span.group(2) or span.group(1))) if span else (0, 0)
            if words and part in _WEEK:
                out += [d for d in range(1, last + 1) if (first + d - 1) % 7 == _WEEK.index(part)]
            elif 1 <= lo <= hi <= last:
                out += range(lo, hi + 1)
            else:
                bad('calendar: %s= takes days from 1 to %d%s, not "%s"' % (
                    key, last, ' or names like sat,sun' if words else '', part), c['line'])
        return out

    pick, off = days('pick', False), set(days('off', True))
    if len(pick) > 1 and 'range' not in c['flags']:
        bad('calendar: pick= has one day. Add "| range" to pick from one day to another', c['line'])
    if off.intersection(pick):
        bad('calendar: a picked day is also in off=. Change pick= or off=', c['line'])
    if a.get('start', 'mon') not in ('mon', 'sun'):
        bad('calendar: start= is mon or sun', c['line'])
    return year, month, pick, set(days('mark', False)), off


def rule_calendar(c, bad):
    _month(c, bad)


def c_calendar(c, ctx):
    year, month, pick, mark, off = _month(c, _quiet)
    lang = ctx.get('lang', 'en').split('-')[0].lower()
    name = MONTHS.get(lang, MONTHS['en']).split()[month - 1]
    heads = DAYS.get(lang, DAYS['en']).split()
    first, last = cal.monthrange(year, month)
    if c['attrs'].get('start') == 'sun':
        heads = heads[-1:] + heads[:-1]
        first = (first + 1) % 7
    lo, hi = (min(pick), max(pick)) if pick else (0, 0)
    focus = lo or next((d for d in range(1, last + 1) if d not in off), 1)
    cells = '<span></span>' * first
    for d in range(1, last + 1):
        cls = [k for k, on in (('sel', d in (lo, hi)), ('in', lo < d < hi), ('mark', d in mark)) if on]
        cells += '<button type="button" data-day="%d" tabindex="%d" aria-pressed="%s" aria-label="%d %s"%s%s>%d</button>' % (
            d, 0 if d == focus else -1, str(bool(lo) and lo <= d <= hi).lower(), d, R.esc(name),
            ' class="%s"' % ' '.join(cls) if cls else '', ' disabled' if d in off else '', d)
    picked = '' if not lo else ('%d %s' % (lo, name) if lo == hi else '%d → %d %s' % (lo, hi, name))
    return _block(c, 'calendar', (
        '<div class="cal-head"><b>%s %d</b><output aria-live="polite">%s</output></div>'
        '<div class="week" aria-hidden="true">%s</div><div class="days">%s</div>%s') % (
        R.esc(name), year, R.esc(picked), ''.join('<span>%s</span>' % h for h in heads), cells, _next_go(c)),
        ' data-month="%s"%s' % (R.esc(name), ' data-range' if 'range' in c['flags'] else ''))


# ---------- map: drawn, no network, the same picture for the same words

W, H = 360, 264


def rule_map(c, bad):
    need_rows(c, bad, '- Bakery" and "- Your door', 1, 5)


def c_map(c, ctx):
    rows = c['rows']
    seed = c['attrs'].get('seed') or '|'.join([c['text']] + [r['text'] for r in rows])
    rnd = random.Random(zlib.crc32(seed.encode('utf-8')))
    xs = [20 + 40 * i + rnd.randint(-6, 6) for i in range(9)]
    ys = [46 + 40 * j + rnd.randint(-3, 3) for j in range(6)]
    n = len(rows)
    spots = []
    for k in range(n):
        j = 3 if n == 1 else round((n - 1 - k) * 5 / (n - 1))
        i = 4 if n == 1 else 1 if k == 0 else 7 if k == n - 1 else rnd.randint(2, 6)
        spots.append((i, j))

    def path(cls, d):
        return '<path class="%s" d="%s"/>' % (cls, d)

    streets = ''.join('M%d -5V%d' % (x, H + 5) for x in xs) + ''.join('M-5 %dH%d' % (y, W + 5) for y in ys)
    ry = rnd.randint(70, 190)
    river = 'M-20 %dC90 %d 150 %d 210 %d S330 %d 390 %d' % (
        ry, ry - 70, ry + 20, ry + 30, ry - 10, ry + rnd.randint(-60, 20))
    pi, pj = rnd.randint(1, 5), rnd.randint(0, 3)
    px, py = xs[pi] + 5, ys[pj] + 5
    pw, ph = xs[pi + 2] - xs[pi] - 10, ys[pj + 1] - ys[pj] - 10
    trees = ''.join('<circle class="tree" cx="%d" cy="%d" r="%d"/>' % (
        px + rnd.randint(8, pw - 8), py + rnd.randint(8, ph - 8), rnd.randint(3, 5)) for _ in range(9))
    main_y, main_x = ys[rnd.randint(1, 4)], xs[rnd.randint(2, 6)]
    mains = 'M-5 %dH%dM%d -5V%dM-5 %dL%d -5' % (
        main_y, W + 5, main_x, H + 5, rnd.randint(150, 250), rnd.randint(130, 240))
    svg = (path('street', streets)
           + '<rect class="park" x="%d" y="%d" width="%d" height="%d" rx="6"/>' % (px, py, pw, ph) + trees
           + path('river', river) + path('casing', mains) + path('main', mains))
    pts = [(xs[i], ys[j]) for i, j in spots]
    if n > 1 and 'noroute' not in c['flags']:
        d = 'M%d %d' % pts[0]
        for (i1, _), (i2, j2) in zip(spots, spots[1:]):
            d += 'H%dV%dH%d' % (xs[(i1 + i2 + 1) // 2], ys[j2], xs[i2])
        svg += path('route-casing', d) + path('route', d)
    pins = ''
    for k, (r, (x, y)) in enumerate(zip(rows, pts)):
        svg += '<circle class="pin%s" cx="%d" cy="%d" r="7"/>' % (' goal' if k and k == n - 1 else '', x, y)
        go = R.go_attrs(r['go'])
        tagname = 'button' if go else 'span'
        side = 'left' if x < 120 else 'right' if x > 240 else 'mid'
        pins += '<%s%s class="pin-label %s%s%s"%s%s style="left:%.2f%%;top:%.2f%%">%s</%s>' % (
            tagname, ' type="button"' if go else '', side, ' tap' if go else '', R.tone(r['attrs']), R.row_attrs(r), go,
            100 * x / W, 100 * y / H, R.inline(r['text']), tagname)
    alt = R.esc('%s: %s' % (c['text'] or 'Map', ', '.join(r['text'] for r in rows)))
    head = ('<div class="map-head"><b>%s</b><span>%s</span></div>' % (R.inline(c['text']), R.inline(c['detail']))
            if c['text'] or c['detail'] else '')
    return _block(c, 'map', head + '<div class="canvas"><svg viewBox="0 0 %d %d" role="img" aria-label="%s">%s</svg>%s</div>' % (
        W, H, alt, svg, pins))


# ---------- receipt

def amount(text):
    """'$1,200.50' -> 1200.5, 'Rp 19.500' -> 19500.0, '-$2' -> -2.0, 'Free' -> 0.0, else None."""
    t = text.strip()
    if t.lower() in ('free', 'gratis'):
        return 0.0
    digits = re.sub(r'[^\d.,]', '', t).strip('.,')
    if not re.search(r'\d', digits):
        return None
    marks = re.findall(r'[.,]', digits)
    decimal = ''
    if len(set(marks)) == 2 or (len(marks) == 1 and len(digits.split(marks[0])[1]) != 3):
        decimal = marks[-1]
    whole_part, _, frac = digits.rpartition(decimal) if decimal else (digits, '', '')
    value = float(re.sub(r'\D', '', whole_part) or 0) + (float('0.' + frac) if frac.isdigit() else 0)
    return -value if '-' in t[:t.index(digits[0])] else value


def _like(value, sample):
    """value written the way sample is written."""
    m = re.match(r'^([^\d]*)(\d(?:[\d.,]*\d)?)(.*)$', sample.strip())
    prefix, digits, suffix = (m.group(1).replace('-', ''), m.group(2), m.group(3)) if m else ('', '0', '')
    cents = re.search(r'([.,])\d{1,2}$', digits)
    point = cents.group(1) if cents else ''
    group = '.' if point == ',' or (not point and '.' in digits) else ','
    out = '{:,.{}f}'.format(abs(value), 2 if cents else 0)
    out = out.translate(str.maketrans(',.', group + (point or '.')))
    return ('-' if value < 0 else '') + prefix + out + suffix


def _sums(c):
    """(subtotal of the lines, lines plus extras, a written amount) for a receipt."""
    lines = [amount(r['detail']) or 0 for r in c['rows'] if 'extra' not in r['flags']]
    extras = [amount(r['detail']) or 0 for r in c['rows'] if 'extra' in r['flags']]
    sample = next((r['detail'] for r in c['rows'] if re.search(r'\d', r['detail'])), '0')
    return sum(lines), sum(lines) + sum(extras), sample


def rule_receipt(c, bad):
    need_rows(c, bad, '- 2x Sourdough | $14.00', 1, 30)
    for r in c['rows']:
        if amount(r['detail']) is None:
            bad('receipt row is "- what | amount", not "%s"' % r['detail'], r['line'])
    for key in ('subtotal', 'total'):
        if key in c['attrs'] and amount(c['attrs'][key]) is None:
            bad('receipt: %s= is an amount, not "%s"' % (key, c['attrs'][key]), c['line'])


def receipt_warnings(c):
    """The written subtotal and total against what the lines add up to."""
    sub, total, sample = _sums(c)
    out = []
    for key, real in (('subtotal', sub), ('total', total)):
        said = amount(c['attrs'].get(key, ''))
        if said is not None and abs(said - real) > 0.004:
            out.append('receipt: the lines add up to %s, but %s= says %s. Fix a line or %s=' % (
                _like(real, sample), key, c['attrs'][key], key))
    return out


WORDS = {'en': ('Subtotal', 'Total'), 'id': ('Subtotal', 'Total'), 'es': ('Subtotal', 'Total'),
         'fr': ('Sous-total', 'Total'), 'de': ('Zwischensumme', 'Gesamt'), 'pt': ('Subtotal', 'Total'),
         'it': ('Subtotale', 'Totale'), 'nl': ('Subtotaal', 'Totaal')}


def c_receipt(c, ctx):
    sub, total, sample = _sums(c)
    words = WORDS.get(ctx.get('lang', 'en').split('-')[0].lower(), WORDS['en'])
    a = c['attrs']

    def row(what, much, cls='', extra=''):
        return '<div class="line%s"%s><span>%s</span><b>%s</b></div>' % (cls, extra, what, much)

    def lines(extra):
        return ''.join(row(R.inline(r['text']), R.esc(r['detail']), extra=R.row_attrs(r))
                       for r in c['rows'] if ('extra' in r['flags']) == extra)

    out = (lines(False) + row(words[0], R.esc(a.get('subtotal') or _like(sub, sample)), ' subtotal')
           + lines(True) + row(words[1], R.esc(a.get('total') or _like(total, sample)), ' total'))
    head = '<div class="receipt-head">%s</div>' % R.inline(c['text']) if c['text'] else ''
    note = '<p>%s</p>' % R.inline(a['note']) if a.get('note') else ''
    return _block(c, 'receipt', head + out + note)
