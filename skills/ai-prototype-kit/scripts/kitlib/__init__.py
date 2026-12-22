# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""The code behind kit.py."""
import json
from pathlib import Path

SKILL = Path(__file__).resolve().parents[2]
ASSETS = SKILL / 'assets'
__version__ = '1.0.0'


def catalog():
    return json.loads((ASSETS / 'mockup.json').read_text(encoding='utf-8'))
