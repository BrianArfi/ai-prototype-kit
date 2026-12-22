# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""What a person writes is on the screen, or the build says which line is not and what to write."""
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skills' / 'ai-prototype-kit'
sys.path.insert(0, str(SKILL / 'scripts'))

from kitlib import catalog, check, page, presets, render, screens  # noqa: E402


def page_says(body):
    try:
        doc = page.parse('---\ntype: page\ntitle: T\n---\n# One section | a line\n%s\n' % body)
        return [p['msg'] for p in page.render(doc, '', ROOT / 'examples')[1]]
    except page.PageError as e:
        return [p['msg'] for p in e.problems]


def mockup_says(body, more='# Done\ntext: ok\n'):
    text = '---\ntype: mockup\ntitle: T\n---\n# Home\n%s\n%s' % (body, more)
    try:
        doc = screens.parse(text)
    except screens.ScreenError as e:
        return e.problems
    html, problems = render.page(doc, text, ROOT / 'examples')
    said = check.static(doc, text)
    return problems + ['line %d: %s' % (p['line'], p['msg']) for p in said if 'cannot be reached' not in p['msg']]


def first(body):
    return screens.parse('# Home\n%s\n' % body)['screens'][0]['comps'][0]


@pytest.mark.parametrize('body, told', [
    ('@steps\n- a | b | c\n- d', '"c" would not be seen'),
    ('@flow\n- a\n  - under it\n- b', 'does not show indented lines'),
    ('@steps\n- a\n- b\n> a note', 'a page has no speaker notes'),
    ('@quote\nI said it.\nby: Ana\n![x](a.png)', '@quote does not show a picture'),
    ('@image\n![A screen](a.png) and words', '"and words" behind the picture would not be seen'),
    ('@steps\n- a | tone=goood\n- b', 'tone="goood" is not known. Did you mean "good"?'),
    ('@callout tone=loud\nWords.', 'tone="loud" is not known. Use: note, risk, good'),
    ('@table\ncolumns: A | B\n- x | 5 tone=greeen\n- y | 6', 'tone="greeen" is not known'),
    ('@table\ncolumns: A | B\npick: Nope\n- x | 5\n- y | 6', '"pick: Nope" is not the name of a line. Names: x | y'),
    ('@bars\nmark: Site9\n- Site 9 | 1\n- Site 4 | 2', 'Did you mean "Site 9"?'),
    ('@lines\nx: 1 | 2\nmark: Nope\n- a | 1 2', '"mark: Nope" is not the name of a line'),
    ('@plan\nover: Week 1 | Week 2\nnow: Week 9\n- Build | 1\n- Ship | 2', '"now: Week 9" is not a period'),
    ('@code\nlines: 4-5\n```\nx\n```', 'lines: "4-5" is not a line or range inside 1-1'),
])
def test_a_page_says_what_would_not_be_seen(body, told):
    assert told in ' '.join(page_says(body)), page_says(body)


@pytest.mark.parametrize('body, seen', [
    ('@plan\nover: Week 1 | Week 2\n- Build\n  - Draw it | 1\n  - Test it | 2', ('Draw it', 'Test it')),
    ('@cta\nCome along.\nbutton: Go -> https://example.com\n- Bring a friend | they get in free\n- Be early', ('they get in free',)),
    ('@faq\n- Why? | Because\n  - More | and a bit more\n- How? | Like this', ('and a bit more',)),
    ('@stats\n- Stops | to=6 from=9 | per week', ('per week',)),
])
def test_a_page_draws_every_field(body, seen):
    doc = page.parse('---\ntype: page\ntitle: T\n---\n# One section\n%s\n' % body)
    html, problems = page.render(doc, '', ROOT / 'examples')
    assert problems == [] and all(word in html for word in seen)


@pytest.mark.parametrize('body, told', [
    ('button: Pay | disabled -> done', 'line 6: "disabled" is not shown. button takes: label'),
    ('list: Stock\n- Milk | 2 litres | cold | fresh', 'line 7: "fresh" is not shown'),
    ('bar: Orders | today | late', 'line 6: "late" is not shown. bar takes'),
    ('select: City | Paris\n- Rome\n- Oslo', 'select: "Paris" is not one of the choices: Rome, Oslo'),
    ('text: a | tone=goood', 'tone="goood" is not known. Did you mean "good"?'),
    ('tabs: Open* | Closed\ntext: a | tab=Opne', 'there is no tab "Opne", so this would never show. Did you mean "Open"?'),
    ('text: a | tab=Open', 'tab=Open needs a "tabs: ..." line on this screen'),
    ('text: a | when=paid', 'nothing sets "paid", so this never shows'),
    ('text: a | when=!paid', 'nothing sets "paid", so this always shows'),
    ('button: Pay -> done set payed=1\ntext: a | when=paid', 'Did you mean "payed"?'),
    ('button: Pay -> done set by=Bank transfer\ntext: a | when=by=card', 'nothing sets by to "card", so this never shows. It is set to: Bank transfer'),
    ('list: To do\n- Milk | done=milk', 'so the tick of "Milk" never shows'),
    ('progress: Steps | count=a,b\nbutton: A -> done set a=1', 'nothing sets "b", so the count of b never shows'),
])
def test_a_prototype_says_what_would_not_be_seen(body, told):
    assert told in ' '.join(mockup_says(body)), mockup_says(body)


@pytest.mark.parametrize('body', [
    'tabs: Open* | Done today\ntext: a | tab=done today\nbutton: Go -> done',
    'button: Pay -> done set by=Bank transfer, city=Bandung\ntext: a | when=by=Bank transfer\ntext: b | when=!by, city=Bandung',
    'toggle: Alerts | on -> set alerts=1\ntext: a\nwhen: alerts',
    'text: a | when=ready\n```script\nkit.set("ready", 1)\n```',
])
def test_a_condition_that_can_come_true_is_taken(body):
    assert mockup_says(body) == []


def test_a_value_needs_no_quotes_and_no_fixed_place():
    assert first('field: Name | placeholder=Your full name')['attrs'] == {'placeholder': 'Your full name'}
    pay = first('receipt: Pay | total=$5 | note=Paid by card, thank you\n- Tea | $5')
    assert pay['attrs']['note'] == 'Paid by card, thank you'
    row = first('list: Stock\n- Milk | tag=Low stock tone=bad | 2 litres')['rows'][0]
    assert (row['detail'], row['attrs']) == ('2 litres', {'tag': 'Low stock', 'tone': 'bad'})
    small = first('text: Small print tone=muted')
    assert (small['text'], small['attrs']) == ('Small print', {'tone': 'muted'})
    assert first('text: Write a=b here')['text'] == 'Write a=b here'


def test_one_colour_word_works_in_every_format():
    assert first('text: a | tone=mute')['attrs']['tone'] == 'muted'
    assert first('banner: a | tone=accent')['attrs']['tone'] == 'info'
    doc = page.parse('# A\n@callout tone=warning\nWords.\n# B\n@steps\n- a | tone=success\n- b | tone=muted')
    assert doc['blocks'][0]['opts']['tone'] == 'risk'
    assert [i['attrs']['tone'] for i in doc['blocks'][1]['items']] == ['good', 'mute']


HEAD = '---\ntype: %s\ntitle: T\n---\n'
EXAMPLES = [(f.name, f.read_text(encoding='utf-8')) for f in sorted((ROOT / 'examples').glob('*.md'))]
EXAMPLES += [('part ' + k, HEAD % 'mockup' + '# Home\n%s\n# Start\ntext: a\n# Pick\ntext: b\n' % s['example'])
             for k, s in catalog()['components'].items() if s.get('example')]
EXAMPLES += [('block ' + k, HEAD % 'page' + s['example'] + '\n') for k, s in page.catalog()['kinds'].items() if s.get('example')]
EXAMPLES += [('start ' + k, presets.starter(k)) for k in presets.PRESETS]


@pytest.mark.parametrize('name, text', EXAMPLES, ids=[n for n, _ in EXAMPLES])
def test_every_text_the_kit_ships_draws_all_its_words(name, text):
    kind = re.search(r'^type:\s*(\w+)', text, re.M)
    if kind and kind.group(1) == 'deck':
        pytest.skip('decks are checked by deck.py')
    if kind and kind.group(1) == 'page':
        problems = [p['msg'] for p in page.render(page.parse(text), text, ROOT / 'examples')[1]]
    else:
        problems = render.page(screens.parse(text), text, ROOT / 'examples')[1]
    assert [p for p in problems if 'is not there' not in p and 'no such' not in p] == []
