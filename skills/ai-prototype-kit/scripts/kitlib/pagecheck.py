# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""Checks of a page. static() reads the HTML and the text, browser() opens the page and draws the sheet.

Both return (problems, hints), lists of {'line', 'msg'}.
"""
import base64
import re
import tempfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

from .page import STARTER, bad, number

WALL = 120
_CSS_REMOTE = re.compile(r'(?:url\(\s*["\']?|@import\s+["\'])\s*(?:https?:)?//', re.I)
_JS_REMOTE = re.compile(r'\b(?:fetch|importScripts|WebSocket|EventSource)\s*\(\s*["\'](?:https?|wss?):|\.src\s*=\s*["\']https?:', re.I)
_VOID = ('area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr')


class _Page(HTMLParser):
    """Collects what the checks need, with the source line of the nearest data-line."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []             # (tag, line)
        self.ids, self.links, self.heads, self.images, self.loads, self.blocks = set(), [], [], [], [], []
        self.buf, self.buf_line = [], 0

    def line(self):
        return self.stack[-1][1] if self.stack else 0

    def flush(self):
        text = ' '.join(''.join(self.buf).split())
        if text:
            self.blocks.append((self.buf_line, text))
        self.buf = []

    def handle_starttag(self, tag, attrs):
        a = dict((k, v or '') for k, v in attrs)
        line = int(a['data-line']) if a.get('data-line', '').isdigit() else self.line()
        if a.get('id'):
            self.ids.add(a['id'])
        if tag in ('p', 'li', 'div', 'td', 'th', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'br', 'pre', 'figure', 'summary'):
            self.flush()
            self.buf_line = line
        if tag == 'a' and 'href' in a:
            self.links.append((line, a['href']))
        if re.match(r'h[1-6]$', tag):
            self.heads.append((line, int(tag[1])))
        if tag == 'img':
            self.images.append((line, a))
        if tag in ('img', 'script', 'iframe', 'video', 'audio', 'source', 'embed', 'track', 'input', 'image', 'use'):
            for key in ('src', 'srcset', 'poster', 'href', 'xlink:href'):
                if re.match(r'\s*(https?:)?//', a.get(key, ''), re.I):
                    self.loads.append((line, a[key]))
        if tag == 'link' and re.match(r'\s*(https?:)?//', a.get('href', ''), re.I):
            self.loads.append((line, a['href']))
        if tag == 'object' and re.match(r'\s*(https?:)?//', a.get('data', ''), re.I):
            self.loads.append((line, a['data']))
        if _CSS_REMOTE.search(a.get('style', '')):
            self.loads.append((line, a['style'][:60]))
        if tag not in _VOID:
            self.stack.append((tag, line))

    def handle_endtag(self, tag):
        if tag in ('p', 'li', 'div', 'td', 'th', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'pre', 'figure', 'summary'):
            self.flush()
        for k in range(len(self.stack) - 1, -1, -1):
            if self.stack[k][0] == tag:
                del self.stack[k:]
                break

    def handle_data(self, data):
        tag = self.stack[-1][0] if self.stack else ''
        if tag == 'style' and _CSS_REMOTE.search(data):
            self.loads.append((self.line(), _CSS_REMOTE.search(data).group(0)))
        elif tag == 'script':
            if _JS_REMOTE.search(data):
                self.loads.append((self.line(), _JS_REMOTE.search(data).group(0)))
        elif tag != 'style' and not any(t == 'pre' for t, _ in self.stack):
            self.buf.append(data)


def static(doc, source, html, base, out_name=''):
    problems, hints = [], []
    page = _Page()
    page.feed(html)
    page.close()
    for n, line in enumerate(source.split('\n'), 1):
        for m in STARTER.finditer(line):
            problems.append(bad(n, 'starter words left: "[[%s]]". Write your own words there' % m.group(1)[:50]))
    for line, href in page.links:
        if '[[' in unquote(href):                    # already reported as starter words
            continue
        if href.startswith('#'):
            if len(href) > 1 and unquote(href[1:]) not in page.ids:
                near = ', '.join(sorted(i for i in page.ids if not re.match(r'(kit-|q\d|src-)', i))[:8])
                problems.append(bad(line, 'the link %s goes nowhere. Anchors here: %s' % (href, near)))
            elif len(href) == 1:
                problems.append(bad(line, 'the link "#" goes nowhere. Name a section: #name'))
        elif not re.match(r'[a-zA-Z][\w+.-]*:|//', href):
            path = unquote(href.split('#')[0].split('?')[0])
            if path and path != out_name and not (Path(base) / path).exists():
                problems.append(bad(line, 'the link %s points to a file that is not there' % href))
    last = 0
    for line, level in page.heads:
        if level > last + 1:
            what = 'the page has no @hero, so it has no main heading' if not last else 'heading level jumps from %d to %d. Use one "#" less' % (last, level)
            problems.append(bad(line, what))
        last = level
    for line, a in page.images:
        if not a.get('alt', '').strip():
            problems.append(bad(line, 'an image has no alt text. Say what it shows'))
    for line, what in page.loads:
        problems.append(bad(line, 'loads from the network: %s. Put the file next to the text instead' % what[:80]))
    for line, text in page.blocks:
        words = len(text.split())
        if words > WALL:
            problems.append(bad(line, '%d words without a break (limit %d). Split the paragraph or make a list' % (words, WALL)))
    for b in doc['blocks']:
        if b['kind'] in ('hero', 'stats') and not b['opts'].get('source'):
            for it in b['items']:
                value = it['text'] if b['kind'] == 'hero' else it['attrs'].get('to', '')
                if number(value) is not None and not it['attrs'].get('source'):
                    hints.append(bad(it['line'], 'the number "%s" has no source. Add source="..." if you have one' % value))
    return problems, hints


# Runs inside the page. Reports overflow and weak contrast, with the source line.
PROBE = r'''(function(width){
  var out=[], seen={}, cv=document.createElement('canvas'); cv.width=cv.height=1;
  var cx=cv.getContext('2d',{willReadFrequently:true});
  function lineOf(el){var e=el.closest('[data-line]');return e?+e.getAttribute('data-line'):0}
  function add(el,kind,msg){var l=lineOf(el),k=kind+l;if(!seen[k]){seen[k]=1;out.push({line:l,msg:msg})}}
  function rgba(c){cx.clearRect(0,0,1,1);cx.fillStyle='rgba(0,0,0,0)';cx.fillStyle=c;cx.fillRect(0,0,1,1);
    var d=cx.getImageData(0,0,1,1).data;return [d[0],d[1],d[2],d[3]/255]}
  function over(top,under){var a=top[3];return [0,1,2].map(function(i){return top[i]*a+under[i]*(1-a)}).concat(1)}
  function behind(el){var stack=[];for(var e=el;e;e=e.parentElement){var c=rgba(getComputedStyle(e).backgroundColor);
    if(c[3]>0){stack.push(c);if(c[3]>=1)break}}
    var base=rgba(getComputedStyle(document.body).backgroundColor);if(base[3]<1)base=[255,255,255,1];
    for(var i=stack.length-1;i>=0;i--)base=over(stack[i],base);return base}
  function lum(c){var f=function(v){v/=255;return v<=0.03928?v/12.92:Math.pow((v+0.055)/1.055,2.4)};
    return 0.2126*f(c[0])+0.7152*f(c[1])+0.0722*f(c[2])}
  function scrolls(el){for(var e=el.parentElement;e&&e!==document.body;e=e.parentElement){
    var o=getComputedStyle(e).overflowX;if(o==='auto'||o==='scroll'||o==='hidden')return true}return false}
  var els=document.body.getElementsByTagName('*'), vw=document.documentElement.clientWidth;
  for(var i=0;i<els.length;i++){
    var el=els[i];
    if(el.closest('svg')&&el.tagName.toLowerCase()!=='text'||el.closest('.p-sr,script,[hidden]'))continue;
    var r=el.getBoundingClientRect(), st=getComputedStyle(el);
    if(!r.width||!r.height||st.visibility==='hidden'||st.opacity==='0')continue;
    if((r.right>vw+1||r.left<-1)&&!scrolls(el))add(el,'o','sticks out at '+width+' px wide: "'+el.textContent.trim().slice(0,40)+'". Shorten the longest word or line');
    var own='';for(var n=el.firstChild;n;n=n.nextSibling)if(n.nodeType===3)own+=n.nodeValue;
    own=own.trim();if(!own)continue;
    if(el.scrollWidth>el.clientWidth+2&&st.overflowX==='visible'&&st.display!=='inline'&&!scrolls(el))
      add(el,'w','text does not fit at '+width+' px wide: "'+own.slice(0,40)+'". Shorten it');
    var bg=behind(el), fg=over(rgba(st.color),bg), a=lum(fg), b=lum(bg);
    var ratio=(Math.max(a,b)+0.05)/(Math.min(a,b)+0.05);
    if(ratio<4.5)add(el,'c','contrast '+ratio.toFixed(1)+' to 1 for "'+own.slice(0,40)+'" ('+
      (document.documentElement.getAttribute('data-theme')||'light')+'). Use a darker accent or no custom colour');
  }
  if(document.documentElement.scrollWidth>vw+1&&!seen.o0&&!out.length)out.push({line:0,msg:'the page scrolls sideways at '+width+' px wide'});
  return out;
})'''

SIZES = ((1280, 'light'), (360, 'light'), (1280, 'dark'))


def browser(path, sheet_path=None):
    """Open the built file: probe at 1280 and 360, light and dark, and draw the sheet."""
    import chrome
    problems, shots = [], []
    with chrome.Browser() as b:
        tab = b.tab(1280, 900)
        tab.media(scheme='light', reduced=True)
        tab.goto(str(path))
        for width, theme in SIZES:
            phone = width < 500
            tab.size(width, 800 if phone else 900, scale=0.75 if phone else 0.5, mobile=False)
            tab.eval('document.documentElement.setAttribute("data-theme", "%s")' % theme)
            problems += tab.eval('%s(%d)' % (PROBE, width))
            if sheet_path:
                tab.eval('window.scrollTo(0,0)')
                shots.append((theme, width, tab.shot(full=True)))
        if sheet_path:
            _sheet(b, shots, sheet_path)
    seen, unique = set(), []
    for p in problems:
        key = (p['line'], p['msg'].split(' at ')[0][:30])
        if key not in seen:
            seen.add(key)
            unique.append(p)
    return unique, []


def _sheet(b, shots, out):
    """Desktop light, desktop dark and the phone side by side, one PNG."""
    order = [shots[0], shots[2], shots[1]]
    cells = ''.join(
        '<figure style="width:%dpx"><figcaption>%s</figcaption><img src="data:image/png;base64,%s" style="width:100%%"></figure>'
        % (270 if w < 500 else 640, 'phone, 360 px' if w < 500 else 'desktop, ' + theme, base64.b64encode(png).decode('ascii'))
        for theme, w, png in order)
    html = ('<!doctype html><meta charset="utf-8"><body style="margin:0;background:#8b8f96;width:max-content">'
            '<main style="display:flex;gap:16px;padding:16px;align-items:flex-start">%s</main>'
            '<style>figure{margin:0}figcaption{font:600 13px sans-serif;color:#000;margin-bottom:6px}img{display:block}</style>') % cells
    with tempfile.TemporaryDirectory(prefix='kit-sheet-') as tmp:
        page = Path(tmp) / 'sheet.html'
        page.write_text(html, encoding='utf-8')
        tab = b.tab(1600, 900)
        tab.goto(str(page))
        w, h = tab.eval('[document.body.scrollWidth, document.querySelector("main").offsetHeight]')
        tab.size(int(w), int(h))
        tab.shot(str(out), clip=(0, 0, w, h))
