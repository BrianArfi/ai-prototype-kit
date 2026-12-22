# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""apply: put the suggested text changes of open threads into a source file.

A change is made only when the old words are in exactly one place in the text
of the file. Scripts, styles, tags and attributes are never edited. JSON files
change only inside string values.
"""
import argparse
import codecs
import difflib
import html
import json
import os
import re
import sys
from pathlib import Path

import loop
import page
import store

SPACES = ' \t\r\n\f\v\xa0'
ENTITY = re.compile(r'&(#[0-9]+;?|#[xX][0-9a-fA-F]+;?|[A-Za-z][A-Za-z0-9]*;?)')
RAW = ('script', 'style', 'title', 'textarea', 'template', 'noscript', 'xmp', 'iframe')
BLOCK = frozenset('address article aside blockquote body br button caption dd details dialog div dl dt '
                  'fieldset figcaption figure footer form h1 h2 h3 h4 h5 h6 head header hr html img li main '
                  'nav ol option p pre section select summary table tbody td tfoot th thead tr ul'.split()) | frozenset(RAW)
JSON_STRING = re.compile(r'"(?:[^"\\\x00-\x1f]|\\.)*"')
JSON_CHAR = re.compile(r'\\u[dD][89abAB][0-9a-fA-F]{2}\\u[dD][c-fC-F][0-9a-fA-F]{2}|\\u[0-9a-fA-F]{4}|\\.|.', re.S)


class Text:
    """The readable text of a source file, with the source span of every character."""

    def __init__(self):
        self.chars, self.spans = [], []

    def add(self, char, start, end, segment):
        if char in SPACES:
            if not self.chars or self.chars[-1] == ' ':
                if self.chars and self.spans[-1][2] == segment:
                    self.spans[-1] = (self.spans[-1][0], end, segment)
                return
            char = ' '
        self.chars.append(char)
        self.spans.append((start, end, segment))

    def gap(self):
        self.add(' ', 0, 0, -1)

    def find(self, needle):
        """Every start of `needle` in the text."""
        text, out, at = ''.join(self.chars), [], 0
        while True:
            at = text.find(needle, at)
            if at < 0:
                return out
            out.append(at)
            at += 1


def tag_end(source, i):
    """(end, name) of the tag at source[i] == '<', read the way a browser reads it."""
    n = len(source)
    j = i + (2 if source.startswith('</', i) else 1)
    start = j
    while j < n and source[j] not in ' \t\r\n\f/>':
        j += 1
    name = source[start:j].lower()
    while j < n:
        while j < n and source[j] in ' \t\r\n\f/':
            j += 1
        if j >= n or source[j] == '>':
            return j + 1, name
        j += 1  # a name may start with "="
        while j < n and source[j] not in ' \t\r\n\f/>=':
            j += 1
        while j < n and source[j] in ' \t\r\n\f':
            j += 1
        if j < n and source[j] == '=':
            j += 1
            while j < n and source[j] in ' \t\r\n\f':
                j += 1
            if j < n and source[j] in '"\'':
                close = source.find(source[j], j + 1)
                j = n if close < 0 else close + 1
            else:
                while j < n and source[j] not in ' \t\r\n\f>':
                    j += 1
    return n, name


def html_text(source):
    out, i, n, segment = Text(), 0, len(source), 0
    markup = re.compile(r'<(?=[A-Za-z!?/])')
    while i < n:
        found = markup.search(source, i)
        stop = found.start() if found else n
        k = i
        while k < stop:
            m = ENTITY.match(source, k, stop) if source[k] == '&' else None
            if m and html.unescape(m.group()) != m.group():
                for char in html.unescape(m.group()):
                    out.add(char, k, m.end(), segment)
                k = m.end()
            else:
                out.add(source[k], k, k + 1, segment)
                k += 1
        if not found:
            break
        segment += 1
        if source.startswith('<!--', stop):
            end = source.find('-->', stop + 4)
            i = n if end < 0 else end + 3
        elif source[stop + 1] in '!?':
            end = source.find('>', stop)
            i = n if end < 0 else end + 1
        else:
            i, name = tag_end(source, stop)
            if name in BLOCK:
                out.gap()
            if name in RAW and source[stop + 1] != '/':
                close = re.compile(r'</%s(?=[\s/>])' % name, re.I).search(source, i)
                i = close.start() if close else n
    return out


def plain_text(source):
    out = Text()
    for i, char in enumerate(source):
        out.add(char, i, i + 1, 0)
    return out


def json_text(source):
    json.loads(source)  # a broken file is not edited
    out = Text()
    for segment, m in enumerate(JSON_STRING.finditer(source)):
        if re.compile(r'\s*:').match(source, m.end()):
            continue  # a key
        out.gap()
        for c in JSON_CHAR.finditer(source, m.start() + 1, m.end() - 1):
            raw = c.group()
            out.add(raw if len(raw) == 1 else json.loads('"%s"' % raw), c.start(), c.end(), segment)
    return out


def as_json(text):
    return json.dumps(text, ensure_ascii=False)[1:-1]


KINDS = {'.html': (html_text, lambda t: html.escape(t, quote=False)),
         '.htm': (html_text, lambda t: html.escape(t, quote=False)),
         '.md': (plain_text, str), '.markdown': (plain_text, str), '.txt': (plain_text, str),
         '.json': (json_text, as_json)}


def plan(text, escape, newline, old, new):
    """((start, end, replacement), None) or (None, why not)."""
    needle = re.sub('[%s]+' % SPACES, ' ', old).strip(' ')
    if old[:1].isspace():
        new = new.lstrip()
    if old[-1:].isspace():
        new = new.rstrip()
    hits = text.find(needle) if needle else []
    if not hits:
        return None, 'not found'
    if len(hits) > 1:
        return None, 'found %d times' % len(hits)
    spans = text.spans[hits[0]:hits[0] + len(needle)]
    if len({s[2] for s in spans}) != 1 or spans[0][2] < 0:
        return None, 'crosses a tag'
    new = new.replace('\r\n', '\n').replace('\n', newline)
    return (spans[0][0], spans[-1][1], escape(new)), None


def slug_for(args, path, source_text, source):
    if args.slug:
        return args.slug
    with_suggestions = [s for s in source.slugs()
                        if any(loop.suggestion(t, r) and not done for t, r, done in loop.threads(source.get(s)))]
    likely = []
    if path.suffix.lower() in ('.html', '.htm'):
        likely += [dict(attrs).get('data-slug') for _, _, attrs in page.client_tags(source_text)]
    try:
        likely.append(page.slug_of(str(path.relative_to(source.home.parent))))
    except ValueError:
        pass
    likely.append(page.slug_of(path.name))
    for slug in likely:
        if slug in with_suggestions:
            return slug
    if len(with_suggestions) > 1:
        raise loop.Problem('suggestions on several pages. Add --slug NAME: ' + ', '.join(with_suggestions[:loop.CAP]))
    return with_suggestions[0] if with_suggestions else ''


def run(args, source, state):
    path = Path(args.file).resolve()
    kind = KINDS.get(path.suffix.lower())
    if not path.is_file() or not kind:
        raise loop.Problem('apply needs an .html, .md, .txt or .json file, not: %s' % args.file)
    raw = path.read_bytes()
    bom = codecs.BOM_UTF8 if raw.startswith(codecs.BOM_UTF8) else b''
    try:
        old = raw[len(bom):].decode('utf-8')
        text = kind[0](old)
    except (UnicodeDecodeError, ValueError) as e:
        raise loop.Problem('%s is not readable (%s). Nothing was changed.' % (path.name, e))
    newline = '\r\n' if '\r\n' in old else '\n'
    slug = slug_for(args, path, old, source)
    edits, skipped = [], []
    for top, replies, done in loop.threads(source.get(slug)) if slug else []:
        change = loop.suggestion(top, replies)
        if done or not change:
            continue
        n = state.number(source.name, slug, top['id'])
        label = '%s -> %s' % (loop.quoted(change.get('from'), 80), loop.quoted(change.get('to'), 80))
        edit, why = plan(text, kind[1], newline, str(change.get('from') or ''), str(change.get('to') or ''))
        if edit and any(edit[0] < e[1] and e[0] < edit[1] for e, _, _ in edits):
            edit, why = None, 'overlaps another suggestion'
        if edit:
            edits.append((edit, n, (top['id'], label)))
        else:
            skipped.append('%d not changed (%s): %s' % (n, why, label))
    if not edits and not skipped:
        print('no open suggestions' + (' on ' + slug if slug else ''))
        return 0
    new = old
    for (start, end, replacement), _, _ in sorted(edits, reverse=True):
        new = new[:start] + replacement + new[end:]
    verb = 'would change' if args.dry_run else 'changed'
    print('%s %d of %d in %s' % (verb, len(edits), len(edits) + len(skipped), path.name))
    lines = ['%d line %d: %s' % (n, old.count('\n', 0, edit[0]) + 1, item[1]) for edit, n, item in edits]
    print('\n'.join(lines[:loop.CAP] + skipped[:loop.CAP]))
    if args.dry_run:
        diff = list(difflib.unified_diff(old.splitlines(), new.splitlines(), path.name, path.name, n=0, lineterm=''))
        for row in diff[:60]:
            print(row if len(row) <= 200 else row[:199] + '…')
        if len(diff) > 60:
            print('and %d more diff lines' % (len(diff) - 60))
    elif edits:
        tmp = path.with_name(path.name + '.ac-tmp')
        tmp.write_bytes(bom + new.encode('utf-8'))
        os.replace(tmp, path)
        for _, _, (cid, _) in edits:
            made = source.post({'slug': slug, 'parent': cid, 'name': args.name, 'mark': 'done',
                                'text': 'Done: changed in ' + path.name})
            state.see([made['id']])
        print('marked done: ' + ', '.join(str(n) for _, n, _ in edits))
    return 1 if skipped else 0


def main(argv):
    ap = argparse.ArgumentParser(prog='comments.py apply', description=__doc__.split('\n\n', 1)[1])
    ap.add_argument('file', help='the source to edit: .html, .md, .txt or .json')
    ap.add_argument('--dry-run', action='store_true', help='show the changes, write nothing')
    ap.add_argument('--slug', default='', help='the page whose suggestions to use')
    ap.add_argument('--db', help='comments file')
    ap.add_argument('--base', help='address of a published page site (needs --slug)')
    ap.add_argument('--name', default='Assistant', help='who marks them done (default Assistant)')
    args = ap.parse_args(argv)
    source = None
    try:
        source = loop.open_source(args, args.file)
        state = loop.State(source.home)
        try:
            return run(args, source, state)
        finally:
            state.save()
    except (loop.Problem, OSError) as e:
        print(e, file=sys.stderr)
        return 1
    except store.Bad as e:
        print(e.message, file=sys.stderr)
        return 1
    finally:
        if source:
            source.close()
