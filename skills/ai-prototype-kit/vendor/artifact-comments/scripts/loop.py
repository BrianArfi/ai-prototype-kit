# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""The agent's loop: todo, reply, done, reopen, export, import.

Comments come from the local store (.artifact-comments/comments.db) or, with
--base, from the comments API of a published page.
"""
import argparse
import base64
import io
import json
import os
import re
import sys
from pathlib import Path

import store

FOLDER = '.artifact-comments'
FORMAT = 'artifact-comments'
CAP = 20
UA = 'artifact-comments-cli/2.0'
DATA_BLOCK = re.compile(r'<script\b[^>]*\bid\s*=\s*["\']artifact-comments-data["\'][^>]*>(.*?)</script\s*>', re.I | re.S)
DATA_LINE = re.compile(r'ac-data:1:([A-Za-z0-9+/=\s>]+?):end')


class Problem(Exception):
    """An expected problem: the message says what to type next."""


# ---------------------------------------------------------------- where the comments are
def find_db(start=None):
    """The comments.db in `start` or above it, else the only one in a folder just below."""
    first = Path(start or '.').resolve()
    if first.is_file():
        first = first.parent
    for folder in (first, *first.parents):
        db = folder / FOLDER / 'comments.db'
        if db.is_file():
            return db
    below = sorted(first.glob('*/%s/comments.db' % FOLDER))
    if len(below) > 1:
        raise Problem('several comment stores below this folder. Pick one with --db:\n  '
                      + '\n  '.join(str(p) for p in below[:CAP]))
    return below[0] if below else None


def new_db(folder):
    home = Path(folder).resolve() / FOLDER
    home.mkdir(parents=True, exist_ok=True)
    ignore = home / '.gitignore'
    if not ignore.exists():
        ignore.write_bytes(b'*\n')
    return home / 'comments.db'


class Local:
    name = 'local'

    def __init__(self, path):
        self.store = store.Store(path)
        self.home = Path(path).resolve().parent

    def slugs(self):
        return self.store.slugs()

    def get(self, slug):
        return self.store.get(slug)

    def post(self, body):
        return self.store.post(body)[1]

    def urls(self):
        return self.store.page_urls()

    def close(self):
        self.store.close()


class Remote:
    def __init__(self, base, slug):
        base = base.rstrip('/')
        if not re.match(r'https?://', base, re.I):
            raise Problem('--base needs http:// or https://, not: ' + base)
        self.api = base if base.endswith('/comments') else base + '/api/comments'
        self.name, self.slug = base, slug
        found = find_state_home()
        self.home = found or Path.cwd() / FOLDER

    def call(self, query='', body=None):
        import urllib.error
        import urllib.request
        data = None if body is None else store.dumps(body).encode('utf-8')
        req = urllib.request.Request(self.api + query, data=data,
                                     headers={'User-Agent': UA, 'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            try:
                reason = json.loads(e.read().decode('utf-8'))['error']
            except Exception:
                reason = e.reason
            raise Problem('%s answered %s: %s. Check the page: comments.py doctor --base URL'
                          % (self.api, e.code, reason))
        except (OSError, ValueError) as e:
            raise Problem('cannot read %s (%s). Check the page: comments.py doctor --base URL' % (self.api, e))

    def slugs(self):
        return [self.slug]

    def get(self, slug):
        return self.call('?slug=' + slug).get('comments', [])

    def post(self, body):
        return self.call(body=body)['comment']

    def urls(self):
        return {}

    def close(self):
        pass


def find_state_home():
    here = Path.cwd().resolve()
    for folder in (here, *here.parents):
        if (folder / FOLDER).is_dir():
            return folder / FOLDER
    return None


def is_here(db):
    """True when a command typed in this folder finds the same comments without a hint."""
    try:
        return find_db() == db
    except Problem:
        return False


def open_source(args, target=None):
    args.where = ''  # what to repeat in the next command so it finds the same comments
    if args.base:
        if not args.slug:
            raise Problem('--base needs --slug NAME (the data-slug of the page)')
        if not store.SLUG_RE.match(args.slug):
            raise Problem('bad slug: ' + args.slug)
        return Remote(args.base, args.slug)
    if args.db:
        db = Path(args.db)
        if not db.is_file():
            raise Problem('no such file: %s' % db)
    else:
        if target and not Path(target).exists():
            raise Problem('no such file: %s' % target)
        db = find_db(target)
        if db is None:
            raise Problem('no comments found here. Start with: comments.py open PAGE.html\n'
                          'or use --db FILE, or --base URL --slug NAME for a published page')
        if target and not is_here(db):
            page = Path(target).as_posix()
            if Path(target).is_dir():
                args.where = ' --db "%s"' % db.as_posix()
            else:
                args.where = ' "%s"' % page if ' ' in page else ' ' + page
    return Local(db)


# ---------------------------------------------------------------- stable numbers
class State:
    def __init__(self, home):
        self.path = Path(home) / 'state.json'
        try:
            self.data = json.loads(self.path.read_text('utf-8'))
        except (OSError, ValueError):
            self.data = {}
        self.data.setdefault('numbers', {})
        self.data.setdefault('seen', [])
        self.seen = set(self.data['seen'])
        self.dirty = False

    def number(self, source, slug, cid):
        key = '%s|%s|%s' % (source, slug, cid)
        numbers = self.data['numbers']
        if key not in numbers:
            numbers[key] = max(numbers.values(), default=0) + 1
            self.dirty = True
        return numbers[key]

    def lookup(self, source, n):
        for key, value in self.data['numbers'].items():
            if value == n:
                where, slug, cid = key.rsplit('|', 2)
                if where == source:
                    return slug, cid
        return None

    def see(self, ids):
        new = set(ids) - self.seen
        if new:
            self.seen |= new
            self.data['seen'] += sorted(new)
            self.dirty = True

    def save(self):
        if self.dirty:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            ignore = self.path.parent / '.gitignore'
            if not ignore.exists():
                ignore.write_bytes(b'*\n')
            tmp = self.path.with_suffix('.tmp')
            tmp.write_bytes(store.dumps(self.data).encode('utf-8'))
            os.replace(tmp, self.path)
            self.dirty = False


# ---------------------------------------------------------------- threads
def threads(comments):
    """[(top comment, replies, done)] oldest first."""
    tops = {c['id']: (c, []) for c in comments if not c.get('parent')}
    for c in comments:
        if c.get('parent') in tops:
            tops[c['parent']][1].append(c)
    out = []
    for top, replies in tops.values():
        marks = [r['mark'] for r in replies if r.get('mark')]
        out.append((top, replies, bool(marks) and marks[-1] == 'done'))
    return out


def suggestion(top, replies):
    """The latest suggested change of a thread, or None."""
    found = None
    for c in (top, *replies):
        if c.get('suggest'):
            found = c['suggest']
    return found


def short(text, maximum, full=False):
    text = ' '.join(str(text or '').split())
    if full or len(text) <= maximum:
        return text
    return text[:maximum - 1].rstrip() + '…'


def quoted(text, maximum, full=False):
    return '"%s"' % short(text, maximum, full).replace('"', "'")


def line(n, top, replies, full=False):
    anchor = top.get('anchor') or {}
    parts = []
    if top.get('where'):
        parts.append(short(top['where'], 40, full))
    change = suggestion(top, replies)
    if change:
        parts.append('CHANGE %s -> %s' % (quoted(change.get('from'), 80, full), quoted(change.get('to'), 80, full)))
    elif anchor.get('quote'):
        parts.append('on ' + quoted(anchor['quote'], 50, full))
    elif anchor.get('text'):
        parts.append('at <%s> %s' % (anchor.get('tag') or '?', quoted(anchor['text'], 40, full)))
    elif anchor.get('sel'):
        parts.append('at ' + short(anchor['sel'], 60, full))
    said = '%s: %s' % (short(top.get('name'), 20, full), short(top.get('text'), 110, full))
    talk = [r for r in replies if not r.get('mark')]
    if talk:
        shown = talk if full else talk[-2:]
        extra = ['%s: %s' % (short(r.get('name'), 20, full), short(r.get('text'), 40, full)) for r in shown]
        if len(talk) > len(shown):
            extra.insert(0, '%d earlier' % (len(talk) - len(shown)))
        said += ' (%s)' % '; '.join(extra)
    parts.append(said)
    return '%d %s' % (n, ' | '.join(parts))


def collect(source, state, slug):
    """[(slug, [(n, top, replies, done)], all ids of each thread)]"""
    pages = []
    for s in ([slug] if slug else source.slugs()):
        rows = [(state.number(source.name, s, top['id']), top, replies, done)
                for top, replies, done in threads(source.get(s))]
        pages.append((s, rows))
    return pages


def suffix(args):
    """What to repeat in the next command so it finds the same comments."""
    if args.base:
        return ' --base %s --slug %s' % (args.base, args.slug)
    return ' --db "%s"' % args.db if args.db else getattr(args, 'where', '')


# ---------------------------------------------------------------- commands
def todo(source, state, args):
    pages = collect(source, state, args.slug)
    left = None if args.all else CAP
    out, shown_ids, hidden = [], [], 0
    result = []
    for slug, rows in pages:
        open_rows = [r for r in rows if not r[3]]
        closed = len(rows) - len(open_rows)
        if args.new:
            open_rows = [r for r in open_rows
                         if any(c['id'] not in state.seen for c in (r[1], *r[2]))]
        take = open_rows if left is None else open_rows[:left]
        hidden += len(open_rows) - len(take)
        if left is not None:
            left -= len(take)
        for n, top, replies, _ in take:
            shown_ids += [c['id'] for c in (top, *replies)]
        total_open = sum(1 for r in rows if not r[3])
        if args.json:
            result.append({'slug': slug, 'open': total_open, 'done': closed, 'items': [
                {'n': n, 'id': top['id'], 'name': top.get('name'), 'text': top.get('text'),
                 'where': top.get('where'), 'anchor': top.get('anchor'), 'suggest': suggestion(top, replies),
                 'replies': [{'name': r.get('name'), 'text': r.get('text')} for r in replies if not r.get('mark')]}
                for n, top, replies, _ in take]})
            continue
        head = '%s: %d open, %d done' % (slug, total_open, closed)
        if args.new:
            head += ', %d new' % len(open_rows)
        out.append(head)
        out += [line(n, top, replies, args.full) for n, top, replies, _ in take]
    state.see(shown_ids)
    if args.json:
        print(store.dumps({'pages': result, 'hidden': hidden}))
        return 0
    if not pages:
        out.append('no comments yet')
    if hidden:
        out.append('and %d more, --all to see them' % hidden)
    if shown_ids:
        out.append('next: comments.py done N "what changed"%s (or reply N "text")' % suffix(args))
    print('\n'.join(out))
    return 0


def numbers_of(words):
    """(numbers, the words that are not numbers) from ['1,3', '5', 'fixed it']."""
    numbers = []
    for i, word in enumerate(words):
        if not re.match(r'[#\d][#\d,\s]*\Z', word):
            return numbers, words[i:]
        numbers += [int(x) for x in re.findall(r'\d+', word)]
    return numbers, []


def page_of(words):
    """(page, the other words): the page may stand first, or last after the quoted text."""
    def like(word):                             # "fixed in plan.html" is a sentence, plan.html is a page
        if re.search(r'\.(html?|md|txt)\Z', word, re.I) and Path(word).is_file():
            return True
        return re.search(r'\.html?\Z', word, re.I) and not re.search(r'\s', word)
    if words and like(words[0]):
        return words[0], words[1:]
    rest = numbers_of(words)[1]
    if 0 < len(rest) <= 2 and like(rest[-1]):
        return rest[-1], words[:-1]
    return None, words


def answer(cmd, source, state, args):
    numbers, rest = numbers_of(args.words)
    message = args.reply if args.reply is not None else ' '.join(rest)
    if args.reply is not None and rest:
        raise Problem('say the text once: comments.py %s N --reply "..."' % cmd)
    if not numbers:
        raise Problem('which comment? Run: comments.py todo%s' % suffix(args))
    if cmd == 'reply' and not message.strip():
        raise Problem('no text. Type: comments.py reply %d "your answer"%s' % (numbers[0], suffix(args)))
    targets = []
    for n in dict.fromkeys(numbers):
        found = state.lookup(source.name, n)
        if found and args.slug and found[0] != args.slug:
            found = None
        if not found:
            raise Problem('no comment %d. Run: comments.py todo%s (nothing was changed)' % (n, suffix(args)))
        targets.append((n, found))
    cache = {}
    for n, (slug, cid) in targets:
        if slug not in cache:
            cache[slug] = {c['id'] for c in source.get(slug) if not c.get('parent')}
        if cid not in cache[slug]:
            raise Problem('comment %d was deleted. Run: comments.py todo%s (nothing was changed)' % (n, suffix(args)))
    sent = []
    for n, (slug, cid) in targets:
        body = {'slug': slug, 'parent': cid, 'name': args.name, 'text': message}
        if cmd == 'done':
            body['mark'] = 'done'
            body['text'] = 'Done: ' + message if message.strip() else 'Done'
        elif cmd == 'reopen':
            body['mark'] = 'open'
            body['text'] = 'Reopened: ' + message if message.strip() else 'Reopened'
        try:
            made = source.post(body)
        except (store.Bad, Problem) as e:
            raise Problem('comment %d: %s%s' % (n, getattr(e, 'message', e),
                          '. Already done: %s' % ', '.join(sent) if sent else ''))
        state.see([made['id']])
        state.save()
        sent.append(str(n))
    word = {'reply': 'replied to', 'done': 'done', 'reopen': 'reopened'}[cmd]
    print('%s %s' % (word, ', '.join(sent)))
    return 0


def document(slug, comments, url, title=''):
    """The file-mode object (references/file-mode.md)."""
    return {'format': FORMAT, 'version': 1, 'slug': slug, 'title': title or slug, 'page': url or '',
            'exported': store.now_iso(), 'comments': comments}


def csv_cell(value):
    value = str(value or '')
    # A spreadsheet runs a cell that starts like a formula.
    return "'" + value if value[:1] in ('=', '+', '-', '@', '\t', '\r') else value


def export(source, state, args):
    urls = source.urls()
    pages = collect(source, state, args.slug)
    total = sum(1 + len(r[2]) for _, rows in pages for r in rows)

    def link(slug, cid):
        url = args.url or urls.get(slug, '')
        return '%s#ac-%s' % (url.split('#')[0], cid) if url else ''

    if args.format == 'json':
        docs = [document(s, [c for _, top, replies, _ in rows for c in (top, *replies)],
                         args.url or urls.get(s, '')) for s, rows in pages]
        text = store.dumps(docs[0] if len(docs) == 1 else docs) + '\n'
    elif args.format == 'csv':
        import csv
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator='\n')
        writer.writerow(['number', 'page', 'status', 'where', 'on', 'name', 'comment', 'from', 'to', 'time', 'link'])
        for slug, rows in pages:
            for n, top, replies, done in rows:
                for c in (top, *replies):
                    change = c.get('suggest') or {}
                    writer.writerow([csv_cell(v) for v in (
                        n, slug, 'done' if done else 'open', top.get('where'),
                        (top.get('anchor') or {}).get('quote'), c.get('name'), c.get('text'),
                        change.get('from'), change.get('to'), c.get('at'), link(slug, top['id']))])
        text = buffer.getvalue()
    else:
        out = []
        for slug, rows in pages:
            out += ['# Comments on ' + slug, '']
            for n, top, replies, done in rows:
                out.append('## %d. %s%s' % (n, short(top.get('where') or 'page', 120), ' (done)' if done else ''))
                quote = (top.get('anchor') or {}).get('quote')
                if quote:
                    out.append('> ' + short(quote, 200))
                for c in (top, *replies):
                    out.append('- **%s** (%s): %s' % (short(c.get('name'), 60), str(c.get('at'))[:10],
                                                     short(c.get('text'), 1000)))
                    change = c.get('suggest')
                    if change:
                        out.append('  - change %s to %s' % (quoted(change.get('from'), 500), quoted(change.get('to'), 500)))
                if link(slug, top['id']):
                    out.append('[open on the page](%s)' % link(slug, top['id']))
                out.append('')
        text = '\n'.join(out)
    if args.out == '-':
        sys.stdout.write(text)
        return 0
    path = Path(args.out) if args.out else source.home / ('export.' + args.format)
    path.parent.mkdir(parents=True, exist_ok=True)
    # A BOM makes Excel read the CSV as UTF-8.
    path.write_bytes(text.encode('utf-8-sig' if args.format == 'csv' else 'utf-8'))
    print('%d comments -> %s' % (total, path.resolve()))
    if not total:
        print('no comments there yet. If you expect some, run this in the folder where you ran `open`, or add --db or --base')
    return 0


# ---------------------------------------------------------------- import
def read_documents(path):
    """The file-mode objects in an .html, .json or text file."""
    try:
        text = Path(path).read_bytes().decode('utf-8-sig', 'replace')
    except OSError as e:
        raise Problem('cannot read %s: %s' % (path, e.strerror or e))
    found = []
    stripped = text.strip()
    try:
        if stripped[:1] in ('{', '['):
            found = [json.loads(stripped)]
    except ValueError:
        pass
    if not found:
        for m in DATA_BLOCK.finditer(text):
            try:
                found.append(json.loads(m.group(1)))
            except ValueError:
                pass
    if not found:
        for m in DATA_LINE.finditer(text):
            try:
                found.append(json.loads(base64.b64decode(re.sub(r'[\s>]', '', m.group(1))).decode('utf-8')))
            except ValueError:
                pass
    docs = []
    for item in found:
        for doc in item if isinstance(item, list) else [item]:
            if isinstance(doc, dict) and doc.get('format') == FORMAT and isinstance(doc.get('comments'), list):
                docs.append(doc)
    if not docs:
        raise Problem('no comment data in %s. Ask for the file from "Save file" or the text from "Copy all".' % path)
    return docs


def bring_in(args):
    docs = [d for f in args.files for d in read_documents(f)]
    if args.db:
        db = Path(args.db).resolve()
        db.parent.mkdir(parents=True, exist_ok=True)
    else:
        db = find_db() or new_db('.')  # where todo looks, not next to the review file
    source = Local(db)
    try:
        added = there = bad = 0
        slugs = []
        for doc in docs:
            slug = args.slug or str(doc.get('slug') or '')
            good = []
            for record in doc['comments']:
                try:
                    store.clean_record(record)
                    good.append(record)
                except store.Bad:
                    bad += 1
            try:
                new, old = source.store.merge(slug, good)
            except store.Bad as e:
                raise Problem('%s: %s. Name the page with --slug NAME' % (slug or '(no slug)', e.message))
            added += len(new)
            there += old
            if slug not in slugs:
                slugs.append(slug)
        skipped = ', %d not readable' % bad if bad else ''
        print('imported %d new, %d already there%s -> %s (%s)' % (added, there, skipped, db, ', '.join(slugs)))
        flag = ' --db "%s"' % db if args.db else ''
        if args.print:
            state = State(source.home)
            args.base, args.new, args.all, args.json, args.full = None, False, False, False, False
            for slug in slugs:
                args.slug = slug
                todo(source, state, args)
            state.save()
        else:
            print('next: comments.py todo%s' % flag)
        return 0
    finally:
        source.close()


# ---------------------------------------------------------------- command line
def parser(cmd):
    ap = argparse.ArgumentParser(prog='comments.py ' + cmd)
    ap.add_argument('--db', help='comments file (default: .artifact-comments/comments.db here or above)')
    ap.add_argument('--slug', default='', help='only this page')
    if cmd == 'import':
        ap.add_argument('files', nargs='+', help='.html saved by a reviewer, .json, or text with the ac-data line')
        ap.add_argument('--print', action='store_true', help='show the open comments after')
        return ap
    ap.add_argument('--base', help='address of a published page site (needs --slug)')
    if cmd == 'todo':
        ap.add_argument('target', nargs='?', help='the page or folder, when it is not here')
        ap.add_argument('--new', action='store_true', help='only what you have not seen')
        ap.add_argument('--all', action='store_true', help='no cap of %d' % CAP)
        ap.add_argument('--full', action='store_true', help='do not shorten text')
        ap.add_argument('--json', action='store_true')
    elif cmd == 'export':
        ap.add_argument('format', nargs='?', default='md', choices=('md', 'csv', 'json'))
        ap.add_argument('target', nargs='?', help='the page or folder, when it is not here')
        ap.add_argument('--out', help='file, or - for the screen')
        ap.add_argument('--url', help='page address used in the links')
    else:
        ap.add_argument('words', nargs='*', metavar='N',
                        help='comment numbers from todo, then the text, then the page when it is not here')
        ap.add_argument('--reply', help='the text to answer with')
        ap.add_argument('--name', default='Assistant', help='who answers (default Assistant)')
    return ap


def main(cmd, argv):
    args = parser(cmd).parse_intermixed_args(argv)
    source = None
    try:
        if cmd == 'import':
            return bring_in(args)
        if cmd in ('reply', 'done', 'reopen'):
            args.target, args.words = page_of(args.words)
        source = open_source(args, args.target)
        state = State(source.home)
        try:
            if cmd == 'todo':
                return todo(source, state, args)
            if cmd == 'export':
                return export(source, state, args)
            return answer(cmd, source, state, args)
        finally:
            state.save()
    except Problem as e:
        print(e, file=sys.stderr)
        return 1
    except store.Bad as e:
        print(e.message, file=sys.stderr)
        return 1
    except Exception as e:
        import sqlite3
        if not isinstance(e, (sqlite3.Error, OSError)):
            raise
        print('cannot use the comments file: %s. Point to another one with --db FILE' % e, file=sys.stderr)
        return 1
    finally:
        if source:
            source.close()
