# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""Every style with every component, on phone and desktop, has no check problem."""
import re
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1] / 'skills' / 'ai-prototype-kit'
sys.path.insert(0, str(SKILL / 'scripts'))

import chrome  # noqa: E402
from kitlib import ASSETS, catalog, render, screens  # noqa: E402


@pytest.fixture(scope='module')
def browser():
    try:
        chrome.find_browser()
    except chrome.NoBrowser:
        pytest.skip('no Chrome or Edge on this computer')
    with chrome.Browser() as b:
        yield b


def everything(device):
    """All catalog examples, spread over a few screens (a bar and a nav work once per screen)."""
    parts = [c['example'] for c in catalog()['components'].values()]
    text = '---\ndevice: %s\n---\n' % device
    for n in range(4):
        text += '# S%d\n%s\n' % (n, '\n'.join(parts[n * len(parts) // 4:(n + 1) * len(parts) // 4]))
    return text


@pytest.mark.parametrize('style', list(screens.STYLES))
def test_style_passes_the_check(browser, tmp_path, style):
    tab = browser.tab(1400, 1400)
    try:
        found = []
        for device in ('phone', 'desktop'):
            text = everything(device)
            page, drawn = render.page(screens.parse(text), text, tmp_path, style)
            out = tmp_path / (device + '.html')
            out.write_text(page, encoding='utf-8')
            tab.goto(str(out))
            found += drawn + ['%s %s' % (device, p['msg']) for p in tab.eval('window.kit.check()')]
        assert found == []
    finally:
        tab.close()


@pytest.mark.parametrize('style', list(screens.STYLES))
def test_style_file_is_small_and_offline(style):
    css = (ASSETS / 'styles' / (style + '.css')).read_text(encoding='utf-8')
    assert len(css.encode('utf-8')) < 6 * 1024
    assert 20 <= len(css.splitlines()) <= 60 or style == 'typographic'
    assert not re.search(r'url\(\s*["\']?(?:https?:)?//|@import|@font-face', css)


def test_styles_command_names_all_seventeen():
    out = subprocess.run([sys.executable, str(SKILL / 'scripts' / 'kit.py'), 'styles'],
                         capture_output=True, text=True, encoding='utf-8', timeout=30).stdout.splitlines()
    assert [line.split()[0] for line in out[:-1]] == list(screens.STYLES) and len(screens.STYLES) == 17
