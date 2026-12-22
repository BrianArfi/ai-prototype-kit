# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""Tests for the text format. They ship with every skill that uses outline.py."""
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(next((p.parent for p in HERE.parent.glob('skills/*/scripts/outline.py')), HERE)))
import outline  # noqa: E402

DOC = '''---
title: Relay pilot
minutes: 12
---

# A handover costs 25 minutes
@pictures cols=3
tag: Problem
- Voice note | the story, spoken | icon=mic
- Paper | a second place | icon=doc value="25 min" tone=bad
+ After | one list
  - child one
  - child two | detail
> Say it slowly.
> Source: operations.

> Second note.

Some paragraph here.
![A real screen](shot.png) mark="10 20 30 40"
```bash
$ docker run - | cat
# not a title
```

# Second
@loop
- `a | b` in code | c \\| d
- Price: $4 a | b=c d | x=1
'''


def test_header_blocks_and_items():
    d = outline.parse(DOC)
    assert d['meta'] == {'title': 'Relay pilot', 'minutes': '12'}
    a, b = d['blocks']
    assert (a['kind'], a['opts']) == ('pictures', {'cols': '3', 'tag': 'Problem'})
    assert a['items'][1] == {'text': 'Paper', 'detail': 'a second place', 'more': [], 'kids': [], 'line': 10,
                             'attrs': {'icon': 'doc', 'value': '25 min', 'tone': 'bad'}}
    assert [k['text'] for k in a['plus'][0]['kids']] == ['child one', 'child two']
    assert a['notes'] == 'Say it slowly. Source: operations.\nSecond note.'
    assert a['text'] == ['Some paragraph here.']
    assert (a['images'][0]['src'], a['images'][0]['after']) == ('shot.png', 'mark="10 20 30 40"')
    assert a['code'][0]['text'] == '$ docker run - | cat\n# not a title'
    assert b['items'][0]['text'] == '`a | b` in code' and b['items'][0]['detail'] == 'c | d'
    assert b['items'][1]['detail'] == 'b=c d' and b['items'][1]['attrs'] == {'x': '1'}


def test_plain_text_is_never_an_option():
    d = outline.parse('# T\nNote: this is a sentence.\nhttps://example.com/a?b=c\n- https://example.com/a?b=c\n- 5 = five\n- "quoted | text"')
    b = d['blocks'][0]
    assert b['opts'] == {} and len(b['text']) == 2
    assert b['items'][0]['text'] == 'https://example.com/a?b=c' and not b['items'][0]['attrs']
    assert b['items'][1]['text'] == '5 = five'
    assert (b['items'][2]['text'], b['items'][2]['detail']) == ('"quoted', 'text"')


def test_windows_files_comments_and_empty():
    d = outline.parse('\ufeff# T\r\n<!-- a\r\nb -->\r\n- one\r\n')
    assert [i['text'] for i in d['blocks'][0]['items']] == ['one']
    assert outline.parse('')['blocks'] == []


@pytest.mark.parametrize('text, part', [
    ('---\ntitle: x\n', 'never closed'),
    ('hello\n# T', 'before the first'),
    ('# T\n```\nabc', 'never closed'),
    ('# T\n@a\n@b', 'already is @a'),
    ('# T\n@a some words', 'key=value'),
])
def test_errors_say_the_line(text, part):
    with pytest.raises(outline.OutlineError) as e:
        outline.parse(text)
    assert part in str(e.value) and 'line' in str(e.value)


CATALOG = {'meta': {'title': 'name', 'minutes': 'length'},
           'all': {'opts': {'tag': 'small label'}, 'attrs': {'tone': 'good or bad', 'icon': 'icon name'}},
           'kinds': {'loop': {'use': 'A cost that repeats', 'items': [3, 6, 'one step'], 'opts': {'number': 'big number'},
                              'need': ['number'], 'example': '- a\n- b\n- c\nnumber: 3'},
                     'screen': {'use': 'Proof', 'need': ['image'], 'items': [0, 3, 'a fact'], 'attrs': {'value': 'big number'}}}}


def test_validate_names_the_line_and_the_fix():
    d = outline.parse('---\ntitel: x\n---\n# A\n@lop\n# B\n@loop\nnumbr: 3\n- one | icn=x\n# C\n@screen\n+ no\n# D')
    text = '\n'.join(outline.validate(d, CATALOG))
    for part in ('Did you mean "title"', 'Did you mean "loop"', 'Did you mean "number"', 'Did you mean "icon"', 'wants 3 to 6',
                 'needs "number', 'takes no "+"', 'needs an image', 'no @kind line'):
        assert part in text, part
    good = outline.parse('# A\n@loop\nnumber: 3\n- a\n- b\n- c | tone=bad')
    assert outline.validate(good, CATALOG) == []


def test_another_word_for_a_kind_leads_to_it():
    kinds = {'bars': {'also': ['chart']}, 'points': {'also': ['cards', 'two-columns']}}
    assert [outline.meant(w, kinds) for w in ('cards', 'Two_Columns', 'chart', 'point', 'zzz')] == ['points', 'points', 'bars', 'points', '']
    out = outline.validate(outline.parse('# A\n@cards\n- a'), {'kinds': kinds})
    assert out == ['slide 1 (line 1): there is no @cards. Did you mean "points"?']


def test_reference_is_generated():
    page = outline.reference(CATALOG)
    assert '### @loop' in page and '(required)' in page and '3 to 6' in page
    assert '### @screen' not in outline.reference(CATALOG, only=['loop'])


@pytest.mark.parametrize('line, detail, more, attrs', [
    ('Name | 30 | the old way tone=bad', '30', ['the old way'], {'tone': 'bad'}),
    ('Name | a = b', 'a = b', [], {}),
    ('Name | see a=b for more', 'see a=b for more', [], {}),
    ('Name | https://example.com/?icon=mic', 'https://example.com/?icon=mic', [], {}),
    ('Name | tone=good | the words', 'the words', [], {'tone': 'good'}),
    ('Name | icon=mic | b | tone=good | c', 'b', ['c'], {'icon': 'mic', 'tone': 'good'}),
    ('Name | source=Paid by card', '', [], {'source': 'Paid by card'}),
    ('Name | words | source=Paid by card tone=bad', 'words', [], {'source': 'Paid by card', 'tone': 'bad'}),
    ('Name | colour=dark red', 'colour=dark red', [], {}),
    ('Name | source="Paid by card', 'source="Paid by card', [], {}),
])
def test_an_attribute_is_read_wherever_it_is_clear(line, detail, more, attrs):
    item = outline.parse('# T\n- top\n  - %s\n' % line)['blocks'][0]['items'][0]
    outline.loose_attrs(item, {'tone', 'icon', 'source'})
    kid = item['kids'][0]
    assert (kid['text'], kid['detail'], kid['more'], kid['attrs']) == ('Name', detail, more, attrs)


def test_a_value_after_the_kind_may_hold_spaces():
    b = outline.parse('# T\n@flow before=Old way after=New way\n- a')['blocks'][0]
    assert b['opts'] == {'before': 'Old way', 'after': 'New way'}
    with pytest.raises(outline.OutlineError, match='only key=value pairs'):
        outline.parse('# T\n@flow Old way\n- a')
