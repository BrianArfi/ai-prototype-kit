# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""Publishing: kit.json, the site in .kit-build/, Cloudflare Pages, and the one step `publish`.

kit.json, paths relative to it:

    {"project": "my-prototypes",      Cloudflare Pages project name, also the subdomain
     "title": "Prototypes",           heading of the index page
     "comments": true,                pinned comments on every page (default true)
     "index": true,                   an index page at / (default true)
     "pages": [{"name": "Coffee order", "source": "coffee.md",      text file or HTML
                "description": "optional", "slug": "optional", "comments": true}]}

Credentials come from the environment only: CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID.
"""
import base64
import glob
import hashlib
import html as htmllib
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import Stop
from .vendored import COMMENTS, ME, comment_words, load

CLIENT = COMMENTS / 'assets' / 'artifact-comments.js'
FUNCTION = COMMENTS / 'assets' / 'functions' / 'api' / 'comments.js'
SERVER = COMMENTS / 'assets' / 'server' / 'server.mjs'
CLI = COMMENTS / 'scripts' / 'comments_cli.py'
CONFIG_NAME = 'kit.json'
BUILD_DIR = '.kit-build'
RESERVED = ('index', 'artifact-comments', 'api', 'functions')
SECRETS = ('CLOUDFLARE_API_TOKEN', 'CF_API_TOKEN', 'ARTIFACT_COMMENTS_TOKEN')


# ---------------------------------------------------------------- secrets and private paths
def redact(text, extra=()):
    """`text` without any token value. Every captured output goes through here before it is cut or printed."""
    values = [os.environ.get(k, '') for k in SECRETS] + list(extra)
    values = {v for x in values if x for v in (x, x.strip()) if len(v) >= 4}
    for v in sorted(values, key=len, reverse=True):
        text = text.replace(v, '[token hidden]')
    return text


def _home_pattern():
    home = Path.home()
    if home.parent == home:
        return None
    sep = r'(?:[\\/]|%5[Cc]|%2[Ff])+'
    parts = [p for p in re.split(r'[\\/]+', str(home)) if p]
    body = [re.escape(p).replace(r'\ ', r'(?:\ |%20)') for p in parts]
    if re.match(r'[A-Za-z]:$', parts[0]):               # also /c/Users/me, as Git Bash writes it
        body[0] = r'(?:%s(?::|%%3A)|(?<![\w.])[\\/]%s)' % (parts[0][0], parts[0][0])
        start = ''
    else:
        start = r'(?<![\w.-])' + sep
    flags = re.I if os.name == 'nt' or sys.platform == 'darwin' else 0
    return re.compile(start + sep.join(body) + r'(?![\w-]|\.\w)', flags)


def embedded(page):
    """The text file a built page carries inside, or None."""
    m = re.search(r'<script type="text/plain" id="kit-source">([A-Za-z0-9+/=]*)</script>', page)
    if m:
        return base64.b64decode(m.group(1)).decode('utf-8', 'replace')
    m = re.search(r'<script type="text/plain" id="deck-source">(.*?)</script>', page, re.S)
    return m.group(1).replace('&lt;', '<').replace('&amp;', '&') if m else None


def refuse_home(text, label):
    """Stop when the text, or the text file inside it, holds the path of the home folder."""
    pattern = _home_pattern()
    if not pattern:
        return
    inside = embedded(text)
    for where, body in (('the text inside %s' % label, inside), (label, text)):
        if body is None:
            continue
        m = pattern.search(body)
        if m:
            raise Stop('refused: %s, line %d holds the path of your home folder, which would become public. '
                       'Take it out, build again, then run this again.' % (where, body.count('\n', 0, m.start()) + 1))


# ---------------------------------------------------------------- kit.json
def slugify(name):
    out = ''.join(c.lower() if c.isascii() and c.isalnum() else '-' for c in name)
    while '--' in out:
        out = out.replace('--', '-')
    return out.strip('-')[:80] or 'page'


def find_config(path, start=None):
    if path:
        p = os.path.abspath(os.path.expanduser(path))
        return os.path.join(p, CONFIG_NAME) if os.path.isdir(p) else p
    first = here = os.path.abspath(start or os.getcwd())
    while True:
        cand = os.path.join(here, CONFIG_NAME)
        if os.path.isfile(cand):
            return cand
        up = os.path.dirname(here)
        if up == here:
            return os.path.join(first, CONFIG_NAME)
        here = up


def _json(path):
    try:
        with open(path, encoding='utf-8-sig') as fh:
            data = json.load(fh)
    except (OSError, ValueError) as e:
        raise Stop('cannot read %s: %s. Fix the file, then run this again.' % (path, e))
    if not isinstance(data, dict):
        raise Stop('%s must hold one {...} object' % path)
    return data


def load_config(path):
    if not os.path.isfile(path):
        raise Stop('no %s at %s. Make one: %s init --project my-prototypes' % (CONFIG_NAME, path, ME))
    cfg = _json(path)
    project = cfg.get('project', '')
    if not project or slugify(project) != project:
        raise Stop('"project" in %s must be lowercase letters, digits and dashes (got %r)' % (path, project))
    seen = {}
    for p in cfg.get('pages', []):
        if not p.get('name') or not p.get('source'):
            raise Stop('every page in %s needs "name" and "source": %s' % (path, p))
        p['slug'] = slugify(p.get('slug') or p['name'])
        if p['slug'] in RESERVED:
            raise Stop('slug "%s" is reserved. Give the page another name or a "slug" in %s' % (p['slug'], path))
        if p['slug'] in seen:
            raise Stop('two pages in %s share the slug "%s": %s and %s' % (path, p['slug'], seen[p['slug']], p['name']))
        seen[p['slug']] = p['name']
    return cfg


def save_json(path, data):
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write('\n')


def put_page(path, entry):
    """Add the page to kit.json as the user wrote it. Same slug: replaced in place, so the link stays."""
    raw = _json(path)
    pages = raw.setdefault('pages', [])
    slug = slugify(entry.get('slug') or entry['name'])
    for i, p in enumerate(pages):
        if slugify(p.get('slug') or p.get('name', '')) == slug:
            pages[i] = dict(p, **entry)
            save_json(path, raw)
            return True
    pages.append(entry)
    save_json(path, raw)
    return False


def relative(source, cfg_path):
    try:
        return os.path.relpath(source, os.path.dirname(cfg_path)).replace(os.sep, '/')
    except ValueError:
        raise Stop('%s is on another drive than %s. Copy the page next to kit.json.' % (source, cfg_path))


def dirs(cfg_path):
    base = os.path.dirname(cfg_path)
    build = os.path.join(base, BUILD_DIR)
    return base, build, os.path.join(build, '_site')


def site_url(cfg):
    return 'https://%s.pages.dev' % cfg['project']


def read_state(build):
    p = os.path.join(build, 'state.json')
    return _json(p) if os.path.isfile(p) else {}


def write_state(build, state):
    os.makedirs(build, exist_ok=True)
    save_json(os.path.join(build, 'state.json'), state)


def read_page(path):
    try:
        with open(path, encoding='utf-8-sig') as fh:
            return fh.read()
    except (OSError, UnicodeDecodeError) as e:
        raise Stop('cannot read %s: %s' % (path, e))


# ---------------------------------------------------------------- the site
KIT = None                       # the kit.py module, set by register()


def built(src):
    """The HTML file of a page. A text file is built first when its HTML is missing or older."""
    src = Path(src)
    if src.suffix.lower() in ('.html', '.htm'):
        return src
    out = src.with_suffix('.html')
    if out.exists():
        if embedded(read_page(out)) is None:
            raise Stop('%s was not built by kit.py, so it will not be overwritten. Name that file in kit.json instead.' % out)
        if out.stat().st_mtime >= src.stat().st_mtime:
            return out
    if KIT.main(['build', str(src), '--no-check']):
        raise Stop('%s has problems (above): fix the text file first' % src.name)
    return out


def with_comments(page_html, slug):
    """Add the comment script before the last </body>, unless the page has that script tag already."""
    tool = load('kit_comment_page', COMMENTS / 'scripts' / 'page.py')
    if tool.client_tags(page_html):
        return page_html
    tag = '<script src="/artifact-comments.js" data-slug="%s" defer></script>' % slug
    return tool.before_body_end(page_html, tag)


INDEX = '''<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>@TITLE@</title>
<style>
:root{--bg:#fafaf8;--ink:#1b1f1d;--muted:#5f6763;--line:#e3e5e1;--card:#fff;--accent:#2f6fde}
@media (prefers-color-scheme:dark){:root{--bg:#111413;--ink:#e8ebe9;--muted:#98a19c;--line:#262b29;--card:#181c1a;--accent:#7aa7ff}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;padding:64px 20px}
.wrap{max-width:760px;margin:0 auto}
h1{font-size:34px;line-height:1.2;margin:0 0 8px}
.sub{color:var(--muted);margin:0 0 36px}
.card{display:flex;justify-content:space-between;gap:20px;align-items:center;background:var(--card);
border:1px solid var(--line);border-radius:12px;padding:18px 20px;margin-bottom:12px;color:inherit;text-decoration:none}
.card:hover{border-color:var(--accent)}
.card h2{font-size:18px;margin:0 0 4px}
.card p{margin:0;color:var(--muted);font-size:14px}
.upd{color:var(--muted);font:12px ui-monospace,Menlo,monospace;white-space:nowrap}
footer{margin-top:40px;color:var(--muted);font-size:13px}
</style></head><body><div class="wrap">
<h1>@TITLE@</h1>
<p class="sub">Open a page, press <b>Comment</b> at the bottom right, and click the part you mean.</p>
@CARDS@
<footer>Published @STAMP@. Links are unlisted and not indexed by search engines.</footer>
</div></body></html>
'''


def build_index(cfg, entries):
    cards = []
    for e in entries:
        desc = '<p>%s</p>' % htmllib.escape(e['description']) if e.get('description') else ''
        cards.append('<a class="card" href="/%s"><div><h2>%s</h2>%s</div><span class="upd">%s</span></a>'
                     % (e['slug'], htmllib.escape(e['name']), desc, e['updated']))
    return (INDEX.replace('@TITLE@', htmllib.escape(cfg.get('title') or 'Prototypes'))
            .replace('@STAMP@', datetime.now(timezone.utc).strftime('%d %B %Y'))
            .replace('@CARDS@', '\n'.join(cards)))


def assemble(cfg_path, public=False, quiet=False):
    """Write .kit-build/_site. public=True (it will be uploaded) refuses the home folder path, before writing."""
    cfg = load_config(cfg_path)
    base, build, site = dirs(cfg_path)
    entries, files = [], {}
    for p in cfg.get('pages', []):
        src = os.path.join(base, p['source'])
        if not os.path.isfile(src):
            print('SKIP (missing, not in the site): %s' % p['source'])
            continue
        page = read_page(built(src))
        if public:
            refuse_home(page, p['source'])
        on = cfg.get('comments', True) and p.get('comments', True)
        if on:
            page = with_comments(page, p['slug'])
        files[p['slug'] + '.html'] = page
        mtime = datetime.fromtimestamp(os.path.getmtime(src), timezone.utc)
        entries.append({'name': p['name'], 'slug': p['slug'], 'source': p['source'],
                        'description': p.get('description', ''), 'comments': on,
                        'updated': mtime.strftime('%d %b %Y'),
                        'sha256_16': hashlib.sha256(page.encode('utf-8')).hexdigest()[:16]})
    if not entries:
        raise Stop('nothing to build: add a page first, %s add "Name" page.html' % ME)
    if cfg.get('index', True):
        files['index.html'] = build_index(cfg, entries)
        if public:
            refuse_home(files['index.html'], 'the index page (a title or description in kit.json)')
    comments = any(e['comments'] for e in entries)
    if comments and not (CLIENT.is_file() and FUNCTION.is_file()):
        raise Stop('the comment files are missing from %s. Install the skill again.' % COMMENTS)

    func_dir = os.path.join(build, 'functions')
    for old in (site, func_dir):
        if os.path.isdir(old):
            shutil.rmtree(old)
    os.makedirs(site)
    with open(os.path.join(build, '.gitignore'), 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('*\n')
    for name, text in files.items():
        with open(os.path.join(site, name), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(text)
    if comments:
        shutil.copyfile(CLIENT, os.path.join(site, 'artifact-comments.js'))
        os.makedirs(os.path.join(func_dir, 'api'))
        with open(os.path.join(func_dir, 'api', 'comments.js'), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write('// GENERATED COPY of artifact-comments functions/api/comments.js, written by kit.py.\n'
                     + FUNCTION.read_text(encoding='utf-8'))

    state = {'project': cfg['project'], 'url': site_url(cfg),
             'built': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'pages': entries}
    old = read_state(build)
    for k in ('deployed', 'comments_bound'):
        if k in old:
            state[k] = old[k]
    write_state(build, state)
    if not quiet:
        for e in entries[:20]:
            print('/%s <- %s%s' % (e['slug'], e['source'], '' if e['comments'] else ' (no comments)'))
        if len(entries) > 20:
            print('and %d more' % (len(entries) - 20))
        print('built %d page(s) into %s' % (len(entries), site))
    return state


# ---------------------------------------------------------------- Cloudflare
def credentials():
    tok = os.environ.get('CLOUDFLARE_API_TOKEN') or os.environ.get('CF_API_TOKEN') or ''
    acct = os.environ.get('CLOUDFLARE_ACCOUNT_ID') or os.environ.get('CF_ACCOUNT_ID') or ''
    return tok.strip(), acct.strip()


def need_credentials():
    tok, acct = credentials()
    missing = [n for n, v in (('CLOUDFLARE_API_TOKEN', tok), ('CLOUDFLARE_ACCOUNT_ID', acct)) if not v]
    if missing:
        raise Stop('cannot publish, not set: %s. You need a Cloudflare account: token from '
                   'https://dash.cloudflare.com/profile/api-tokens (Cloudflare Pages: Edit, Workers KV Storage: Edit), '
                   'account id on the dashboard home page. Set both in your shell, then run this again.'
                   % ' and '.join(missing))
    return tok, acct


def find_npx():
    for name in ('npx', 'npx.cmd'):
        found = shutil.which(name)
        if found:
            return found
    cands = ['/opt/homebrew/bin/npx', '/usr/local/bin/npx', os.path.expanduser('~/.volta/bin/npx')]
    cands += sorted(glob.glob(os.path.expanduser('~/.nvm/versions/node/*/bin/npx')), reverse=True)
    for c in cands:
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    raise Stop('npx not found. Install Node.js (https://nodejs.org), then run this again.')


def wrangler_cmd(npx):
    """Prefer a wrangler that npx already downloaded: it starts at once, where
    `npx --yes wrangler@4` asks the registry first and can hang on a slow link."""
    node = shutil.which('node')
    if node:
        roots = [os.path.expanduser('~/.npm/_npx')]
        if os.environ.get('LOCALAPPDATA'):
            roots.append(os.path.join(os.environ['LOCALAPPDATA'], 'npm-cache', '_npx'))
        best = None
        for root in roots:
            for entry in glob.glob(os.path.join(root, '*', 'node_modules', 'wrangler', 'bin', 'wrangler.js')):
                try:
                    with open(os.path.join(os.path.dirname(os.path.dirname(entry)), 'package.json'),
                              encoding='utf-8') as fh:
                        parts = json.load(fh).get('version', '').split('.')
                except (OSError, ValueError):
                    continue
                if parts[0] == '4':
                    key = [int(x) for x in parts if x.isdigit()]
                    if best is None or key > best[0]:
                        best = (key, entry)
        if best:
            return [node, best[1]]
    return [npx, '--yes', 'wrangler@4']


def run(cmd, cwd, env, timeout=600):
    """(exit code, output). The output is UTF-8 and has no token value in it."""
    try:
        r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, encoding='utf-8',
                           errors='replace', timeout=timeout, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise Stop('no answer after %d seconds from %s. Check the network, then run this again.'
                   % (timeout, os.path.basename(cmd[0])))
    except OSError as e:
        raise Stop('cannot run %s: %s' % (cmd[0], e))
    return r.returncode, redact((r.stdout or '') + (r.stderr or '')).strip()


def upload(cfg_path, skip_setup=False):
    """Upload the assembled site. Returns the state."""
    cfg = load_config(cfg_path)
    base, build, site = dirs(cfg_path)
    project = cfg['project']
    state = read_state(build)
    tok, acct = need_credentials()
    npx = find_npx()
    wrangler = wrangler_cmd(npx)
    env = dict(os.environ)
    env.update({'CLOUDFLARE_API_TOKEN': tok, 'CLOUDFLARE_ACCOUNT_ID': acct, 'CF_API_TOKEN': tok,
                'CF_ACCOUNT_ID': acct, 'PYTHONIOENCODING': 'utf-8', 'PYTHONDONTWRITEBYTECODE': '1'})
    env['PATH'] = os.path.dirname(npx) + os.pathsep + env.get('PATH', '')

    # 1. The project must exist before the first upload.
    _, listed = run(wrangler + ['pages', 'project', 'list'], build, env, 300)
    if project not in listed:
        print("creating Cloudflare Pages project '%s' ..." % project)
        code, out = run(wrangler + ['pages', 'project', 'create', project, '--production-branch', 'main'],
                        build, env, 300)
        # A token without Pages:Read lists no projects, so create reports an
        # existing project as a conflict (code 8000002). That is fine.
        if code != 0 and 'already exists' not in out and '8000002' not in out:
            raise Stop('could not create the Pages project:\n' + out[-1500:])

    # 2. Comments need a KV store bound to the project. Once per project.
    if any(p.get('comments') for p in state.get('pages', [])) and not state.get('comments_bound') and not skip_setup:
        print('connecting the comment store (Workers KV) to the project ...')
        code, out = run([sys.executable, str(CLI), '--namespace-title', project + '-comments',
                         'setup', '--project', project], build, env, 300)
        if code != 0:
            raise Stop('comment store setup failed:\n%s\nCheck the token has Workers KV Storage: Edit, '
                       'or add --skip-comments-setup.' % out[-1500:])
        state['comments_bound'] = True
        write_state(build, state)

    # 3. Upload. functions/ is picked up from the working directory.
    print("uploading to Cloudflare Pages project '%s' ..." % project)
    sys.stdout.flush()
    code, out = run(wrangler + ['pages', 'deploy', '_site', '--project-name', project,
                                '--branch', 'main', '--commit-dirty=true'], build, env, 900)
    if code != 0:
        raise Stop('the upload failed (wrangler exit %d):\n%s' % (code, out[-1500:]))
    for line in [x for x in out.splitlines() if x.strip()][-3:]:
        print('wrangler: ' + line.strip()[:200])
    state['deployed'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
    write_state(build, state)
    return state


def would_run(state, cfg, build):
    project = cfg['project']
    print('--dry-run: nothing uploaded. Deploy would run, from %s:' % build)
    print('  wrangler pages deploy _site --project-name %s --branch main --commit-dirty=true' % project)
    if any(p.get('comments') for p in state['pages']) and not state.get('comments_bound'):
        print('  and first: comments_cli.py --namespace-title %s-comments setup --project %s' % (project, project))
    for e in state['pages'][:20]:
        print('  %s/%s' % (site_url(cfg), e['slug']))
    if len(state['pages']) > 20:
        print('  and %d more' % (len(state['pages']) - 20))


# ---------------------------------------------------------------- commands
def cmd_init(a, kit):
    path = find_config(a.config) if a.config else os.path.join(os.getcwd(), CONFIG_NAME)
    if os.path.exists(path) and not a.force:
        raise Stop('%s is there. Add --force to overwrite it.' % path)
    save_json(path, {'project': slugify(a.project), 'title': a.title or 'Prototypes', 'comments': True,
                     'index': True, 'pages': []})
    print('wrote %s\nnext: %s add "Page name" path/to/page.html' % (path, ME))
    return 0


def cmd_add(a, kit):
    path = find_config(a.config)
    cfg = load_config(path)
    src = os.path.abspath(a.source)
    if not os.path.isfile(src):
        raise Stop('%s does not exist' % a.source)
    slug = slugify(a.slug or a.name)
    if slug in RESERVED:
        raise Stop('slug "%s" is reserved. Pick another name or add --slug.' % slug)
    entry = {'name': a.name, 'source': relative(src, path)}
    if a.slug:
        entry['slug'] = slug
    if a.description:
        entry['description'] = a.description
    if a.no_comments:
        entry['comments'] = False
    hit = put_page(path, entry)
    print('%s "%s" -> %s/%s' % ('updated' if hit else 'added', a.name, site_url(cfg), slug))
    return 0


def cmd_site(a, kit):
    assemble(find_config(a.config))
    return 0


def cmd_deploy(a, kit):
    path = find_config(a.config)
    cfg = load_config(path)
    if not a.dry_run:
        need_credentials()
    state = assemble(path, public=True, quiet=not a.dry_run)
    if a.dry_run:
        would_run(state, cfg, dirs(path)[1])
        return 0
    state = upload(path, a.skip_comments_setup)
    print('LIVE %s' % site_url(cfg))
    for e in state['pages'][:20]:
        print('  %s: %s/%s' % (e['name'], site_url(cfg), e['slug']))
    if len(state['pages']) > 20:
        print('  and %d more, %s list' % (len(state['pages']) - 20, ME))
    print('The links stay the same when you publish again.')
    return 0


def _node():
    node = shutil.which('node')
    version = ''
    if node:
        version = subprocess.run([node, '--version'], capture_output=True, text=True).stdout.strip()
    m = re.match(r'v(\d+)\.(\d+)', version)
    if not m or (int(m.group(1)), int(m.group(2))) < (22, 13):
        raise Stop('serve needs Node.js 22.13 or later (found: %s). Install it from https://nodejs.org'
                   % (version or 'none'))
    return node


def cmd_serve(a, kit):
    path = find_config(a.config)
    assemble(path, quiet=True)
    base, build, site = dirs(path)
    cmd = [_node(), '--no-warnings=ExperimentalWarning', str(SERVER), '--static', site,
           '--db', os.path.join(build, 'comments.db'), '--port', str(a.port)]
    env = dict(os.environ)
    if a.token:
        env['ARTIFACT_COMMENTS_TOKEN'] = a.token        # not on the command line, where other programs see it
    print('serving on http://127.0.0.1:%d/ (Ctrl+C to stop)' % a.port)
    sys.stdout.flush()
    try:
        return subprocess.call(cmd, env=env)
    except KeyboardInterrupt:
        return 0


def cmd_list(a, kit):
    path = find_config(a.config)
    cfg = load_config(path)
    state = read_state(dirs(path)[1])
    pages = cfg.get('pages', [])
    if a.json:
        print(json.dumps({'project': cfg['project'], 'url': site_url(cfg), 'deployed': state.get('deployed'),
                          'pages': [{'name': p['name'], 'url': '%s/%s' % (site_url(cfg), p['slug']),
                                     'source': p['source']} for p in pages]}, separators=(',', ':')))
        return 0
    print('%s -> %s (%s)' % (cfg['project'], site_url(cfg),
                             'last deploy ' + state['deployed'] if state.get('deployed') else 'not deployed yet'))
    shown = pages if a.all else pages[:20]
    for p in shown:
        print('  %s: %s/%s <- %s' % (p['name'], site_url(cfg), p['slug'], p['source']))
    if len(pages) > len(shown):
        print('  and %d more, --all to see them' % (len(pages) - len(shown)))
    return 0


def cmd_comments(a, kit):
    path = find_config(a.config)
    cfg = load_config(path)
    cmd = [sys.executable, str(CLI)]
    if a.backend == 'node':
        cmd += ['--backend', 'node']
    cmd += ['list', '--base', a.base or site_url(cfg)]
    for s in [a.slug] if a.slug else [p['slug'] for p in cfg.get('pages', [])]:
        cmd += ['--slug', s]
    for p in cfg.get('pages', []):
        cmd += ['--title', '%s=%s' % (p['slug'], p['name'])]
    env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONDONTWRITEBYTECODE='1')
    code, out = run(cmd, os.path.dirname(path), env, 300)
    print(comment_words(out))
    return code


# ---------------------------------------------------------------- publish, in one step
def _default_project(path):
    digest = hashlib.sha256(str(path).encode('utf-8')).hexdigest()[:6]
    return '%s-%s' % (slugify(path.stem)[:40].strip('-'), digest)


def _plan(a):
    """Everything publish will do, worked out without writing anything."""
    path = Path(a.file).resolve()
    if not path.is_file():
        raise Stop('no such file: %s. Make one: %s new mockup %s' % (a.file, ME, a.file))
    is_html = path.suffix.lower() in ('.html', '.htm')
    out = path if is_html else path.with_suffix('.html')
    text = read_page(path)
    refuse_home(text, path.name)
    if not is_html and out.exists() and embedded(read_page(out)) is None:
        raise Stop('%s is there and was not built by kit.py, so publish will not overwrite it. '
                   'Publish it itself: %s publish "%s"' % (out.name, ME, out))
    cfg_path = find_config(a.config, str(path.parent))
    exists = os.path.isfile(cfg_path)
    if exists:
        cfg = load_config(cfg_path)
        if a.project and slugify(a.project) != cfg['project']:
            raise Stop('%s says project "%s". Drop --project, or change it in that file.' % (cfg_path, cfg['project']))
    else:
        cfg = {'project': slugify(a.project) if a.project else _default_project(path), 'comments': True,
               'index': True, 'pages': []}
    base = os.path.dirname(cfg_path)
    mine = os.path.normcase(str(out))
    old = next((p for p in cfg.get('pages', [])                       # kit.json may name the text or its HTML
                if os.path.normcase(str(Path(base, p['source']).resolve().with_suffix(out.suffix))) == mine), None)
    name = a.name or (old['name'] if old else path.stem.replace('-', ' ').replace('_', ' ').strip().capitalize())
    slug = old['slug'] if old else slugify(name)
    if slug in RESERVED:
        raise Stop('a page cannot be called "%s". Add --name "Another name".' % slug)
    entry = {'name': name, 'source': old['source'] if old else relative(str(out), cfg_path)}
    if old and old['slug'] != slugify(name):
        entry['slug'] = slug
    carries = not is_html or embedded(text) is not None
    return {'path': path, 'html': is_html, 'out': out, 'cfg': cfg, 'cfg_path': cfg_path, 'exists': exists,
            'entry': entry, 'slug': slug, 'old': old, 'carries': carries}


def _config_flag(a):
    return ' --config "%s"' % os.path.abspath(a.config) if a.config else ''


def _preview(a, plan):
    cfg, url, base = plan['cfg'], site_url(plan['cfg']), os.path.dirname(plan['cfg_path'])
    print('Nothing was written or uploaded. Publishing would make this public:')
    pages = [p for p in cfg.get('pages', []) if p['slug'] != plan['slug']]
    mine = next((p for p in cfg.get('pages', []) if p['slug'] == plan['slug']), None)
    note = 'carries its own text file inside, anyone can read it' if plan['carries'] else 'as it is'
    if mine and not plan['old']:
        note += '; replaces %s at this link' % mine['source']
    print('  %s/%s <- %s (%s)' % (url, plan['slug'], plan['path'].name, note))
    for p in pages:
        src = os.path.join(base, p['source'])
        if not os.path.isfile(src):
            print('  %s/%s <- %s (file missing: left out of the site)' % (url, p['slug'], p['source']))
            continue
        other = read_page(src)
        refuse_home(other, p['source'])
        print('  %s/%s <- %s%s' % (url, p['slug'], p['source'],
                                  ' (carries its own text file inside)' if embedded(other) is not None else ''))
    if cfg.get('index', True):
        print('  %s/ <- an index that lists every page' % url)
    print('Anybody with a link can open it, no password%s.'
          % (', and can read and write comments' if cfg.get('comments', True) else ''))
    cmd = '%s publish "%s" --project %s' % (ME, plan['path'], cfg['project'])
    if a.name:
        cmd += ' --name "%s"' % a.name
    cmd += _config_flag(a) + (' --skip-comments-setup' if a.skip_comments_setup else '')
    print('To publish: %s --yes' % cmd)


def cmd_publish(a, kit):
    plan = _plan(a)
    if not a.yes and not a.dry_run:
        _preview(a, plan)
        return 0
    if a.yes:                       # fail before anything is built
        need_credentials()
        find_npx()

    out, path = plan['out'], plan['path']
    if not plan['html']:
        fresh = (out.exists() and out.stat().st_mtime >= path.stat().st_mtime
                 and (embedded(read_page(out)) or '').replace('\r\n', '\n') == read_page(path).replace('\r\n', '\n'))
        if not fresh:
            code = kit.main(['build', str(path), '--no-check'])
            if code:
                print('not published: fix the text file first', file=sys.stderr)
                return code
    cfg, cfg_path = plan['cfg'], plan['cfg_path']
    base = os.path.dirname(cfg_path)
    refuse_home(read_page(out), out.name)
    for p in cfg.get('pages', []):
        src = os.path.join(base, p['source'])
        if p['slug'] != plan['slug'] and os.path.isfile(src):
            refuse_home(read_page(src), p['source'])

    if not plan['exists']:
        save_json(cfg_path, {'project': cfg['project'], 'title': 'Prototypes', 'comments': True, 'index': True,
                             'pages': []})
        print('wrote %s' % cfg_path)
    put_page(cfg_path, plan['entry'])
    state = assemble(cfg_path, public=True, quiet=True)
    if a.dry_run:
        would_run(state, cfg, dirs(cfg_path)[1])
        return 0
    upload(cfg_path, a.skip_comments_setup)
    print('LIVE %s/%s' % (site_url(cfg), plan['slug']))
    print('Anybody with this link can open it. Publish again to update, the link stays.')
    if cfg.get('comments', True):
        print('Read the comments: %s comments %s --config "%s"' % (ME, plan['slug'], cfg_path))
    return 0


def register(add, kit):
    """The publishing commands of kit.py. `add(name, fn, help)` makes one subcommand."""
    global KIT
    KIT = kit
    def command(name, fn, help_):
        s = add(name, lambda a: fn(a, kit), help_)
        s.add_argument('--config', help='path to kit.json (default: search upward)')
        return s

    s = command('publish', cmd_publish, 'one file to a public link (asks for --yes first)')
    s.add_argument('file')
    s.add_argument('--name', help='page name, which makes the link')
    s.add_argument('--project', help='Cloudflare Pages project, the subdomain of the link')
    g = s.add_mutually_exclusive_group()
    g.add_argument('--yes', action='store_true', help='upload')
    g.add_argument('--dry-run', action='store_true', help='build on this computer, upload nothing')
    s.add_argument('--skip-comments-setup', action='store_true', help='do not create or bind the comment store')
    s = command('init', cmd_init, 'write a new kit.json')
    s.add_argument('--project', required=True, help='Cloudflare Pages project name')
    s.add_argument('--title', help='index page heading')
    s.add_argument('--force', action='store_true')
    s = command('add', cmd_add, 'add or update a page in kit.json')
    s.add_argument('name')
    s.add_argument('source')
    s.add_argument('--slug')
    s.add_argument('--description')
    s.add_argument('--no-comments', action='store_true')
    command('site', cmd_site, 'assemble the site of kit.json, upload nothing')
    s = command('deploy', cmd_deploy, 'assemble and upload every page of kit.json')
    s.add_argument('--dry-run', action='store_true', help='assemble, print what would be uploaded, stop')
    s.add_argument('--skip-comments-setup', action='store_true', help='do not create or bind the comment store')
    s = command('serve', cmd_serve, 'the site on this computer, with comments')
    s.add_argument('--port', type=int, default=8787)
    s.add_argument('--token', help='owner token, turns on delete and restore')
    s = command('list', cmd_list, 'pages of kit.json and their links')
    s.add_argument('--json', action='store_true')
    s.add_argument('--all', action='store_true')
    s = command('comments', cmd_comments, 'read the comments on the published pages')
    s.add_argument('slug', nargs='?')
    s.add_argument('--base', help='site URL (default: https://<project>.pages.dev)')
    s.add_argument('--backend', choices=('cloudflare', 'node'), default='cloudflare')
