# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""open, todo, reply, done, reopen, apply: the vendored comments.py, told about kit.py files."""
import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

from . import Stop, deckcli, vendored
from .vendored import COMMENTS, ME

COMMANDS = ('open', 'todo', 'reply', 'done', 'reopen', 'apply')
VALUES = ('--port', '--host', '--db', '--slug', '--base', '--token', '--allow-origin', '--allow-host',
          '--webhook', '--reply', '--name')
HTML = ('.html', '.htm')


def positionals(argv):
    """Where the words that are not options stand in argv, after the command."""
    found, skip = [], False
    for i, a in enumerate(argv[1:], 1):
        if skip:
            skip = False
        elif a in VALUES:
            skip = True
        elif not a.startswith('-'):
            found.append(i)
    return found


def value(argv, name):
    for i, a in enumerate(argv):
        if a == name and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith(name + '='):
            return a[len(name) + 1:]
    return ''


def built(path, kit):
    """Did kit.py, or the deck builder it runs, write this HTML file?"""
    try:
        text = kit.read(path)
    except Stop:
        return False
    return kit.source_of(text) is not None or bool(deckcli._SCRIPT.search(text))


def guard(out, kit):
    """Before a build writes `out`: a file from somewhere else stays as it is."""
    out = Path(out)
    if out.exists() and not built(out, kit):
        raise Stop('%s was not built by kit.py, so it is not overwritten. Build to another name: '
                   '%s build FILE --out NAME.html' % (out, ME))


def cmd_open(argv, kit):
    where = positionals(argv)
    if where:
        i = where[0]
        src = Path(argv[i])
        if not re.match(r'https?://', argv[i], re.I) and not src.is_dir() and src.suffix.lower() not in HTML:
            kit.read(src)
            out = src.with_suffix('.html')
            guard(out, kit)
            if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
                code = kit.main(['build', str(src)])
                if code not in (0, 1):                   # 1: problems found, the page is there all the same
                    return code
            argv = argv[:i] + [str(out)] + argv[i + 1:]
    return vendored.comments(argv)


def published(start, slug, named):
    """(address, slug) when a deployed kit.json near `start` holds the page that was named."""
    from .site import slugify
    start = Path(start).resolve()
    for folder in (start, *start.parents):
        if (folder / 'kit.json').is_file():
            break
    else:
        return None
    try:
        cfg = json.loads((folder / 'kit.json').read_text(encoding='utf-8-sig'))
        state = json.loads((folder / '.kit-build' / 'state.json').read_text(encoding='utf-8'))
        if not state.get('deployed'):
            return None
        for page in cfg['pages']:
            its = slugify(page.get('slug') or page['name'])
            hit = slug == its if slug else named in (its, page['name'])
            if not hit and not slug and named and page.get('source'):
                hit = os.path.splitext(str(Path(named).resolve()))[0].lower() == \
                    os.path.splitext(str((folder / page['source']).resolve()))[0].lower()
            if hit:
                return 'https://%s.pages.dev' % cfg['project'], its
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return None


def remote(argv):
    """argv pointed at the published page, when one was named; else argv as it was."""
    local = '--local' in argv
    argv = [a for a in argv if a != '--local']
    if local or value(argv, '--db') or value(argv, '--base'):
        return argv
    where = positionals(argv) if argv[0] in ('todo', 'apply') else []
    named = argv[where[0]] if where else ''
    start = Path(named).resolve().parent if named and Path(named).is_file() else Path.cwd()
    slug = value(argv, '--slug')
    found = published(start, slug, named) if slug or named else None
    if not found:
        return argv
    base, its = found
    if argv[0] == 'todo' and where:
        del argv[where[0]]
    print('on the published page %s/%s (--local: the comments on this computer)' % (base, its), file=sys.stderr)
    return argv + ['--base', base] + ([] if slug else ['--slug', its])


def local_slug(html, db):
    """The page apply.py would take for this HTML file (from the .md it would guess another name)."""
    folder = str(COMMENTS / 'scripts')
    if folder not in sys.path:
        sys.path.insert(0, folder)
    sys.dont_write_bytecode = True
    import apply
    import loop
    try:
        source = loop.open_source(argparse.Namespace(db=db, base='', slug=''), str(html))
    except loop.Problem:
        return '', ''                                    # apply.py says it again, with the next command
    try:
        state = loop.find_db(str(html)) if not db else Path(db)
        return apply.slug_for(argparse.Namespace(slug=''), html, html.read_text(encoding='utf-8-sig'), source), \
            str(state.resolve())
    except loop.Problem as e:
        raise Stop(vendored.comment_words(str(e)))
    finally:
        source.close()


def cmd_apply(argv, kit):
    argv = remote(argv)
    where = positionals(argv)
    if not where:
        return vendored.comments(argv)
    i = where[0]
    given = Path(argv[i])
    is_html = given.suffix.lower() in HTML
    html = given if is_html else given.with_suffix('.html')
    if not given.is_file() or not html.is_file() or not built(html, kit):
        return vendored.comments(argv)                   # not ours: comments.py edits the file named
    html = html.resolve()
    dry = '--dry-run' in argv
    text = html.with_suffix('.md') if is_html else given.resolve()
    with tempfile.TemporaryDirectory(prefix='kit-apply-') as tmp:
        if not text.exists():
            if dry:
                text = Path(tmp) / text.name
            if kit.source_of(kit.read(html)) is None:
                if deckcli.run(['unpack', html, '-o', text]):
                    return 2
            else:
                kit.write(text, kit.source_of(kit.read(html)))
                print('wrote %s from the text inside %s' % (text.name, html.name))
        argv = argv[:i] + [str(text)] + argv[i + 1:]
        if not value(argv, '--base'):
            slug, db = local_slug(html, value(argv, '--db'))
            if slug and not value(argv, '--slug'):
                argv += ['--slug', slug]
            if db and not value(argv, '--db'):
                argv += ['--db', db]
        before = text.read_bytes()
        code = vendored.comments(argv)
        if not dry and text.read_bytes() != before:
            print('next: %s build %s' % (ME, text))
    return code


def main(argv, kit):
    if argv[0] == 'open':
        return cmd_open(argv, kit)
    if argv[0] == 'apply':
        return cmd_apply(argv, kit)
    code = vendored.comments(remote(argv))
    return 2 if code == 1 else code                      # there 1 is "cannot do it", which is 2 in kit.py
