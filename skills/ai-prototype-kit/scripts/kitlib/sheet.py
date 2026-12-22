# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""styles --open / --out: the same small screen in every look, on one page."""
import html
import tempfile
import webbrowser
from pathlib import Path

from . import Stop, render, screens
from .vendored import ME

MARK = '<meta name="generator" content="ai-prototype-kit styles">'
DEMO = '''---
type: mockup
title: Demo
style: %s
---
# Today
bar: Bakery | Friday
heading: 12 orders to bake | First pick-up at 07:30
stats:
- 12 | orders | tone=good
- 2 | late | tone=bad
list: Next up
- Sourdough x2 | Ana, 07:30 | icon=clock tag=New -> back
- Rye loaf | Ben, 08:00 | icon=clock -> back
toggle: Tell me about new orders | | on
button: Start baking -> toast:Started
nav: Today* | Orders
'''
PAGE = '''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
%s
<title>%d looks</title>
<style>
body{margin:0;padding:24px;font:14px/1.4 system-ui,sans-serif;background:#ddd;color:#111}
main{display:flex;flex-wrap:wrap;gap:20px}
figure{margin:0;width:260px}
div{width:260px;height:480px;overflow:hidden;background:#fff}
iframe{width:400px;height:739px;border:0;transform:scale(.65);transform-origin:0 0}
figcaption{margin-top:6px}
b{display:block;font-size:15px}
</style>
</head>
<body>
<h1>%d looks</h1>
<p>Say the name, or put <code>style: NAME</code> in the header of the text file.</p>
<main>
%s
</main>
</body>
</html>
'''


def draw():
    figures = []
    for name, what in screens.STYLES.items():
        text = DEMO % name
        page = render.page(screens.parse(text), text, Path.cwd())[0]
        figures.append('<figure><div><iframe title="%s" srcdoc="%s"></iframe></div>'
                       '<figcaption><b>%s</b>%s</figcaption></figure>'
                       % (name, html.escape(page), name, html.escape(what)))
    return PAGE % (MARK, len(figures), len(figures), '\n'.join(figures))


def run(out, show):
    """Write the page to `out`, or to the temp folder and open it."""
    path = Path(out) if out else Path(tempfile.gettempdir()) / 'ai-prototype-kit-styles.html'
    if out and path.exists() and MARK not in path.read_text(encoding='utf-8', errors='replace'):
        raise Stop('%s is there and is not a styles page. Pick another name: %s styles --out NAME.html' % (path, ME))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(draw(), encoding='utf-8', newline='\n')
    print('wrote %s' % path.resolve())
    if show and not out and not webbrowser.open(path.resolve().as_uri()):
        print('no browser answered. Open the file above yourself')
    return 0
