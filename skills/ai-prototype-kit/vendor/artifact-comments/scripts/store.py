# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""The Python backend: shared validation and SQLite storage.

CONTRACT: assets/server/server.mjs and assets/functions/api/comments.js do the
same validation. A change to one must be made in all three;
tests/test_parity.py runs one table of inputs against them.

The database file has the same schema as the Node server's, so either server
can open it.
"""
import hashlib
import json
import math
import re
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timezone

MAX_PER_SLUG = 1000
MAX_BODY_BYTES = 8192
SLUG_RE = re.compile(r'^[a-z0-9][a-z0-9-]{0,79}\Z')
ID_RE = re.compile(r'^[a-z0-9]{6,24}\Z')
KEY_RE = re.compile(r'^[a-f0-9]{32,64}\Z')
MARKS = ('done', 'open')
MAX_SUGGEST = 500

# What JavaScript's String.trim() removes (Python's strip() differs).
JS_SPACE = ('\t\n\x0b\x0c\r \xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008'
            '\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff')
_CTRL = re.compile('[\x00-\x1f\x7f]')
_CTRL_KEEP_NL = re.compile('[\x00-\x09\x0b-\x1f\x7f]')
_SURROGATE = re.compile('[\ud800-\udfff]')
_JS_NUMBER = re.compile(r'[+-]?(Infinity|(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?)\Z|0[xX][0-9a-fA-F]+\Z|0[oO][0-7]+\Z|0[bB][01]+\Z')


class Bad(Exception):
    """An expected refusal, with its HTTP status."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


# ---------------------------------------------------------------- JavaScript-compatible helpers
def dumps(obj):
    """Compact JSON as JSON.stringify writes it (lone surrogates escaped)."""
    text = json.dumps(_js_numbers(obj), ensure_ascii=False, separators=(',', ':'))
    return _SURROGATE.sub(lambda m: '\\u%04x' % ord(m.group()), text)


def _js_numbers(v):
    if isinstance(v, float):
        if not math.isfinite(v):
            return None
        return int(v) if v.is_integer() and abs(v) < 1e21 else v
    if isinstance(v, dict):
        return {k: _js_numbers(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_js_numbers(x) for x in v]
    return v


def _reject(name):
    raise ValueError(name)


def parse_json(data):
    """Like TextDecoder plus JSON.parse: no NaN or Infinity."""
    if isinstance(data, bytes):
        data = data.decode('utf-8-sig', 'replace')
    return json.loads(data, parse_constant=_reject)


def js_str(v):
    if v is None:
        return ''
    if isinstance(v, str):
        return v
    if v is True:
        return 'true'
    if v is False:
        return 'false'
    if isinstance(v, float):
        return str(_js_numbers(v))
    if isinstance(v, list):
        return ','.join(js_str(x) for x in v)
    if isinstance(v, dict):
        return '[object Object]'
    return str(v)


def u16len(s):
    return len(s.encode('utf-16-le', 'surrogatepass')) // 2


def u16cut(s, n):
    """s.slice(0, n) as JavaScript counts it (UTF-16 code units)."""
    if len(s) <= n // 2:
        return s
    return s.encode('utf-16-le', 'surrogatepass')[:n * 2].decode('utf-16-le', 'surrogatepass')


def clean(v, maximum, keep_newlines=False):
    text = (_CTRL_KEEP_NL if keep_newlines else _CTRL).sub(' ', js_str(v))
    return u16cut(text.strip(JS_SPACE), maximum)


def js_number(v):
    if v is None or v is False:
        return 0.0
    if v is True:
        return 1.0
    if isinstance(v, (int, float)):
        try:
            return float(v)
        except OverflowError:
            return math.inf
    if isinstance(v, dict):
        return math.nan
    s = js_str(v).strip(JS_SPACE)
    if not s:
        return 0.0
    if not _JS_NUMBER.match(s):
        return math.nan
    if s[:2].lower() in ('0x', '0o', '0b'):
        return float(int(s, 0))
    return float(s)


def frac(v, missing=False):
    n = math.nan if missing else js_number(v)
    if not math.isfinite(n):
        return 0.5
    return min(1, max(0, math.floor(n * 1000 + 0.5) / 1000))


def clean_anchor(a):
    if not isinstance(a, (dict, list)):
        return None
    d = a if isinstance(a, dict) else {}
    out = {
        'sel': clean(d.get('sel'), 400),
        'text': clean(d.get('text'), 120),
        'tag': re.sub(r'[^a-z0-9-]', '', clean(d.get('tag'), 20).lower()),
        'fx': frac(d.get('fx'), 'fx' not in d),
        'fy': frac(d.get('fy'), 'fy' not in d),
    }
    # 2.0: selected words, and their offset in the element's text.
    quote = clean(d.get('quote'), 200)
    if quote:
        out['quote'] = quote
        for side in ('pre', 'post'):   # a few characters around the quote
            near = clean(d.get(side), 40)
            if near:
                out[side] = near
        at = d.get('at')
        if isinstance(at, (int, float)) and not isinstance(at, bool) and math.isfinite(at):
            out['at'] = int(min(10000000, max(0, math.floor(at))))
    return out


def clean_state(s):
    if not isinstance(s, dict):
        return None
    text = dumps(s)
    return json.loads(text) if u16len(text) <= 600 else None


def clean_suggest(v):
    """{from, to}: two strings of up to 500 characters; anything else is refused."""
    if not isinstance(v, dict) or not isinstance(v.get('from'), str) or not isinstance(v.get('to'), str):
        raise Bad(400, 'bad suggest')
    old = _CTRL_KEEP_NL.sub(' ', v['from'])
    new = _CTRL_KEEP_NL.sub(' ', v['to'])
    if not old.strip(JS_SPACE) or u16len(old) > MAX_SUGGEST or u16len(new) > MAX_SUGGEST:
        raise Bad(400, 'bad suggest')
    return {'from': old, 'to': new}


def new_id():
    n, digits, out = int(time.time() * 1000), '0123456789abcdefghijklmnopqrstuvwxyz', ''
    while n:
        n, r = divmod(n, 36)
        out = digits[r] + out
    return out + ''.join(secrets.choice(digits) for _ in range(6))


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def sha256(s):
    return hashlib.sha256(str(s).encode('utf-8', 'surrogatepass')).hexdigest()


def build_comment(body):
    """Validate a POST body. Returns (slug, comment) without id and time."""
    if not isinstance(body, dict):
        body = {}
    slug = clean(body.get('slug'), 80)
    if not SLUG_RE.match(slug):
        raise Bad(400, 'bad slug')
    text = clean(body.get('text'), 1000, True)
    if not text:
        raise Bad(400, 'empty comment')
    name = clean(body.get('name'), 60)
    if not name:
        raise Bad(400, 'name required')
    parent = None
    if body.get('parent') is not None and body.get('parent') != '':
        parent = clean(body.get('parent'), 24)
        if not ID_RE.match(parent):
            raise Bad(400, 'bad parent')
    mark = body.get('mark')
    if mark is not None and (not isinstance(mark, str) or mark not in MARKS or not parent):
        raise Bad(400, 'bad mark')
    suggest = None if body.get('suggest') is None else clean_suggest(body.get('suggest'))
    c = {
        'id': None,
        'parent': parent,
        'name': name,
        'text': text,
        'where': clean(body.get('where'), 200),
        'anchor': None if parent else clean_anchor(body.get('anchor')),
        'state': None if parent else clean_state(body.get('state')),
        'at': None,
    }
    if mark is not None:
        c['mark'] = mark
    if suggest is not None:
        c['suggest'] = suggest
    return slug, c


def clean_record(record):
    """A stored comment that came from a file (import). Keeps its id and time."""
    if not isinstance(record, dict):
        raise Bad(400, 'bad comment')
    cid, at = record.get('id'), record.get('at')
    if not isinstance(cid, str) or not ID_RE.match(cid):
        raise Bad(400, 'bad id')
    try:
        datetime.fromisoformat(str(at).replace('Z', '+00:00'))
    except ValueError:
        raise Bad(400, 'bad time')
    _, c = build_comment(dict(record, slug='x'))
    c['id'], c['at'] = cid, str(at)[:40]
    return c


# ---------------------------------------------------------------- storage
SCHEMA = """
CREATE TABLE IF NOT EXISTS comments (
  seq        INTEGER PRIMARY KEY AUTOINCREMENT,
  slug       TEXT NOT NULL,
  id         TEXT NOT NULL,
  parent     TEXT,
  at         TEXT NOT NULL,
  record     TEXT NOT NULL,
  deleted_at TEXT,
  UNIQUE (slug, id)
);
CREATE INDEX IF NOT EXISTS comments_by_slug ON comments (slug, deleted_at, at);
CREATE TABLE IF NOT EXISTS pages (slug TEXT PRIMARY KEY, url TEXT NOT NULL);
"""


class Store:
    def __init__(self, path):
        self.path = str(path)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(self.path, timeout=5, check_same_thread=False, isolation_level=None)
        self.db.execute('PRAGMA journal_mode = WAL')
        self.db.executescript(SCHEMA)
        if 'key_hash' not in [r[1] for r in self.db.execute('PRAGMA table_info(comments)')]:
            self.db.execute('ALTER TABLE comments ADD COLUMN key_hash TEXT')

    def close(self):
        with self.lock:
            self.db.close()

    def _all(self, sql, args=()):
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def _tx(self, fn):
        with self.lock:
            self.db.execute('BEGIN IMMEDIATE')
            try:
                out = fn(self.db)
                self.db.execute('COMMIT')
                return out
            except BaseException:
                self.db.execute('ROLLBACK')
                raise

    def get(self, slug):
        rows = self._all('SELECT record FROM comments WHERE slug = ? AND deleted_at IS NULL ORDER BY at, seq', (slug,))
        return [json.loads(r[0]) for r in rows]

    def slugs(self):
        return [r[0] for r in self._all('SELECT DISTINCT slug FROM comments ORDER BY slug')]

    def post(self, body):
        """Returns (slug, comment, delete key)."""
        slug, c = build_comment(body)

        def run(db):
            n = db.execute('SELECT COUNT(*) FROM comments WHERE slug = ? AND deleted_at IS NULL', (slug,)).fetchone()[0]
            if n >= MAX_PER_SLUG:
                raise Bad(429, 'comment limit reached for this page')
            if c['parent']:  # replies are one level deep
                p = db.execute('SELECT parent FROM comments WHERE slug = ? AND id = ? AND deleted_at IS NULL',
                               (slug, c['parent'])).fetchone()
                if p and p[0]:
                    c['parent'] = p[0]
            c['id'], c['at'] = new_id(), now_iso()
            key = secrets.token_hex(24)
            db.execute('INSERT INTO comments (slug, id, parent, at, record, key_hash) VALUES (?, ?, ?, ?, ?, ?)',
                       (slug, c['id'], c['parent'], c['at'], dumps(c), sha256(key)))
            return slug, c, key

        return self._tx(run)

    def merge(self, slug, records):
        """Add imported records that are not there yet. Returns (added, already there)."""
        if not SLUG_RE.match(slug):
            raise Bad(400, 'bad slug')
        cleaned = [clean_record(r) for r in records]

        def run(db):
            have = {r[0] for r in db.execute('SELECT id FROM comments WHERE slug = ?', (slug,))}
            live = db.execute('SELECT COUNT(*) FROM comments WHERE slug = ? AND deleted_at IS NULL', (slug,)).fetchone()[0]
            added = []
            for c in cleaned:
                if c['id'] in have:
                    continue
                if live + len(added) >= MAX_PER_SLUG:
                    raise Bad(429, 'comment limit reached for this page')
                have.add(c['id'])
                db.execute('INSERT INTO comments (slug, id, parent, at, record) VALUES (?, ?, ?, ?, ?)',
                           (slug, c['id'], c['parent'], c['at'], dumps(c)))
                added.append(c)
            return added, len(cleaned) - len(added)

        return self._tx(run)

    def delete(self, body, owner=False):
        """Delete from the page: the author with the key, or the owner."""
        if not isinstance(body, dict):
            body = {}
        slug = clean(body.get('slug'), 80)
        if not SLUG_RE.match(slug):
            raise Bad(400, 'bad slug')
        cid = clean(body.get('id'), 24)
        if not ID_RE.match(cid):
            raise Bad(400, 'bad id')
        key = clean(body.get('key'), 64)

        def run(db):
            row = db.execute('SELECT deleted_at, key_hash FROM comments WHERE slug = ? AND id = ?',
                             (slug, cid)).fetchone()
            author = bool(row and row[1] and KEY_RE.match(key) and secrets.compare_digest(sha256(key), row[1]))
            if not owner and not author:
                raise Bad(403, 'only the author or the page owner can delete this comment')
            if not row or row[0]:
                raise Bad(404, 'no such comment')
            return self._soft_delete(db, slug, cid)

        return self._tx(run)

    @staticmethod
    def _soft_delete(db, slug, cid):
        where = 'slug = ? AND deleted_at IS NULL AND (id = ? OR parent = ?)'
        ids = [r[0] for r in db.execute('SELECT id FROM comments WHERE ' + where, (slug, cid, cid))]
        db.execute('UPDATE comments SET deleted_at = ? WHERE ' + where, (now_iso(), slug, cid, cid))
        return ids

    def admin_list(self, slug=''):
        pages = {}
        for s in ([slug] if slug else self.slugs()):
            page = pages[s] = {'comments': [], 'deleted': []}
            rows = self._all('SELECT record, deleted_at FROM comments WHERE slug = ? ORDER BY at, seq', (s,))
            for record, gone in rows:
                c = json.loads(record)
                if gone:
                    page['deleted'].append(dict(c, deleted_at=gone))
                else:
                    page['comments'].append(c)
        return {'pages': pages}

    def admin_action(self, action, body):
        if not isinstance(body, dict):
            body = {}
        slug, cid = clean(body.get('slug'), 80), clean(body.get('id'), 24)
        if not SLUG_RE.match(slug):
            raise Bad(400, 'bad slug')
        if not ID_RE.match(cid):
            raise Bad(400, 'bad id')

        def run(db):
            row = db.execute('SELECT record, deleted_at FROM comments WHERE slug = ? AND id = ?', (slug, cid)).fetchone()
            if action == 'delete':
                if not row or row[1]:
                    raise Bad(404, 'no comment %s on %s' % (cid, slug))
                return {'deleted': self._soft_delete(db, slug, cid), 'comment': json.loads(row[0])}
            if not row or not row[1]:
                raise Bad(404, 'no comment %s in the trash of %s' % (cid, slug))
            where = 'slug = ? AND deleted_at IS NOT NULL AND (id = ? OR parent = ?)'
            ids = [r[0] for r in db.execute('SELECT id FROM comments WHERE ' + where, (slug, cid, cid))]
            db.execute('UPDATE comments SET deleted_at = NULL WHERE ' + where, (slug, cid, cid))
            return {'restored': ids, 'comment': json.loads(row[0])}

        return self._tx(run)

    def set_page_url(self, slug, url):
        with self.lock:
            self.db.execute('INSERT OR REPLACE INTO pages (slug, url) VALUES (?, ?)', (slug, url))

    def page_urls(self):
        return dict(self._all('SELECT slug, url FROM pages'))
