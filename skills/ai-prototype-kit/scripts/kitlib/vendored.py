# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""Where the copies of the two other tools are, and their command names turned into kit.py ones."""
import re
import sys
from pathlib import Path

from . import SKILL

VENDOR = SKILL / 'vendor'
DECK = VENDOR / 'deck-visuals'
COMMENTS = VENDOR / 'artifact-comments'
ME = 'python "%s"' % (SKILL / 'scripts' / 'kit.py')


def load(name, path):
    """One vendored module under a name of our own, without leaving __pycache__ there."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    before, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = before
    return mod


def _deck(m):
    verb, name = m.group(1), m.group(2)
    if verb == 'scenes':
        return '%s parts deck%s' % (ME, ' NAME' if name else '')
    if verb == 'new':
        return '%s new deck' % ME
    if verb in ('png', 'pdf', 'pptx'):
        return '%s export FILE --%s' % (ME, verb)
    return '%s %s%s' % (ME, verb, name or '')


def deck_words(text):
    return re.sub(r'\bdeck\.py (build|check|unpack|new|scenes|png|pdf|pptx)\b( <name>)?', _deck, text)


def comment_words(text):
    text = re.sub(r'\bcomments\.py (?=(?:open|todo|reply|done|reopen|apply)\b)', lambda m: ME + ' ', text)
    other = 'python "%s" ' % (COMMENTS / 'scripts' / 'comments.py')
    return re.sub(r'(?<![\\/"])\bcomments\.py ', lambda m: other, text)


class Words:
    """A stream that renames the commands in what passes through."""

    def __init__(self, stream, change):
        self.stream, self.change = stream, change

    def write(self, text):
        self.stream.write(self.change(text))
        return len(text)

    def __getattr__(self, name):
        return getattr(self.stream, name)


def comments(argv):
    """Run the vendored comments.py in this process, so that no server outlives kit.py."""
    folder = str(COMMENTS / 'scripts')
    if folder not in sys.path:
        sys.path.insert(0, folder)
    sys.dont_write_bytecode = True
    out, err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = Words(out, comment_words), Words(err, comment_words)
    try:
        import comments as tool
        return tool.main(argv)
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code, file=sys.stderr)
            return 2
        return e.code or 0
    finally:
        sys.stdout.flush()
        sys.stdout, sys.stderr = out, err
