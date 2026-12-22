# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""The code behind kit.py."""
import json
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2]
ASSETS = SKILL / 'assets'
__version__ = '1.0.0'


def catalog():
    return json.loads((ASSETS / 'mockup.json').read_text(encoding='utf-8'))


# One colour word may be written the way a deck, a page or a prototype calls it, or by its usual name.
_SAME_TONE = (('good', 'success', 'ok'), ('warn', 'warning', 'risk'), ('bad', 'error', 'danger'),
              ('accent', 'info', 'note'), ('mute', 'muted', 'planned'))


def tone_word(word, known):
    """The word of `known` that means this one, or None."""
    word = word.strip(' ,').lower()
    group = next((g for g in _SAME_TONE if word in g), ())
    return word if word in known else next((w for w in group if w in known), None)


class Stop(Exception):
    """An expected problem. The message says what is wrong and what to type next."""

    def __init__(self, msg, code=2):
        super().__init__(msg)
        self.code = code
