# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""Read a mockup text: header, screens, one component per line.

Each line uses the item grammar of outline.py (cells split by |, key=value cells, flags).
A component repeats on a screen, so the body is read here and not by outline.parse.
"""
import re

import outline

from . import catalog, tone_word, widgets

DEVICES = ('phone', 'tablet', 'desktop', 'kiosk')
# name -> what it looks like and what it suits (printed by `kit.py styles`)
STYLES = {
    'typographic': 'Swiss type, hairlines, one red accent: business and finance, the safe default',
    'math': 'cream graph paper, ink outlines, red underlines: lessons and explaining numbers',
    'cutpaper': 'torn coloured paper layers, serif text: warm consumer apps and onboarding',
    'sketchbook': 'pencil on ruled paper, wobbly double lines: early ideas that may still change',
    'riso': 'two-ink print, offset plates, halftone, all caps: launches and events',
    'terminal': 'green on black, prompts and scanlines: developer and AI tools',
    'isometric': '3D blocks on a 30 degree grid: systems and flows',
    'blueprint': 'white lines on navy, corner marks, mono caps: technical plans',
    'brutalist': 'thick black borders, hard shadows, loud colour: promos and bold consumer apps',
    'whiteboard': 'marker outlines and handwriting on a framed board: workshops and brainstorms',
    'liquid': 'glowing blobs and gradient pills, dark: launches that should feel alive',
    'holo': 'iridescent neon edges over a grid floor, dark: AI and future concepts',
    'glass': 'frosted panels over colour orbs: calm premium apps',
    'clay': 'puffy pastel shapes: friendly apps, kids, health',
    'ascii': 'line-printer paper with +---+ borders: developer tools and indie projects',
    'pixel': '16-colour pixel blocks, dark: games and nostalgic products',
    'artdeco': 'gold on navy, serif caps, chamfered frames: luxury and finance',
}
_HEAD = re.compile(r'^#\s+(.+)$')
_COMP = re.compile(r'^([a-z][a-z0-9_-]*):(?:\s+(.*))?$')
_SET = re.compile(r'(?:^|\s+)set\s+([\w-]+=.*)$')
_TAIL = re.compile(r'\s+([a-z]+)=("[^"]*"|\S+)$')
_COMMON = ('when', 'tab')
TONES = ('good', 'warn', 'bad', 'info', 'muted')


class ScreenError(ValueError):
    def __init__(self, problems):
        self.problems = problems
        super().__init__('\n'.join(problems))


def slug(name):
    return re.sub(r'[^\w]+', '-', name.strip().lower()).strip('-') or 'screen'


def split_arrow(text):
    """(left, right) around the first -> that is not inside quotes or backticks."""
    quote, code = False, False
    for i, c in enumerate(text):
        if c == '`':
            code = not code
        elif c == '"' and not code:
            quote = not quote
        elif c == '-' and text[i:i + 2] == '->' and not quote and not code:
            return text[:i].rstrip(), text[i + 2:].strip()
    return text, None


def target(spec, line):
    """'sheet:Why set a=1' -> {'kind': 'sheet', 'to': 'why', 'set': {'a': '1'}, ...}"""
    if spec is None:
        return None
    out = {'kind': 'stay', 'to': '', 'set': {}, 'line': line, 'raw': spec}
    m = _SET.search(spec)
    if m:
        for pair in re.split(r'[\s,]+(?=[\w-]+=)', m.group(1)):     # a value may hold spaces
            k, _, v = pair.partition('=')
            out['set'][k] = outline._unquote(v.strip(' ,'))
        spec = spec[:m.start()].strip()
    if not spec:
        if not out['set']:
            raise ValueError('nothing after ->. Write a screen name, back, next, sheet:Name, toast:Text or off')
        return out
    head, sep, rest = spec.partition(':')
    if sep and head.strip().lower() in ('sheet', 'dialog'):
        out['kind'], out['to'] = head.strip().lower(), slug(rest)
    elif sep and head.strip().lower() == 'toast':
        out['kind'], out['to'] = 'toast', rest.strip()
    elif spec.lower() in ('back', 'next', 'off'):
        out['kind'] = spec.lower()
    elif '://' in spec:
        raise ValueError('a target cannot be a URL. Use a screen name, or toast:Opens the site')
    else:
        out['kind'], out['to'] = 'screen', slug(spec)
    return out


def _cell_attrs(cell, keys):
    if keys and re.match(r'(?:%s)=' % '|'.join(keys), cell):      # a condition has = and , of its own: when=!a, city=b
        cell = re.sub(r'(^|\s)when=([^"\s].*?)(?=\s+(?:%s)=|$)' % '|'.join(keys), r'\1when="\2"', cell)
    return outline._attrs(cell) or outline.pairs(cell, keys)


def item(text, line, flags=(), keys=(), tail=False):
    """One 'label | detail | key=value | flag -> target' piece. keys: attributes whose value may hold spaces."""
    left, right = split_arrow(text)
    cells = outline._cells(left)
    out = {'text': cells[0], 'cells': [], 'attrs': {}, 'flags': [], 'line': line,
           'go': target(right, line)}
    for cell in cells[1:]:
        attrs = _cell_attrs(cell, keys)
        if attrs:
            out['attrs'].update(attrs)
        elif cell in flags:
            out['flags'].append(cell)
        else:
            out['cells'].append(cell)
    last = out['cells'][-1] if out['cells'] else out['text']
    m = outline._TAIL.match(last) if keys else None         # 'Small print tone=muted' without the |
    found = outline.pairs(m.group(2), keys) if m else None
    if found:
        out['attrs'].update(found)
        if out['cells']:
            out['cells'][-1] = m.group(1)
        else:
            out['text'] = m.group(1)
    while tail:                                   # 'Home* icon=home' keeps its attributes too
        m = _TAIL.search(out['text'])
        if not m:
            break
        out['attrs'][m.group(1)] = outline._unquote(m.group(2))
        out['text'] = out['text'][:m.start()]
    out['detail'] = out['cells'][0] if out['cells'] else ''
    return out


def _starred(it):
    it['on'] = it['text'].endswith('*')
    if it['on']:
        it['text'] = it['text'][:-1].rstrip()
    return it


def _near(word, options):
    return outline._near(word, options)


def _check_attrs(it, allowed, kind, bad):
    for k in it['attrs']:
        if k not in allowed:
            bad('@%s has no "%s=".%s' % (kind, k, _near(k, allowed) or ' Known: ' + (', '.join(allowed) or 'none')), it['line'])
    if it['attrs'].get('tone'):
        word = it['attrs']['tone']
        it['attrs']['tone'] = tone_word(word, TONES) or ''
        if not it['attrs']['tone']:
            bad('tone="%s" is not known.%s Use: %s' % (word, _near(word, TONES), ', '.join(TONES)), it['line'])


def _link_by_name(screens, blocks):
    """A tab or a button without a target opens the screen that carries its words, when exactly one does.
    -> ['nav "Handover" -> Start handover', ...]"""
    out = []
    for s in blocks:
        for c in s['comps']:
            pieces = {'nav': c['items'] + c['rows'], 'buttons': c['items'], 'button': [c]}.get(c['kind'], [])
            for it in pieces:
                word = slug(it['text'])
                if it['go'] or it.get('on') or 'off' in it['flags'] or not word:
                    continue
                hits = [x for x in screens if x['id'] == word] or \
                       [x for x in screens if '-%s-' % word in '-%s-' % x['id']]
                if len(hits) == 1 and hits[0] is not s:
                    it['go'] = target(hits[0]['name'], it['line'])
                    out.append('%s "%s" -> %s' % (c['kind'], it['text'], hits[0]['name']))
    return out


def _tab_names(s, bad):
    """A part with tab= belongs to one label of the tabs on its screen, or it would never show."""
    names = {it['text'].lower(): it['text'] for c in s['comps'] if c['kind'] == 'tabs' for it in c['items']}
    for c in s['comps']:
        if c['tab'] and not names:
            bad('tab=%s needs a "tabs: ..." line on this screen' % c['tab'], c['line'])
        elif c['tab'] and c['tab'].lower() not in names:
            bad('there is no tab "%s", so this would never show.%s' % (
                c['tab'], _near(c['tab'], names.values()) or ' Tabs: ' + ', '.join(names.values())), c['line'])
        elif c['tab']:
            c['tab'] = names[c['tab'].lower()]


def parse(text):
    """-> {'meta': {...}, 'screens': [...], 'overlays': [...], 'linked': [...]}. Raises ScreenError with line numbers."""
    cat = catalog()
    comps = cat['components']
    lines = text.lstrip('\ufeff').replace('\r\n', '\n').replace('\r', '\n').split('\n')
    problems, meta, i = [], {}, 0

    def bad(msg, line):
        problems.append('line %d: %s' % (line, msg))

    while i < len(lines) and not lines[i].strip():
        i += 1
    if i < len(lines) and lines[i].strip() == '---':
        end = next((j for j in range(i + 1, len(lines)) if lines[j].strip() == '---'), None)
        if end is None:
            raise ScreenError(['line %d: the --- header is never closed' % (i + 1)])
        try:
            meta = outline.parse('\n'.join(lines[:end + 1]))['meta']
        except outline.OutlineError as e:
            raise ScreenError([str(e)])
        for k in meta:
            if k not in cat['meta']:
                bad('header has no key "%s".%s' % (k, _near(k, cat['meta'])), 1)
        i = end + 1
    screens, overlays, screen, comp, comment = [], [], None, None, False
    while i < len(lines):
        raw, n = lines[i], i + 1
        line = raw.strip()
        i += 1
        if comment or line.startswith('<!--'):
            comment = '-->' not in line
            continue
        if not line:
            continue
        head = _HEAD.match(raw)
        if head:
            cells = outline._cells(head.group(1))
            name, kind = cells[0], 'screen'
            pre, sep, rest = name.partition(':')
            if sep and pre.strip().lower() in ('sheet', 'dialog'):
                kind, name = pre.strip().lower(), rest.strip()
            screen = {'name': name, 'id': slug(name), 'kind': kind, 'sub': ' | '.join(cells[1:]),
                      'device': '', 'notes': [], 'comps': [], 'line': n}
            if any(s['id'] == screen['id'] for s in screens + overlays):
                bad('there is already a block called "%s". Give this one another name' % name, n)
            (screens if kind == 'screen' else overlays).append(screen)
            comp = None
            continue
        if screen is None:
            bad('text before the first "# Screen" line', n)
            continue
        fence = outline._FENCE.match(raw)
        if fence:
            mark, body = fence.group(1), []
            while i < len(lines) and not re.match(r'^\s*%s+\s*$' % re.escape(mark[0] * len(mark)), lines[i]):
                body.append(lines[i])
                i += 1
            if i == len(lines):
                bad('the ``` block is never closed', n)
                break
            i += 1
            lang = fence.group(2).lower()
            kind = {'html': 'html', 'script': 'script', 'js': 'script', 'javascript': 'script'}.get(lang)
            if not kind:
                bad('a ``` block must be ```html or ```script', n)
                continue
            comp = {'kind': kind, 'code': '\n'.join(body), 'rows': [], 'items': [], 'when': '', 'tab': '',
                    'attrs': {}, 'flags': [], 'cells': [], 'text': '', 'detail': '', 'go': None, 'line': n}
            screen['comps'].append(comp)
            continue
        if line.startswith('>'):
            screen['notes'].append(line[1:].strip())
            continue
        try:
            if re.match(r'^[-+]\s', line):
                if not comp or not comps[comp['kind']].get('rows'):
                    bad('a "- " row needs a component with rows above it (%s)'
                        % ', '.join(k for k, v in comps.items() if v.get('rows')), n)
                    continue
                spec = comps[comp['kind']]
                allowed = spec.get('row_attrs') or (['icon', 'when'] if comp['kind'] == 'nav' else [])
                row = item(line[1:].strip(), n, spec.get('row_flags', ()), allowed)
                if comp['kind'] in ('nav', 'radio', 'steps'):
                    _starred(row)
                    row['on'] = row['on'] or 'now' in row['flags']
                _check_attrs(row, allowed, comp['kind'], bad)
                comp['rows'].append(row)
                continue
            m = _COMP.match(line)
            if not m:
                bad('not a component line: "%s". Write "kind: ...", for example "text: %s"' % (line[:40], line[:30]), n)
                continue
            kind, rest = m.group(1), (m.group(2) or '').strip()
            if kind == 'when':
                if comp:
                    comp['when'] = rest
                else:
                    bad('"when:" goes under the component it controls', n)
                continue
            if kind == 'device':
                if rest not in DEVICES:
                    bad('device is one of ' + ', '.join(DEVICES), n)
                screen['device'] = rest
                continue
            if kind not in comps or comps[kind].get('block'):
                other = outline.meant(kind, comps)
                bad('there is no component "%s".%s' % (kind, ' Did you mean "%s"?' % other if other else ' See: kit.py parts mockup'), n)
                comp = None
                continue
            spec = comps[kind]
            allowed = list(spec.get('attrs', [])) + list(_COMMON)
            comp = {'kind': kind, 'rows': [], 'items': [], 'line': n}
            if spec.get('inline'):
                comp.update(text='', detail='', cells=[], attrs={}, flags=[], go=None)
                for cell in outline._cells(rest):
                    attrs = outline._attrs(cell)
                    if attrs and set(attrs) <= {'multi', 'tab', 'when'}:
                        comp['attrs'].update(attrs)
                    elif cell:
                        it = _starred(item(cell, n, tail=True))
                        _check_attrs(it, spec.get('attrs', []), kind, bad)
                        comp['items'].append(it)
            else:
                got = item(rest, n, spec.get('flags', ()), allowed)
                _check_attrs(got, allowed, kind, bad)
                comp.update(got)
            comp['when'] = comp['attrs'].get('when', '')
            comp['tab'] = comp['attrs'].get('tab', '')
            screen['comps'].append(comp)
        except ValueError as e:
            bad(str(e), n)
    linked = _link_by_name(screens, screens + overlays)
    for s in screens + overlays:
        _tab_names(s, bad)
        for c in s['comps']:
            rule = getattr(widgets, 'rule_' + c['kind'], None)
            if rule:
                rule(c, bad)
    if not screens and not problems:
        problems.append('line 1: nothing to build. Write one "# Name" line per screen')
    device = meta.get('device', 'phone')
    if device not in DEVICES:
        bad('header: device is one of ' + ', '.join(DEVICES), 1)
    if meta.get('style', 'typographic') not in STYLES and not str(meta['style']).endswith('.css'):
        bad('header: style "%s" is not built yet. Use: %s' % (meta['style'], ', '.join(STYLES)), 1)
    if meta.get('accent') and not re.match(r'^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$', meta['accent']):
        bad('header: accent is a hex colour such as #2457c5', 1)
    if problems:
        raise ScreenError(problems)
    return {'meta': meta, 'screens': screens, 'overlays': overlays, 'linked': linked}
