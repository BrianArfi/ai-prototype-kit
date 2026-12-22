# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""Draw the parsed screens into one self-contained HTML file."""
import base64
import difflib
import html
import json
import mimetypes
import re
from pathlib import Path

import outline

from . import ASSETS, __version__, catalog, widgets

_ICONS = None
# icon: words of a tab that get it when the text names no icon (English and Indonesian)
NAV_WORDS = {
    'house': 'home today start beranda utama', 'list-todo': 'issue task todo tugas masalah', 'briefcase': 'job work kerja pekerjaan',
    'chart-column': 'summary stat report ringkasan laporan statistik', 'chart-line': 'insight analytics sale penjualan trend',
    'user': 'profile me account you profil akun saya', 'users': 'team people customer client staff tim pelanggan anggota member',
    'settings': 'setting pengaturan setelan', 'search': 'search find explore cari', 'message-circle': 'chat message pesan',
    'bell': 'alert notification notifikasi pemberitahuan', 'calendar': 'calendar schedule booking visit jadwal kunjungan kalender',
    'circle-plus': 'new add create baru tambah buat', 'package': 'order product stock pesanan produk stok barang',
    'credit-card': 'pay payment bayar pembayaran', 'history': 'history past riwayat', 'map': 'map route peta rute',
    'heart': 'favourite favorite saved favorit', 'book-open': 'learn lesson course class belajar kelas materi',
    'circle-help': 'help support bantuan', 'check-check': 'confirm done selesai', 'arrow-left-right': 'handover',
    'mic': 'record rekam', 'list': 'list all daftar semua', 'layout-dashboard': 'dashboard overview dasbor'}
NAV_ICONS = {w: name for name, words in NAV_WORDS.items() for w in words.split()}
TONE_ICONS = {'good': 'circle-check', 'warn': 'triangle-alert', 'bad': 'octagon-alert', 'info': 'info'}


def esc(s):
    return html.escape(str(s), quote=True)


def inline(s):
    """Escaped text with **bold** and `code`."""
    s = esc(s)
    s = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', s)
    return re.sub(r'`([^`]+)`', r'<code>\1</code>', s)


def library():
    global _ICONS
    if _ICONS is None:
        _ICONS = json.loads((ASSETS / 'icons.json').read_text(encoding='utf-8'))
        _ICONS['icons'].setdefault('dot', '<circle cx="12" cy="12" r="3.5" fill="currentColor" stroke="none"/>')
    return _ICONS


def no_icon(name):
    """What to say about an icon that is not in the library, or ''. It would be a silent empty circle."""
    names = {*library()['icons'], *library().get('alias', {})}
    if not name or name in names:
        return ''
    near = difflib.get_close_matches(name, sorted(names), 3, 0.4)
    near += [n for n in sorted(names) if n not in near and set(n.split('-')) & set(name.split('-'))][:3]
    return 'there is no icon "%s". Close: %s' % (name, ', '.join(near[:4]) or 'check, clock, users, file')


def nav_icon(text):
    """An icon for a tab that names none: from its words, else a small dot."""
    words = re.findall(r'[a-z]+', text.lower())
    for w in words + [w[:-1] for w in words if w.endswith('s')]:
        hit = NAV_ICONS.get(w) or library()['alias'].get(w) or (w if w in library()['icons'] else '')
        if hit:
            return hit
    return 'dot'


def icon(name, cls='ic'):
    library()
    name = _ICONS.get('alias', {}).get(name, name)
    body = _ICONS['icons'].get(name) or _ICONS['icons']['circle']
    return ('<svg class="%s" viewBox="%s" fill="none" stroke="currentColor" stroke-width="1.8" '
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">%s</svg>'
            % (cls, _ICONS.get('viewBox', '0 0 24 24'), body))


def go_attrs(go):
    """data- attributes that make an element a target."""
    if not go or (go['kind'] == 'off' and not go['set']):
        return ''
    out = ' data-go="%s" data-to="%s"' % (go['kind'], esc(go['to']))
    if go['set']:
        out += ' data-set="%s"' % esc(json.dumps(go['set']))
    return out


def common(c, cls):
    out = ' class="%s" data-line="%d"' % (cls, c['line'])
    if c.get('when'):
        out += ' data-when="%s"' % esc(c['when'])
    if c.get('tab'):
        out += ' data-tab="%s"' % esc(c['tab'])
    return out


def row_attrs(r):
    a = r['attrs']
    out = ' data-line="%d"' % r['line']
    if a.get('when'):
        out += ' data-when="%s"' % esc(a['when'])
    if a.get('done'):
        out += ' data-done="%s"' % esc(a['done'])
    return out


def tone(a):
    return ' tone-' + a['tone'] if a.get('tone') else ''


def tag(a):
    return '<span class="tag%s">%s</span>' % (tone(a), esc(a['tag'])) if a.get('tag') else ''


def label(text):
    return '<div class="label">%s</div>' % inline(text) if text else ''


def initials(name):
    parts = [p for p in re.split(r'\s+', name.strip()) if p]
    return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else '')).upper() if parts else '?'


def _wrap(tagname, c, cls, inner, extra=''):
    """A component that is itself a button when it has a target."""
    go = go_attrs(c.get('go'))
    if go:
        return '<button type="button"%s%s%s>%s</button>' % (common(c, cls + ' tap'), go, extra, inner)
    return '<%s%s%s>%s</%s>' % (tagname, common(c, cls), extra, inner, tagname)


def c_heading(c, ctx):
    ic = icon(c['attrs']['icon'], 'ic big') if c['attrs'].get('icon') else ''
    sub = '<p>%s</p>' % inline(c['detail']) if c['detail'] else ''
    return _wrap('div', c, 'c c-heading', ic + '<h2>%s</h2>%s' % (inline(c['text']), sub))


def c_text(c, ctx):
    return _wrap('p', c, 'c c-text' + tone(c['attrs']), inline(c['text']))


def c_card(c, ctx):
    a = c['attrs']
    ic = icon(a['icon']) if a.get('icon') else ''
    head = '<div class="card-head">%s<b>%s</b>%s</div>' % (ic, inline(c['text']), tag(a))
    sub = '<p>%s</p>' % inline(c['detail']) if c['detail'] else ''
    rows = ''.join('<div class="kv"%s><span>%s</span><b>%s</b></div>'
                   % (row_attrs(r), inline(r['text']), inline(r['detail'])) for r in c['rows'])
    return _wrap('div', c, 'c c-card' + tone(a), head + sub + ('<div class="kvs">%s</div>' % rows if rows else ''))


def _row(r, lead=''):
    a = r['attrs']
    go = go_attrs(r['go'])
    meta = '<span class="meta">%s</span>' % esc(a['meta']) if a.get('meta') else ''
    sub = '<span class="sub">%s</span>' % inline(r['detail']) if r['detail'] else ''
    trail = meta + tag(a)
    if a.get('done'):
        trail += '<span class="done-mark">%s</span>' % icon('check')
    if go:
        trail += icon('chevron-right', 'ic chev')
    name = 'button type="button"' if go else 'div'
    return '<%s class="row%s%s"%s%s>%s<span class="main"><b>%s</b>%s</span><span class="trail">%s</span></%s>' % (
        name, ' tap' if go else '', tone(a), row_attrs(r), go, lead, inline(r['text']), sub, trail,
        name.split()[0])


def c_list(c, ctx):
    rows = []
    for r in c['rows']:
        ic = r['attrs'].get('icon')
        rows.append(_row(r, '<span class="lead%s">%s</span>' % (tone(r['attrs']), icon(ic)) if ic else ''))
    return '<div%s>%s<div class="rows">%s</div></div>' % (common(c, 'c c-list'), label(c['text']), ''.join(rows))


def c_people(c, ctx):
    rows = [_row(r, '<span class="avatar">%s</span>' % esc(initials(r['text']))) for r in c['rows']]
    return '<div%s>%s<div class="rows">%s</div></div>' % (common(c, 'c c-people'), label(c['text']), ''.join(rows))


def c_button(c, ctx):
    kind = next((f for f in c['flags'] if f != 'off'), 'secondary' if c.get('second') else 'primary')
    ic = icon(c['attrs']['icon']) if c['attrs'].get('icon') else ''
    return '<div%s><button type="button" class="btn %s" data-line="%d"%s>%s<span>%s</span></button></div>' % (
        common(c, 'c c-button'), kind, c['line'], go_attrs(c['go']), ic, inline(c['text']))


def c_buttons(c, ctx):
    main = next((i for i, it in enumerate(c['items']) if it['on']), len(c['items']) - 1)
    out = ''.join('<button type="button" class="btn %s" data-line="%d"%s>%s<span>%s</span></button>' % (
        'primary' if i == main else 'secondary', it['line'], go_attrs(it['go']),
        icon(it['attrs']['icon']) if it['attrs'].get('icon') else '', inline(it['text']))
        for i, it in enumerate(c['items']))
    return '<div%s>%s</div>' % (common(c, 'c c-buttons'), out)


def c_field(c, ctx):
    a = c['attrs']
    ph = esc(a.get('placeholder', ''))
    if 'multiline' in c['flags']:
        box = '<textarea rows="3" placeholder="%s">%s</textarea>' % (ph, esc(c['detail']))
    else:
        box = '<input type="text" placeholder="%s" value="%s">' % (ph, esc(c['detail']))
    ic = icon(a['icon']) if a.get('icon') else ''
    return '<label%s><span class="label">%s</span><span class="input">%s%s</span></label>' % (
        common(c, 'c c-field'), inline(c['text']), ic, box)


def c_select(c, ctx):
    opts = ''.join('<option%s>%s</option>' % (' selected' if r['text'] == c['detail'] else '', esc(r['text']))
                   for r in c['rows']) or '<option>%s</option>' % esc(c['detail'])
    return '<label%s><span class="label">%s</span><span class="input"><select>%s</select>%s</span></label>' % (
        common(c, 'c c-field'), inline(c['text']), opts, icon('chevron-down'))


def c_search(c, ctx):
    return ('<label%s><span class="input">%s<input type="search" class="filter" placeholder="%s" aria-label="%s">'
            '</span></label>' % (common(c, 'c c-search'), icon('search'), esc(c['text']), esc(c['text'] or 'Search')))


def c_chips(c, ctx):
    multi = ' data-multi="1"' if c['attrs'].get('multi') else ''
    out = ''.join('<button type="button" class="chip%s" data-line="%d" data-chip aria-pressed="%s"%s>%s</button>' % (
        ' on' if it['on'] else '', it['line'], 'true' if it['on'] else 'false', go_attrs(it['go']), inline(it['text']))
        for it in c['items'])
    return '<div%s%s>%s</div>' % (common(c, 'c c-chips'), multi, out)


def c_tabs(c, ctx):
    any_on = any(it['on'] for it in c['items'])
    out = ''.join('<button type="button" role="tab" class="tabbtn%s" data-line="%d" data-tabname="%s"%s>%s</button>' % (
        ' on' if it['on'] or (not any_on and i == 0) else '', it['line'], esc(it['text']), go_attrs(it['go']),
        inline(it['text'])) for i, it in enumerate(c['items']))
    return '<div%s role="tablist">%s</div>' % (common(c, 'c c-tabs'), out)


def c_toggle(c, ctx):
    on = 'on' in c['flags']
    ic = '<span class="lead">%s</span>' % icon(c['attrs']['icon']) if c['attrs'].get('icon') else ''
    sub = '<span class="sub">%s</span>' % inline(c['detail']) if c['detail'] else ''
    return ('<button type="button" role="switch" aria-checked="%s" data-switch%s%s>%s<span class="main"><b>%s</b>%s'
            '</span><span class="switch"><i></i></span></button>' % (
                'true' if on else 'false', common(c, 'c c-toggle row tap'), go_attrs(c['go']), ic,
                inline(c['text']), sub))


def c_check(c, ctx):
    on = 'checked' in c['flags']
    sub = '<span class="sub">%s</span>' % inline(c['detail']) if c['detail'] else ''
    return ('<button type="button" role="checkbox" aria-checked="%s" data-check%s%s><span class="box">%s</span>'
            '<span class="main"><b>%s</b>%s</span></button>' % (
                'true' if on else 'false', common(c, 'c c-check row tap'), go_attrs(c['go']), icon('check'),
                inline(c['text']), sub))


def c_radio(c, ctx):
    out = ''.join(
        '<button type="button" role="radio" aria-checked="%s" class="row tap" data-radio%s%s><span class="dot"></span>'
        '<span class="main"><b>%s</b>%s</span></button>' % (
            'true' if r['on'] else 'false', row_attrs(r), go_attrs(r['go']), inline(r['text']),
            '<span class="sub">%s</span>' % inline(r['detail']) if r['detail'] else '') for r in c['rows'])
    return '<div%s role="radiogroup">%s<div class="rows">%s</div></div>' % (
        common(c, 'c c-radio'), label(c['text']), out)


def c_stats(c, ctx):
    out = ''.join('<div class="stat%s"%s><b>%s</b><span>%s</span></div>' % (
        tone(r['attrs']), row_attrs(r), inline(r['text']), inline(r['detail'])) for r in c['rows'])
    return '<div%s>%s<div class="stats">%s</div></div>' % (common(c, 'c c-stats'), label(c['text']), out)


_SHARE = r'(\d+(?:\.\d+)?)\s*(?:%|(?:of|/)\s*(\d+(?:\.\d+)?))'


def share_of(c):
    """How full a progress line is: '60%', '60', '2 of 4', or the same inside its label. -> (percent, text) or None"""
    value = c['detail'].strip()
    if re.match(r'^\d+(\.\d+)?$', value):          # a bare number is a percentage
        value += '%'
    m = re.match(_SHARE, value) or (not value and re.search(_SHARE, c['text']))
    if not m:
        return None
    total = float(m.group(2) or 100)
    return (100 * float(m.group(1)) / total if total else 0), value


def c_progress(c, ctx):
    a = c['attrs']
    pct, shown = share_of(c) or (0, c['detail'])
    count = ''
    if a.get('count'):
        keys = [k for k in a['count'].split(',') if k]
        count, shown, pct = ' data-count="%s"' % esc(','.join(keys)), '0 of %d' % len(keys), 0
    return ('<div%s%s><div class="prog-head"><span class="label">%s</span><b>%s</b></div>'
            '<div class="track"><i style="width:%.0f%%"></i></div></div>' % (
                common(c, 'c c-progress' + tone(a)), count, inline(c['text']), esc(shown), min(pct, 100)))


def c_banner(c, ctx):
    a = c['attrs']
    ic = icon(a.get('icon') or TONE_ICONS.get(a.get('tone'), 'info'))
    sub = '<span class="sub">%s</span>' % inline(c['detail']) if c['detail'] else ''
    return _wrap('div', c, 'c c-banner' + tone(a), '%s<span class="main"><b>%s</b>%s</span>' % (
        ic, inline(c['text']), sub))


def c_chat(c, ctx):
    out = ''.join('<div class="msg%s"%s><span class="who">%s%s</span><p>%s</p></div>' % (
        ' me' if 'me' in r['flags'] else '', row_attrs(r), esc(r['text']),
        ' · ' + esc(r['attrs']['meta']) if r['attrs'].get('meta') else '', inline(r['detail'])) for r in c['rows'])
    return '<div%s>%s</div>' % (common(c, 'c c-chat'), out)


def c_voice(c, ctx):
    try:
        limit = int(c['attrs'].get('max', 90))
    except ValueError:
        limit = 90
    bars = ''.join('<i style="--h:%d;--d:%d"></i>' % (18 + (i * 37 + i * i * 11) % 78, i % 9) for i in range(32))
    hint = '<p class="hint">%s</p>' % inline(c['detail']) if c['detail'] else ''
    return ('<div%s data-max="%d"><div class="timer"><b class="time">0:00</b><span>/ %d:%02d</span></div>'
            '<div class="wave" aria-hidden="true">%s</div><button type="button" class="mic tap" data-mic '
            'data-line="%d"%s aria-label="%s">%s%s</button><div class="label">%s</div>%s</div>' % (
                common(c, 'c c-voice'), limit, limit // 60, limit % 60, bars, c['line'], go_attrs(c['go']),
                esc(c['text'] or 'Record'), icon('mic', 'ic on-idle'), icon('square', 'ic on-rec'),
                inline(c['text']), hint))


def c_divider(c, ctx):
    return '<div%s><span>%s</span></div>' % (common(c, 'c c-divider'), inline(c['text']))


def picture(src, alt, line, ctx):
    """A picture file from next to the text, stored in the page."""
    path = (ctx['base'] / src).resolve()
    if re.match(r'^[a-z]+://', src, re.I):
        ctx['problems'].append('line %d: the image comes from the network. Save the file next to the text' % line)
    elif not path.is_file():
        ctx['problems'].append('line %d: image "%s" is not there. Fix the path or leave it empty' % (line, src))
    else:
        mime = mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
        return '<img alt="%s" src="data:%s;base64,%s">' % (esc(alt), mime, base64.b64encode(path.read_bytes()).decode())
    return icon('image', 'ic big')


def c_image(c, ctx):
    src, caption = c['text'], c['detail']
    box = picture(src, caption, c['line'], ctx) if src else icon(c['attrs'].get('icon', 'image'), 'ic big')
    cap = '<figcaption>%s</figcaption>' % inline(caption) if caption else ''
    return '<figure%s><div class="frame">%s</div>%s</figure>' % (common(c, 'c c-image'), box, cap)


def c_html(c, ctx):
    return '<div%s>%s</div>' % (common(c, 'c c-html'), c['code'])


def c_script(c, ctx):
    ctx['scripts'].append((c['line'], c['code']))
    return ''


def bar(c):
    back = ''
    if 'back' in c['flags']:
        back = '<button type="button" class="icon-btn back" data-go="back" aria-label="Back" data-line="%d">%s</button>' % (
            c['line'], icon('chevron-left'))
    action = ''
    if c['attrs'].get('icon'):
        action = '<button type="button" class="icon-btn action" data-line="%d"%s aria-label="%s">%s</button>' % (
            c['line'], go_attrs(c['go']), esc(c['attrs']['icon']), icon(c['attrs']['icon']))
    top = '<div class="bar-row">%s<span class="grow"></span>%s</div>' % (back, action) if back else ''
    sub = '<p>%s</p>' % inline(c['detail']) if c['detail'] else ''
    title = '<div class="bar-title"><div><h1>%s</h1>%s</div>%s</div>' % (
        inline(c['text']), sub, '' if back else action)
    return '<header%s>%s%s</header>' % (common(c, 'bar' + (' has-back' if back else '')), top, title)


def nav(c):
    out = []
    for it in c['items'] + c['rows']:
        name = it['attrs'].get('icon') or nav_icon(it['text'])
        out.append('<button type="button" class="navbtn%s" data-line="%d"%s%s>%s<span>%s</span></button>' % (
            ' on' if it['on'] else '', it['line'], go_attrs(it['go']),
            ' data-when="%s"' % esc(it['attrs']['when']) if it['attrs'].get('when') else '',
            icon(name), inline(it['text'])))
    return '<nav%s>%s</nav>' % (common(c, 'nav'), ''.join(out))


def _seen(c, drawn, ctx):
    """The drawn component. A word of its lines that is not in it would vanish without a sign, so it is said."""
    spec = catalog()['components'][c['kind']]
    for piece, flags in [(c, 'flags')] + [(r, 'row_flags') for r in c['rows']] + [(i, '') for i in c['items']]:
        for cell in piece['cells']:
            if cell and inline(cell) not in drawn and esc(cell) not in drawn and not widgets.reads_number(cell):
                near = outline._near(cell.lower(), spec.get(flags) or [])
                ctx['problems'].append('line %d: "%s" is not shown.%s' % (
                    piece['line'], cell[:60], near or ' %s takes: %s' % (c['kind'], spec['fields'])))
    return drawn


def screen_body(s, ctx):
    """(bar, body, dock, nav) of one screen or overlay."""
    top, bottom, comps = '', '', []
    for c in s['comps']:
        if c['kind'] == 'bar' and not top:
            top = _seen(c, bar(c), ctx)
        elif c['kind'] == 'nav' and not bottom:
            bottom = _seen(c, nav(c), ctx)
        else:
            comps.append(c)
    for a, b in zip(comps, comps[1:]):          # Save, then Cancel: one loud button, the next one is quiet
        if a['kind'] == b['kind'] == 'button' and not a.get('when') and not b.get('when'):
            b['second'] = True
    cut, inside = len(comps), False
    for c in comps:
        if c['kind'] == 'cols' and c['text'] != 'next':
            inside = c['text'] != '1'
    while not inside and cut and comps[cut - 1]['kind'] in ('button', 'buttons', 'script'):
        cut -= 1

    def draw(c):
        name = 'c_' + c['kind']
        return _seen(c, (globals().get(name) or getattr(widgets, name))(c, ctx), ctx)

    return top, widgets.cols(comps[:cut], draw), widgets.cols(comps[cut:], draw), bottom


def _readable(hex_colour, against='#fafaf7', need=4.6):
    """(the accent made darker, or lighter on a dark background, until small text in it can be read;
    the text colour to put on the accent)."""
    def rgb(h):
        h = h.lstrip('#')
        h = ''.join(x * 2 for x in h) if len(h) == 3 else h
        return [int(h[i:i + 2], 16) for i in (0, 2, 4)]

    def lum(c):
        v = [x / 255 for x in c]
        v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]

    col, back = rgb(hex_colour), lum(rgb(against))
    lighten = back < 0.18
    while (max(back, lum(col)) + 0.05) / (min(back, lum(col)) + 0.05) < need and col != [255 if lighten else 0] * 3:
        col = [x + max(1, int((255 - x) * 0.08)) if lighten and x < 255 else x if lighten else int(x * 0.93) for x in col]
    on = '#111111' if (lum(rgb(hex_colour)) + 0.05) / 0.05 > 1.05 / (lum(rgb(hex_colour)) + 0.05) else '#ffffff'
    return '#%02x%02x%02x' % tuple(col), on


def page(doc, source, base, style=None):
    """-> (html text, problems found while drawing)."""
    meta = doc['meta']
    ctx = {'base': Path(base), 'problems': [], 'scripts': [], 'lang': str(meta.get('lang', 'en'))}
    device = meta.get('device', 'phone')
    style = style or meta.get('style', 'typographic')
    title = meta.get('title') or doc['screens'][0]['name']
    sheet = ASSETS / 'styles' / (style + '.css')
    if style.endswith('.css'):                  # a style file of your own, next to the text
        sheet = Path(base) / style
        style = re.sub(r'[^A-Za-z0-9_-]+', '-', sheet.stem)
        if not sheet.is_file():
            ctx['problems'].append('line 1: style file "%s" is not there. Fix the path or use typographic' % sheet.name)
            sheet = ASSETS / 'styles' / 'typographic.css'
    css = (ASSETS / 'base.css').read_text(encoding='utf-8') + sheet.read_text(encoding='utf-8')
    if meta.get('accent'):
        back = re.findall(r'--bg\s*:\s*(#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3}))\b', css)
        ink, on = _readable(meta['accent'], back[-1])
        css += ':root{--accent:%s;--accent-ink:%s;--on-accent:%s}' % (meta['accent'], ink, on)
    screens = []
    for s in doc['screens']:
        top, body, dock, bottom = screen_body(s, ctx)
        screens.append(
            '<section class="screen%s" data-id="%s" data-line="%d" data-device="%s">%s<div class="body">%s</div>%s%s</section>'
            % (' has-nav' if bottom else '', esc(s['id']), s['line'], s['device'] or device, top or '<header class="bar none"></header>',
               body, '<div class="dock">%s</div>' % dock if dock else '', bottom))
    for s in doc['overlays']:
        top, body, dock, bottom = screen_body(s, ctx)
        screens.append(
            '<div class="overlay %s" data-id="%s" data-line="%d"><div class="scrim" data-go="back"></div>'
            '<div class="panel" role="dialog" aria-label="%s"><div class="grab"></div><h3>%s</h3><div class="body">%s</div>%s</div></div>'
            % (s['kind'], esc(s['id']), s['line'], esc(s['name']), esc(s['sub'] or s['name']), top + body,
               '<div class="dock">%s</div>' % dock if dock else ''))
    data = {'screens': [{'id': s['id'], 'name': s['name'], 'sub': s['sub'], 'notes': ' '.join(s['notes'])}
                        for s in doc['screens']],
            'overlays': [{'id': s['id'], 'name': s['name'], 'kind': s['kind']} for s in doc['overlays']]}
    scripts = ''.join('<script data-user="%d">\n%s\n</script>\n' % (n, code.replace('</script', '<\\/script'))
                      for n, code in ctx['scripts'])
    status = ('<div class="statusbar" aria-hidden="true"><b>9:41</b><span>%s%s</span></div>'
              % (icon('wifi'), icon('battery')))
    tools = ''.join('<button type="button" data-tool="%s" title="%s">%s</button>' % (k, t, icon(i)) for k, t, i in (
        ('prev', 'Previous (left arrow)', 'arrow-left'), ('next', 'Next (right arrow)', 'arrow-right'),
        ('map', 'All screens (M)', 'grid-2x2'), ('notes', 'Notes (N)', 'message-square-text'),
        ('restart', 'Restart (R)', 'rotate-ccw')))
    out = ('<!doctype html>\n<html lang="%s">\n<head>\n<meta charset="utf-8">\n'
           '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n'
           '<meta name="generator" content="ai-prototype-kit %s">\n<title>%s</title>\n<style>\n%s</style>\n</head>\n'
           '<body class="style-%s">\n<main id="stage"><div id="device" class="device %s">%s<div id="app">\n%s\n</div>'
           '<div id="toast" role="status"></div></div></main>\n'
           '<div id="tools">%s<span id="where"></span></div>\n<aside id="notes" hidden></aside>\n<div id="map" hidden></div>\n'
           '<script type="application/json" id="kit-data">%s</script>\n'
           '<script type="text/plain" id="kit-source">%s</script>\n<script>\n%s</script>\n%s</body>\n</html>\n') % (
        esc(meta.get('lang', 'en')), __version__, esc(title), css, style, device, status, '\n'.join(screens), tools,
        json.dumps(data).replace('<', '\\u003c'), base64.b64encode(source.encode('utf-8')).decode(),
        (ASSETS / 'mockup.js').read_text(encoding='utf-8'), scripts)
    return out, ctx['problems']
