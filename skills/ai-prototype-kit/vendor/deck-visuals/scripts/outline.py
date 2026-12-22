#!/usr/bin/env python3
# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""Read the small text format that decks, pages and prototypes are written in.

One heading is one block (a slide, a section, a screen). The rest is short lines:

    ---
    title: Relay pilot
    theme: light
    ---

    # A handover costs the next lead 25 minutes
    @pictures
    tag: Problem
    - WhatsApp voice note | the story, spoken | icon=mic
    - Paper sheet | a second place to look | icon=doc
    - 25 minutes | to find what is still open | icon=clock tone=bad
    > Say it slowly. Source: operations team, October.

    line starts with        becomes
    # Title                 a new block, its title
    @name key=value         the kind of block, with options
    - a | b | key=value     an item: label, detail, more cells, and attributes
    + a | b                 an item of the second list (outputs, "after", dates)
      - a                   indented: a child of the item above
    key: value              an option of the block (lowercase key)
    > text                  notes, never shown to the audience
    ```lang ... ```         code or raw markup, kept as it is
    ![alt](file.png)        an image
    <!-- ... -->            ignored
    anything else           a paragraph

This file is shared. The same copy ships in deck-visuals and ai-prototype-kit. Fix it in
deck-visuals first, then copy it.
"""
import difflib
import re

__version__ = '1.0.1'

_KEY = re.compile(r'^([a-z][a-z0-9_-]*):(?:\s+(.*))?$')
_ATTR = re.compile(r'([A-Za-z][\w-]*)=("(?:[^"\\]|\\.)*"|\'[^\']*\'|[^\s"\']\S*|(?=\s|$))')
_ITEM = re.compile(r'^(\s*)([-+])\s+(.*)$')
_IMAGE = re.compile(r'^!\[([^\]]*)\]\(([^)\s]+)\)\s*(.*)$')
_FENCE = re.compile(r'^\s*(`{3,}|~{3,})\s*([\w+-]*)\s*(.*)$')


class OutlineError(ValueError):
    """The text cannot be read. The message says the line and the fix."""


def _unquote(v):
    if len(v) > 1 and v[0] == v[-1] and v[0] in '"\'':
        return re.sub(r'\\(.)', r'\1', v[1:-1]) if v[0] == '"' else v[1:-1]
    return v


def _attrs(cell):
    """{key: value} when the whole cell is key=value pairs, else None."""
    out, end = {}, 0
    for m in _ATTR.finditer(cell):
        if cell[end:m.start()].strip(' \t,'):         # a comma between two attributes is fine
            return None
        more = _ATTR.search(cell, m.end())
        out[m.group(1)] = _unquote(m.group(2).rstrip(',') if more else m.group(2))
        end = m.end()
    return out if out and not cell[end:].strip() else None


def _quoted(cell):
    """The cell or line with quotes round every value that has a space: the form that is read as meant."""
    out = []
    for part in re.split(r'\s+(?=[A-Za-z][\w-]*=)', cell.strip()):
        key, eq, v = part.partition('=')
        v = v.strip().strip('"\'')
        out.append('%s="%s"' % (key, v.replace('"', '\\"')) if eq and (re.search(r'\s', v) or not v) else part)
    return ' '.join(out)


def _cells(text):
    """Split on | but not on \\| and not inside `code` or a quoted value."""
    out, cur, code, quote, i = [], '', False, False, 0
    while i < len(text):
        c = text[i]
        if c == '\\' and i + 1 < len(text) and text[i + 1] == '|':
            cur += '|'
            i += 2
            continue
        if c == '`' and not quote:
            code = not code
        elif c == '"' and not code and (quote or cur.endswith('=')):
            quote = not quote
        if c == '|' and not code and not quote:
            out.append(cur.strip())
            cur = ''
        else:
            cur += c
        i += 1
    if code or quote:                       # an unclosed mark is plain text, so split again without it
        return [p.replace('\0', '|').strip() for p in text.replace('\\|', '\0').split('|')]
    return out + [cur.strip()]


def _item(text, line):
    cells, attrs = _cells(text), {}
    while len(cells) > 1:
        found = _attrs(cells[-1])
        if found is None:
            break
        attrs = dict(found, **attrs)
        cells.pop()
    item = {'text': cells[0], 'detail': cells[1] if len(cells) > 1 else '', 'more': cells[2:],
            'attrs': attrs, 'kids': [], 'line': line}
    if any(re.match(r'[A-Za-z][\w-]*=', c) for c in cells[1:]):
        item['raw'] = text               # a cell that looks like an attribute: validate() may quote the line
    return item


_TAIL = re.compile(r'^(.*\S)\s+((?:[a-z][\w-]*=(?:"[^"]*"|[^\s"`]+)\s*)+)$', re.S)


def pairs(cell, keys=None):
    """{key: value} when the cell is nothing but keys with their values, else None. A value may hold spaces
    without quotes: `note=Paid by card tone=good`. keys: the ones that are known (None: any word)."""
    found = _attrs(cell)
    if found is None and '"' not in cell and (keys is None or keys):
        known = r'[A-Za-z][\w-]*' if keys is None else '|'.join(map(re.escape, keys))
        parts = [p.partition('=') for p in re.split(r',?\s+(?=(?:%s)=)' % known, cell.strip())]
        found = {k: v.strip() for k, eq, v in parts if eq and re.match(r'[A-Za-z][\w-]*$', k)}
        if len(found) != len(parts):
            return None
    return found if found and (keys is None or all(k in keys for k in found)) else None


def loose_attrs(item, keys):
    """Read attributes that do not stand in the strict place, when every key is known: before the words
    (`| value=40 | of people`), a value with spaces (`| note=Paid by card`), or behind a note without
    the | (`a note tone=good`). Not for kinds whose cells take their own attributes, such as tables."""
    for kid in item['kids']:
        loose_attrs(kid, keys)
    cells, found = [item['text']], {}
    for cell in [item['detail']] + item['more']:
        got = pairs(cell, keys)
        if got:
            found.update(got)
        else:
            cells.append(cell)
    k = max([n for n, c in enumerate(cells) if c] or [0])
    m = _TAIL.match(cells[k])
    tail = _attrs(m.group(2)) if m else None
    if tail and all(key in keys for key in tail):
        cells[k] = m.group(1)
        found.update(tail)
    if found:
        item['text'], item['detail'], item['more'] = cells[0], ''.join(cells[1:2]), cells[2:]
        item['attrs'] = dict(found, **item['attrs'])


def _value(v):
    v = (v or '').strip()
    return _unquote(v) if len(v) > 1 and v[0] == v[-1] == '"' else v


def parse(text):
    """-> {'meta': {...}, 'blocks': [{title, kind, opts, items, plus, notes, text, code, images, line}]}"""
    lines = text.lstrip('\ufeff').replace('\r\n', '\n').replace('\r', '\n').split('\n')
    meta, blocks, i = {}, [], 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i < len(lines) and lines[i].strip() == '---':
        start, i = i, i + 1
        while i < len(lines) and lines[i].strip() != '---':
            if lines[i].strip() and not lines[i].lstrip().startswith('#'):
                m = _KEY.match(lines[i].strip())
                if not m:
                    raise OutlineError('line %d: inside the --- header every line is "key: value"' % (i + 1))
                meta[m.group(1)] = _value(m.group(2))
            i += 1
        if i == len(lines):
            raise OutlineError('line %d: the --- header is never closed' % (start + 1))
        i += 1
    block, last, notes_open, comment = None, [], False, False
    while i < len(lines):
        raw, n = lines[i], i + 1
        line = raw.strip()
        i += 1
        if comment:
            comment = '-->' not in line
            continue
        if line.startswith('<!--'):
            comment = '-->' not in line
            continue
        if not line:
            notes_open = False
            continue
        if re.match(r'^#\s+\S', raw):
            block = {'title': line[1:].strip(), 'kind': '', 'opts': {}, 'items': [], 'plus': [], 'notes': '',
                     'text': [], 'code': [], 'images': [], 'line': n}
            blocks.append(block)
            last, notes_open = [], False
            continue
        if block is None:
            m = _KEY.match(line)
            if m:
                meta[m.group(1)] = _value(m.group(2))
                continue
            raise OutlineError('line %d: text before the first "# Title" line: %s' % (n, line[:60]))
        fence = _FENCE.match(raw)
        if fence:
            body, start = [], n
            while i < len(lines) and not re.match(r'^\s*%s+\s*$' % re.escape(fence.group(1)[0] * len(fence.group(1))), lines[i]):
                body.append(lines[i])
                i += 1
            if i == len(lines):
                raise OutlineError('line %d: the ``` block is never closed' % start)
            i += 1
            block['code'].append({'lang': fence.group(2), 'text': '\n'.join(body), 'after': fence.group(3).strip(), 'line': start})
            last = []
            continue
        if line.startswith('>'):
            piece = line[1:].strip()
            block['notes'] += (' ' if notes_open else '\n' if block['notes'] else '') + piece
            notes_open = True
            continue
        notes_open = False
        m = _ITEM.match(raw)
        if m:
            depth, item = len(m.group(1).expandtabs(4)), _item(m.group(3), n)
            while last and last[-1][0] >= depth:
                last.pop()
            if last:
                last[-1][1]['kids'].append(item)
            else:
                block['items' if m.group(2) == '-' else 'plus'].append(item)
            last.append((depth, item))
            continue
        if line.startswith('@'):
            name, _, rest = line[1:].partition(' ')
            if block['kind']:
                raise OutlineError('line %d: this block already is @%s. Start a new block with "# Title"' % (n, block['kind']))
            block['kind'] = name.strip().lower()
            if rest.strip():
                found = pairs(rest.strip())
                if found is None:
                    raise OutlineError('line %d: after @%s only key=value pairs. Write: @%s %s' % (
                        n, name, name, _quoted(rest) if re.match(r'\s*[A-Za-z][\w-]*=', rest) else 'key=value'))
                block['opts'].update(found)
            continue
        m = _IMAGE.match(line)
        if m:
            block['images'].append({'alt': m.group(1), 'src': m.group(2), 'after': m.group(3).strip(), 'line': n})
            continue
        m = _KEY.match(line)
        if m:
            block['opts'][m.group(1)] = _value(m.group(2))
            last = []
            continue
        block['text'].append(line)
    return {'meta': meta, 'blocks': blocks}


# ------------------------------------------------------------------ checking against a catalog
#
# A catalog is a dict that one engine ships as JSON. It is the only place where a kind of block
# is described, so the check, the reference page and the engine cannot drift apart.
#
#   {"meta":  {"title": "the name of the deck", ...},
#    "all":   {"opts": {"tag": "small label above the title"}, "attrs": {"tone": "good, bad, ..."}},
#    "kinds": {"loop": {"use": "a cost or habit that repeats",
#                       "items": [3, 6, "one step of the circle"],
#                       "plus":  [0, 0, ""],
#                       "opts":  {"number": "big number on the right"},
#                       "attrs": {"icon": "a name from the icon list"},
#                       "need":  ["number"],
#                       "example": "- Question\n- Meeting\nnumber: 3 hours"}}}
#
# Nothing that is written may vanish, so a kind also says what else it draws: "draws" (text, image, code;
# "all" holds the default), "kids" for indented lines, "rest" when every further field is drawn too. The
# pattern of its items says how many fields are seen: "step | detail" is two, "cell" in it is any number.

def _near(word, options):
    hit = difflib.get_close_matches(word, list(options), 1, 0.6)
    return ' Did you mean "%s"?' % hit[0] if hit else ''


def meant(word, kinds):
    """The kind behind a name that is not one: another word for it ("also" in the catalog), else a near spelling."""
    low = word.lower().replace('_', '-')
    hit = [k for k, spec in kinds.items() if low in spec.get('also', ())] or difflib.get_close_matches(low, list(kinds), 1, 0.6)
    return hit[0] if hit else ''


def _allowed(spec, common, field):
    return dict(common.get(field) or {}, **(spec.get(field) or {}))


def _unseen(kind, spec, kinds, common, b, where):
    """What stands in the text and would not be in the result."""
    out = []
    for field, mark in (('items', '-'), ('plus', '+')):
        what = (list(spec.get(field) or [0, 0, '']) + [''])[2]
        room = 0 if spec.get('rest') or 'cell' in what else max(2, sum('=' not in part for part in what.split('|')))
        for item in b[field]:
            if item['kids'] and not spec.get('kids'):
                out.append('line %d: @%s does not show indented lines. Put the words in the line above, after " | ", or give them a "%s" line'
                           % (item['kids'][0]['line'], kind, mark))
            for it in _walk(item) if spec.get('kids') else [item]:
                lost = [c for c in ([it['text'], it['detail']] + it['more'])[room:] if c]
                if room and lost:
                    out.append('line %d: @%s shows %d fields, "%s" would not be seen. Join it to the field before it, or cut it'
                               % (it['line'], kind, room, lost[0][:60]))
    draws = spec.get('draws', common.get('draws') or [])
    place = 'a "- " line' if (spec.get('items') or [0, 0])[1] else 'a line of its own' if 'text' in draws else 'the # title'
    for part, name in [(i, 'the picture') for i in b['images']] + [(c, 'the ``` that opens the block') for c in b['code']]:
        if part['after']:
            out.append('line %d: "%s" behind %s would not be seen. Put it in %s, or cut it' % (
                part['line'], part['after'][:60], name, place))
    for field, name in (('images', 'image'), ('code', 'code'), ('text', 'text')):
        if not b[field] or name in draws or name in (spec.get('need') or []):
            continue
        does = [k for k, s in kinds.items() if name in (s.get('draws') or []) + (s.get('need') or [])]
        if name == 'text':
            out.append('%s: @%s does not show the plain line "%s": make it a "- " line or a "> " note' % (where, kind, b['text'][0][:60]))
        else:
            out.append('line %d: @%s does not show %s. These do: %s' % (
                b[field][0]['line'], kind, 'a picture' if name == 'image' else 'a ``` block', ', '.join('@' + k for k in does)))
    return out


def validate(doc, catalog, default_kind=None, noun='slide'):
    """Problems as short lines with the line number. An empty list means it can be built."""
    out, kinds, common = [], catalog['kinds'], catalog.get('all') or {}
    if not doc['blocks']:
        return ['nothing to build: write one "# Title" line per %s' % noun]
    for k in doc['meta']:
        if k not in catalog.get('meta', {}):
            out.append('header: unknown key "%s".%s' % (k, _near(k, catalog.get('meta', {}))))
    for n, b in enumerate(doc['blocks'], 1):
        where = '%s %d (line %d)' % (noun, n, b['line'])
        kind = b['kind'] or default_kind
        if not kind:
            out.append('%s: no @kind line. Pick one from the reference' % where)
            continue
        if kind not in kinds:
            other = meant(kind, kinds)
            out.append('%s: there is no @%s.%s' % (where, kind, ' Did you mean "%s"?' % other if other else ' Known: ' + ', '.join(sorted(kinds))))
            continue
        spec = kinds[kind]
        opts, attrs = _allowed(spec, common, 'opts'), _allowed(spec, common, 'attrs')
        for k in b['opts']:
            if k not in opts:
                out.append('%s: @%s has no option "%s".%s' % (where, kind, k, _near(k, opts) or ' Known: ' + ', '.join(sorted(opts))))
        for field, mark in (('items', '-'), ('plus', '+')):
            lo, hi, what = (list(spec.get(field) or [0, 0, '']) + [''])[:3]
            have = len(b[field])
            if have and not hi:
                out.append('%s: @%s takes no "%s" lines' % (where, kind, mark))
            elif have < lo or (hi and have > hi):
                out.append('%s: @%s wants %s "%s" lines (%s), it has %d' % (
                    where, kind, lo if lo == hi else '%d to %d' % (lo, hi), mark, what, have))
            for item in b[field]:
                for it in _walk(item):
                    for cell in [it['detail']] + it['more']:
                        m = re.match(r'([A-Za-z][\w-]*)=', cell)
                        if m and (m.group(1) in attrs or difflib.get_close_matches(m.group(1), list(attrs), 1, .6)):
                            fixed, why = _quoted(cell), 'a value with a space needs quotes'
                            if m.group(1) not in attrs:
                                why = 'there is no "%s="' % m.group(1)
                                fixed = difflib.get_close_matches(m.group(1), list(attrs), 1, .6)[0] + fixed[len(m.group(1)):]
                            elif cell.count('"') % 2:
                                why = 'the quote is never closed'
                            out.append('line %d: "%s" is read as plain text: %s. Write: %s %s' % (
                                it['line'], cell, why, mark, it['raw'].replace(cell, fixed)))
                    for k in it['attrs']:
                        if k not in attrs:
                            out.append('line %d: @%s items have no "%s=".%s' % (
                                it['line'], kind, k, _near(k, attrs) or ' Known: ' + ', '.join(sorted(attrs))))
        out += _unseen(kind, spec, kinds, common, b, where)
        for k in spec.get('need') or []:
            if k in ('image', 'code', 'text'):
                if not b[{'image': 'images', 'code': 'code', 'text': 'text'}[k]]:
                    out.append('%s: @%s needs %s' % (where, kind, {
                        'image': 'an image line ![what it shows](file.png)', 'code': 'a ``` block',
                        'text': 'a line of text'}[k]))
            elif not b['opts'].get(k):
                out.append('%s: @%s needs "%s: ..." (%s)' % (where, kind, k, opts.get(k, '')))
    return out


def _walk(item):
    yield item
    for kid in item['kids']:
        yield from _walk(kid)


def reference(catalog, only=None):
    """The catalog as a short markdown page for the agent. Written by the build, never by hand."""
    common, out = catalog.get('all') or {}, []
    if catalog.get('meta'):
        out.append('**Header keys:** ' + '. '.join('`%s` %s' % kv for kv in catalog['meta'].items()) + '.')
    if common.get('opts'):
        out.append('**Every block:** ' + '. '.join('`%s:` %s' % kv for kv in common['opts'].items()) + '.')
    if common.get('attrs'):
        out.append('**Every item:** ' + '. '.join('`%s=` %s' % kv for kv in common['attrs'].items()) + '.')
    for name, spec in catalog['kinds'].items():
        if only and name not in only:
            continue
        parts = []
        for field, mark in (('items', '-'), ('plus', '+')):
            lo, hi, what = (list(spec.get(field) or [0, 0, '']) + [''])[:3]
            if hi:
                parts.append('`%s` %s %s' % (mark, lo if lo == hi else '%d to %d' % (lo, hi), what))
        need = spec.get('need') or []
        for k in need:
            if k in ('image', 'code', 'text'):
                parts.append({'image': '`![alt](file)`', 'code': '``` block', 'text': 'a line of text'}[k])
        if 'text' in (spec.get('draws') or []) and 'text' not in need:
            parts.append('a plain line is the text under the title')
        parts += ['`%s:` %s%s' % (k, v, ' (required)' if k in need else '') for k, v in (spec.get('opts') or {}).items()]
        parts += ['`%s=` %s' % kv for kv in (spec.get('attrs') or {}).items()]
        out.append('### @%s\n%s. %s.' % (name, spec['use'], '. '.join(parts)))
        if spec.get('example'):
            fence = '~~~' if '```' in spec['example'] else '```'
            out.append('%s\n%s\n%s' % (fence, spec['example'], fence))
    return '\n\n'.join(out) + '\n'
