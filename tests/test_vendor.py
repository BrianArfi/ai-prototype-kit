# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""The carried copies, decks through kit.py, the looks page and the command list. No browser."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / 'skills' / 'ai-prototype-kit' / 'scripts' / 'kit.py'
sys.path.insert(0, str(KIT.parent))

from kitlib import screens  # noqa: E402


def run(cwd, *args, script=KIT, code=0):
    r = subprocess.run([sys.executable, str(script), *map(str, args)], cwd=str(cwd), capture_output=True,
                       text=True, encoding='utf-8', timeout=120)
    assert r.returncode == code, r.stdout + r.stderr
    return r.stdout + r.stderr


def test_vendored_copies_are_clean():
    run(ROOT, '--check', script=ROOT / 'scripts' / 'vendor.py')


def test_deck_builds_and_unpacks(tmp_path):
    run(tmp_path, 'new', 'deck', 'pitch.md', '--for', 'pitch')
    text = (tmp_path / 'pitch.md').read_text('utf-8')
    run(tmp_path, 'build', 'pitch.md', '--no-check')
    assert (tmp_path / 'pitch.html').is_file()
    run(tmp_path, 'unpack', 'pitch.html', '-o', 'back.md')
    assert (tmp_path / 'back.md').read_text('utf-8') == text
    (tmp_path / 'mine.html').write_text('<p>mine</p>', encoding='utf-8')
    run(tmp_path, 'build', 'pitch.md', '--no-check', '-o', 'mine.html', code=2)
    assert (tmp_path / 'mine.html').read_text('utf-8') == '<p>mine</p>'


def test_unpack_force_replaces_a_text_only_with_a_whole_one(tmp_path):
    run(tmp_path, 'new', 'deck', 'pitch.md', '--for', 'pitch')
    text = (tmp_path / 'pitch.md').read_text('utf-8')
    run(tmp_path, 'build', 'pitch.md', '--no-check')
    mine = tmp_path / 'mine.md'
    mine.write_text('my own words', encoding='utf-8')
    run(tmp_path, 'unpack', 'pitch.html', '-o', 'mine.md', code=2)
    page = (tmp_path / 'pitch.html').read_text('utf-8')
    (tmp_path / 'broken.html').write_text(page[:page.index('id="deck-source">') + 60], encoding='utf-8')   # cut off
    run(tmp_path, 'unpack', 'broken.html', '-o', 'mine.md', '--force', code=2)
    assert mine.read_text('utf-8') == 'my own words'
    out = run(tmp_path, 'unpack', 'pitch.html', '-o', 'mine.md', '--force')
    assert mine.read_text('utf-8') == text
    assert out.startswith('mine.md ') and 'kit-unpack-' not in out


def test_the_example_builds_to_four_screens(tmp_path):
    out = run(tmp_path, 'build', ROOT / 'examples' / 'coffee-order.md', '-o', tmp_path / 'c.html', '--no-check')
    assert '4 screens' in out


def test_styles_page_has_every_look(tmp_path):
    for _ in range(2):                                   # its own page may be written again
        run(tmp_path, 'styles', '--out', 'looks.html')
    assert (tmp_path / 'looks.html').read_text('utf-8').count('<iframe') == len(screens.STYLES)
    (tmp_path / 'mine.html').write_text('<p>mine</p>', encoding='utf-8')
    run(tmp_path, 'styles', '--out', 'mine.html', code=2)


def test_help_has_four_groups(tmp_path):
    out = run(tmp_path, '--help')
    for group in ('make', 'look', 'share (this computer)', 'publish ('):
        assert '\n%s' % group in out
