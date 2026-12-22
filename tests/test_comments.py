# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""A clickable mockup with pinned comments, driven in a real browser over localhost. A comment belongs to
the screen it was made on: that has to survive a reload, the other screens and a click in the list."""
import json
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'skills' / 'ai-prototype-kit' / 'scripts'
sys.path.insert(0, str(SCRIPTS))

import chrome  # noqa: E402

LIMIT = 90  # seconds for the whole run
UI = 'document.querySelector("artifact-comments").shadowRoot.querySelector(%s)'


def get(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return r.read().decode('utf-8')


@pytest.fixture
def served(tmp_path):
    md = tmp_path / 'coffee-order.md'
    md.write_text((ROOT / 'examples' / 'coffee-order.md').read_text(encoding='utf-8'), encoding='utf-8')
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    assert subprocess.run([sys.executable, str(SCRIPTS / 'kit.py'), 'build', str(md), '--no-check'],
                          capture_output=True, timeout=60).returncode == 0
    proc = subprocess.Popen([sys.executable, str(SCRIPTS / 'kit.py'), 'open', str(md), '--port', str(port)],
                            cwd=str(tmp_path), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base, end = 'http://127.0.0.1:%d' % port, time.time() + 20
    while True:
        try:
            get(base + '/coffee-order')
            break
        except OSError:
            assert proc.poll() is None and time.time() < end, 'the page is not served'
            time.sleep(0.1)
    yield base
    proc.kill()
    proc.wait(10)


@pytest.fixture
def tab():
    try:
        b = chrome.Browser(timeout=30)
    except chrome.NoBrowser as e:
        pytest.skip('no browser: %s' % e)
    timer = threading.Timer(LIMIT, b.close)
    timer.daemon = True
    timer.start()
    yield b.tab(1280, 900)
    timer.cancel()
    b.close()


class Reader:
    """The few gestures of somebody who reads the mockup. Clicks and keys are real input events."""

    def __init__(self, tab):
        self.tab = tab

    def wait(self, js, seconds=8):
        end, got, error = time.time() + seconds, None, ''
        while time.time() < end:
            try:
                got = self.tab.eval(js)
            except chrome.PageError as e:
                error = e
            if got:
                return got
            time.sleep(0.05)
        raise AssertionError('never true in %ss: %s %s' % (seconds, js, error))

    def click(self, find):
        x, y = self.wait('(async () => { const at = () => { const e = %s; if (!e) return null;'
                         ' const b = e.getBoundingClientRect(); return b.width ? [b.left + b.width / 2, b.top + b.height / 2]'
                         ' : null; }; const a = at(); await new Promise(f => requestAnimationFrame(() =>'
                         ' requestAnimationFrame(f))); const b = at(); return String(a) === String(b) ? b : null; })()' % find)
        for kind in ('mouseMoved', 'mousePressed', 'mouseReleased'):
            self.tab.call('Input.dispatchMouseEvent', type=kind, x=x, y=y, button='left',
                          buttons=1 if kind == 'mousePressed' else 0, clickCount=1)

    def ui(self, selector):
        return UI % json.dumps(selector)

    def key(self, key, code, vk):
        for kind in ('keyDown', 'keyUp'):
            self.tab.call('Input.dispatchKeyEvent', type=kind, key=key, code=code, windowsVirtualKeyCode=vk,
                          **({'text': key} if kind == 'keyDown' and len(key) == 1 else {}))

    def screen(self, title):
        """Wait until the screen with this title is the one that shows."""
        self.wait('(document.querySelector("#app .screen.on") || document.body).dataset.id === %s' % json.dumps(title))

    def pins(self, n):
        self.wait('[...document.querySelector("artifact-comments").shadowRoot.querySelectorAll(".pin")]'
                  '.filter(p => p.getBoundingClientRect().width > 0).length === %d' % n)


def test_a_comment_stays_on_its_screen(served, tab):
    url, r = served + '/coffee-order', Reader(tab)
    ids = json.loads(get(url).split('id="kit-data">', 1)[1].split('</script>', 1)[0])['screens']
    first, second, third = [s['id'] for s in ids][:3]

    def load():
        tab.goto('about:blank')
        tab.goto(url)
        r.wait('window.__artifactComments')
        r.screen(first)

    load()
    r.key('ArrowRight', 'ArrowRight', 39)
    r.screen(second)
    r.click(r.ui('.fab-add'))
    r.click('document.querySelector("#app .screen.on h1")')
    r.wait('!%s.hidden' % r.ui('.compose'))
    r.click(r.ui('.compose input.name'))
    tab.call('Input.insertText', text='Dina')
    r.click(r.ui('.compose textarea.text'))
    for letter in 'Make 2 or 3 the default?':              # typed, so a digit could move the mockup
        r.key(letter, '', ord(letter.upper()))
    r.screen(second)
    r.click(r.ui('.compose button[type=submit]'))
    r.pins(1)
    saved = json.loads(r.wait('fetch("/__ac/api/comments?slug=coffee-order").then(x => x.text())'
                              '.then(t => t.includes("the default?") && t)'))['comments']
    assert len(saved) == 1 and saved[0]['text'] == 'Make 2 or 3 the default?' and saved[0]['state']['s'] == second, saved

    load()
    r.wait('%s.textContent === "1"' % r.ui('.count'))
    r.pins(0)                                              # it belongs to screen 2
    r.click(r.ui('.fab-list'))
    r.click(r.ui('.panel .row'))
    r.screen(second)
    r.pins(1)
    r.wait('!%s.hidden' % r.ui('.bubble'))
    r.key('Escape', 'Escape', 27)
    r.key('ArrowRight', 'ArrowRight', 39)
    r.screen(third)
    r.pins(0)
    assert not [line for line in tab.logs if 'error' in line.lower()], tab.logs
