# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""The deck side of kit.py: every command goes to the vendored deck.py.
route() answers None when the command is not about a deck."""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from . import Stop
from .vendored import DECK, ME, deck_words

STORIES = ('pitch', 'update', 'teaching', 'decision')
_SCRIPT = re.compile(r'<script type="text/plain" id="deck-source">')


def is_deck(text):
    head = re.match(r'\s*---\n(.*?)\n---', text.lstrip('\ufeff').replace('\r\n', '\n'), re.S)
    return bool(head and re.search(r'^type:\s*"?deck"?\s*$', head.group(1), re.M))


def is_deck_file(path, kit):
    """A deck.md with `type: deck`, or a deck that deck.py built."""
    text = kit.read(path)
    if str(path).lower().endswith(('.html', '.htm')):
        return kit.source_of(text) is None and bool(_SCRIPT.search(text))
    return is_deck(text)


def looks():
    """The deck looks, read from the vendored deck.py without loading it."""
    found = re.search(r'^STYLES = \((.*?)\)', (DECK / 'scripts' / 'deck.py').read_text(encoding='utf-8'), re.M | re.S)
    return re.findall(r"'([a-z0-9-]+)'", found.group(1)) if found else []


def run(args, shown=('', '')):
    """deck.py with these arguments. Its output and exit code pass through. shown: a path and what to print for it."""
    cmd = [sys.executable, str(Path(__file__).with_name('deckrun.py'))] + [str(x) for x in args]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=900,
                       env=dict(__import__('os').environ, PYTHONIOENCODING='utf-8'))
    for stream, text in ((sys.stdout, r.stdout), (sys.stderr, r.stderr)):
        stream.write(deck_words(text.replace(*shown) if shown[0] else text))
    sys.stdout.flush()
    return r.returncode


def route(a, kit):
    if a.cmd == 'new' and a.type == 'deck':
        return new(a)
    if a.cmd == 'parts' and a.type == 'deck':
        return parts(a)
    if a.cmd == 'export':
        return export(a, kit)
    if a.cmd in ('build', 'check', 'unpack') and is_deck_file(a.file, kit):
        if a.cmd == 'build':
            from . import share
            share.guard(a.out or Path(a.file).with_suffix('.html'), kit)
        return {'build': build, 'check': check, 'unpack': unpack}[a.cmd](a)
    return None


def new(a):
    if a.preset and a.preset not in STORIES:
        raise Stop('a deck has no story "%s". Use: %s new deck FILE --for %s' % (a.preset, ME, '|'.join(STORIES)))
    out = Path(a.file or a.out or 'deck.md')
    if out.exists():
        raise Stop('%s is already there. Pick another name: %s new deck NAME.md' % (out, ME))
    out.parent.mkdir(parents=True, exist_ok=True)
    args = ['new', '-o', out]
    if a.preset:
        args += ['--for', a.preset]
    if a.style:
        args += ['--style', a.style]
    code = run(args)
    if code == 0:
        text = out.read_text(encoding='utf-8')
        out.write_bytes(text.replace('---\n', '---\ntype: deck\n', 1).encode('utf-8'))
    return code


def build(a):
    if a.style:
        raise Stop('a deck takes its look from its header. Add the line `style: %s` to %s' % (a.style, a.file))
    args = ['build', a.file]
    if a.out:
        args += ['-o', a.out]
    args += ['--no-check'] * a.no_check + ['--json'] * a.json
    return run(args)


def check(a):
    return run(['check', a.file] + ['--json'] * a.json)


def unpack(a):
    out = Path(a.out) if a.out else Path(a.file).with_suffix('.md')
    if not (a.force and out.exists()):
        return run(['unpack', a.file, '-o', out])
    with tempfile.TemporaryDirectory(prefix='kit-unpack-') as tmp:   # the old text goes when the new one is there
        new = Path(tmp) / out.name
        code = run(['unpack', a.file, '-o', new], (str(new), str(out)))
        if code == 0:
            out.write_bytes(new.read_bytes())
    return code


def export(a, kit):
    if not is_deck_file(a.file, kit):
        raise Stop('export works on decks: a text with `type: deck`, or a built deck. Start one: %s new deck' % ME)
    args = [a.format, a.file]
    if a.out:
        args += ['-o', a.out]
    extra = [('--notes', a.notes, 'pdf'), ('--sheet', a.sheet, 'png'), ('--slides', a.slides, 'png'),
             ('--size', a.size, 'png')]
    for flag, value, only in extra:
        if value:
            if a.format != only:
                raise Stop('%s goes with --%s only' % (flag, only))
            args += [flag] if value is True else [flag, value]
    return run(args)


def parts(a):
    if a.json:
        cat = json.loads((DECK / 'assets' / 'scenes.json').read_text(encoding='utf-8'))
        if a.name and a.name in cat['kinds']:
            cat = dict(cat['kinds'][a.name], name=a.name)
        print(json.dumps(cat, separators=(',', ':')))
        return 0
    return run(['scenes'] + ([a.name] if a.name else []))
