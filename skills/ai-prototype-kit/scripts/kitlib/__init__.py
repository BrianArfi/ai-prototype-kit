# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""The code behind kit.py."""
import json
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2]
ASSETS = SKILL / 'assets'
__version__ = '1.0.0'


def catalog():
    return json.loads((ASSETS / 'mockup.json').read_text(encoding='utf-8'))


class Stop(Exception):
    """An expected problem. The message says what is wrong and what to type next."""

    def __init__(self, msg, code=2):
        super().__init__(msg)
        self.code = code
