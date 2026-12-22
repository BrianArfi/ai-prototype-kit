# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""Starter texts of `new page --for NAME`. Every [[question]] is found by the check until it is answered."""

HEAD = '''---
type: page
title: [[Short name of this %s]]
for: %s
---
<!-- Replace each [[question]] with your answer. Delete blocks you do not need.
     One block is "# Statement | detail" plus "@kind". Say the point in the heading.
     All blocks: kit.py parts page. One block: kit.py parts page stats. -->
'''

B = {
    'hero': '''
# [[What is the point, as one sentence?]] | [[Why does it matter to this reader?]]
@hero
- [[Key number]] | [[What does it count?]] | source="[[Who measured it?]]"
ask: [[What do you want from the reader?]]
''',
    'context': '''
# [[What is happening today, as a statement?]]
@text
[[Two or three short sentences: who is affected, how often, what it costs.]]
''',
    'stats': '''
# [[Which numbers prove it?]]
@stats
- [[What is measured]] | [[Unit or period]] | to=[[Value]] source="[[Where from?]]"
- [[What else is measured]] | [[Unit or period]] | to=[[Value]] source="[[Where from?]]"
''',
    'before-after': '''
# [[What changes for the reader?]]
@before-after
before: Today
after: [[With what?]]
- [[What happens today?]]
+ [[What happens after?]]
''',
    'flow': '''
# [[How does it work, in one sentence?]]
@flow
- [[First stage]] | [[What happens?]]
- [[Second stage]] | [[What happens?]]
- [[Third stage]] | [[What comes out?]]
''',
    'steps': '''
# [[What are the steps?]]
@steps
- [[Step one]] | [[Who does what?]]
- [[Step two]] | [[Who does what?]]
''',
    'compare': '''
# [[Why this option and not the others?]]
@compare
columns: [[Keep as is]] | [[Other option]] | [[Your option]]
- [[Criterion]] | [[Value]] | [[Value]] | [[Value]]
''',
    'table': '''
# [[What are the facts, side by side?]]
@table
columns: [[Thing]] | [[Fact]] | [[Fact]]
- [[Name]] | [[Value]] | [[Value]]
''',
    'plan': '''
# [[What happens when?]]
@plan
over: Week 1 | Week 2 | Week 3 | Week 4
- [[Task]] | 1 | [[Who?]]
- [[Task]] | 2-4 | [[Who?]]
''',
    'timeline': '''
# [[What happened, or will happen, in order?]]
@timeline
- [[Date]] | [[Event]] | [[Detail]]
- [[Date]] | [[Event]] | [[Detail]]
''',
    'people': '''
# [[Who is involved?]]
@people
- [[Name]] | [[What they own]]
''',
    'risk': '''
# [[What can go wrong, or is not done yet?]]
@callout tone=risk
[[The risk and what you will do about it.]]
''',
    'checklist': '''
# [[What must be true to call it a success?]]
@checklist
- [[Measure]] | [[Target]]
''',
    'decision': '''
# Decision
@decision
recommend: [[What should happen?]]
why: [[The strongest reason]]
owner: [[Who owns it?]]
date: [[Decide by when?]]
question: [[What do you ask the reader?]]
''',
    'faq': '''
# [[Which questions will the reader ask?]]
@faq
- [[Question]] | [[Short answer]]
- [[Question]] | [[Short answer]]
''',
    'cards': '''
# [[What does the reader get?]]
@cards
- [[Benefit]] | [[One sentence]] | icon=check
- [[Benefit]] | [[One sentence]] | icon=clock
- [[Benefit]] | [[One sentence]] | icon=lock
''',
    'quote': '''
# [[What does a user say?]]
@quote
[[Their words. Only a real quote, with permission.]]
by: [[Name]]
role: [[Job or place]]
''',
    'bars': '''
# [[Which one is biggest, and by how much?]]
@bars
unit: [[unit]]
- [[Label]] | [[Number]]
- [[Label]] | [[Number]]
''',
    'sources': '''
# Sources
@sources
- [[Document or person]] | [[Date, and what it says]]
''',
    'cta': '''
# [[What should the reader do now?]]
@cta
[[One sentence: what it costs them and what happens next.]]
button: [[Button label]] -> [[https or mailto address]]
''',
}

PRESETS = {
    'proposal': ('hero', 'context', 'stats', 'flow', 'compare', 'plan', 'risk', 'decision', 'sources'),
    'report': ('hero', 'stats', 'bars', 'context', 'table', 'risk', 'timeline', 'sources'),
    'onepager': ('hero', 'before-after', 'flow', 'stats', 'cta'),
    'explainer': ('hero', 'context', 'before-after', 'flow', 'steps', 'faq', 'cta'),
    'decision': ('hero', 'decision', 'context', 'compare', 'risk', 'checklist', 'sources'),
    'spec': ('hero', 'context', 'flow', 'steps', 'table', 'checklist', 'risk', 'faq'),
    'status': ('hero', 'stats', 'checklist', 'plan', 'risk', 'people'),
    'faq': ('hero', 'faq', 'cta'),
    'landing': ('hero', 'cards', 'flow', 'quote', 'faq', 'cta'),
}


def starter(name):
    return HEAD % (name, name) + ''.join(B[k] for k in PRESETS[name])
