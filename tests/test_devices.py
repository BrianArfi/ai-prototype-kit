# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""Desktop, tablet and kiosk layout."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skills' / 'ai-prototype-kit'
sys.path.insert(0, str(SKILL / 'scripts'))

import chrome  # noqa: E402
from kitlib import check, render, screens  # noqa: E402

APP = '''---
type: mockup
title: Demo
device: %s
---
# Home
bar: Demo
card: One | first
card: Two | second
button: Save -> off
'''

SIZE = '''() => { document.body.classList.add('checking'); window.dispatchEvent(new Event('resize'));
  const q = s => document.querySelector('.screen.on ' + s).getBoundingClientRect();
  const cards = [...document.querySelectorAll('.screen.on .c-card')].map(c => c.getBoundingClientRect());
  return {btn: q('.btn').width, high: q('.btn').height, body: q('.body').width, card: cards[0].width,
          side: cards[0].top === cards[1].top,
          font: parseFloat(getComputedStyle(document.querySelector('.screen.on .btn')).fontSize)
                * (document.querySelector('.screen.on').currentCSSZoom || 1)} }'''


@pytest.fixture(scope='module')
def browser():
    try:
        b = chrome.Browser()
    except chrome.NoBrowser as e:
        pytest.skip(str(e))
    with b:
        yield b


def measure(browser, tmp_path, device):
    text = APP % device
    out = tmp_path / (device + '.html')
    out.write_text(render.page(screens.parse(text), text, tmp_path)[0], encoding='utf-8')
    tab = browser.tab(1400, 1400)
    try:
        tab.goto(str(out))
        assert tab.eval('window.kit.check()') == []
        return tab.eval('(%s)()' % SIZE)
    finally:
        tab.close()


def test_desktop_uses_the_width_and_buttons_fit_their_words(browser, tmp_path):
    m = measure(browser, tmp_path, 'desktop')
    assert m['card'] >= 1000 and m['btn'] < 300


def test_tablet_puts_two_cards_side_by_side(browser, tmp_path):
    m = measure(browser, tmp_path, 'tablet')
    assert m['side'] and m['card'] < m['body'] / 2 and m['high'] >= 64


def test_kiosk_is_large(browser, tmp_path):
    m = measure(browser, tmp_path, 'kiosk')
    assert m['high'] >= 112 and m['font'] >= 32 and not m['side']


def test_kiosk_asks_one_question_per_screen():
    text = '---\ndevice: kiosk\n---\n# A\nfield: Name\nfield: Birthday\ncheck: Yes\nbutton: Go -> off'
    said = [p for p in check.static(screens.parse(text), text) if 'one question' in p['msg']]
    assert [p['line'] for p in said] == [7]
    phone = text.replace('kiosk', 'phone')
    assert not [p for p in check.static(screens.parse(phone), phone) if 'one question' in p['msg']]


@pytest.mark.parametrize('name', ['bakery-orders', 'clinic-kiosk', 'home-repair'])
def test_example_has_no_problems(browser, tmp_path, name):
    src = SKILL.parents[1] / 'examples' / (name + '.md')
    text = src.read_text(encoding='utf-8')
    doc = screens.parse(text)
    assert 5 <= len(doc['screens']) <= 7
    page, drawn = render.page(doc, text, src.parent)
    out = tmp_path / (name + '.html')
    out.write_text(page, encoding='utf-8')
    assert check.static(doc, text) + list(drawn) == []
    tab = browser.tab(1400, 1400)
    try:
        tab.goto(str(out))
        assert tab.eval('window.kit.check()') == []
    finally:
        tab.close()


CROSSED = """() => { const g = document.querySelector('#map .grid'), b = g.getBoundingClientRect();
  const frames = [...g.querySelectorAll('.device')].map(f => f.getBoundingClientRect()); let bad = 0, n = 0;
  g.querySelectorAll('.arrows > path').forEach(p => { n++; const len = p.getTotalLength();
    for (let i = 0; i <= 200; i++) { const q = p.getPointAtLength(len * i / 200), x = q.x + b.left, y = q.y + b.top;
      if (frames.some(f => x > f.left + 2 && x < f.right - 2 && y > f.top + 2 && y < f.bottom - 2)) { bad++; break; } } });
  return [n, bad]; }"""


@pytest.mark.parametrize('name', ['home-repair', 'bakery-orders', 'clinic-kiosk'])
def test_map_arrows_stay_between_the_screens(browser, tmp_path, name):
    src = ROOT / 'examples' / (name + '.md')
    out = tmp_path / 'x.html'
    text = src.read_text(encoding='utf-8')
    out.write_text(render.page(screens.parse(text), text, src.parent)[0], encoding='utf-8')
    tab = browser.tab(1500, 1100)
    try:
        tab.goto(out)
        tab.eval("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'm', bubbles: true}))")
        arrows, bad = tab.eval('(%s)()' % CROSSED)
        assert arrows >= 5 and bad == 0
    finally:
        tab.close()
