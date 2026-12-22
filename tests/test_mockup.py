# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1] / 'skills' / 'ai-prototype-kit'
sys.path.insert(0, str(SKILL / 'scripts'))

import chrome  # noqa: E402
from kitlib import catalog, check, render, screens, widgets  # noqa: E402

APP = '''---
type: mockup
title: Demo
---
# Home
bar: Demo
list:
- One | detail -> more
nav: Home* | More -> more
> presenter note
# More
bar: More | back
check: I read it -> set ok=1
button: Finish | when=ok -> sheet:Why
# sheet:Why | Why this
text: Because.
button: Close -> back
'''


def test_targets_rows_and_notes():
    doc = screens.parse(APP)
    home, more = doc['screens']
    assert home['comps'][1]['rows'][0]['go']['to'] == 'more'
    assert home['notes'] == ['presenter note']
    assert more['comps'][1]['go']['set'] == {'ok': '1'}
    assert more['comps'][2]['when'] == 'ok'
    assert doc['overlays'][0]['id'] == 'why'


@pytest.mark.parametrize('spec,kind', [('back', 'back'), ('next', 'next'), ('off', 'off'), ('toast:Saved', 'toast'),
                                       ('dialog:A b', 'dialog'), ('set a=1', 'stay'), ('Home', 'screen')])
def test_target_forms(spec, kind):
    assert screens.target(spec, 1)['kind'] == kind


@pytest.mark.parametrize('bad,says', [('buton: x', 'Did you mean "button"'), ('- row', 'needs a component'),
                                      ('input: Name', 'Did you mean "field"'), ('dropdown: A | B', 'Did you mean "select"'),
                                      ('text: a | colour=red', 'no "colour="'), ('button: x -> http://a.b', 'URL'),
                                      ('just words', 'not a component line')])
def test_errors_carry_the_line(bad, says):
    with pytest.raises(screens.ScreenError) as e:
        screens.parse('# Home\n' + bad)
    assert 'line 2' in str(e.value) and says in str(e.value)


def test_a_tab_or_button_finds_the_screen_with_its_words():
    text = '''# Start handover
nav: Handover | Summary*
button: Summary
button: Print
# Daily summary
buttons: Start handover | Later | Print -> off
'''
    doc = screens.parse(text)
    home, last = doc['screens']
    assert home['comps'][0]['items'][0]['go'] is None          # "Handover" is the screen it stands on
    assert home['comps'][1]['go']['to'] == 'daily-summary'
    assert last['comps'][0]['items'][0]['go']['to'] == 'start-handover'
    assert doc['linked'] == ['button "Summary" -> Daily summary', 'buttons "Start handover" -> Start handover']
    msgs = [p['msg'] for p in check.static(doc, text)]
    assert any('"Handover" goes nowhere' in m and '"nav: Handover -> SCREEN | Summary*"' in m for m in msgs)
    assert sum('does nothing' in m for m in msgs) == 2         # Print and Later: no screen has those words
    two = screens.parse('# Home\nnav: Home* | Order\n# Order list\nbutton: Home\n# Order done\ntext: a')
    assert two['linked'] == ['button "Home" -> Home']          # two screens have the word: no guess


def test_steps_take_rows_and_progress_reads_plain_numbers(tmp_path):
    doc = screens.parse('# A\nsteps:\n- Recorded | 90 s\n- Checked* | 3 issues\n- Sent\n'
                        'progress: 1 of 4 confirmed\nprogress: Upload | 33\nprogress: Done | 60%\n')
    html = render.page(doc, '', tmp_path)[0]
    assert re.findall(r'class="step (\w+)', html) == ['done', 'now', 'next']
    assert '<small>90 s</small>' in html
    assert re.findall(r'class="track"><i style="width:(\d+)%', html) == ['25', '33', '60']
    assert '<b>33%</b>' in html
    assert screens.parse('# A\nsteps:\n- One\n- Two | now')['screens'][0]['comps'][0]['rows'][1]['on']
    for bad, says in (('steps: One', 'steps needs 2 to 5'), ('progress: Nearly | soon', 'progress needs how far')):
        with pytest.raises(screens.ScreenError) as e:
            screens.parse('# A\n' + bad)
        assert says in str(e.value)


def test_every_catalog_example_parses_and_draws(tmp_path):
    cat = catalog()
    for name, spec in cat['components'].items():
        doc = screens.parse('# Start\n' + spec['example'])
        assert doc['screens'][0]['comps'][0]['kind'] == name
        assert not render.page(doc, '', tmp_path)[1]
        assert hasattr(render, 'c_' + name) or hasattr(widgets, 'c_' + name) or name in ('bar', 'nav', 'cols')


def test_static_check():
    text = '# A\nbutton: Go\nbutton: B -> nowhere\nimage: https://x.test/a.png\n# Lost\ntext: TODO'
    doc = screens.parse(text)
    msgs = ' '.join(p['msg'] for p in check.static(doc, text))
    for part in ('does nothing', 'no screen "nowhere"', 'cannot be reached', 'starter words'):
        assert part in msgs
    assert 'network' in render.page(doc, text, '.')[1][0]


def kit(*args, cwd):
    return subprocess.run([sys.executable, str(SKILL / 'scripts' / 'kit.py'), *args], cwd=cwd,
                          capture_output=True, text=True, encoding='utf-8', timeout=90)


def test_cli_unpack_parts_and_errors(tmp_path):
    (tmp_path / 'a.md').write_text(APP, encoding='utf-8')
    assert kit('build', 'a.md', '--no-check', cwd=tmp_path).returncode == 0
    assert kit('unpack', 'a.html', '--out', 'b.md', cwd=tmp_path).returncode == 0
    assert (tmp_path / 'b.md').read_text(encoding='utf-8') == APP
    assert 'fields:' in kit('parts', 'mockup', 'list', cwd=tmp_path).stdout
    missing = kit('build', 'none.md', cwd=tmp_path)
    assert missing.returncode == 2 and 'Traceback' not in missing.stderr
    assert kit('--version', cwd=tmp_path).stdout.strip() == '1.0.0'
    assert kit('new', 'mockup', 's.md', cwd=tmp_path).returncode == 0
    assert 'starter words' in kit('build', 's.md', '--no-check', cwd=tmp_path).stdout


def test_an_error_brings_the_fields_of_its_component(tmp_path):
    (tmp_path / 'a.md').write_text('# A\nchart: Sales\nstepz: 1\ntext: x | colour=red\n', encoding='utf-8')
    r = kit('build', 'a.md', '--no-check', cwd=tmp_path)
    assert r.returncode == 2 and 'chart: Loaves sold | unit=loaves' in r.stderr and 'Did you mean' in r.stderr
    assert r.stderr.count('Example:') == 3
    (tmp_path / 'b.md').write_text('# A\ninput: Name\n', encoding='utf-8')
    said = kit('build', 'b.md', '--no-check', cwd=tmp_path).stderr
    assert 'Did you mean "field"?' in said and '\nfield: ' in said and 'Example:' in said


def browser_or_skip():
    try:
        chrome.find_browser()
    except chrome.NoBrowser:
        pytest.skip('no Chrome or Edge on this computer')


@pytest.mark.parametrize('device', ['phone', 'desktop'])
def test_all_components_pass_the_browser_check(tmp_path, device):
    browser_or_skip()
    parts = [c['example'] for c in catalog()['components'].values()]
    text = '---\ndevice: %s\n---\n# Start\n%s\n' % (device, '\n'.join(parts))
    page, _ = render.page(screens.parse(text), text, tmp_path)
    (tmp_path / 'all.html').write_text(page, encoding='utf-8')
    assert check.browser(tmp_path / 'all.html', tmp_path / 's.png') == []
    assert (tmp_path / 's.png').stat().st_size > 1000


def test_show_mode_set_when_and_adapter(tmp_path):
    browser_or_skip()
    (tmp_path / 'a.html').write_text(render.page(screens.parse(APP), APP, tmp_path)[0], encoding='utf-8')
    with chrome.Browser() as b:
        tab = b.tab(1280, 900)
        tab.goto(str(tmp_path / 'a.html'))

        def key(k):
            tab.eval('document.dispatchEvent(new KeyboardEvent("keydown", {key: %s, bubbles: true}))' % json.dumps(k))

        def state():
            return tab.eval('kit.state()')

        hidden = 'document.querySelector(".screen[data-id=more] .c-button").hidden'
        key('ArrowRight')
        assert state()['screen'] == 'more' and tab.eval(hidden) and tab.eval('location.hash') == '#more'
        key(' ')
        assert state()['set'] == {'ok': '1'} and not tab.eval(hidden)
        key(' ')
        assert state()['overlay'] == 'why'
        saved = tab.eval('window.ArtifactComments.state()')
        key('r')
        assert state() == {'screen': 'home', 'overlay': '', 'set': {}}
        tab.eval('window.ArtifactComments.restore(%s)' % json.dumps(saved))
        assert state()['overlay'] == 'why' and state()['set'] == {'ok': '1'}
        assert tab.eval('window.ArtifactComments.isCurrent(%s)' % json.dumps(saved))
        key('Escape')
        key('m')
        assert tab.eval('document.querySelectorAll("#map .tile").length') == 3
        key('m')
        key('n')
        assert not tab.eval('document.querySelector("#notes").hidden')
        key('h')
        assert tab.eval('document.body.classList.contains("bare")')
        key('1')
        assert state()['screen'] == 'home'
        tab.size(390, 844, mobile=True)
        tab.eval('window.dispatchEvent(new Event("resize"))')
        assert tab.eval('document.querySelector("#device").classList.contains("full")')


NAMES = """---
type: mockup
title: Names
---
# One
bar: One
text: Hello
button: Save -> two
button: Leave -> three
button: Remove | danger -> off
nav: Pesanan* | Jobs -> two | Zzz -> three
# Two
bar: Two
card: A card | icon=trukc
button: On -> three
# Three
bar: Three
button: Again -> one
"""


def test_the_second_button_is_quiet_and_tabs_get_icons():
    doc = screens.parse(NAMES.replace('Remove | danger', 'Remove'))
    html = render.page(doc, NAMES, '.')[0]
    looks = re.findall(r'class="btn (\w+)"', html)
    assert looks[:3] == ['primary', 'secondary', 'secondary'] and looks[3:] == ['primary', 'primary']
    assert render.nav_icon('Pesanan') == 'package' and render.nav_icon('Jobs') == 'briefcase'
    assert render.nav_icon('Zzz') == 'dot'
    said = [p['msg'] for p in check.static(doc, NAMES)]
    assert any('no icon "trukc"' in m and 'truck' in m for m in said), said
