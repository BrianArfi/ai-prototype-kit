// artifact-comments: Cloudflare Pages Function, the whole backend.
//
//   GET  /api/comments?slug=<slug>   -> {"comments":[...]}   oldest first
//   POST /api/comments  {slug, name, text, parent?, where?, anchor?, state?}
//                                    -> {"comment":{...}, "key":"..."}
//   DELETE /api/comments  {slug, id, key?}   -> {"deleted":[ids]}
//
// `key` is the comment's delete key, returned once, to its author only. The
// author's browser keeps it and sends it back to delete that comment. The page
// owner deletes any comment with "Authorization: Bearer <OWNER_KEY>", where
// OWNER_KEY is a Pages secret. Deleting a top comment deletes its thread.
//
// Storage is one Workers KV namespace bound as COMMENTS. Three kinds of key:
//
//   c:<slug>:<id>       one per comment. Written once, never rewritten, so two
//                       people posting at the same moment can never overwrite
//                       each other. This is the record of truth.
//   comments:<slug>     the summary: every comment of the page in one array.
//                       GET reads only this key, so a page view costs one KV
//                       read. Rebuilt on every POST from the per-comment keys
//                       plus its own previous content, which also heals it if
//                       an earlier rebuild ever missed a comment.
//   deleted:<slug>      ids removed by the owner or the author (DELETE, or
//                       comments_cli.py delete), so a rebuild never brings a
//                       deleted comment back.
//   k:<slug>:<id>       SHA-256 of the comment's delete key. Never served.
//   trash:<slug>:<id>   a deleted comment, so comments_cli.py restore can undo it.
//
// KV is eventually consistent: another region can see a new comment up to
// about 60 seconds late. The client keeps the comments its own reader posted
// until the server shows them, so nobody ever sees their own comment vanish.
//
// No login, by design: the pages are unlisted and the payload is capped.
// Deleting needs the comment's own key or the owner key; the owner can also
// moderate with comments_cli.py, which talks to the KV API directly.
//
// Cross-origin is opt-in. Set the Pages environment variable ALLOWED_ORIGINS
// to a comma-separated list of origins (or "*") whose pages may call this
// endpoint. Unset, the endpoint answers same-origin pages only.
//
// Set WEBHOOK_URL (https) to get one message per new comment.
// GET /api/comments?info=1 -> {"info":{"version","owner","webhook"}}
//
// CONTRACT: server/node/server.mjs implements the same HTTP contract and the
// same validation (SLUG_RE, ID_RE, caps, clean, frac, cleanAnchor, cleanState,
// one-hop reply flattening). A change to one must be made in the other, and
// tests/e2e_test.py runs the same suite against both. This file stays a single
// self-contained module: publishers copy it on its own.

const VERSION = '2.0.0';
const MAX_PER_SLUG = 1000;
const MAX_BODY_BYTES = 8192;
const SLUG_RE = /^[a-z0-9][a-z0-9-]{0,79}$/;
const ID_RE = /^[a-z0-9]{6,24}$/;
const KEY_RE = /^[a-f0-9]{32,64}$/;

function json(data, status = 200, cors = null) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store', ...(cors || {}) },
  });
}

// CORS headers for this request, or null when its origin is not allowed.
function corsFor(request, env) {
  const origin = request.headers.get('origin');
  const allowed = String((env && env.ALLOWED_ORIGINS) || '').split(',').map((s) => s.trim()).filter(Boolean);
  if (!origin || !allowed.length) return null;
  if (allowed.includes('*')) return { 'access-control-allow-origin': '*' };
  if (allowed.includes(origin)) return { 'access-control-allow-origin': origin, vary: 'Origin' };
  return null;
}

function newKey() {
  const b = new Uint8Array(24);
  crypto.getRandomValues(b);
  return [...b].map((x) => x.toString(16).padStart(2, '0')).join('');
}

async function sha256(s) {
  const d = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(String(s)));
  return [...new Uint8Array(d)].map((x) => x.toString(16).padStart(2, '0')).join('');
}

// Compared as hashes, so the time taken says nothing about the secret.
async function sameSecret(a, b) {
  if (!a || !b) return false;
  return (await sha256(a)) === (await sha256(b));
}

function bearer(request) {
  const m = /^Bearer\s+(.+)$/i.exec(request.headers.get('authorization') || '');
  return m ? m[1].trim() : '';
}

function byteLength(s) {
  return new TextEncoder().encode(s).length;
}

// Strip control characters, keep newlines in the comment body.
function clean(s, max, keepNewlines = false) {
  const re = keepNewlines ? /[\u0000-\u0009\u000b-\u001f\u007f]/g : /[\u0000-\u001f\u007f]/g;
  return String(s == null ? '' : s).replace(re, ' ').trim().slice(0, max);
}

function frac(v) {
  const n = Number(v);
  return Number.isFinite(n) ? Math.min(1, Math.max(0, Math.round(n * 1000) / 1000)) : 0.5;
}

function cleanAnchor(a) {
  if (!a || typeof a !== 'object') return null;
  const out = {
    sel: clean(a.sel, 400),
    text: clean(a.text, 120),
    tag: clean(a.tag, 20).toLowerCase().replace(/[^a-z0-9-]/g, ''),
    fx: frac(a.fx),
    fy: frac(a.fy),
  };
  // 2.0: selected words, and their offset in the element's text.
  const quote = clean(a.quote, 200);
  if (quote) {
    out.quote = quote;
    for (const side of ['pre', 'post']) {   // a few characters around the quote
      const near = clean(a[side], 40);
      if (near) out[side] = near;
    }
    if (typeof a.at === 'number' && Number.isFinite(a.at)) out.at = Math.min(10000000, Math.max(0, Math.floor(a.at)));
  }
  return out;
}

// Page state is whatever the page's adapter returns (a screen index, a slide,
// a #hash). Kept opaque, only size-capped.
function cleanState(s) {
  if (!s || typeof s !== 'object' || Array.isArray(s)) return null;
  const txt = JSON.stringify(s);
  return txt.length <= 600 ? JSON.parse(txt) : null;
}

// 2.0: mark is "done" or "open" on a reply; suggest is {from, to}. Anything else is refused.
// Returns the fields to add to the record, or an error string.
function extras(body, parent) {
  const out = {};
  if (body.mark != null) {
    if ((body.mark !== 'done' && body.mark !== 'open') || !parent) return 'bad mark';
    out.mark = body.mark;
  }
  if (body.suggest != null) {
    const s = body.suggest;
    if (typeof s !== 'object' || typeof s.from !== 'string' || typeof s.to !== 'string') return 'bad suggest';
    const re = /[\u0000-\u0009\u000b-\u001f\u007f]/g;
    const from = s.from.replace(re, ' ');
    const to = s.to.replace(re, ' ');
    if (!from.trim() || from.length > 500 || to.length > 500) return 'bad suggest';
    out.suggest = { from, to };
  }
  return out;
}

// One message per new comment, in a shape Slack, Discord, Teams and plain
// receivers accept. Only https:, or http: on this machine.
function webhookAllowed(url) {
  try {
    const u = new URL(url);
    return u.protocol === 'https:' || (u.protocol === 'http:' && ['localhost', '127.0.0.1', '[::1]'].includes(u.hostname));
  } catch (e) {
    return false;
  }
}

// The page the comment was made on, without its query (it can hold the owner key).
function pageUrl(referer, origin) {
  for (const [value, whole] of [[referer, true], [origin, false]]) {
    try {
      const u = new URL(value);
      if (u.protocol === 'http:' || u.protocol === 'https:') return u.origin + (whole ? u.pathname : '/');
    } catch (e) {}
  }
  return '';
}

function webhookMessage(slug, c, page) {
  const safe = (s) => String(s).replace(/</g, '\u2039').replace(/>/g, '\u203a');
  let text = `New ${c.parent ? 'reply' : 'comment'} on ${slug} by ${safe(c.name)}: ${safe(c.text)}`;
  if (c.suggest) text += `\nCHANGE "${safe(c.suggest.from)}" -> "${safe(c.suggest.to)}"`;
  if (page) text += `\n${page}#ac-${c.parent || c.id}`;
  text = text.slice(0, 1900);
  return { text, content: text, allowed_mentions: { parse: [] } };
}

function notify(url, slug, c, page) {
  return fetch(url, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(webhookMessage(slug, c, page)),
    redirect: 'manual',
    signal: AbortSignal.timeout(5000),
  }).catch(() => {});
}

async function readArray(env, key) {
  const raw = await env.COMMENTS.get(key);
  if (!raw) return [];
  try {
    const v = JSON.parse(raw);
    return Array.isArray(v) ? v : [];
  } catch (e) {
    return [];
  }
}

async function listIds(env, slug) {
  const prefix = `c:${slug}:`;
  const ids = [];
  let cursor;
  do {
    const page = await env.COMMENTS.list({ prefix, cursor });
    for (const k of page.keys) ids.push(k.name.slice(prefix.length));
    cursor = page.list_complete ? undefined : page.cursor;
  } while (cursor);
  return ids;
}

function byTime(a, b) {
  return a.at < b.at ? -1 : a.at > b.at ? 1 : 0;
}

// Rebuild the summary: previous summary + every per-comment key + the new
// comment, minus anything the owner deleted. Two readers posting at the same
// moment both rebuild, and the one that writes last may have listed the keys
// before the other's comment existed. So after writing, list again, and go
// round once more if a comment appeared that the summary lacks.
async function rebuild(env, slug, fresh) {
  const deleted = new Set(await readArray(env, `deleted:${slug}`));
  let ids = await listIds(env, slug);
  for (let round = 0; round < 3; round++) {
    const summary = await readArray(env, `comments:${slug}`);
    const byId = new Map();
    for (const c of summary) if (c && c.id) byId.set(c.id, c);
    if (fresh) byId.set(fresh.id, fresh);
    const missing = ids.filter((id) => !byId.has(id) && !deleted.has(id));
    const got = await Promise.all(missing.map((id) => env.COMMENTS.get(`c:${slug}:${id}`)));
    got.forEach((raw) => {
      if (!raw) return;
      try {
        const c = JSON.parse(raw);
        if (c && c.id) byId.set(c.id, c);
      } catch (e) {}
    });
    const all = [...byId.values()].filter((c) => !deleted.has(c.id)).sort(byTime);
    await env.COMMENTS.put(`comments:${slug}`, JSON.stringify(all));
    const written = new Set(all.map((c) => c.id));
    ids = await listIds(env, slug);
    if (ids.every((id) => written.has(id) || deleted.has(id))) return all;
  }
}

async function readBody(request) {
  const len = Number(request.headers.get('content-length') || 0);
  if (len > MAX_BODY_BYTES) return { error: 'comment too large', status: 413 };
  try {
    const raw = await request.text();
    if (byteLength(raw) > MAX_BODY_BYTES) return { error: 'comment too large', status: 413 };
    const body = JSON.parse(raw);
    if (!body || typeof body !== 'object') return { error: 'bad json', status: 400 };
    return { body };
  } catch (e) {
    return { error: 'bad json', status: 400 };
  }
}

// Delete one comment, and its replies when it is a top comment. Same moves as
// `comments_cli.py delete`: each record goes to the trash, its id onto the
// deleted list, its key is removed, and the summary is rewritten without it.
// Resolves to the deleted ids, or null when the comment does not exist.
async function remove(env, slug, id) {
  const summary = await readArray(env, `comments:${slug}`);
  const records = new Map();
  for (const c of summary) if (c && c.id) records.set(c.id, c);
  const missing = (await listIds(env, slug)).filter((k) => !records.has(k));
  const got = await Promise.all(missing.map((k) => env.COMMENTS.get(`c:${slug}:${k}`)));
  got.forEach((raw) => {
    if (!raw) return;
    try {
      const c = JSON.parse(raw);
      if (c && c.id) records.set(c.id, c);
    } catch (e) {}
  });
  const deleted = new Set(await readArray(env, `deleted:${slug}`));
  const target = records.get(id);
  if (!target || deleted.has(id)) return null;
  const gone = [id, ...[...records.values()].filter((c) => c.parent === id).map((c) => c.id)];
  await Promise.all(gone.map((g) => env.COMMENTS.put(`trash:${slug}:${g}`, JSON.stringify(records.get(g)))));
  gone.forEach((g) => deleted.add(g));
  await env.COMMENTS.put(`deleted:${slug}`, JSON.stringify([...deleted].sort()));
  await Promise.all(gone.map((g) => env.COMMENTS.delete(`c:${slug}:${g}`)));
  const drop = new Set(gone);
  await env.COMMENTS.put(`comments:${slug}`, JSON.stringify(summary.filter((c) => c && !drop.has(c.id))));
  return gone;
}

export async function onRequest(context) {
  const { request, env } = context;
  const cors = corsFor(request, env);
  if (request.method === 'OPTIONS') {
    if (!cors) return new Response(null, { status: 204 });
    return new Response(null, {
      status: 204,
      headers: {
        ...cors,
        'access-control-allow-methods': 'GET, POST, DELETE, OPTIONS',
        'access-control-allow-headers': 'content-type, authorization',
        'access-control-max-age': '86400',
      },
    });
  }
  const reply = (data, status = 200) => json(data, status, cors);
  if (!env.COMMENTS) return reply({ error: 'KV binding COMMENTS missing' }, 500);
  const url = new URL(request.url);

  if (request.method === 'GET') {
    if (url.searchParams.get('info')) {
      const hook = !!env.WEBHOOK_URL && webhookAllowed(env.WEBHOOK_URL);
      return reply({ info: { version: VERSION, owner: !!env.OWNER_KEY, webhook: hook } });
    }
    const slug = url.searchParams.get('slug') || '';
    if (!SLUG_RE.test(slug)) return reply({ error: 'bad slug' }, 400);
    return reply({ comments: await readArray(env, `comments:${slug}`) });
  }

  if (request.method === 'POST') {
    const read = await readBody(request);
    if (read.error) return reply({ error: read.error }, read.status);
    const body = read.body;

    const slug = clean(body.slug, 80);
    if (!SLUG_RE.test(slug)) return reply({ error: 'bad slug' }, 400);
    const text = clean(body.text, 1000, true);
    if (!text) return reply({ error: 'empty comment' }, 400);
    const name = clean(body.name, 60);
    if (!name) return reply({ error: 'name required' }, 400);

    const summary = await readArray(env, `comments:${slug}`);
    if (summary.length >= MAX_PER_SLUG) return reply({ error: 'comment limit reached for this page' }, 429);

    // Replies are one level deep, as in Figma: a reply to a reply joins the
    // thread of the comment at the top.
    let parent = null;
    if (body.parent != null && body.parent !== '') {
      parent = clean(body.parent, 24);
      if (!ID_RE.test(parent)) return reply({ error: 'bad parent' }, 400);
      let p = summary.find((c) => c.id === parent);
      if (!p) {
        const raw = await env.COMMENTS.get(`c:${slug}:${parent}`);
        if (raw) { try { p = JSON.parse(raw); } catch (e) {} }
      }
      // Not found yet can simply be replication lag, so the reply is kept.
      if (p && p.parent) parent = p.parent;
    }

    const more = extras(body, parent);
    if (typeof more === 'string') return reply({ error: more }, 400);

    const c = {
      id: Date.now().toString(36) + Math.random().toString(36).slice(2, 8),
      parent,
      name,
      text,
      where: clean(body.where, 200),
      anchor: parent ? null : cleanAnchor(body.anchor),
      state: parent ? null : cleanState(body.state),
      at: new Date().toISOString(),
      ...more,
    };
    const key = newKey();
    await env.COMMENTS.put(`k:${slug}:${c.id}`, await sha256(key));
    await env.COMMENTS.put(`c:${slug}:${c.id}`, JSON.stringify(c));
    try {
      await rebuild(env, slug, c);
    } catch (e) {
      // The comment is already safe in its own key; the next POST or
      // `comments_cli.py repair` folds it into the summary.
    }
    // Sent after the answer: a slow or broken receiver never costs the reader.
    const hook = env.WEBHOOK_URL;
    if (hook && webhookAllowed(hook)) {
      const sent = notify(hook, slug, c, pageUrl(request.headers.get('referer'), request.headers.get('origin')));
      if (context.waitUntil) context.waitUntil(sent);
    }
    return reply({ comment: c, key });
  }

  if (request.method === 'DELETE') {
    const read = await readBody(request);
    if (read.error) return reply({ error: read.error }, read.status);
    const body = read.body;
    const slug = clean(body.slug, 80);
    if (!SLUG_RE.test(slug)) return reply({ error: 'bad slug' }, 400);
    const id = clean(body.id, 24);
    if (!ID_RE.test(id)) return reply({ error: 'bad id' }, 400);
    let allowed = await sameSecret(bearer(request), env.OWNER_KEY);
    if (!allowed) {
      const key = clean(body.key, 64);
      const stored = KEY_RE.test(key) ? await env.COMMENTS.get(`k:${slug}:${id}`) : null;
      allowed = !!stored && (await sha256(key)) === stored;
    }
    if (!allowed) return reply({ error: 'only the author or the page owner can delete this comment' }, 403);
    const gone = await remove(env, slug, id);
    if (!gone) return reply({ error: 'no such comment' }, 404);
    return reply({ deleted: gone });
  }

  return reply({ error: 'method not allowed' }, 405);
}
