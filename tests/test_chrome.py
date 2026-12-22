"""The browser helper: a browser never outlives the script that started it."""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SCRIPTS = next((p.parent for p in [*HERE.parent.glob('skills/*/scripts/chrome.py'), HERE / 'chrome.py'] if p.exists()), HERE)
sys.path.insert(0, str(SCRIPTS))
import chrome  # noqa: E402

try:
    chrome.find_browser()
except chrome.NoBrowser as exc:
    pytest.skip('no browser: %s' % exc, allow_module_level=True)


def answers(port):
    try:
        socket.create_connection(('127.0.0.1', port), timeout=1).close()
        return True
    except OSError:
        return False


def gone(port, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if not answers(port):
            return True
        time.sleep(0.1)
    return False


def test_the_browser_ends_with_a_script_that_is_stopped_halfway():
    code = ('import sys, time; sys.path.insert(0, %r); import chrome; b = chrome.Browser(); '
            'b.tab(); print(b.port, flush=True); time.sleep(120)' % str(SCRIPTS))
    p = subprocess.Popen([sys.executable, '-c', code], stdout=subprocess.PIPE, text=True)
    try:
        port = int(p.stdout.readline())
        assert answers(port)
    finally:
        p.kill()                            # no goodbye: what a time limit does
        p.wait(10)
    assert gone(port), 'the browser on port %d is still running' % port


def test_close_ends_the_browser_and_removes_its_profile():
    with chrome.Browser() as b:
        t = b.tab(400, 300)
        t.goto('data:text/html,<p>hello')
        assert t.eval('document.body.innerText').strip() == 'hello'
        port, profile = b.port, b.profile
    assert gone(port)
    end = time.monotonic() + 5
    while os.path.isdir(profile) and time.monotonic() < end:
        time.sleep(0.1)
    # Windows can hold a file for a moment; the next run removes what is left
    assert os.name == 'nt' or not os.path.isdir(profile)
