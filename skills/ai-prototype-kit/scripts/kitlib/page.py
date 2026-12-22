# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""type: page. Reads the text, returns one self-contained HTML document.

parse(text) -> doc, or PageError with a list of {'line', 'msg'}.
render(doc, text, base_dir, style) -> (html, problems).
Every element that comes from the text carries data-line, so the browser check can name the line.
"""
import base64
import json
import mimetypes
import re
from html import escape as _escape
from pathlib import Path

import outline

from . import ASSETS, tone_word
from .render import no_icon
from .words import words_for

RTL = ('ar', 'he', 'fa', 'ur')
STARTER = re.compile(r'\[\[(.+?)\]\]', re.S)
_REMOTE = re.compile(r'^\s*(?:https?:)?//', re.I)
_COLOUR = re.compile(r'^(#[0-9a-fA-F]{3,8}|(?:rgb|hsl|oklch|oklab|lab|lch)\([0-9a-zA-Z.,%/ +-]+\)|[a-zA-Z]+)$')
_NUM = re.compile(r'[-+]?\d[\d,]*(?:\.\d+)?|[-+]?\.\d+')
QUIET = ('hero', 'quote', 'callout', 'cta', 'sources', 'html')    # not in the contents unless "nav:"


class PageError(Exception):
    def __init__(self, problems):
        super().__init__(problems[0]['msg'])
        self.problems = problems


def catalog():
    return json.loads((ASSETS / 'page.json').read_text(encoding='utf-8'))


def esc(s):
    return _escape(str(s), quote=True)


def bad(line, msg):
    return {'line': line, 'msg': msg}


# ------------------------------------------------------------------ reading

OWN_CELLS = ('table', 'compare', 'text', 'code', 'html')      # a cell may end with its own tone=
TONES = ('good', 'warn', 'bad', 'accent', 'planned', 'mute')
CALLOUTS = ('note', 'risk', 'good')


def _tones(b):
    """Every tone= gets the word of this page, or a problem: a colour that is not known would just be missing."""
    for i in [k for top in b['items'] + b.get('plus', []) for k in outline._walk(top)]:
        word = i['attrs'].get('tone')
        if word:
            i['attrs']['tone'] = tone_word(word, TONES) or ''
            if not i['attrs']['tone']:
                yield bad(i['line'], unknown_tone(word, TONES))
    word = b['opts'].get('tone')
    if word and b['kind'] == 'callout':
        b['opts']['tone'] = tone_word(word, CALLOUTS) or ('risk' if tone_word(word, ('bad',)) else '')
        if not b['opts']['tone']:
            yield bad(b['line'], unknown_tone(word, CALLOUTS))


def unknown_tone(word, known):
    return 'tone="%s" is not known.%s Use: %s' % (word, outline._near(word, known), ', '.join(known))


def _icons(b):
    for i in b['items'] + b.get('plus', []):
        missing = no_icon(i['attrs'].get('icon'))
        if missing:
            yield bad(i['line'], missing)


def parse(text):
    try:
        doc = outline.parse(text)
    except outline.OutlineError as e:
        m = re.match(r'line (\d+): (.*)', str(e), re.S)
        raise PageError([bad(int(m.group(1)), m.group(2)) if m else bad(0, str(e))])
    cat = catalog()
    lines = text.lstrip('\ufeff').replace('\r\n', '\n').replace('\r', '\n').split('\n')
    blocks = doc['blocks']
    for i, b in enumerate(blocks):
        end = blocks[i + 1]['line'] - 1 if i + 1 < len(blocks) else len(lines)
        b['kind'] = b['kind'] or 'text'
        head, _, detail = b['title'].partition(' | ')
        b['head'], b['detail'] = head.strip(), detail.strip()
        if b['kind'] == 'text':
            _markdown_block(b, lines[b['line']:end], cat)
        if b['kind'] == 'plan':                 # a task may stand indented under its group
            b['items'] = [dict(k, kids=[]) for i in b['items'] for k in outline._walk(i)]
        if b['kind'] not in OWN_CELLS:
            keys = {'tone', 'icon', 'source', *(cat['kinds'].get(b['kind'], {}).get('attrs') or {})}
            for item in b['items'] + b.get('plus', []):
                outline.loose_attrs(item, keys)
    problems = []
    for p in outline.validate(doc, cat, 'text', 'section'):
        m = re.match(r'(?:section \d+ \(line (\d+)\)|line (\d+)): (.*)', p, re.S)
        problems.append(bad(int(m.group(1) or m.group(2)), m.group(3)) if m else bad(0, p))
    for b in blocks:
        problems += _values(b)
        problems += _icons(b)
        problems += _tones(b)
        if b['notes'].strip() and b['kind'] != 'text':
            n = next(k for k, row in enumerate(lines[b['line']:], b['line'] + 1) if row.strip().startswith('>'))
            problems.append(bad(n, 'a page has no speaker notes, so this "> " line would not be seen. Use @quote or @callout, or cut it'))
    if problems:
        raise PageError(problems)
    return doc


def _markdown_block(b, raw, cat):
    """A text block is markdown, so it is read from the source lines, not from the outline parts."""
    keys = set(cat['all']['opts'])
    opts, start = {}, 0
    for start, line in enumerate(raw):
        s = line.strip()
        m = re.match(r'([a-z]+):\s*(.*)$', s)
        if m and m.group(1) in keys:
            opts[m.group(1)] = m.group(2).strip('"')
        elif s and not re.match(r'@text\b', s):
            break
    else:
        start = len(raw)
    md = [(b['line'] + 1 + start + k, row) for k, row in enumerate(raw[start:]) if not re.match(r'@text\s*$', row.strip())]
    b.update(md=md, opts=opts, items=[], plus=[], text=[], code=[], images=[])


def number(value):
    """The number in "$1,800" or "25 min". None when there is none."""
    if STARTER.search(value or ''):
        return None
    m = _NUM.search(value or '')
    return float(m.group(0).replace(',', '')) if m else None


def _values(b):
    """Problems a catalog cannot see: numbers, column counts, periods."""
    out, kind = [], b['kind']

    def want(value, line, what):
        if STARTER.search(value):
            return
        n = number(value)
        if n is None:
            out.append(bad(line, '%s needs a number, got "%s"' % (what, value)))
        elif n < 0:
            out.append(bad(line, 'charts start at zero, so %s cannot be negative: "%s"' % (what, value)))

    if kind in ('bars', 'share'):
        for it in b['items']:
            want(it['detail'], it['line'], '"- %s | value"' % it['text'])
    if kind == 'code' and b['opts'].get('lines') and b['code']:
        count = max(len(c['text'].split('\n')) for c in b['code'])
        for part in b['opts']['lines'].split(','):
            m = re.match(r'\s*(\d+)(?:\s*-\s*(\d+))?\s*$', part)
            if not m or not 1 <= int(m.group(1)) <= int(m.group(2) or m.group(1)) <= count:
                out.append(bad(b['line'], 'lines: "%s" is not a line or range inside 1-%d, like 2-4' % (part.strip(), count)))
    if kind == 'lines':
        n = len(cells(b['opts'].get('x', '')))
        for it in b['items']:
            values = it['detail'].split()
            if not STARTER.search(it['detail']):
                for v in values:
                    want(v, it['line'], 'a point of "%s"' % it['text'])
                if n and len(values) != n:
                    out.append(bad(it['line'], '"%s" has %d numbers and "x:" has %d places' % (it['text'], len(values), n)))
    if kind == 'stats':
        for it in b['items']:
            if not it['attrs'].get('to'):
                out.append(bad(it['line'], 'a stats row needs to=: "- %s | detail | to=6"' % it['text']))
    if kind == 'plan':
        from . import plan
        out += plan.problems(b)
    if kind == 'board':
        cols = cells(b['opts'].get('columns', ''))
        for it in b['items']:
            if cols and not STARTER.search(it['detail']) and it['detail'].lower() not in [c.lower() for c in cols]:
                out.append(bad(it['line'], '"%s" is not a column. Write "- title | column | detail" with: %s' % (
                    it['detail'], ' | '.join(cols))))
    for key, on in (('pick', 'table'), ('mark', 'lines'), ('mark', 'bars')):
        value, names = b['opts'].get(key, '').strip(), [i['text'] for i in b['items']]
        if on == kind and value and value.lower() not in [n.strip().lower() for n in names]:
            out.append(bad(b['line'], '"%s: %s" is not the name of a line.%s' % (key, value, outline._near(value, names) or ' Names: ' + ' | '.join(names[:12]))))
    if kind in ('table', 'compare'):
        cols = cells(b['opts'].get('columns', ''))
        need = len(cols) + (1 if kind == 'compare' else 0)
        widths = cells(b['opts'].get('widths', ''))
        if widths and (len(widths) != need or any(number(g) is None for g in widths)):
            out.append(bad(b['line'], '"widths:" needs %d numbers split by |' % need))
        for key in cells(b['opts'].get('status', '')):
            if key.lower() not in [c.lower() for c in cols]:
                out.append(bad(b['line'], '"status: %s" is not one of the columns' % key))
        for it in b['items']:
            got = len(row_cells(it))
            if cols and got != need:
                out.append(bad(it['line'], 'this row has %d cells and needs %d' % (got, need)))
    return out


def cells(value):
    return [c.strip() for c in value.split('|')] if value.strip() else []


def row_cells(item):
    out = [item['text']]
    if item['detail'] or item['more']:
        out += [item['detail']] + item['more']
    return out


def period(value, over):
    """(first, last) as positions from 0, or None."""
    names = [o.lower() for o in over]

    def one(s):
        s = s.strip().lower()
        if s in names:
            return names.index(s)
        return int(s) - 1 if s.isdigit() and 0 < int(s) <= len(over) else None

    if one(value) is not None:
        return (one(value),) * 2
    for m in re.finditer(r'\s*(?:\.\.|\u2013|-|\bto\b)\s*', value):        # 1-3, Week 1..Week 3, March to May
        first, last = one(value[:m.start()]), one(value[m.end():])
        if first is not None and last is not None and first <= last:
            return first, last
    return None


def slug(text, used):
    s = re.sub(r'[^\w]+', '-', text.lower()).strip('-')[:48].strip('-') or 'section'
    out, n = s, 1
    while out in used:
        n += 1
        out = '%s-%d' % (s, n)
    used.add(out)
    return out


# ------------------------------------------------------------------ words and markdown

class Ctx:
    def __init__(self, base):
        self.base, self.problems, self.line, self.slugs = Path(base), [], 0, set()
        self.lang, self.w = 'en', words_for('en')[0]

    def problem(self, msg, line=None):
        self.problems.append(bad(line or self.line, msg))

    def link(self, url):
        url = url.strip()
        if re.match(r'(?i)^\s*(javascript|data|vbscript):', url):
            self.problem('a link cannot run code: %s' % url[:40])
            return '#'
        return url

    def image(self, src, alt, line=None):
        if not alt.strip():
            self.problem('this image has no alt text. Write ![what it shows](%s)' % src, line)
        if _REMOTE.match(src):
            self.problem('the image %s loads from the network. Save the file next to the text and name it' % src, line)
            return '<span class="p-missing">%s</span>' % esc(alt or src)
        data = src
        if not src.startswith('data:image/'):
            path = self.base / src
            if not path.is_file():
                self.problem('no such image file: %s. Put it next to the text file' % src, line)
                return '<span class="p-missing">%s</span>' % esc(alt or src)
            mime = mimetypes.guess_type(path.name)[0] or 'application/octet-stream'
            data = 'data:%s;base64,%s' % (mime, base64.b64encode(path.read_bytes()).decode('ascii'))
        return '<img src="%s" alt="%s">' % (esc(data), esc(alt))


_INLINE = re.compile(
    r'(?P<code>`[^`]+`)|(?P<img>!\[(?P<alt>[^\]]*)\]\((?P<src>[^)\s]+)\))|'
    r'(?P<starter>\[\[.+?\]\])|(?P<note>\[\^(?P<ref>[\w-]+)\])|'
    r'(?P<link>\[(?P<label>(?:[^\[\]]|\[[^\]]*\])+)\]\((?P<url>[^)\s]+)\))|'
    r'(?P<auto>https?://[^\s<>()]+[^\s<>().,;:!?])')


def inline(ctx, s):
    """Markdown inside one line: code, images, links, footnotes, bold, italic."""
    out, end = [], 0
    for m in _INLINE.finditer(s):
        out.append(_emph(esc(s[end:m.start()])))
        end = m.end()
        if m.group('code'):
            out.append('<code>%s</code>' % esc(m.group('code')[1:-1]))
        elif m.group('img'):
            out.append(ctx.image(m.group('src'), m.group('alt')))
        elif m.group('starter'):
            out.append('<mark class="p-starter">%s</mark>' % esc(m.group('starter')[2:-2]))
        elif m.group('note'):
            r = esc(m.group('ref'))
            out.append('<sup class="p-fn"><a href="#src-%s" aria-label="source %s">%s</a></sup>' % (r, r, r))
        elif m.group('link'):
            out.append('<a href="%s">%s</a>' % (esc(ctx.link(m.group('url'))), inline(ctx, m.group('label'))))
        else:
            out.append('<a href="%s">%s</a>' % (esc(m.group('auto')), esc(m.group('auto'))))
    out.append(_emph(esc(s[end:])))
    return ''.join(out)


def _emph(s):
    s = re.sub(r'\*\*(?=\S)(.+?)(?<=\S)\*\*', r'<strong>\1</strong>', s)
    return re.sub(r'(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])', r'<em>\1</em>', s)


_LIST = re.compile(r'^(\s*)([-*+]|\d+[.)])\s+(.*)$')


def _split_row(line):
    cut = line.strip().replace('\\|', '\0').strip('|')
    return [c.strip().replace('\0', '|') for c in cut.split('|')]


def markdown(ctx, rows):
    """rows: (line number, text). "##" starts at h3, because the block title is the h2."""
    out, i, n = [], 0, len(rows)

    def special(s):
        return re.match(r'\s*(#{2,}\s|```|~~~|>|\||-{3,}\s*$|<!--)', s) or _LIST.match(s)

    while i < n:
        ln, raw = rows[i]
        s = raw.strip()
        ctx.line = ln
        if not s:
            i += 1
        elif s.startswith('<!--'):
            while i < n and '-->' not in rows[i][1]:
                i += 1
            i += 1
        elif s.startswith(('```', '~~~')):
            body = []
            i += 1
            while i < n and not rows[i][1].strip().startswith(s[:3]):
                body.append(rows[i][1])
                i += 1
            i += 1
            out.append(codebox('\n'.join(body), s[3:].strip(), ln))
        elif re.match(r'#{2,}\s', s):
            marks, title = s.split(None, 1)
            level = min(len(marks) + 1, 6)
            if len(marks) == 3 and title.startswith('> '):
                body, fence = [], False
                i += 1
                while i < n and (fence or not re.match(r'\s*#{2,3}\s', rows[i][1])):
                    fence ^= rows[i][1].strip().startswith(('```', '~~~'))
                    body.append(rows[i])
                    i += 1
                out.append('<details class="p-more" id="%s" data-line="%d"><summary>%s</summary><div class="p-md">%s</div></details>' % (
                    slug(title[2:], ctx.slugs), ln, inline(ctx, title[2:]), markdown(ctx, body)))
                continue
            out.append('<h%d id="%s" data-line="%d">%s</h%d>' % (level, slug(title, ctx.slugs), ln, inline(ctx, title), level))
            i += 1
        elif re.match(r'-{3,}$', s):
            out.append('<hr>')
            i += 1
        elif s.startswith('>'):
            body = []
            while i < n and rows[i][1].strip().startswith('>'):
                body.append((rows[i][0], re.sub(r'^\s*>\s?', '', rows[i][1])))
                i += 1
            out.append('<blockquote>%s</blockquote>' % markdown(ctx, body))
        elif s.startswith('|') and i + 1 < n and re.match(r'\s*\|?[\s:|-]+\|[\s:|-]*$', rows[i + 1][1]):
            head, body = _split_row(s), []
            i += 2
            while i < n and rows[i][1].strip().startswith('|'):
                body.append(_split_row(rows[i][1]))
                i += 1
            out.append('<div class="p-scroll p-panel"><table data-line="%d"><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (
                ln, ''.join('<th>%s</th>' % inline(ctx, c) for c in head),
                ''.join('<tr>%s</tr>' % ''.join('<td>%s</td>' % inline(ctx, c) for c in r) for r in body)))
        elif _LIST.match(raw):
            group = []
            while i < n:
                m = _LIST.match(rows[i][1])
                if m:
                    group.append([len(m.group(1).expandtabs(4)), m.group(2)[0].isdigit(), m.group(3), rows[i][0]])
                elif group and rows[i][1].strip() and rows[i][1].startswith((' ', '\t')):
                    group[-1][2] += ' ' + rows[i][1].strip()
                else:
                    break
                i += 1
            start = 0
            while start < len(group):
                piece, start = _list(ctx, group, start)
                out.append(piece)
        else:
            body = [s]
            i += 1
            while i < n and rows[i][1].strip() and not special(rows[i][1]):
                body.append(rows[i][1].strip())
                i += 1
            out.append('<p data-line="%d">%s</p>' % (ln, inline(ctx, ' '.join(body))))
    return ''.join(out)


def _list(ctx, rows, i):
    depth, tag = rows[i][0], 'ol' if rows[i][1] else 'ul'
    out = []
    while i < len(rows) and rows[i][0] >= depth:
        if rows[i][0] > depth and out:
            child, i = _list(ctx, rows, i)
            out[-1] = out[-1][:-5] + child + '</li>'
            continue
        ctx.line = rows[i][3]
        out.append('<li data-line="%d">%s</li>' % (rows[i][3], inline(ctx, rows[i][2])))
        i += 1
    return '<%s>%s</%s>' % (tag, ''.join(out), tag), i


def codebox(text, lang, line, mark=''):
    wanted = set()
    for part in mark.split(','):
        a, _, z = part.strip().partition('-')
        if a.isdigit():
            wanted.update(range(int(a), int(z if z.isdigit() else a) + 1))
    body = ''.join('<span class="p-ln%s">%s\n</span>' % (' on' if k in wanted else '', esc(t))
                   for k, t in enumerate(text.split('\n'), 1))
    return '<figure class="p-code" dir="ltr" data-line="%d">%s<pre tabindex="0"><code>%s</code></pre></figure>' % (
        line, '<figcaption>%s</figcaption>' % esc(lang) if lang else '', body)


# ------------------------------------------------------------------ the whole page

def render(doc, text, base='.', style=None):
    from . import blocks
    ctx = Ctx(base)
    meta = doc['meta']
    lang = meta.get('lang') or 'en'
    direction = meta.get('dir') or ('rtl' if lang.split('-')[0] in RTL else 'ltr')
    anchors = [slug(b['opts'].get('id') or b['opts'].get('nav') or STARTER.sub(r'\1', b['head']), ctx.slugs)
               for b in doc['blocks']]
    ctx.lang = lang.split('-')[0].lower()
    ctx.w, wrong = words_for(lang, meta.get('words'))
    for w in wrong:
        ctx.problem('"words: %s" is not understood. Write name=word, names: %s' % (w[:30], ', '.join(ctx.w)), 1)
    parts, contents = [], []
    for b, anchor in zip(doc['blocks'], anchors):
        ctx.line = b['line']
        kind = b['kind']
        body = blocks.KINDS[kind](ctx, b)
        if kind == 'hero':
            parts.append('<header class="p-hero" id="%s" data-line="%d">%s</header>' % (anchor, b['line'], body))
            continue
        label = b['opts'].get('nav') or STARTER.sub(r'\1', b['head'])
        if b['opts'].get('nav') or kind not in QUIET:
            contents.append((anchor, label))
        parts.append(blocks.section(ctx, b, anchor, body, label))
    title = STARTER.sub(r'\1', meta.get('title') or (doc['blocks'][0]['head'] if doc['blocks'] else 'Page'))
    toc = ''
    if len(contents) > 4 and str(meta.get('toc', '')).lower() != 'off':
        toc = '<nav class="p-toc%s" aria-label="%s"><p>%s</p><ol>%s</ol></nav>' % (
            ' dense' if len(contents) > 14 else '', esc(ctx.w['contents']), esc(ctx.w['contents']),
            ''.join('<li><a href="#%s">%s</a></li>' % (a, esc(t)) for a, t in contents))
        parts.insert(1 if doc['blocks'][0]['kind'] == 'hero' else 0, toc)
    css = (ASSETS / 'page.css').read_text(encoding='utf-8') + _theme(ctx, meta, style or meta.get('style'))
    theme = meta.get('theme', 'auto')
    foot = ' · '.join(esc(x) for x in (meta.get('author'), meta.get('date')) if x)
    page = (
        '<!doctype html>\n<html lang="%s" dir="%s"%s>\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '<meta name="generator" content="ai-prototype-kit">\n<title>%s</title>\n<style>\n%s</style>\n</head>\n<body>\n'
        '<div class="p-top"><span>%s</span><button type="button" class="p-theme" hidden aria-label="%s">%s</button></div>\n'
        '<main class="p-page%s">\n%s\n%s</main>\n'
        '<script type="text/plain" id="kit-source">%s</script>\n<script>\n%s</script>\n</body>\n</html>\n') % (
        esc(lang), esc(direction), ' data-theme="%s"' % theme if theme in ('light', 'dark') else '',
        esc(title), css, esc(meta.get('brand') or title), esc(ctx.w['theme']), blocks.icon('moon'),
        ' has-toc' if toc else '', '\n'.join(parts),
        '<footer class="p-foot">%s</footer>\n' % foot if foot else '',
        base64.b64encode(text.encode('utf-8')).decode('ascii'),
        (ASSETS / 'page.js').read_text(encoding='utf-8'))
    return page, ctx.problems


def _opaque(tokens):
    """See-through panels of a style, laid over its background. A page stacks panels, and every layer would wash out the text."""
    bg = re.search(r'--bg:\s*#([0-9a-fA-F]{6})\b', tokens)
    if not bg:
        return tokens
    under = [int(bg.group(1)[i:i + 2], 16) for i in (0, 2, 4)]

    def flat(m):
        *top, a = [float(x) for x in m.group(2).split(',')]
        return m.group(1) + '#' + ''.join('%02x' % round(t * a + u * (1 - a)) for t, u in zip(top, under))
    return re.sub(r'(--(?:surface|soft):\s*)rgba\(([\d\s,.]+)\)', flat, tokens)


def _theme(ctx, meta, style):
    """Tokens of a style and of "accent:". A page uses only the colours and fonts of a style."""
    out, accent = '', meta.get('accent')
    if style:
        path = ASSETS / 'styles' / ('%s.css' % style)
        if not re.match(r'^[\w-]+$', style) or not path.is_file():
            have = sorted(p.stem for p in (ASSETS / 'styles').glob('*.css'))
            ctx.problem('style "%s" is not built yet. Use: %s, or leave "style:" out' % (style, ', '.join(have)), 1)
        else:
            m = re.search(r':root\{([^}]*)\}', path.read_text(encoding='utf-8'))
            if m:
                found = re.search(r'--accent:\s*([^;}]+)', m.group(1))
                accent = accent or (found and found.group(1))
                out += '@media screen{:root:not([data-theme=dark]){%s}}\n' % _opaque(m.group(1))
    if accent:
        if not _COLOUR.match(accent.strip()):
            ctx.problem('accent "%s" is not a colour. Write it like #2457c5' % accent, 1)
        else:
            out += ':root{--brand:%s}\n' % accent.strip()
    return out
