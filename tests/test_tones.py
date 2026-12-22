# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""The catalog shows each part with one tone at most. Here every part that takes a tone gets each of them, in every style."""
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1] / 'skills' / 'ai-prototype-kit'
sys.path.insert(0, str(SKILL / 'scripts'))

import chrome  # noqa: E402
from kitlib import page, pagecheck, render, screens  # noqa: E402

SCREEN = '''# Tone {t}
text: A line of words | tone={t}
card: Damaged rack | Do not load bay 3 | tag=Urgent tone={t}
- Owner | Marcus
list: Today
- Forklift battery | Dana, 16:00 | icon=battery tag=High tone={t}
- Pallet count | Ana, 18:00 | meta=2h tone={t}
stats:
- 6 min | to read | tone={t}
- 4 | open issues
progress: Confirmed | 60% | tone={t}
banner: Bay 3 is blocked | Check before loading | tone={t}
people: On this shift
- Ana Putri | Outgoing lead | tag=New tone={t}
grid: Services | cols=2
- Plumbing | from $20 | icon=wrench tag=New tone={t}
- Electric | from $25 | icon=zap tag=Old tone={t}
table: Orders today | Order | Due | State
- #214 | 10:00 | tag=Paid tone={t}
- #215 | 11:30 | tag=Open tone={t}
chart: Loaves sold | unit=loaves
- Mon | 42 | tone={t}
- Tue | 55
timeline: Your repair
- Booked | Tuesday | done | meta=09:10 tone={t}
- On the way | 12 minutes | now | tone={t}
- Work done | Not yet | tone={t}
'''
BUTTONS = '# Buttons\n' + ''.join('button: %s | %s\n' % (w, w.lower()) for w in ('Danger', 'Text', 'Secondary', 'Off', 'Primary'))
BLOCKS = '''# Flow {t}
@flow
- Talk | 90 seconds | icon=mic tone={t}
- List | owner | tone={t}

# Table {t}
@table
columns: Site | Handovers | State
status: State
- Site 4 | 84 | Live tone={t}
- Site 9 | 76 | Next tone={t}

# Dates {t}
@timeline
- 6 Jan | Start | 12 leads | status=Planned tone={t}
- 2 Feb | Review | go or stop | status=Next tone={t}

# Plan {t}
@plan
from: 2026-01-05
unit: week
- Train the leads | 2026-01-05..2026-01-20 | note | tone={t}
- Review | 2026-02-02 | go or stop | tone={t}

# Board {t}
@board
columns: To do | Doing | Done
- Train leads | To do | 30 minutes each | owner=Lena tone={t}
- Set up phones | Doing | Site 9 is left | owner=Marcus date="9 Jan" tone={t}
- Agree the test | Done | in writing | tone={t}

# Cards {t}
@cards
- No new hardware | the phones they have | icon=phone status=Ready tone={t}
- Private by default | audio is deleted | tone={t}
'''
PICKS = ''.join('# Pick %s\n@compare\ncolumns: Paper | App | Relay\npick: %s\n- Price | Free | $9 | $4\n- Used | yes | no | yes\n\n' % (p, p)
                for p in ('Paper', 'App', 'Relay'))
NOTES = ''.join('# Say %s\n@callout\ntone: %s\nOne thing with a [link](https://example.com).\n- A point\n\n' % (t, t) for t in ('note', 'risk', 'good'))


@pytest.fixture(scope='module')
def browser():
    try:
        chrome.find_browser()
    except chrome.NoBrowser:
        pytest.skip('no Chrome or Edge on this computer')
    with chrome.Browser() as b:
        yield b


@pytest.mark.parametrize('style', list(screens.STYLES))
def test_every_tone_can_be_read(browser, tmp_path, style):
    found = []
    tab = browser.tab(1400, 1400)
    try:
        for device in ('phone', 'desktop'):
            text = '---\ndevice: %s\n---\n' % device + '\n'.join(SCREEN.format(t=t) for t in screens.TONES) + BUTTONS
            html, drawn = render.page(screens.parse(text), text, tmp_path, style)
            out = tmp_path / (device + '.html')
            out.write_text(html, encoding='utf-8')
            tab.goto(str(out))
            found += drawn + ['%s %s' % (device, p['msg']) for p in tab.eval('window.kit.check()')]
        text = '---\ntype: page\ntitle: Tones\nstyle: %s\n---\n' % style + '\n'.join(BLOCKS.format(t=t) for t in page.TONES) + '\n' + PICKS + NOTES
        html, problems = page.render(page.parse(text), text, tmp_path)
        out = tmp_path / 'page.html'
        out.write_text(html, encoding='utf-8')
        tab.goto(str(out))
        found += problems
        for theme in ('light', 'dark'):
            tab.eval('document.documentElement.setAttribute("data-theme", "%s")' % theme)
            found += ['page %s' % p['msg'] for p in tab.eval('%s(1280)' % pagecheck.PROBE)]
    finally:
        tab.close()
    assert found == []


def test_a_page_lays_see_through_panels_over_the_background():
    assert page._opaque('--bg:#3a2ea6;--surface:rgba(255,255,255,.14);--ink:#fff') == '--bg:#3a2ea6;--surface:#564bb2;--ink:#fff'
    assert page._opaque('--bg:#fff;--surface:#fff;--line:rgba(0,0,0,.1)') == '--bg:#fff;--surface:#fff;--line:rgba(0,0,0,.1)'
