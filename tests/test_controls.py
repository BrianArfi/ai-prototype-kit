# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""The controls, the map and the receipt: one test of each one's own behaviour."""
import json
import shutil
from contextlib import contextmanager
from pathlib import Path

import pytest

from test_mockup import browser_or_skip, catalog, check, chrome, render, screens, widgets

TEXT = '''# Start
slider: Budget | 40 | min=10 | max=200 | step=5 | unit=$
stepper: Loaves | 1 | min=1 | max=3
rating: How was it? | 2
code: Your code | 4 -> toast:Code accepted
calendar: 2027-01 | range | pick=14 | off=sat,sun
map: Rider | 1.8 km
- Bakery
- Your door -> more
receipt: Order 214
- Bread | $14.00
- Rye | $6.50
- Discount | -$1.50 | extra
button: On -> more

# More
text: Second screen
button: Back -> back
'''


def draw(text, tmp_path, lang=None):
    if lang:
        text = '---\nlang: %s\n---\n%s' % (lang, text)
    page, problems = render.page(screens.parse(text), text, tmp_path)
    assert problems == []
    return page


@contextmanager
def opened(tmp_path):
    browser_or_skip()
    (tmp_path / 'c.html').write_text(draw(TEXT, tmp_path), encoding='utf-8')
    with chrome.Browser() as b:
        tab = b.tab(1280, 900)
        tab.goto(str(tmp_path / 'c.html'))
        tab.eval('window.q = s => document.querySelector("#app " + s); window.key = (el, k) => '
                 'el.dispatchEvent(new KeyboardEvent("keydown", {key: k, bubbles: true, cancelable: true})); 1')
        yield tab


def screen(tab):
    return tab.eval('kit.state()')['screen']


def away_and_back(tab):
    tab.eval('q(".c-button button").click()')
    assert screen(tab) == 'more'
    tab.eval('q(".screen[data-id=more] .c-button button").click()')
    assert screen(tab) == 'start'


def test_slider_moves_shows_and_keeps(tmp_path):
    with opened(tmp_path) as tab:
        tab.eval('var s = q(".c-slider input"); s.value = 75; s.dispatchEvent(new Event("input", {bubbles: true}))')
        away_and_back(tab)
        assert tab.eval('[q(".c-slider input").value, q(".c-slider output").textContent]') == ['75', '$75']
        tab.eval('key(q(".c-slider input"), "ArrowRight")')
        assert screen(tab) == 'start'


def test_stepper_stops_at_the_ends_and_takes_arrows(tmp_path):
    with opened(tmp_path) as tab:
        value = 'q(".c-stepper output").textContent'
        for _ in range(5):
            tab.eval('q(".c-stepper [data-step=\'1\']").click()')
        assert tab.eval(value) == '3' and tab.eval('q(".c-stepper [data-step=\'1\']").disabled')
        tab.eval('key(q(".c-stepper [data-step=\'-1\']"), "ArrowLeft")')
        assert tab.eval(value) == '2' and screen(tab) == 'start'
        away_and_back(tab)
        assert tab.eval(value) == '2'


def test_rating_tap_and_arrows(tmp_path):
    with opened(tmp_path) as tab:
        on = 'document.querySelectorAll("#app .c-rating .on").length'
        tab.eval('q("[data-star=\'4\']").click()')
        assert tab.eval(on) == 4
        tab.eval('key(q("[data-star=\'4\']"), "ArrowRight")')
        assert tab.eval(on) == 5 and screen(tab) == 'start'


def test_code_types_pastes_and_goes_on(tmp_path):
    with opened(tmp_path) as tab:
        boxes = 'Array.from(document.querySelectorAll("#app .c-code input"), x => x.value).join("")'
        tab.eval('var a = q(".c-code input"); a.focus(); a.value = "7"; a.dispatchEvent(new Event("input", {bubbles: true}))')
        assert tab.eval('document.activeElement.getAttribute("aria-label")') == 'Digit 2'
        tab.eval('var d = new DataTransfer(); d.setData("text", "12 34"); q(".c-code input").dispatchEvent('
                 'new ClipboardEvent("paste", {clipboardData: d, bubbles: true, cancelable: true}))')
        assert tab.eval(boxes) == '1234'
        assert tab.eval('document.getElementById("toast").textContent') == 'Code accepted'
        tab.eval('key(q(".c-code input"), "ArrowRight")')
        assert screen(tab) == 'start'


def test_calendar_range_closed_days_and_arrows(tmp_path):
    with opened(tmp_path) as tab:
        out = 'q(".c-calendar output").textContent'
        day = lambda n: 'q("[data-day=\'%d\']")' % n
        assert tab.eval(out) == '14 January' and tab.eval(day(16) + '.disabled')
        tab.eval(day(12) + '.click()')
        tab.eval(day(15) + '.click()')
        assert tab.eval(out) == '12 \u2192 15 January'
        tab.eval(day(15) + '.focus(); key(' + day(15) + ', "ArrowRight")')      # over the weekend
        assert tab.eval('document.activeElement.textContent') == '18' and screen(tab) == 'start'
        away_and_back(tab)
        assert tab.eval(out) == '12 \u2192 15 January'


def test_calendar_week_and_language(tmp_path):
    text = '# A\ncalendar: 2027-01\n'
    page = draw(text, tmp_path, 'id')
    assert '<span>Sen</span><span>Sel</span>' in page and 'Januari 2027' in page
    # 1 January 2027 is a Friday: four blanks from Monday, five from Sunday
    assert '<div class="days">' + '<span></span>' * 4 + '<button' in page
    sunday = draw('# A\ncalendar: 2027-01 | start=sun\n', tmp_path)
    assert '<div class="days">' + '<span></span>' * 5 + '<button' in sunday


def test_map_is_the_same_for_the_same_input(tmp_path):
    def art(title):
        page = draw('# A\nmap: %s | 2 km\n- Shop\n- Home\n' % title, tmp_path)
        return page[page.index('<div class="canvas">'):page.index('</svg>', page.index('<div class="canvas">'))]

    assert art('Way') == art('Way') and art('Way') != art('Other way')
    for part in ('class="river"', 'class="park"', 'class="route"', 'class="main"'):
        assert part in art('Way')


def test_map_pin_is_a_target(tmp_path):
    with opened(tmp_path) as tab:
        tab.eval('q("button.pin-label").click()')
        assert screen(tab) == 'more'


def test_receipt_adds_up_and_warns(tmp_path):
    good = '# A\nreceipt: R | total=$19.00\n- Bread | $14.00\n- Rye | $6.50\n- Off | -$1.50 | extra\n'
    assert check.static(screens.parse(good), good) == []
    page = draw(good, tmp_path)
    assert '<b>$20.50</b>' in page and '<b>$19.00</b>' in page
    bad = good.replace('total=$19.00', 'total=$21.00')
    found = check.static(screens.parse(bad), bad)
    assert [f['line'] for f in found] == [2] and '$19.00' in found[0]['msg']
    assert widgets.receipt_warnings(screens.parse(good)['screens'][0]['comps'][0]) == []
    rupiah = '# A\nreceipt: R\n- Roti | Rp 19.500\n- Teh | Rp 5.000\n'
    assert '<b>Rp 24.500</b>' in draw(rupiah, tmp_path)


@pytest.mark.parametrize('line', [
    'slider: A | 500', 'stepper: A | x', 'rating: A | 9', 'code: A | 9', 'calendar: January',
    'calendar: 2027-01 | pick=3-5', 'calendar: 2027-02 | off=31', 'map: A', 'receipt: A\n- x | lots'])
def test_field_errors_name_the_line(line):
    with pytest.raises(screens.ScreenError) as e:
        screens.parse('# A\n' + line + '\n')
    assert json.dumps(e.value.args[0] if e.value.args else str(e.value)).count('line ') >= 1


@pytest.mark.parametrize('device', ['phone', 'desktop'])
def test_every_component_on_a_dark_style(tmp_path, device):
    browser_or_skip()
    shutil.copy(Path(__file__).with_name('dark.css'), tmp_path / 'dark.css')
    parts = '\n'.join(c['example'] for c in catalog()['components'].values())
    text = '---\nstyle: dark.css\ndevice: %s\naccent: "#2457c5"\n---\n# Start\n%s\n' % (device, parts)
    page = draw(text, tmp_path)
    assert 'class="style-dark"' in page
    (tmp_path / 'd.html').write_text(page, encoding='utf-8')
    assert check.browser(tmp_path / 'd.html', tmp_path / 'd.png') == []


def test_accent_text_is_readable_on_both(tmp_path):
    assert render._readable('#2457c5', '#111418')[0] > '#2457c5'
    assert render._readable('#ffee00', '#fafaf7')[0] < '#ffee00'
