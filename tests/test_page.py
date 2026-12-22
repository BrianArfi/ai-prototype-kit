# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""type: page. One browser for the whole file, one tab per test."""
import re
import subprocess
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1] / 'skills' / 'ai-prototype-kit'
sys.path.insert(0, str(SKILL / 'scripts'))

import chrome  # noqa: E402
from kitlib import blocks, page, pagecheck  # noqa: E402

CAT = page.catalog()
EVERY = '---\ntype: page\ntitle: All\n---\n' + '\n\n'.join(
    v['example'] for k, v in CAT['kinds'].items() if k != 'image') + '\n'
EXAMPLES = sorted(p for p in (SKILL.parents[1] / 'examples').glob('*.md') if 'type: page' in p.read_text(encoding='utf-8'))


def build(text, base='.'):
    return page.render(page.parse(text), text, base)


@pytest.fixture(scope='module')
def browser():
    with chrome.Browser() as b:
        yield b


@pytest.fixture
def tab(browser):
    t = browser.tab(1280, 900)
    t.media(scheme='light', reduced=True)
    yield t
    t.close()


def probe(tab, html, tmp_path):
    f = tmp_path / 'p.html'
    f.write_text(html, encoding='utf-8')
    tab.goto(str(f))
    found = []
    for width in (1280, 360):
        for theme in ('light', 'dark'):
            tab.size(width, 800)
            tab.eval('document.documentElement.setAttribute("data-theme", "%s")' % theme)
            found += tab.eval('%s(%d)' % (pagecheck.PROBE, width))
    return found


@pytest.mark.parametrize('text,line', [
    ('# A\n@nothing\n', 1),
    ('# A\n@bars\n- x | many\n- y | 2\n', 4),
    ('# A\n@table\ncolumns: a | b\n- only | two | three\n', 4),
    ('# A\n@plan\nfrom: 2026-01-05\n- x | soon\n', 4),
    ('# A\n@board\ncolumns: To do | Done\n- x | Later\n', 4),
])
def test_errors_name_the_line(text, line):
    with pytest.raises(page.PageError) as e:
        page.parse('---\ntype: page\n---\n' + text)
    assert line + 2 <= e.value.problems[0]['line'] <= line + 3


def test_every_catalog_example(tab, tmp_path):
    html, problems = build(EVERY)
    assert problems == []
    assert probe(tab, html, tmp_path) == []


@pytest.mark.parametrize('path', EXAMPLES, ids=lambda p: p.stem)
def test_shipped_examples(path, tab, tmp_path):
    text = path.read_text(encoding='utf-8')
    html, problems = build(text, path.parent)
    static, _ = pagecheck.static(page.parse(text), text, html, path.parent)
    assert problems + static == []
    assert probe(tab, html, tmp_path) == []


def test_chart_arithmetic():
    html, _ = build('# B\n@bars\n- a | 50\n- b | 200\n\n# S\n@share\n- a | 1\n- b | 3\n\n'
                    '# L\n@lines\nx: 1 | 2 | 3\n- s | 0 10 20\n')
    assert '--v:0.2500' in html and '--v:1.0000' in html
    assert '>25%<' in html and '>75%<' in html
    assert 'points="0.00,100.00 50.00,50.00 100.00,0.00"' in html
    assert [blocks.nice_top(v) for v in (0, 7, 100, 130)] == [4, 8, 100, 200]


def test_plan_dates_are_to_scale():
    html, problems = build('# P\n@plan\nfrom: 2026-01-05\nunit: day\n- a | 2026-01-05..2026-01-06\n- b | 2026-01-08\n')
    assert problems == []
    assert 'inset-inline-start:0.000%;width:50.000%' in html
    assert 'inset-inline-start:87.500%' in html


def test_plan_reads_what_the_rows_say():
    weeks = build('# P\n@plan\n- Setup | Week 1\n- Run | Week 2..Week 4 | two sites\n')
    assert weeks[1] == [] and '--cols:' + ' '.join(['minmax(0,1fr)'] * 4) in weeks[0]
    assert 'inset-inline-start:25.000%;width:75.000%' in weeks[0]
    dates = build('# P\n@plan\nunit: day\n- a | 2026-01-05..2026-01-06\n- b | 2026-01-08\n')
    assert dates[1] == [] and 'inset-inline-start:0.000%;width:50.000%' in dates[0]
    over = ['Week 1', 'Week 2', 'Pre-launch', 'Go live']
    for value, want in (('2', (1, 1)), ('1-3', (0, 2)), ('Week 1 to Week 2', (0, 1)), ('week 2 - pre-launch', (1, 2)),
                        ('Pre-launch', (2, 2)), ('Pre-launch-Go live', (2, 3)), ('3-1', None), ('Week 9', None)):
        assert page.period(value, over) == want, value


def test_an_error_brings_the_rules_of_its_block(tmp_path):
    (tmp_path / 'p.md').write_text('---\ntype: page\n---\n# Hi\n@hero\n# The pilot\n@plan\ntag: x\n- Leads | 12\n'
                                   '# Next\n@bars\n- a | many\n', encoding='utf-8')
    r = subprocess.run([sys.executable, str(SKILL / 'scripts' / 'kit.py'), 'build', 'p.md', '--no-check'], cwd=tmp_path,
                       capture_output=True, text=True, encoding='utf-8', timeout=60)
    assert r.returncode == 2
    assert re.findall(r'line (\d+):', r.stderr) == sorted(re.findall(r'line (\d+):', r.stderr), key=int)
    assert '### @plan' in r.stderr and '### @bars' in r.stderr and 'over: Week 1' in r.stderr and '### @hero' not in r.stderr


def test_words_follow_lang():
    html, problems = build('---\nlang: id\nwords: owner=PIC\n---\n# K\n@decision\nrecommend: x\nowner: y\nwhy: z\n')
    assert problems == [] and '>PIC<' in html and '>Alasan<' in html
    assert 'dir="rtl"' in build('---\nlang: ar\n---\n# A\n@text\nx\n')[0]


def test_nothing_loads_from_the_network():
    html, _ = build(EVERY)
    assert not re.search(r'(src=|url\(|@import )["\']?(https?:)?//', html)
    text = '# A\n@html\n```html\n<img src="https://example.com/x.png" alt="x">\n```\n'
    found, _ = pagecheck.static(page.parse(text), text, build(text)[0], '.')
    assert any('network' in p['msg'] for p in found)


def test_readable_without_javascript(tab, tmp_path):
    html, _ = build(EVERY)
    f = tmp_path / 'p.html'
    f.write_text(re.sub(r'<script>.*?</script>', '', html, flags=re.S), encoding='utf-8')
    tab.goto(str(f))
    words = tab.eval('document.body.innerText')
    for block in page.parse(EVERY)['blocks']:
        head = re.sub(r'\W.*', '', block['head'])
        assert head.lower() in words.lower()


def test_contrast_check_finds_a_bad_colour(tab, tmp_path):
    html, _ = build('# A\n@text\nhello there\n')
    html = html.replace('</style>', '.p-md p{color:#ddd}</style>')
    assert any('contrast' in p['msg'] for p in probe(tab, html, tmp_path))


def test_print_gives_a_pdf_with_blocks_kept_whole(tab, tmp_path):
    html, _ = build(EVERY)
    f, out = tmp_path / 'p.html', tmp_path / 'p.pdf'
    f.write_text(html, encoding='utf-8')
    tab.goto(str(f))
    tab.media(scheme='light', reduced=True, kind='print')
    loose = tab.eval('Array.from(document.querySelectorAll(".p-panel,.p-decision,.p-side,.p-time li"))'
                     '.filter(e=>getComputedStyle(e).breakInside!=="avoid").length')
    tab.pdf(str(out))
    assert loose == 0 and out.read_bytes()[:4] == b'%PDF'


def test_unpack_and_same_output(tmp_path):
    src = tmp_path / 'a.md'
    src.write_bytes(EVERY.encode('utf-8'))
    kit = str(SKILL / 'scripts' / 'kit.py')
    for args in (['build', str(src), '--no-check'], ['unpack', str(tmp_path / 'a.html'), '--out', str(tmp_path / 'b.md')]):
        subprocess.run([sys.executable, kit] + args, check=True, capture_output=True, timeout=30)
    assert (tmp_path / 'b.md').read_bytes() == src.read_bytes()
    assert build(EVERY) == build(EVERY)


def html_of(tmp_path, body, head=''):
    src = tmp_path / 'p.md'
    src.write_bytes(('---\ntype: page\n%s---\n%s' % (head, body)).encode('utf-8'))
    r = subprocess.run([sys.executable, str(SKILL / 'scripts' / 'kit.py'), 'build', str(src), '--no-check'],
                       capture_output=True, text=True, encoding='utf-8')
    out = tmp_path / 'p.html'
    return r.stdout + r.stderr, out.read_text(encoding='utf-8') if out.exists() else ''


def test_an_attribute_after_a_note_is_an_attribute(tmp_path):
    said, page = html_of(tmp_path, '# Plan\n@plan\nfrom: 2027-01-04\nunit: week\n- Launch | 2027-01-05 | spare day 12 Jan tone=accent\n')
    assert 'spare day 12 Jan<' in page and 'tone=accent' not in page, said
    said, page = html_of(tmp_path, '# Say it\n@cards\n- Write `a tone=good` | the note `x tone=good`\n- Two | the sum is a=b\n')
    assert 'tone=good' in page and 'a=b' in page, said


def test_an_unknown_icon_is_reported_with_close_names(tmp_path):
    said, _ = html_of(tmp_path, '# Cards\n@cards\n- One | text | icon=layout-grid\n- Two | text | icon=check\n')
    assert 'no icon "layout-grid"' in said and 'Close:' in said and 'line 6' in said


def test_big_numbers_and_months_follow_the_language(tmp_path):
    body = '# Harga\n@bars\nunit: ribu\n- Workshop | 35000\n- Buku | 499\n\n# Jadwal\n@plan\nfrom: 2026-12-21\nunit: week\n- Rilis | 2026-12-23..2026-12-28\n'
    said, page = html_of(tmp_path, body, 'lang: id\n')
    assert '35.000 ribu' in page and '21 Des' in page, said
    said, page = html_of(tmp_path, body)
    assert '35,000 ribu' in page and '21 Dec' in page, said
