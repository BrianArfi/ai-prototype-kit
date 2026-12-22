# python-ok: public skill, runs on strangers' machines with no build step; plugin directories reject binaries
"""png, pdf, pptx and notes of a built deck. deck.py loads this file only for the export commands."""
import io
import json
import os
import re
import sys
import tempfile
import zipfile
import zlib
from pathlib import Path

PX_W, PX_H = 1280, 720


class Deck:
    """The built HTML of the file the person named, and what is inside it."""

    def __init__(self, deck, name):
        self.cli = deck
        path = Path(name)
        if path.suffix.lower() in ('.html', '.htm'):
            self.html = path
            page = deck.read(path)
        else:
            text = deck.read(path)
            page, _ = deck.render(text, path.resolve().parent)
            self.html = path.with_suffix('.html')
            if self.html.exists() and 'id="deck-source"' not in deck.read(self.html):
                raise deck.Problem('%s exists and was not built by deck.py. Build with: deck.py build %s -o other.html'
                                   % (self.html, path))
            save(deck, self.html, page.encode('utf-8'))
        found = re.search(r'<script type="application/json" id="deck-data">(.*?)</script>', page, re.S)
        if not found:
            raise deck.Problem('%s was not built by deck.py. Name the deck.md, or a deck built from it.' % self.html)
        self.data = json.loads(found.group(1))
        self.slides = self.data['slides']

    def out(self, given, ending):
        out = Path(given) if given else self.html.with_name(self.html.stem + ending)
        if out.resolve() == self.html.resolve():
            raise self.cli.Problem('the output would overwrite the deck. Name another file with -o.')
        return out


def save(deck, path, data):
    """Write the whole file or nothing."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, tmp = tempfile.mkstemp(dir=str(path.parent), suffix='.part')
    try:
        with os.fdopen(handle, 'wb') as f:
            f.write(data)
        os.replace(tmp, path)
    except PermissionError:
        raise deck.Problem('%s cannot be written. It is probably open in another program: close it there and '
                           'run again, or name another file with -o.' % path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def size_of(n):
    return '%.1f MB' % (n / 1048576) if n >= 1048576 else '%d KB' % max(1, round(n / 1024))


def open_tab(br, d, query, w=PX_W, h=PX_H, scale=1):
    tab = br.tab(w, h, scale)
    tab.media('light', reduced=True)
    tab.goto(d.html.resolve().as_uri() + query)
    tab.eval('DECK.ready')
    return tab


SHOW = ('new Promise(done => { DECK.go(%d); '
        'requestAnimationFrame(() => requestAnimationFrame(() => done(true))); })')


def pictures(d, numbers, width, height):
    """One PNG per slide number (from 1): one browser, one page load."""
    import chrome
    scale = min(width / PX_W, height / PX_H)
    with chrome.Browser(timeout=60) as br:
        tab = open_tab(br, d, '?still', round(width / scale), round(height / scale), scale)
        for n in numbers:
            tab.eval(SHOW % (n - 1))
            yield n, tab.shot()


def pick(deck, text, count):
    """'2,5-7' -> [2, 5, 6, 7]"""
    if not text:
        return list(range(1, count + 1))
    out = []
    for part in text.split(','):
        m = re.fullmatch(r'\s*(\d+)(?:\s*-\s*(\d+))?\s*', part)
        a, b = (int(m.group(1)), int(m.group(2) or m.group(1))) if m else (0, 0)
        if not 1 <= a <= b <= count:
            raise deck.Problem('--slides "%s": use numbers from 1 to %d, like 2,5-7' % (text, count))
        out += [n for n in range(a, b + 1) if n not in out]
    return out


def png(a, deck):
    d = Deck(deck, a.file)
    m = re.fullmatch(r'(\d{2,5})x(\d{2,5})', a.size.lower())
    if not m:
        raise deck.Problem('--size wants width x height, like 1920x1080')
    width, height = int(m.group(1)), int(m.group(2))
    numbers = pick(deck, a.slides, len(d.slides))
    if a.sheet:
        if a.slides:
            raise deck.Problem('--sheet shows every slide. Use --sheet or --slides, not both.')
        import chrome
        out = d.out(a.out, '-sheet.png')
        with chrome.Browser(timeout=60) as br:
            tab = open_tab(br, d, '?still')
            tab.size(1368, 720)
            tab.eval('DECK.mode("grid")')
            data = tab.shot(full=True)
        save(deck, out, data)
        print('%s  %s, %d slides on one picture' % (out, size_of(len(data)), len(numbers)))
        return 0
    folder, total = d.out(a.out, '-png'), 0
    if folder.is_file():
        raise deck.Problem('%s is a file. -o names the folder for the pictures.' % folder)
    for n, data in pictures(d, numbers, width, height):
        save(deck, folder / ('slide-%02d.png' % n), data)
        total += len(data)
    print('%s  %d file%s, %s' % (folder, len(numbers), '' if len(numbers) == 1 else 's', size_of(total)))
    return 0


# Notes pages: the slide smaller at the top, the notes under it, one page per slide.
HANDOUT = r'''(notes => {
const css = document.createElement('style');
css.textContent = `body.handout .cell{width:1280px!important;height:720px!important;background:#fff;color:#111}
body.handout .frame{position:absolute!important;left:200px;top:24px;width:880px!important;height:495px!important;overflow:hidden;box-shadow:0 0 0 1px #bbb!important}
body.handout .slide{position:absolute!important;left:0;top:0;transform:scale(.6875)!important}
.handnote{position:absolute;left:100px;top:540px;width:1080px;height:156px;overflow:hidden;font:18px/1.45 system-ui,sans-serif;white-space:pre-wrap;color:#111}`;
document.head.append(css);
document.body.classList.add('handout');
const cut = [];
DECK.cells.forEach((cell, i) => {
  const box = document.createElement('div');
  box.className = 'handnote'; box.dir = 'auto'; box.textContent = notes[i] || '';
  cell.append(box);
  let size = 18;
  while (box.scrollHeight > box.clientHeight + 1 && size > 9) box.style.fontSize = (size -= .5) + 'px';
  if (box.scrollHeight > box.clientHeight + 1) cut.push(i + 1);
});
return cut;
})'''


def pdf(a, deck):
    import chrome
    d = Deck(deck, a.file)
    out = d.out(a.out, '-notes.pdf' if a.notes else '.pdf')
    with tempfile.TemporaryDirectory() as tmp, chrome.Browser(timeout=60) as br:
        tab = open_tab(br, d, '?print&still')
        tab.eval('(() => { const s = document.createElement("style"); s.textContent = '
                 '"@media print{.cell:last-child{break-after:auto!important}}"; document.head.append(s); })()')
        cut = tab.eval(HANDOUT, [s['notes'] for s in d.slides]) if a.notes else []
        made = Path(tmp) / 'deck.pdf'
        tab.pdf(made, width_in=13.333, height_in=7.5)
        data = made.read_bytes()
    save(deck, out, data)
    print('%s  %s, %d pages%s%s' % (out, size_of(len(data)), len(d.slides), ' with notes' if a.notes else '',
                                    '. Notes too long on slide %s: the end is cut'
                                    % ', '.join(map(str, cut[:12])) if cut else ''))
    return 0


def plain(text):
    return re.sub(r'\*\*|[*`]', '', text or '')


def seconds_of(slide):
    try:
        return max(0.0, float(slide['opts'].get('time') or 0))
    except ValueError:
        return 0.0


def clock(seconds):
    return '%d:%02d' % divmod(int(round(seconds)), 60)


def script(data):
    """The speaker script as markdown."""
    slides, meta = data['slides'], data['meta']
    total = sum(map(seconds_of, slides))
    if total:
        missing = sum(1 for s in slides if not seconds_of(s))
        when = clock(total) + (' (%d slide%s without time:)' % (missing, '' if missing == 1 else 's') if missing else '')
    else:
        when = '%s min (planned)' % meta['minutes'] if meta.get('minutes') else 'not set'
    out = ['# %s' % plain(meta.get('title') or slides[0]['title']), '',
           'Total time: %s. %d slides.' % (when, len(slides))]
    for n, s in enumerate(slides, 1):
        out += ['', '## %d. %s' % (n, plain(s['title'])), '']
        if seconds_of(s):
            out += ['Time: %s' % clock(seconds_of(s)), '']
        out.append(s['notes'].strip().replace('\n', '\n\n') or '(no notes)')
    return '\n'.join(out) + '\n'


SEAL = '\n<!-- deck.py wrote this file (%s). Once you change it, deck.py will not write over it. -->\n'


def sealed(text):
    return text + SEAL % ('%08x' % zlib.crc32(text.encode('utf-8')))


def untouched(path):
    """True when the file is still as `notes` wrote it: its last line holds the checksum of the rest."""
    text = path.read_text(encoding='utf-8-sig').replace('\r\n', '\n')
    return text == sealed(text.rpartition(SEAL.split('%')[0])[0])


def notes(a, deck):
    d = Deck(deck, a.file)
    out = d.out(a.out, '-notes.md')
    if out.resolve() == Path(a.file).resolve():
        raise deck.Problem('the output would overwrite the text. Name another file with -o.')
    if out.exists() and not a.force and not untouched(out):
        raise deck.Problem('%s has changes made by hand. Name another file with -o, or lose them with --force.' % out)
    data = sealed(script(d.data)).encode('utf-8')
    save(deck, out, data)
    print('%s  %s, notes of %d slides' % (out, size_of(len(data)), len(d.slides)))
    return 0


def pptx(a, deck):
    d = Deck(deck, a.file)
    out = d.out(a.out, '.pptx')
    shots = [data for _, data in pictures(d, range(1, len(d.slides) + 1), PX_W * 2, PX_H * 2)]
    data = make_pptx(d.data, shots)
    save(deck, out, data)
    print('%s  %s, %d slides with notes' % (out, size_of(len(data)), len(shots)))
    return 0


# ---------------------------------------------------------------- PowerPoint (Office Open XML by hand)

NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
      'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')
REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
TYPE = 'application/vnd.openxmlformats-officedocument.'
CX, CY = 12192000, 6858000
HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'


def xml(text):
    text = re.sub('[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]', '', str(text))
    return (text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')
            .replace('\n', '&#10;').replace('\r', ''))


def rels(*pairs):
    return (HEAD + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + ''.join('<Relationship Id="rId%d" Type="%s%s" Target="%s"/>' % (i, REL, kind, target)
                      for i, (kind, target) in enumerate(pairs, 1)) + '</Relationships>')


def tree(shapes):
    return ('<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr/>' + shapes + '</p:spTree></p:cSld>')


def place(x, y, cx, cy):
    return '<a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm>' % (x, y, cx, cy)


def holder(number, name, ph, box=None, text=None):
    """A placeholder shape. text is None for the slide image, which has no text body."""
    body = ''
    if text is not None:
        body = '<p:txBody><a:bodyPr/><a:lstStyle/>%s</p:txBody>' % ''.join(
            '<a:p><a:r><a:rPr lang="en-US"/><a:t>%s</a:t></a:r></a:p>' % xml(line) if line else '<a:p/>'
            for line in text.split('\n'))
    return ('<p:sp><p:nvSpPr><p:cNvPr id="%d" name="%s"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
            '<p:nvPr><p:ph %s/></p:nvPr></p:nvSpPr><p:spPr>%s</p:spPr>%s</p:sp>'
            % (number, name, ph, place(*box) + '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>' if box else '', body))


def theme():
    colors = (('dk1', '000000'), ('lt1', 'FFFFFF'), ('dk2', '1F2430'), ('lt2', 'F4F4F0'), ('accent1', '2B57C4'),
              ('accent2', 'B4462B'), ('accent3', '2E7D4F'), ('accent4', '7A4FB0'), ('accent5', '1F7A8C'),
              ('accent6', 'A86B00'), ('hlink', '2B57C4'), ('folHlink', '7A4FB0'))
    font = '<a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/>'
    fill = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    line = '<a:ln w="9525">%s</a:ln>' % fill
    effect = '<a:effectStyle><a:effectLst/></a:effectStyle>'
    return (HEAD + '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Deck">'
            '<a:themeElements><a:clrScheme name="Deck">'
            + ''.join('<a:%s><a:srgbClr val="%s"/></a:%s>' % (n, c, n) for n, c in colors)
            + '</a:clrScheme><a:fontScheme name="Deck"><a:majorFont>%s</a:majorFont><a:minorFont>%s</a:minorFont>'
              '</a:fontScheme><a:fmtScheme name="Deck"><a:fillStyleLst>%s</a:fillStyleLst><a:lnStyleLst>%s</a:lnStyleLst>'
              '<a:effectStyleLst>%s</a:effectStyleLst><a:bgFillStyleLst>%s</a:bgFillStyleLst></a:fmtScheme>'
              '</a:themeElements></a:theme>' % (font, font, fill * 3, line * 3, effect * 3, fill * 3))


CLRMAP = ('<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" '
          'accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>')
TITLE_BOX = (609600, 365760, 10972800, 1143000)
IMAGE_BOX = (381000, 685800, 6096000, 3429000)
NOTES_BOX = (685800, 4343400, 5486400, 4114800)


def make_pptx(data, shots):
    """The bytes of a .pptx: one full picture per slide, the title behind it, the notes as notes."""
    slides, meta = data['slides'], data['meta']
    count = len(slides)
    parts, types = {}, []

    def part(name, content, kind=None):
        parts[name] = content
        if kind:
            types.append('<Override PartName="/%s" ContentType="%s%s+xml"/>' % (name, TYPE, kind))

    def page(tag, body, attrs=''):
        return '%s<p:%s %s%s>%s</p:%s>' % (HEAD, tag, NS, attrs, body, tag)

    part('_rels/.rels', rels(('officeDocument', 'ppt/presentation.xml'), ('extended-properties', 'docProps/app.xml'))
         .replace('</Relationships>', '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/package/2006/'
                  'relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>'))
    part('docProps/app.xml', HEAD + '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/'
         'extended-properties"><Application>deck-visuals</Application></Properties>', 'extended-properties')
    title = plain(meta.get('title') or slides[0]['title'])
    parts['docProps/core.xml'] = (HEAD + '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/'
                                  'metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/">'
                                  '<dc:title>%s</dc:title></cp:coreProperties>' % xml(title))
    types.append('<Override PartName="/docProps/core.xml" '
                 'ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>')

    pres = [('slideMaster', 'slideMasters/slideMaster1.xml'), ('notesMaster', 'notesMasters/notesMaster1.xml'),
            ('theme', 'theme/theme1.xml'), ('presProps', 'presProps.xml'), ('viewProps', 'viewProps.xml'),
            ('tableStyles', 'tableStyles.xml')]
    first = len(pres) + 1
    pres += [('slide', 'slides/slide%d.xml' % n) for n in range(1, count + 1)]
    part('ppt/presentation.xml', page('presentation', (
        '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
        '<p:notesMasterIdLst><p:notesMasterId r:id="rId2"/></p:notesMasterIdLst><p:sldIdLst>%s</p:sldIdLst>'
        '<p:sldSz cx="%d" cy="%d"/><p:notesSz cx="6858000" cy="9144000"/>'
        % (''.join('<p:sldId id="%d" r:id="rId%d"/>' % (256 + i, first + i) for i in range(count)), CX, CY))),
        'presentationml.presentation.main')
    part('ppt/_rels/presentation.xml.rels', rels(*pres))
    part('ppt/presProps.xml', page('presentationPr', ''), 'presentationml.presProps')
    part('ppt/viewProps.xml', page('viewPr', ''), 'presentationml.viewProps')
    part('ppt/tableStyles.xml', HEAD + '<a:tblStyleLst xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
         'def="{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}"/>', 'presentationml.tableStyles')
    part('ppt/theme/theme1.xml', theme(), 'theme')
    part('ppt/theme/theme2.xml', theme(), 'theme')

    title_ph = holder(2, 'Title', 'type="title"', TITLE_BOX, 'Title')
    part('ppt/slideMasters/slideMaster1.xml', page('sldMaster', (
        tree(title_ph) + CLRMAP + '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>')),
        'presentationml.slideMaster')
    part('ppt/slideMasters/_rels/slideMaster1.xml.rels',
         rels(('slideLayout', '../slideLayouts/slideLayout1.xml'), ('theme', '../theme/theme1.xml')))
    part('ppt/slideLayouts/slideLayout1.xml', page('sldLayout', (
        tree(title_ph).replace('<p:cSld>', '<p:cSld name="Title Only">') + '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'),
        ' type="titleOnly"'), 'presentationml.slideLayout')
    part('ppt/slideLayouts/_rels/slideLayout1.xml.rels', rels(('slideMaster', '../slideMasters/slideMaster1.xml')))

    part('ppt/notesMasters/notesMaster1.xml', page('notesMaster', (
        tree(holder(2, 'Slide Image', 'type="sldImg" idx="2"', IMAGE_BOX)
             + holder(3, 'Notes', 'type="body" sz="quarter" idx="3"', NOTES_BOX, 'Notes')) + CLRMAP)),
        'presentationml.notesMaster')
    part('ppt/notesMasters/_rels/notesMaster1.xml.rels', rels(('theme', '../theme/theme2.xml')))

    for n, (s, shot) in enumerate(zip(slides, shots), 1):
        name = plain(s['title'])
        picture = ('<p:pic><p:nvPicPr><p:cNvPr id="3" name="Slide %d" descr="%s"/><p:cNvPicPr>'
                   '<a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr><p:blipFill>'
                   '<a:blip r:embed="rId2"/><a:stretch><a:fillRect/></a:stretch></p:blipFill><p:spPr>%s'
                   '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>'
                   % (n, xml(name), place(0, 0, CX, CY)))
        # the title comes first, so the picture lies on top of it
        part('ppt/slides/slide%d.xml' % n, page('sld', (
            tree(holder(2, 'Title', 'type="title"', TITLE_BOX, name) + picture)
            + '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>')), 'presentationml.slide')
        part('ppt/slides/_rels/slide%d.xml.rels' % n, rels(
            ('slideLayout', '../slideLayouts/slideLayout1.xml'), ('image', '../media/slide%d.png' % n),
            ('notesSlide', '../notesSlides/notesSlide%d.xml' % n)))
        parts['ppt/media/slide%d.png' % n] = shot
        part('ppt/notesSlides/notesSlide%d.xml' % n, page('notes', (
            tree(holder(2, 'Slide Image', 'type="sldImg" idx="2"')
                 + holder(3, 'Notes', 'type="body" idx="3"', None, s['notes']))
            + '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>')), 'presentationml.notesSlide')
        part('ppt/notesSlides/_rels/notesSlide%d.xml.rels' % n, rels(
            ('notesMaster', '../notesMasters/notesMaster1.xml'), ('slide', '../slides/slide%d.xml' % n)))

    parts['[Content_Types].xml'] = (
        HEAD + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/>'
        + ''.join(types) + '</Types>')
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for name in ['[Content_Types].xml'] + [p for p in parts if p != '[Content_Types].xml']:
            z.writestr(name, parts[name], zipfile.ZIP_STORED if name.endswith('.png') else zipfile.ZIP_DEFLATED)
    return out.getvalue()


def run(a, deck):
    import chrome
    try:
        return {'png': png, 'pdf': pdf, 'pptx': pptx, 'notes': notes}[a.do](a, deck)
    except chrome.NoBrowser as exc:
        # no browser at all, or one that does not start: the message of chrome.py says which
        print('[ERROR] %s needs Chrome or Edge. %s' % (a.do, exc), file=sys.stderr)
        return 3
    except chrome.PageError as exc:
        raise deck.Problem('the browser failed: %s. Run again.' % str(exc)[:200])
    except OSError as exc:
        if exc.filename:
            raise
        raise deck.Problem('the browser failed: %s. Run again.' % str(exc)[:200])
