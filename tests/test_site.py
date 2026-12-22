# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""Publishing through kit.py. No browser, no network: `npx` is a fake that records its arguments.

Every run gets a home folder of its own, so that no wrangler from the real npx cache can be found,
and a dead proxy, so that a request to the internet fails instead of leaving the computer.
"""
import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'skills' / 'ai-prototype-kit' / 'scripts'
KIT = SCRIPTS / 'kit.py'
sys.path.insert(0, str(SCRIPTS))

TOKEN = 'fake-token-123456789'
TEXT = """---
type: mockup
title: Coffee
device: phone
---
# Menu
bar: Coffee | Monday
button: Order a latte -> done

# Done
bar: Ready | back
button: Again -> menu
"""
FAKE_NPX = """import os, sys
with open(os.environ['FAKE_LOG'], 'a', encoding='utf-8') as f:
    f.write(' '.join(sys.argv[1:]) + '\\n')
print('Success. Token seen: ' + os.environ.get('CLOUDFLARE_API_TOKEN', ''))
if os.environ.get('FAKE_FAIL') and 'deploy' in sys.argv:
    print('x' * 3000 + ' Authorization: Bearer ' + os.environ['CLOUDFLARE_API_TOKEN'])
    sys.exit(1)
"""


@pytest.fixture
def box(tmp_path):
    """(work folder, environment, log of the fake npx)."""
    work, home, bin_ = tmp_path / 'work', tmp_path / 'home', tmp_path / 'bin'
    for d in (work, home, bin_):
        d.mkdir()
    fake = bin_ / 'fake_npx.py'
    fake.write_text(FAKE_NPX, encoding='utf-8')
    if os.name == 'nt':
        (bin_ / 'npx.cmd').write_text('@"%s" "%s" %%*\n' % (sys.executable, fake), encoding='utf-8')
    else:
        (bin_ / 'npx').write_text('#!/bin/sh\nexec "%s" "%s" "$@"\n' % (sys.executable, fake), encoding='utf-8')
        (bin_ / 'npx').chmod(0o755)
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith(('CLOUDFLARE_', 'CF_', 'ARTIFACT_COMMENTS', 'NO_PROXY'))}
    log = tmp_path / 'npx.log'
    env.update({'PATH': str(bin_) + os.pathsep + env.get('PATH', ''), 'HOME': str(home), 'USERPROFILE': str(home),
                'LOCALAPPDATA': str(home), 'FAKE_LOG': str(log), 'PYTHONDONTWRITEBYTECODE': '1',
                'HTTP_PROXY': 'http://127.0.0.1:9', 'HTTPS_PROXY': 'http://127.0.0.1:9', 'NO_PROXY': '127.0.0.1'})
    (work / 'coffee.md').write_text(TEXT, encoding='utf-8')
    return work, env, log


def kit(box, *args, token=False, **extra):
    work, env, _ = box
    env = dict(env, **extra)
    if token:
        env.update({'CLOUDFLARE_API_TOKEN': TOKEN, 'CLOUDFLARE_ACCOUNT_ID': 'account-1'})
    r = subprocess.run([sys.executable, str(KIT), *args], cwd=work, env=env, capture_output=True, text=True,
                       encoding='utf-8', timeout=120)
    assert 'Traceback' not in r.stderr, r.stderr
    assert TOKEN not in r.stdout + r.stderr
    return r


def tree(folder):
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob('*'))


def test_publish_without_yes_writes_nothing(box):
    work, _, log = box
    r = kit(box, 'publish', 'coffee.md', '--project', 'demo', token=True)
    assert r.returncode == 0, r.stderr
    assert 'https://demo.pages.dev/coffee' in r.stdout and 'Anybody with a link can open it' in r.stdout
    assert 'text file inside' in r.stdout
    assert r.stdout.strip().splitlines()[-1].endswith('--project demo --yes')
    assert str(KIT) in r.stdout
    assert tree(work) == ['coffee.md'] and not log.exists()


def test_default_project_is_stable(box):
    first = kit(box, 'publish', 'coffee.md').stdout
    assert first == kit(box, 'publish', 'coffee.md').stdout
    assert '--project coffee-' in first


def test_dry_run_builds_and_uploads_nothing(box):
    work, _, log = box
    r = kit(box, 'publish', 'coffee.md', '--project', 'demo', '--dry-run')
    assert r.returncode == 0, r.stdout + r.stderr
    assert 'nothing uploaded' in r.stdout and 'pages deploy _site --project-name demo' in r.stdout
    assert not log.exists()
    page = (work / '.kit-build' / '_site' / 'coffee.html').read_text(encoding='utf-8')
    assert page.count('src="/artifact-comments.js" data-slug="coffee"') == 1
    assert (work / '.kit-build' / '_site' / 'artifact-comments.js').is_file()
    assert (work / '.kit-build' / 'functions' / 'api' / 'comments.js').is_file()
    cfg = json.loads((work / 'kit.json').read_text(encoding='utf-8'))
    assert cfg['project'] == 'demo' and cfg['pages'] == [{'name': 'Coffee', 'source': 'coffee.html'}]


def test_yes_uploads_with_the_fake(box):
    work, _, log = box
    r = kit(box, 'publish', 'coffee.md', '--project', 'demo', '--yes', '--skip-comments-setup', token=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert 'LIVE https://demo.pages.dev/coffee' in r.stdout
    assert '[token hidden]' in r.stdout
    calls = log.read_text(encoding='utf-8')
    assert '--yes wrangler@4 pages deploy _site --project-name demo --branch main' in calls
    assert 'deployed' in json.loads((work / '.kit-build' / 'state.json').read_text(encoding='utf-8'))
    listed = kit(box, 'list', '--json')
    assert json.loads(listed.stdout)['deployed']


def test_failed_upload_hides_the_token(box):
    r = kit(box, 'publish', 'coffee.md', '--yes', '--skip-comments-setup', token=True, FAKE_FAIL='1')
    assert r.returncode == 2
    assert 'upload failed' in r.stderr and 'Bearer [token hidden]' in r.stderr
    assert 'LIVE' not in r.stdout


def test_comment_store_setup_output_hides_the_token(box, tmp_path, monkeypatch, capsys):
    import kit as kit_module
    from kitlib import site
    work, env, _ = box
    fake = tmp_path / 'setup.py'
    fake.write_text("import os, sys\nprint('bad token ' + os.environ['CF_API_TOKEN'])\nsys.exit(1)\n",
                    encoding='utf-8')
    for k, v in dict(env, CLOUDFLARE_API_TOKEN=TOKEN, CLOUDFLARE_ACCOUNT_ID='a').items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(site, 'CLI', fake)
    monkeypatch.chdir(work)
    assert kit_module.main(['publish', 'coffee.md', '--yes']) == 2
    said = capsys.readouterr()
    assert 'comment store setup failed' in said.err and 'bad token [token hidden]' in said.err
    assert TOKEN not in said.out + said.err


def test_missing_token_stops_before_building(box):
    work, _, log = box
    r = kit(box, 'publish', 'coffee.md', '--yes')
    assert r.returncode == 2
    assert len(r.stderr.strip().splitlines()) == 1
    assert 'CLOUDFLARE_API_TOKEN' in r.stderr and 'CLOUDFLARE_ACCOUNT_ID' in r.stderr
    assert 'dash.cloudflare.com' in r.stderr
    assert tree(work) == ['coffee.md'] and not log.exists()


def test_home_folder_in_the_text_is_refused(box):
    work, env, log = box
    path = Path(env['HOME']) / 'secret' / 'plan.txt'
    for written in (str(path), path.as_posix()):
        (work / 'coffee.md').write_text(TEXT.replace('Ready | back', 'Ready | ' + written), encoding='utf-8')
        for extra in ([], ['--yes'], ['--dry-run']):
            r = kit(box, 'publish', 'coffee.md', *extra, token=True)
            assert r.returncode == 2 and 'coffee.md, line 11 ' in r.stderr, r.stdout + r.stderr
    assert tree(work) == ['coffee.md'] and not log.exists()


def test_home_folder_in_the_embedded_text_is_refused(box):
    work, env, log = box
    inside = base64.b64encode(('one\ntwo %s/x' % env['HOME']).encode()).decode()
    (work / 'old.html').write_text(
        '<body><script type="text/plain" id="kit-source">%s</script></body>' % inside, encoding='utf-8')
    assert kit(box, 'init', '--project', 'demo').returncode == 0
    assert kit(box, 'add', 'Old', 'old.html').returncode == 0
    r = kit(box, 'deploy', token=True)
    assert r.returncode == 2 and 'the text inside old.html, line 2 ' in r.stderr, r.stderr
    assert not (work / '.kit-build').exists() and not log.exists()


def test_kit_json_builds_its_text_files(box):
    work, _, log = box
    for name in ('kit.json', 'coffee-order.md'):
        shutil.copy(ROOT / 'examples' / name, work / name)
    r = kit(box, 'site')
    assert r.returncode == 0, r.stdout + r.stderr
    first = (work / 'coffee-order.html').stat().st_mtime_ns
    assert kit(box, 'site').returncode == 0 and (work / 'coffee-order.html').stat().st_mtime_ns == first
    text = work / 'coffee-order.md'
    text.write_text(text.read_text(encoding='utf-8').replace('Cold brew', 'Iced brew'), encoding='utf-8')
    os.utime(text, ns=(first + 10 ** 9, first + 10 ** 9))
    assert kit(box, 'site').returncode == 0
    page = (work / '.kit-build' / '_site' / 'coffee-order.html').read_text(encoding='utf-8')
    assert 'Iced brew' in page
    assert 'data-slug="coffee-order"' in page
    assert 'Coffee order' in (work / '.kit-build' / '_site' / 'index.html').read_text(encoding='utf-8')
    dry = kit(box, 'deploy', '--dry-run')
    assert dry.returncode == 0 and 'ai-prototype-kit-demo.pages.dev/coffee-order' in dry.stdout
    done = kit(box, 'deploy', '--skip-comments-setup', token=True)
    assert done.returncode == 0 and 'LIVE https://ai-prototype-kit-demo.pages.dev' in done.stdout
    assert log.exists()


def test_a_mention_of_the_comment_script_is_not_the_script(box):
    work = box[0]
    (work / 'doc.html').write_text('<body><p>We ship artifact-comments.js</p></body>', encoding='utf-8')
    (work / 'has.html').write_text('<body><script src="/artifact-comments.js" data-slug="x"></script></body>',
                                   encoding='utf-8')
    kit(box, 'init', '--project', 'demo')
    kit(box, 'add', 'Doc', 'doc.html')
    kit(box, 'add', 'Has', 'has.html')
    assert kit(box, 'site').returncode == 0
    site = work / '.kit-build' / '_site'
    assert '<script src="/artifact-comments.js" data-slug="doc"' in (site / 'doc.html').read_text(encoding='utf-8')
    assert (site / 'has.html').read_text(encoding='utf-8').count('<script') == 1


def test_publish_again_keeps_the_link_and_says_what_else_is_public(box):
    work = box[0]
    kit(box, 'publish', 'coffee.md', '--project', 'demo', '--name', 'The order', '--dry-run')
    (work / 'two.md').write_text(TEXT, encoding='utf-8')
    r = kit(box, 'publish', 'two.md')
    assert 'demo.pages.dev/two ' in r.stdout and 'demo.pages.dev/the-order <- coffee.html' in r.stdout
    again = kit(box, 'publish', 'coffee.md')
    assert 'demo.pages.dev/the-order <- coffee.md' in again.stdout
    assert kit(box, 'publish', 'coffee.md', '--project', 'other').returncode == 2


def test_a_text_file_that_is_wrong_stops_the_site(box):
    work = box[0]
    (work / 'coffee.md').write_text(TEXT.replace('-> done', '-> nowhere'), encoding='utf-8')
    kit(box, 'init', '--project', 'demo')
    kit(box, 'add', 'Coffee', 'coffee.md')
    r = kit(box, 'site')
    assert r.returncode == 2 and 'nowhere' in r.stdout + r.stderr and 'fix the text file' in r.stderr
    assert not (work / '.kit-build' / '_site').exists()
    (work / 'coffee.md').write_text(TEXT, encoding='utf-8')
    dry = kit(box, 'publish', 'coffee.md', '--dry-run')
    assert dry.returncode == 0, dry.stderr
    pages = json.loads((work / 'kit.json').read_text(encoding='utf-8'))['pages']
    assert len(pages) == 1 and pages[0]['source'] == 'coffee.md'      # the entry that names the text is this page


def test_a_hand_made_html_is_not_overwritten(box):
    work = box[0]
    (work / 'coffee.html').write_text('<p>mine</p>', encoding='utf-8')
    r = kit(box, 'publish', 'coffee.md', '--dry-run')
    assert r.returncode == 2 and 'will not overwrite' in r.stderr
    assert (work / 'coffee.html').read_text(encoding='utf-8') == '<p>mine</p>'


def test_old_scripts_say_what_to_type(box):
    for name in ('publish.py', 'install.py'):
        r = subprocess.run([sys.executable, str(ROOT / 'scripts' / name), 'deploy'], capture_output=True, text=True)
        assert r.returncode == 2 and 'kit.py' in r.stderr


def _node_ok():
    node = shutil.which('node')
    if not node:
        return False
    v = subprocess.run([node, '--version'], capture_output=True, text=True).stdout.strip().lstrip('v').split('.')
    return (int(v[0]), int(v[1])) >= (22, 13)


@pytest.mark.skipif(not _node_ok(), reason='serve needs Node 22.13 or newer')
def test_serve_answers_and_comments_reads_it(box):
    work, env, _ = box
    kit(box, 'publish', 'coffee.md', '--project', 'demo', '--dry-run')
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
    base = 'http://127.0.0.1:%d' % port
    server = subprocess.Popen([sys.executable, str(KIT), 'serve', '--port', str(port)], cwd=work, env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for _ in range(100):
            try:
                page = opener.open(base + '/coffee', timeout=2).read().decode('utf-8')
                break
            except OSError:
                time.sleep(0.1)
        else:
            pytest.fail('the server did not answer')
        assert 'data-slug="coffee"' in page
        r = kit(box, 'comments', '--base', base)
        assert r.returncode == 0 and 'Coffee' in r.stdout, r.stdout + r.stderr
    finally:
        if os.name == 'nt':            # the server is a child of kit.py: end both
            subprocess.run(['taskkill', '/T', '/F', '/PID', str(server.pid)], capture_output=True)
        else:
            os.killpg(server.pid, 15)
        server.wait(timeout=20)
