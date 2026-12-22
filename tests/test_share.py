# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""open, todo, reply, done, reopen, apply. No browser, no tunnel, everything on localhost."""
import json
import os
import queue
import signal
import socket
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1] / 'skills' / 'ai-prototype-kit'
KIT = SKILL / 'scripts' / 'kit.py'
sys.path.insert(0, str(SKILL / 'scripts'))

import kit  # noqa: E402
from kitlib import share, vendored  # noqa: E402

TEXT = '''---
type: mockup
title: Coffee
---
# Home
bar: Coffee
heading: Order ahead | Pick it up hot
button: Order now -> toast:Done
'''


def run(folder, *args, code=0):
    r = subprocess.run([sys.executable, str(KIT), *map(str, args)], cwd=str(folder), capture_output=True,
                       text=True, encoding='utf-8', timeout=60)
    assert r.returncode == code, r.stdout + r.stderr
    return r.stdout + r.stderr


@pytest.fixture
def page(tmp_path):
    md = tmp_path / 'coffee.md'
    md.write_text(TEXT, encoding='utf-8')
    run(tmp_path, 'build', md, '--no-check')
    return md


def comment(md, **extra):
    """One comment, put in the local store the way the server does it."""
    sys.path.insert(0, str(vendored.COMMENTS / 'scripts'))
    import store
    folder = md.parent / '.artifact-comments'
    folder.mkdir(exist_ok=True)
    db = store.Store(folder / 'comments.db')
    try:
        return db.post(dict({'slug': 'coffee', 'name': 'Ana', 'text': 'too vague'}, **extra))[1]
    finally:
        db.close()


def test_open_serves_with_comments_and_stops(page):
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    group = {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == 'nt' else {}
    proc = subprocess.Popen([sys.executable, '-u', str(KIT), 'open', str(page), '--port', str(port)],
                            cwd=str(page.parent), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding='utf-8', **group)
    lines = queue.Queue()
    reader = threading.Thread(target=lambda: [lines.put(x) for x in proc.stdout], daemon=True)
    reader.start()
    try:
        out = ''
        while 'stop the server' not in out:
            out += lines.get(timeout=30)
        assert 'kit.py" todo' in out and 'built ' not in out     # the newer HTML was kept
        url = out.split('open: ')[1].split()[0]
        assert url.startswith('http://127.0.0.1:%d/' % port)
        assert 'artifact-comments' in urllib.request.urlopen(url, timeout=10).read().decode('utf-8')
        proc.send_signal(signal.CTRL_BREAK_EVENT if os.name == 'nt' else signal.SIGTERM)
        assert proc.wait(15) == 0
        reader.join(10)
        assert 'stopped' in ''.join(lines.queue)
    finally:
        if proc.poll() is None:
            proc.kill()


def test_share_is_only_passed_on(page, monkeypatch):
    seen = []
    monkeypatch.setattr(vendored, 'comments', lambda argv: seen.append(argv) or 0)
    assert kit.main(['open', str(page), '--share', '--port', '9000']) == 0
    assert seen == [['open', str(page.with_suffix('.html')), '--share', '--port', '9000']]


def test_todo_reply_done_reopen(page):
    comment(page)
    out = run(page.parent, 'todo')
    assert 'too vague' in out and 'kit.py" done' in out
    assert json.loads(run(page.parent, 'todo', '--json'))['pages'][0]['open'] == 1
    run(page.parent, 'reply', '1', 'will fix')
    assert 'will fix' in run(page.parent, 'todo', '--full')
    run(page.parent, 'done', '1', 'fixed')
    assert '0 open, 1 done' in run(page.parent, 'todo')
    run(page.parent, 'reopen', '1')
    assert '1 open' in run(page.parent, 'todo')


def test_nothing_to_read_is_exit_2(tmp_path):
    assert 'open' in run(tmp_path, 'todo', code=2)


@pytest.mark.parametrize('name', ['coffee.html', 'coffee.md'])
def test_apply_changes_the_text_not_the_page(page, name):
    html = page.with_suffix('.html')
    before = html.read_bytes()
    comment(page, suggest={'from': 'Order now', 'to': 'Order a coffee'})
    out = run(page.parent, 'apply', name, '--dry-run')
    assert 'would change 1 of 1 in coffee.md' in out and 'Order now' in page.read_text('utf-8')
    out = run(page.parent, 'apply', name)
    assert 'Order a coffee' in page.read_text('utf-8') and html.read_bytes() == before
    assert 'next: ' in out and 'build' in out


def test_apply_unpacks_a_missing_text(page):
    comment(page, suggest={'from': 'Order now', 'to': 'Order a coffee'})
    html = page.with_suffix('.html')
    page.unlink()
    run(page.parent, 'apply', html.name, '--dry-run')
    assert not page.exists()
    run(page.parent, 'apply', html.name)
    assert 'Order a coffee' in page.read_text('utf-8')


@pytest.mark.parametrize('command', [['build', '--no-check'], ['open']])
def test_a_foreign_file_is_not_overwritten(tmp_path, command):
    (tmp_path / 'coffee.md').write_text(TEXT, encoding='utf-8')
    (tmp_path / 'coffee.html').write_text('<p>mine</p>', encoding='utf-8')
    os.utime(tmp_path / 'coffee.html', (1, 1))
    out = run(tmp_path, command[0], 'coffee.md', *command[1:], code=2)
    assert 'not built by kit.py' in out
    assert (tmp_path / 'coffee.html').read_text('utf-8') == '<p>mine</p>'


def test_a_named_published_page_is_read_there(tmp_path, monkeypatch):
    (tmp_path / 'kit.json').write_text(json.dumps({'project': 'demo', 'pages': [
        {'name': 'Coffee Order', 'source': 'coffee.html'}]}), encoding='utf-8')
    (tmp_path / '.kit-build').mkdir()
    state = tmp_path / '.kit-build' / 'state.json'
    state.write_text('{}', encoding='utf-8')
    monkeypatch.chdir(tmp_path)
    assert share.remote(['todo', 'coffee-order']) == ['todo', 'coffee-order']      # never deployed
    state.write_text('{"deployed": "2026-01-01"}', encoding='utf-8')
    away = ['--base', 'https://demo.pages.dev']
    assert share.remote(['todo', 'coffee-order']) == ['todo', *away, '--slug', 'coffee-order']
    assert share.remote(['reply', '1', 'ok', '--slug', 'coffee-order']) == \
        ['reply', '1', 'ok', '--slug', 'coffee-order', *away]
    assert share.remote(['apply', 'coffee.md']) == ['apply', 'coffee.md', *away, '--slug', 'coffee-order']
    assert share.remote(['todo']) == ['todo']
    assert share.remote(['todo', 'coffee-order', '--local']) == ['todo', 'coffee-order']


def test_a_mistyped_word_gets_the_right_one(tmp_path):
    said = run(tmp_path, 'bild', 'coffee.md', code=2)
    assert 'Did you mean build?' in said and ' todo ' in said      # the list holds the comment commands too
    assert 'Did you mean todo?' in run(tmp_path, 'tood', code=2)
    said = run(tmp_path, 'build', 'coffee.md', '--no-chek', code=2)
    assert 'Did you mean --no-check?' in said and 'usage' not in said
    assert 'does not take "b.md"' in run(tmp_path, 'build', 'a.md', 'b.md', code=2)
