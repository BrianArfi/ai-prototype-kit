/* deck-visuals engine: draws the scenes, fits the text, runs the show and checks the page.
   To add a scene: one entry in scenes.json and one SCENES.<name> function below. */
(function () {
'use strict';
const DATA = JSON.parse(document.getElementById('deck-data').textContent);
const META = DATA.meta, root = document.documentElement, body = document.body;
const SVGNS = 'http://www.w3.org/2000/svg';
const RTL = root.dir === 'rtl';

/* The words the engine writes itself. Order of the columns: WORD_KEYS. `lang:` picks the row,
   an unknown language gets English, and "words: before=..." in the header replaces single ones. */
const WORD_KEYS = 'before|after|planned|lower|higher|step|week|now|na|notes|slide'.split('|');
const WORD_TABLE = {
  en: 'Before|After|not built yet|lower is better|higher is better|{p} of the step before|week|now|n/a|Notes|Slide',
  id: 'Sebelum|Sesudah|belum dibuat|makin rendah makin baik|makin tinggi makin baik|{p} dari langkah sebelumnya|minggu|sekarang|-|Catatan|Slide',
  ms: 'Sebelum|Selepas|belum dibina|lebih rendah lebih baik|lebih tinggi lebih baik|{p} daripada langkah sebelumnya|minggu|sekarang|-|Nota|Slaid',
  es: 'Antes|Después|aún sin construir|menos es mejor|más es mejor|{p} del paso anterior|semana|ahora|n/d|Notas|Diapositiva',
  pt: 'Antes|Depois|ainda não feito|menos é melhor|mais é melhor|{p} da etapa anterior|semana|agora|n/d|Notas|Slide',
  fr: 'Avant|Après|pas encore construit|plus bas, c’est mieux|plus haut, c’est mieux|{p} de l’étape précédente|semaine|maintenant|n/d|Notes|Diapo',
  de: 'Vorher|Nachher|noch nicht gebaut|weniger ist besser|mehr ist besser|{p} der Stufe davor|Woche|jetzt|k. A.|Notizen|Folie',
  it: 'Prima|Dopo|non ancora fatto|meno è meglio|più è meglio|{p} del passo precedente|settimana|ora|n/d|Note|Diapositiva',
  nl: 'Voor|Na|nog niet gebouwd|lager is beter|hoger is beter|{p} van de vorige stap|week|nu|n.v.t.|Notities|Dia',
  tr: 'Önce|Sonra|henüz yapılmadı|düşük olması iyi|yüksek olması iyi|önceki adımın {p} kadarı|hafta|şimdi|yok|Notlar|Slayt',
  ar: 'قبل|بعد|لم يُبنَ بعد|الأقل أفضل|الأعلى أفضل|{p} من الخطوة السابقة|أسبوع|الآن|غير متاح|ملاحظات|شريحة',
  he: 'לפני|אחרי|טרם נבנה|נמוך עדיף|גבוה עדיף|{p} מהשלב הקודם|שבוע|עכשיו|אין|הערות|שקופית',
  hi: 'पहले|बाद में|अभी बना नहीं|कम बेहतर है|ज़्यादा बेहतर है|पिछले चरण का {p}|सप्ताह|अभी|उपलब्ध नहीं|नोट्स|स्लाइड',
  ja: '導入前|導入後|未実装|低いほど良い|高いほど良い|前の段階の{p}|週|現在|なし|ノート|スライド',
  ko: '이전|이후|아직 미구현|낮을수록 좋음|높을수록 좋음|이전 단계의 {p}|주|지금|없음|노트|슬라이드',
  zh: '之前|之后|尚未实现|越低越好|越高越好|为上一步的 {p}|周|现在|无|备注|幻灯片'
};
const LANG = String(META.lang || 'en').toLowerCase().split(/[-_]/)[0];
const W = {};
(WORD_TABLE[LANG] || WORD_TABLE.en).split('|').forEach((w, i) => { W[WORD_KEYS[i]] = w; });
String(META.words || '').split(/,(?=\s*[a-z]+\s*=)/).forEach(pair => {
  const at = pair.indexOf('='), key = pair.slice(0, at).trim();
  if (at > 0 && WORD_KEYS.includes(key)) W[key] = pair.slice(at + 1).trim();
});
/* A share of 1, written the way the language writes percents, in the digits the deck is typed in. */
const percent = v => {
  try { return new Intl.NumberFormat((WORD_TABLE[LANG] ? LANG : 'en') + '-u-nu-latn', {style: 'percent', maximumFractionDigits: 0}).format(v); }
  catch (e) { return Math.round(v * 100) + '%'; }
};
/* In a right-to-left deck "25 min" would be shown as "min 25": keep a number and its Latin unit together. */
const UNIT_RUN = /[+\-~≈]?[$€£¥]?\d[\d.,:]*%?\+?(?:[ \u00a0]?[A-Za-z]+(?:[.\/][A-Za-z]*)*)+/g;
const isolate = t => RTL ? t.replace(UNIT_RUN, '\u2066$&\u2069') : t;

/* ---------------------------------------------------------------- small helpers */

function h(tag, cls, ...kids) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  for (const k of kids) if (k != null && k !== false) el.append(k);
  return el;
}
function s(tag, attrs, ...kids) {
  const el = document.createElementNS(SVGNS, tag);
  for (const k in attrs) el.setAttribute(k, attrs[k]);
  el.append(...kids);
  return el;
}
/* **bold**, *accent*, `code`. Built from text nodes, so deck text is never read as HTML. */
function md(el, text) {
  const re = /\*\*([^*]+)\*\*|\*([^*\s][^*]*)\*|`([^`]+)`/g;
  let at = 0, m;
  text = isolate(String(text == null ? '' : text));
  while ((m = re.exec(text))) {
    el.append(text.slice(at, m.index));
    el.append(h(m[1] != null ? 'b' : m[2] != null ? 'em' : 'code', '', m[1] || m[2] || m[3]));
    at = re.lastIndex;
  }
  el.append(text.slice(at));
  return el;
}
/* a text element that may shrink down to `min` px; elements with the same group end at one size */
function txt(tag, cls, text, min, group) {
  const el = md(h(tag, cls), text);
  el.dataset.fit = min || 18;
  if (group) el.dataset.group = group;
  return el;
}
const tone = (item, dflt) => (item && item.attrs && item.attrs.tone) || dflt;
const tclass = t => 't-' + (t || 'accent');
const plain = t => String(t || '').replace(/\*\*|[*`]/g, '');
function initials(name) {
  const w = plain(name).trim().split(/\s+/);
  const two = w.length > 1 ? [...w[0]][0] + [...w[w.length - 1]][0] : [...(w[0] || '?')].slice(0, 2).join('');
  return two.toUpperCase();
}

const GLYPH = {   // the few shapes the engine needs itself, so they are always there
  check: '<path d="M20 6 9 17l-5-5"/>', x: '<path d="M18 6 6 18M6 6l12 12"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>'
};
function icon(name, cls) {
  const el = s('svg', {viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': '1.8',
    'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true'});
  if (cls) el.setAttribute('class', cls);
  el.innerHTML = DATA.icons[name] || GLYPH[name] || '';   // icon markup comes from the builder's own list
  return el;
}
const iconOf = item => item.attrs.icon || (/^icon:/.test(item.attrs.art || '') ? item.attrs.art.slice(5) : '');
function reveal(el, i) { el.classList.add('rv'); el.style.setProperty('--i', i); return el; }

/* ---------------------------------------------------------------- art */

function personGlyph(x, y, k, cls) {
  return s('g', {class: cls, transform: `translate(${x} ${y}) scale(${k})`},
    s('circle', {cx: 12, cy: 6, r: 5.5}), s('path', {d: 'M1.5 27c0-9 4.5-13.5 10.5-13.5S22.500 18 22.500 27z'}));
}
function svgBox(w, hgt, ...kids) { return s('svg', {width: w, height: hgt, viewBox: `0 0 ${w} ${hgt}`, 'aria-hidden': 'true'}, ...kids); }

const ART = {
  icon: v => h('div', 'disc', icon(v)),
  number: v => txt('div', 'big', v, 36, 'artbig'),
  clock(v) {
    const n = parseFloat(v) || 0, part = Math.min(.999, /h/i.test(v) ? n / 12 : /sec|\ds\b/i.test(v) ? n / 60 : n / 60);
    const a = part * 2 * Math.PI, x = 80 + 62 * Math.sin(a), y = 80 - 62 * Math.cos(a);
    const face = svgBox(160, 160, s('circle', {cx: 80, cy: 80, r: 76, class: 'edge'}),
      s('path', {d: `M80 80V18A62 62 0 ${part > .5 ? 1 : 0} 1 ${x} ${y}Z`, class: 'solid', opacity: '.22'}),
      s('path', {d: `M80 80V26M80 80L${80 + 46 * Math.sin(a)} ${80 - 46 * Math.cos(a)}`, class: 'stroke', style: 'stroke-width:5'}),
      s('circle', {cx: 80, cy: 80, r: 5.5, class: 'solid'}));
    return [face, txt('div', 'cap', v, 20, 'artcap')];
  },
  dots(v) {
    const [red, all] = v.split('/').map(n => Math.max(0, parseInt(n, 10) || 0));
    const total = Math.min(all, 400), cols = Math.max(1, Math.ceil(Math.sqrt(total * 1.7))), rows = Math.ceil(total / cols);
    const step = Math.min(240 / cols, 172 / Math.max(rows, 1), 34), r = step * .36, svg = svgBox(cols * step, rows * step);
    for (let i = 0; i < total; i++)
      svg.append(s('circle', {cx: (i % cols + .5) * step, cy: (Math.floor(i / cols) + .5) * step, r, class: i < red ? 'solid' : 'dim'}));
    return svg;
  },
  crowd(v) {
    const n = Math.min(60, Math.max(1, parseInt(v, 10) || 1)), cols = n <= 5 ? n : Math.ceil(Math.sqrt(n * 2));
    const rows = Math.ceil(n / cols), k = Math.min(1.7, 250 / (cols * 32), 176 / (rows * 36));
    const svg = svgBox(cols * 32 * k, rows * 36 * k);
    for (let i = 0; i < n; i++) {
      const last = Math.floor(i / cols) === rows - 1, spare = last ? cols * rows - n : 0;
      svg.append(personGlyph((i % cols + spare / 2) * 32 * k + 4 * k, Math.floor(i / cols) * 36 * k + 4 * k, k, 'solid'));
    }
    return svg;
  },
  bubble(v) { const b = h('div', 'bubble'); b.append(txt('span', '', v, 18, 'bubble')); return b; },
  list(v) {
    const [at, all] = v.split('/').map(n => parseInt(n, 10) || 0);
    const n = Math.min(8, Math.max(1, all || 4)), row = Math.min(36, 184 / n), svg = svgBox(230, n * row + 16);
    svg.append(s('rect', {x: 0, y: 0, width: 230, height: n * row + 16, rx: 14, class: 'fillsurf'}));
    for (let i = 0; i < n; i++) {
      const y = 8 + i * row, on = i + 1 === at, w = 150 - (i % 3) * 24;
      if (on) svg.append(s('rect', {x: 6, y: y + 1, width: 218, height: row - 2, rx: 8, class: 'solid', opacity: '.16'}));
      svg.append(s('rect', {x: 20, y: y + row / 2 - 7, width: 14, height: 14, rx: 4, class: on ? 'solid' : 'dim'}),
        s('rect', {x: 48, y: y + row / 2 - 4, width: w, height: 8, rx: 4, class: on ? 'solid' : 'dim'}));
    }
    return svg;
  },
  bar(v) {
    const n = Math.max(0, Math.min(100, parseFloat(v) || 0));
    const t = h('div', 'track', h('i'));
    t.firstChild.style.width = n + '%';
    return [txt('div', 'big', v, 36, 'artbig'), t];
  },
  doc() {
    const g = svgBox(130, 170, s('path', {d: 'M10 2h76l42 42v114a10 10 0 0 1-10 10H12a10 10 0 0 1-10-10V12A10 10 0 0 1 12 2Z', class: 'edge'}),
      s('path', {d: 'M86 2v32a10 10 0 0 0 10 10h32', class: 'stroke'}));
    [62, 84, 106, 128].forEach((y, i) => g.append(s('path', {d: `M24 ${y}h${i % 2 ? 58 : 82}`, class: 'soft'})));
    return g;
  },
  phone() {
    const g = svgBox(100, 184, s('rect', {x: 2, y: 2, width: 96, height: 180, rx: 18, class: 'edge'}),
      s('path', {d: 'M38 14h24', class: 'stroke'}));
    [46, 80, 114].forEach(y => g.append(s('circle', {cx: 22, cy: y, r: 7, class: 'solid'}), s('path', {d: `M38 ${y - 4}h42`, class: 'soft'}), s('path', {d: `M38 ${y + 10}h26`, class: 'soft'})));
    g.append(s('rect', {x: 16, y: 142, width: 68, height: 22, rx: 11, class: 'solid'}));
    return g;
  },
  window() {
    const g = svgBox(230, 160, s('rect', {x: 2, y: 2, width: 226, height: 156, rx: 14, class: 'edge'}), s('path', {d: 'M2 34h226', class: 'stroke'}));
    [18, 32, 46].forEach(x => g.append(s('circle', {cx: x, cy: 18, r: 4.5, class: 'solid'})));
    g.append(s('rect', {x: 18, y: 50, width: 56, height: 90, rx: 6, class: 'dim'}),
      s('path', {d: 'M92 60h112M92 84h88', class: 'soft'}), s('rect', {x: 92, y: 110, width: 74, height: 28, rx: 8, class: 'solid'}));
    return g;
  },
  voice() {
    const tall = [16, 34, 58, 40, 88, 64, 112, 76, 50, 96, 62, 30, 46, 20], svg = svgBox(232, 132);
    tall.forEach((t, i) => svg.append(s('rect', {x: i * 17, y: 66 - t / 2, width: 10, height: t, rx: 5, class: 'solid'})));
    return svg;
  }
};
/* art("dots:9/61", "bad") -> a box that holds the drawing */
function art(spec, t) {
  const at = String(spec).indexOf(':');
  const name = at < 0 ? spec : spec.slice(0, at), value = at < 0 ? '' : spec.slice(at + 1).trim();
  const el = h('div', 'art ' + tclass(t || (name === 'dots' || name === 'list' ? 'bad' : 'accent')));
  el.append(...[].concat((ART[name] || ART.icon)(value)));
  return el;
}
const itemArt = (item, dflt) => item.attrs.art || (item.attrs.icon ? 'icon:' + item.attrs.icon : dflt);

/* ---------------------------------------------------------------- wires (lines and arrows) */

function rel(el, base) {
  const a = el.getBoundingClientRect(), b = base.getBoundingClientRect(), k = b.width / base.offsetWidth || 1;
  const x = (a.left - b.left) / k, y = (a.top - b.top) / k, w = a.width / k, hgt = a.height / k;
  return {x, y, w, h: hgt, cx: x + w / 2, cy: y + hgt / 2, r: x + w, b: y + hgt};
}
function wires(box) {
  const svg = s('svg', {class: 'wires', 'aria-hidden': 'true'});
  box.prepend(svg);
  return {
    svg,
    path(d, cls) { const p = s('path', {d, class: cls || ''}); svg.append(p); return p; },
    head(x, y, angle, cls, size) {
      const L = size || 13, a = angle, p = (da, l) => `${x - l * Math.cos(a + da)} ${y - l * Math.sin(a + da)}`;
      svg.append(s('path', {d: `M${x} ${y}L${p(.46, L)}L${p(-.46, L)}Z`, class: 'head-fill ' + (cls || '')}));
    }
  };
}

/* ---------------------------------------------------------------- QR code
   Byte mode, error level M, versions 1 to 10 (213 bytes at most). No network. */
const QR_M = [[10, 1], [16, 1], [26, 1], [18, 2], [24, 2], [16, 4], [18, 4], [22, 4], [22, 5], [26, 5]];  // check bytes, blocks
const QR_ALIGN = [[], [6, 18], [6, 22], [6, 26], [6, 30], [6, 34], [6, 22, 38], [6, 24, 42], [6, 26, 46], [6, 28, 50]];
const QR_MASKS = [(x, y) => (x + y) % 2, (x, y) => y % 2, x => x % 3, (x, y) => (x + y) % 3,
  (x, y) => (Math.floor(x / 3) + Math.floor(y / 2)) % 2, (x, y) => x * y % 2 + x * y % 3,
  (x, y) => (x * y % 2 + x * y % 3) % 2, (x, y) => ((x + y) % 2 + x * y % 3) % 2];
function gfMul(a, b) {
  let z = 0;
  for (let i = 7; i >= 0; i--) z = (z << 1) ^ ((z >>> 7) * 0x11d) ^ (((b >>> i) & 1) * a);
  return z;
}
function qrCheckBytes(data, n) {
  const gen = new Array(n).fill(0);
  gen[n - 1] = 1;
  for (let i = 0, root = 1; i < n; i++, root = gfMul(root, 2))
    for (let j = 0; j < n; j++) gen[j] = gfMul(gen[j], root) ^ (j + 1 < n ? gen[j + 1] : 0);
  const rem = new Array(n).fill(0);
  for (const byte of data) {
    const f = byte ^ rem.shift();
    rem.push(0);
    gen.forEach((g, i) => { rem[i] ^= gfMul(g, f); });
  }
  return rem;
}
function qrPenalty(m) {
  const size = m.length;
  let score = 0, dark = 0;
  for (const rows of [m, m[0].map((_, x) => m.map(r => r[x]))]) {
    for (const row of rows) {
      const line = row.join('');
      for (const run of line.match(/0{5,}|1{5,}/g) || []) score += run.length - 2;
      const wide = '0000' + line + '0000';   // a finder look-alike with 4 light modules on one side counts once
      for (let at = wide.indexOf('1011101'), next; at >= 0; at = wide.indexOf('1011101', next)) {
        const counts = wide.slice(at - 4, at) === '0000' || wide.substr(at + 7, 4) === '0000';
        if (counts) score += 40;
        next = at + (counts ? 7 : 4);
      }
    }
  }
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
    dark += m[y][x];
    if (x && y && m[y][x] === m[y][x - 1] && m[y][x] === m[y - 1][x] && m[y][x] === m[y - 1][x - 1]) score += 3;
  }
  return score + 10 * (Math.ceil(Math.abs(dark * 20 - size * size * 10) / (size * size)) - 1);
}
/* -> rows of 0 and 1 (1 = dark), without the quiet zone; null when the text is too long */
function qrMatrix(text, forced) {
  const bytes = new TextEncoder().encode(text);
  const total = v => {   // all codewords of a version
    let n = (16 * v + 128) * v + 64;
    if (v >= 2) { const a = Math.floor(v / 7) + 2; n -= (25 * a - 10) * a - 55; }
    if (v >= 7) n -= 36;
    return Math.floor(n / 8);
  };
  let ver = 0, room = 0;
  while (++ver <= 10) {
    room = total(ver) - QR_M[ver - 1][0] * QR_M[ver - 1][1];
    if (4 + (ver < 10 ? 8 : 16) + bytes.length * 8 <= room * 8) break;
  }
  if (ver > 10) return null;
  const bits = [];
  const put = (v, n) => { for (let i = n - 1; i >= 0; i--) bits.push((v >>> i) & 1); };
  put(4, 4);
  put(bytes.length, ver < 10 ? 8 : 16);
  bytes.forEach(b => put(b, 8));
  put(0, Math.min(4, room * 8 - bits.length));
  while (bits.length % 8) bits.push(0);
  const data = [];
  for (let i = 0; i < bits.length; i += 8) data.push(parseInt(bits.slice(i, i + 8).join(''), 2));
  for (let pad = 0xec; data.length < room; pad ^= 0xec ^ 0x11) data.push(pad);
  const [ecc, count] = QR_M[ver - 1], short = count - total(ver) % count, len = Math.floor(room / count);
  const blocks = [], checks = [];
  for (let i = 0, at = 0; i < count; i++) {
    const block = data.slice(at, at += len + (i < short ? 0 : 1));
    blocks.push(block);
    checks.push(qrCheckBytes(block, ecc));
  }
  const words = [];
  for (let i = 0; i <= len; i++) blocks.forEach(b => { if (i < b.length) words.push(b[i]); });
  for (let i = 0; i < ecc; i++) checks.forEach(c => words.push(c[i]));

  const size = ver * 4 + 17;
  const m = Array.from({length: size}, () => new Array(size).fill(0));
  const fixed = Array.from({length: size}, () => new Array(size).fill(false));
  const set = (x, y, dark) => { m[y][x] = dark ? 1 : 0; fixed[y][x] = true; };
  for (let i = 0; i < size; i++) { set(6, i, i % 2 === 0); set(i, 6, i % 2 === 0); }
  for (const [cx, cy] of [[3, 3], [size - 4, 3], [3, size - 4]])
    for (let dy = -4; dy <= 4; dy++) for (let dx = -4; dx <= 4; dx++) {
      const far = Math.max(Math.abs(dx), Math.abs(dy)), x = cx + dx, y = cy + dy;
      if (x >= 0 && x < size && y >= 0 && y < size) set(x, y, far !== 2 && far !== 4);
    }
  const spots = QR_ALIGN[ver - 1], last = spots.length - 1;
  spots.forEach((cx, i) => spots.forEach((cy, j) => {
    if ((i === 0 && j === 0) || (i === 0 && j === last) || (i === last && j === 0)) return;
    for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++)
      set(cx + dx, cy + dy, Math.max(Math.abs(dx), Math.abs(dy)) !== 1);
  }));
  const bch = (v, poly, n) => { let r = v; for (let i = 0; i < n; i++) r = (r << 1) ^ ((r >>> (n - 1)) * poly); return (v << n) | r; };
  const format = mask => {
    const f = bch(mask, 0x537, 10) ^ 0x5412, bit = i => (f >>> i) & 1;   // level M is 00
    for (let i = 0; i <= 5; i++) set(8, i, bit(i));
    set(8, 7, bit(6)); set(8, 8, bit(7)); set(7, 8, bit(8));
    for (let i = 9; i < 15; i++) set(14 - i, 8, bit(i));
    for (let i = 0; i < 8; i++) set(size - 1 - i, 8, bit(i));
    for (let i = 8; i < 15; i++) set(8, size - 15 + i, bit(i));
    set(8, size - 8, 1);
  };
  format(0);
  if (ver >= 7) {
    const v = bch(ver, 0x1f25, 12);
    for (let i = 0; i < 18; i++) {
      const a = size - 11 + i % 3, b = Math.floor(i / 3);
      set(a, b, (v >>> i) & 1); set(b, a, (v >>> i) & 1);
    }
  }
  let k = 0;
  for (let right = size - 1; right >= 1; right -= 2) {
    if (right === 6) right = 5;
    for (let step = 0; step < size; step++) for (let j = 0; j < 2; j++) {
      const x = right - j, y = ((right + 1) & 2) === 0 ? size - 1 - step : step;
      if (!fixed[y][x] && k < words.length * 8) { m[y][x] = (words[k >>> 3] >>> (7 - (k & 7))) & 1; k++; }
    }
  }
  const flip = mask => {
    for (let y = 0; y < size; y++) for (let x = 0; x < size; x++)
      if (!fixed[y][x] && QR_MASKS[mask](x, y) === 0) m[y][x] ^= 1;
  };
  let best = forced;
  if (best == null) {
    let low = Infinity;
    for (let mask = 0; mask < 8; mask++) {
      flip(mask); format(mask);
      const score = qrPenalty(m);
      if (score < low) { low = score; best = mask; }
      flip(mask);
    }
  }
  flip(best); format(best);
  return m;
}
/* dark on white in every theme, with a quiet zone of 4 modules */
function qrSvg(text) {
  const m = qrMatrix(text) || [[0]], n = m.length + 8;
  let d = '';
  m.forEach((row, y) => row.forEach((v, x) => { if (v) d += `M${x + 4} ${y + 4}h1v1h-1z`; }));
  return s('svg', {class: 'qr', viewBox: `0 0 ${n} ${n}`, 'shape-rendering': 'crispEdges', role: 'img', 'aria-label': 'QR code: ' + text},
    s('rect', {width: n, height: n, fill: '#fff'}), s('path', {d, fill: '#000'}));
}

/* ---------------------------------------------------------------- scenes
   SCENES.name(slide data, body element) draws. It may return a function that
   runs after the text is fitted (to place lines), or {before, after}, where
   before runs once pictures are loaded and before the text is fitted.
   SCENES.name.bare = true means the scene draws its own heading. */
const SCENES = {};

SCENES.title = function (d, el) {
  const lead = h('div', 'lead');
  if (d.opts.tag) lead.append(txt('div', 'tag', d.opts.tag));
  lead.append(txt('h1', '', d.title, 40));
  if (d.text.length) lead.append(txt('p', 'sub', d.text.join(' '), 20));
  if (d.opts.by) lead.append(txt('div', 'by', d.opts.by, 22));
  el.append(lead);
  if (d.opts.art) el.append(h('div', 'stage-art ' + tclass('accent'), art(d.opts.art)));
};
SCENES.title.bare = true;

SCENES.statement = function (d, el) {
  const lead = h('div', 'lead');
  if (d.opts.tag) lead.append(txt('div', 'tag', d.opts.tag));
  lead.append(txt('h1', '', d.title, 34));
  if (d.text.length) lead.append(txt('p', 'sub', d.text.join(' '), 20));
  el.append(lead);
  if (d.opts.number) {
    const side = h('div', 'side ' + tclass(d.opts.tone || 'bad'), txt('div', 'bignum', d.opts.number, 56));
    if (d.opts.label) side.append(txt('div', 'numlabel', d.opts.label, 20));
    el.append(reveal(side, 1));
  }
};
SCENES.statement.bare = true;

SCENES.points = function (d, el) {
  const many = d.items.length > 4;
  const list = h('div', many ? 'cols2' : 'rows');
  d.items.forEach((it, i) => {
    const t = tone(it, 'accent'), name = iconOf(it);
    const mark = h('div', 'disc', name ? icon(name) : String(i + 1));
    const label = txt('div', 'label', it.text, 24, 'plabel');
    const detail = it.detail ? txt('div', 'detail', it.detail, 18, 'pdetail') : null;
    const planned = t === 'planned' ? h('div', 'notyet', W.planned) : null;
    let row;
    if (many) row = h('div', 'cell2 ' + tclass(t), mark, h('div', '', label, detail, planned));
    else row = h('div', 'row ' + tclass(t) + (detail || planned ? '' : ' nodetail'), mark, label, (detail || planned) ? h('div', '', detail, planned) : null);
    list.append(reveal(row, i));
  });
  el.append(list);
};

SCENES.pictures = function (d, el) {
  const grid = h('div', 'cards n' + d.items.length);
  d.items.forEach((it, i) => {
    const t = tone(it, '');
    const card = h('div', 'card ' + tclass(t || 'accent'));
    card.append(h('div', 'panel', art(itemArt(it, 'number:' + (i + 1)), t)));
    card.append(txt('div', 'label', it.text, 24, 'clabel'));
    if (it.detail) card.append(txt('div', 'detail', it.detail, 18, 'cdetail'));
    if (t === 'planned') card.append(h('div', 'notyet', W.planned));
    grid.append(reveal(card, i));
  });
  el.append(grid);
};

SCENES.loop = function (d, el) {
  const n = d.items.length, main = d.opts.tone || 'bad';
  const wrap = h('div', 'loopwrap'), ring = h('div', 'ring ' + tclass(main));
  wrap.append(ring);
  if (!d.opts.number && !d.opts.label) ring.classList.add('alone');
  if (d.opts.number || d.opts.label) {
    const side = h('div', 'aside ' + tclass(main));
    if (d.opts.number) side.append(txt('div', 'bignum', d.opts.number, 56));
    if (d.opts.label) side.append(txt('div', 'numlabel', d.opts.label, 20));
    if (d.opts.detail) side.append(txt('div', 'numdetail', d.opts.detail, 18));
    wrap.append(reveal(side, n));
  }
  el.append(wrap);
  const nodes = d.items.map((it, i) => {
    const t = tone(it, ''), name = iconOf(it);
    const node = h('div', 'node ' + tclass(t || main) + (t ? ' toned' : ''));
    if (name) node.append(icon(name));
    node.append(txt('div', 'label', it.text, 24, 'llabel'));
    if (it.detail) node.append(txt('div', 'detail', it.detail, 18, 'ldetail'));
    ring.append(reveal(node, i));
    return node;
  });
  return () => {
    const W = ring.offsetWidth, H = ring.offsetHeight;
    const angle = i => -Math.PI / 2 + i * 2 * Math.PI / n;
    const tallest = Math.max(...nodes.map(x => x.offsetHeight)), widest = Math.max(...nodes.map(x => x.offsetWidth));
    const rx = Math.min(W / 2 - widest / 2 - 4, 330);
    const ry = H / 2 - tallest / 2 - 4;
    /* centre the shape that the nodes really make, not the full circle */
    const ys = nodes.map((_, i) => Math.sin(angle(i))), cy = H / 2 - ry * (Math.min(...ys) + Math.max(...ys)) / 2;
    const ryy = Math.min(ry * 2 / (Math.max(...ys) - Math.min(...ys)), 240);
    const cx = W / 2, cyy = H / 2 - ryy * (Math.min(...ys) + Math.max(...ys)) / 2;
    const at = a => [cx + rx * Math.cos(a), cyy + ryy * Math.sin(a)];
    nodes.forEach((node, i) => { const [x, y] = at(angle(i)); node.style.left = x + 'px'; node.style.top = y + 'px'; });
    const w = wires(ring), boxes = nodes.map(x => rel(x, ring));
    const inside = ([x, y], b) => x > b.x - 12 && x < b.r + 12 && y > b.y - 12 && y < b.b + 12;
    for (let i = 0; i < n; i++) {
      const pts = [];
      for (let k = 0; k <= 120; k++) {
        const p = at(angle(i) + (angle(i + 1) - angle(i)) * k / 120);
        if (!inside(p, boxes[i]) && !inside(p, boxes[(i + 1) % n])) pts.push(p);
      }
      if (pts.length < 4) continue;
      w.path('M' + pts.map(p => p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join('L'), 'w-' + main);
      const a = pts[pts.length - 1], b = pts[pts.length - 4];
      w.head(a[0], a[1], Math.atan2(a[1] - b[1], a[0] - b[0]), 'w-' + main);
    }
    if (!body.classList.contains('still')) {
      const dot = s('circle', {r: 8, class: 'mover'});
      dot.append(s('animateMotion', {dur: (n * 1.6) + 's', repeatCount: 'indefinite',
        path: `M${cx} ${cyy - ryy}A${rx} ${ryy} 0 1 1 ${cx} ${cyy + ryy}A${rx} ${ryy} 0 1 1 ${cx} ${cyy - ryy}`}));
      w.svg.append(dot);
    }
  };
};

SCENES.flow = function (d, el) {
  const flow = h('div', 'flow'), row = h('div', 'steps n' + d.items.length);
  const n = d.items.length;
  const steps = d.items.map((it, i) => {
    const t = tone(it, ''), name = iconOf(it), a = it.attrs.art || '';
    const disc = h('div', 'disc', name ? icon(name) : txt('span', 'num', /^number:/.test(a) ? a.slice(7) : String(i + 1), 20));
    const step = h('div', 'step ' + tclass(t || 'accent'), disc, txt('div', 'label', it.text, 24, 'flabel'));
    if (it.detail) step.append(txt('div', 'detail', it.detail, 18, 'fdetail'));
    if (t === 'planned') step.append(h('div', 'notyet', W.planned));
    row.append(reveal(step, i));
    return step;
  });
  flow.append(row);
  let gap = null, label = null;
  if (d.opts.back) {
    gap = h('div', 'backgap');
    label = md(h('div', 'backlabel'), d.opts.back);
    gap.append(label);
    flow.append(reveal(gap, n));
  }
  if (d.plus.length) {
    const chips = h('div', 'chips');
    d.plus.forEach((it, i) => {
      const t = tone(it, 'good');
      const c = h('div', 'chip ' + tclass(t), h('i'));
      const words = txt('span', '', it.text, 18, 'chip');
      if (it.detail) words.append(md(h('span', 'muted'), ' ' + it.detail));
      c.append(words);
      if (t === 'planned') c.append(h('span', 'state', W.planned));
      chips.append(reveal(c, n + i + 1));
    });
    flow.append(chips);
  }
  el.append(flow);
  return () => {
    const w = wires(flow), discs = steps.map(x => rel(x.querySelector('.disc'), flow));
    for (let i = 0; i + 1 < n; i++) {
      const a = discs[i], b = discs[i + 1], dir = b.cx > a.cx ? 1 : -1;
      const x1 = a.cx + dir * (a.w / 2 + 16), x2 = b.cx - dir * (b.w / 2 + 16);
      const planned = tone(d.items[i + 1]) === 'planned';
      w.path(`M${x1} ${a.cy}L${x2} ${a.cy}`, planned ? 'w-planned' : 'w-strong');
      w.head(x2 + dir * 2, a.cy, dir > 0 ? 0 : Math.PI, planned ? 'w-planned' : 'w-strong');
    }
    if (gap) {
      const g = rel(gap, flow), first = rel(steps[0], flow), last = rel(steps[n - 1], flow);
      const x1 = last.cx, x2 = first.cx, y1 = last.b + 14, y2 = first.b + 14, low = g.b, dir = x1 > x2 ? 1 : -1;
      w.path(`M${x1} ${Math.min(y1, low - 30)}V${low - 20}Q${x1} ${low} ${x1 - dir * 20} ${low}H${x2 + dir * 20}Q${x2} ${low} ${x2} ${low - 20}V${y2 + 6}`, 'w-accent');
      w.head(x2, y2, -Math.PI / 2, 'w-accent');
    }
  };
};

SCENES.compare = function (d, el) {
  const names = d.opts.columns.split('|').map(x => x.trim()).filter(Boolean);
  const want = (d.opts.pick || names[names.length - 1]).toLowerCase();
  const pick = names.findIndex(x => x.toLowerCase() === want);
  const grid = h('div', 'cmp');
  grid.style.gridTemplateColumns = `minmax(0,${names.length > 3 ? 1 : 1.1}fr) repeat(${names.length},minmax(0,1fr))`;
  const cell = (cls, text, min, group) => h('div', cls, txt('span', '', text, min, group));
  grid.append(h('div', 'colname corner'));
  names.forEach((x, c) => grid.append(cell('colname' + (c === pick ? ' pick' : ''), x, 26, 'chead')));
  d.items.forEach((it, r) => {
    const values = [it.detail, ...it.more];
    grid.append(reveal(cell('rowname', it.text, 26, 'rname'), r));
    names.forEach((_, c) => grid.append(reveal(cell('val' + (c === pick ? ' pick' + (r === d.items.length - 1 ? ' last' : '') : ''),
      values[c] || '', 26, 'cval'), r)));
  });
  grid.style.gridTemplateRows = `minmax(76px,auto) repeat(${d.items.length},minmax(min-content,1fr))`;
  grid.style.height = Math.min(430, 96 + d.items.length * 140) + 'px';
  el.append(grid);
};

function sideList(items, heading, cls, mark, t) {
  const side = h('div', cls, txt('div', 'sidehead', heading, 18));
  items.forEach((it, i) => {
    const own = tone(it, t), name = iconOf(it);
    const words = h('div', '', txt('div', 'label', it.text, 24, 'balabel'));
    if (it.detail) words.append(txt('div', 'detail', it.detail, 18, 'badetail'));
    if (own === 'planned') words.append(h('div', 'notyet', W.planned));
    side.append(reveal(h('div', 'li ' + tclass(own), icon(name || mark), words), i + (mark === 'check' ? 3 : 0)));
  });
  return side;
}
SCENES['before-after'] = function (d, el) {
  const before = d.opts.before || W.before, after = d.opts.after || W.after;
  if (d.opts.kind !== 'network') {
    el.append(h('div', 'ba', sideList(d.items, before, 'side-b', 'x', 'bad'), h('div', 'midarrow', icon('arrow')),
      sideList(d.plus, after, 'side-a', 'check', 'good')));
    return;
  }
  const n = d.items.length, hub = d.plus[0];
  const make = (cls, heading) => {
    const box = h('div', 'netbox');
    const names = [];
    const people = d.items.map((it, i) => {
      const t = tclass(tone(it, cls === 'after' ? 'good' : 'mute'));
      const p = h('div', 'person ' + t, h('div', 'disc', iconOf(it) ? icon(iconOf(it)) : initials(it.text)));
      names.push(txt('div', 'netname', it.text, 24, 'netlabel'));
      box.append(p, names[i]);
      return p;
    });
    return {box, people, names, side: h('div', 'netside ' + cls, txt('div', 'sidehead', heading, 18), box)};
  };
  const a = make('before', before), b = make('after', after);
  const core = h('div', 'hubnode', txt('div', 'label', hub.text, 18));
  if (hub.detail) core.append(txt('div', 'detail', hub.detail, 18));
  b.box.append(core);
  el.append(h('div', 'net', a.side, h('div', 'midarrow', icon('arrow')), reveal(b.side, 2)));
  return () => {
    for (const side of [a, b]) {
      const W = side.box.offsetWidth, H = side.box.offsetHeight;
      const D = side.people[0].offsetWidth, gap = 8;
      /* two people sit left and right; more start at the top */
      const start = n === 2 ? Math.PI : n === 4 ? -Math.PI * 3 / 4 : -Math.PI / 2;
      const angles = side.people.map((_, i) => start + i * 2 * Math.PI / n);
      /* a name near the top or bottom of the ring goes above or below, the others go left or right */
      const flat = angles.map(g => Math.abs(Math.sin(g)) < .6);
      const beside = Math.max(0, ...side.names.map((x, i) => flat[i] ? x.offsetWidth : 0));
      const tall = Math.max(...side.names.map(x => x.offsetHeight));
      const rx = Math.min(W / 2 - D / 2 - gap - beside, 190);
      const sins = angles.map(Math.sin), lo = Math.min(...sins), hi = Math.max(...sins);
      const room = H - D - 2 * (tall + gap), ry = Math.min(room / Math.max(hi - lo, 1), 190);
      const cy = H / 2 - ry * (lo + hi) / 2;
      const pts = angles.map((g, i) => {
        const x = W / 2 + rx * Math.cos(g), y = cy + ry * Math.sin(g), name = side.names[i];
        side.people[i].style.left = x + 'px'; side.people[i].style.top = y + 'px';
        const nw = name.offsetWidth, nh = name.offsetHeight;
        const left = flat[i] ? (Math.cos(g) > 0 ? x + D / 2 + gap : x - D / 2 - gap - nw) : x - nw / 2;
        const top = flat[i] ? y - nh / 2 : Math.sin(g) < 0 ? y - D / 2 - gap - nh : y + D / 2 + gap;
        name.style.left = left + 'px'; name.style.top = top + 'px';
        return [x, y];
      });
      const w = wires(side.box);
      if (side === a) {
        /* everyone talks to everyone: bent lines, each bent its own way */
        let k = 0;
        for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++, k++) {
          const [p, q] = [pts[i], pts[j]], curve = 26 + (k * 17) % 46;
          const dx = q[0] - p[0], dy = q[1] - p[1], len = Math.hypot(dx, dy) || 1;
          /* bend towards the middle of the ring, so that no line reaches a name outside it */
          const mx = (p[0] + q[0]) / 2, my = (p[1] + q[1]) / 2;
          const bend = (-dy * (W / 2 - mx) + dx * (cy - my)) < 0 ? -curve : curve;
          w.path(`M${p[0]} ${p[1]}Q${mx - dy / len * bend} ${my + dx / len * bend} ${q[0]} ${q[1]}`, 'w-bad w-thin');
        }
      } else {
        core.style.left = W / 2 + 'px'; core.style.top = cy + 'px';
        pts.forEach(p => w.path(`M${W / 2} ${cy}L${p[0]} ${p[1]}`, 'w-good'));
      }
    }
  };
};

SCENES.screen = function (d, el) {
  const im = d.images[0];
  const media = h(im.video ? 'video' : 'img');
  media.src = DATA.media[im.src] || im.src;
  if (im.video) { media.controls = true; media.muted = true; media.loop = true; media.playsInline = true; media.setAttribute('aria-label', im.alt); }
  else media.alt = im.alt;
  const box = h('div', 'media', media), device = h('div', 'device', box);
  const wrap = h('div', 'screen', device);
  const facts = h('div', 'facts');
  let num = 0;
  d.items.forEach((it, i) => {
    const m = (it.attrs.mark || '').trim().split(/[\s,]+/).map(Number), t = tone(it, it.attrs.mark ? 'bad' : 'accent');
    const words = h('div');
    if (it.attrs.value) words.append(txt('div', 'value', it.attrs.value, 30, 'fvalue'));
    words.append(txt('div', 'label', it.text, 24, 'xlabel'));
    if (it.detail) words.append(txt('div', 'detail', it.detail, 18, 'xdetail'));
    if (t === 'planned') words.append(h('div', 'notyet', W.planned));
    const fact = h('div', 'fact ' + tclass(t));
    if (m.length === 4 && !m.some(isNaN)) {
      num++;
      const mark = h('div', 'mark ' + tclass(t), h('span', 'badge', String(num)));
      Object.assign(mark.style, {left: m[0] + '%', top: m[1] + '%', width: m[2] + '%', height: m[3] + '%'});
      box.append(reveal(mark, i));
      fact.append(h('span', 'badge', String(num)));
    }
    fact.append(words);
    facts.append(reveal(fact, i));
  });
  if (d.items.length) wrap.append(facts);
  el.append(wrap);
  /* the frame takes the shape of the picture, so marks in percent stay on the right spot */
  return {before() {
    const ratio = (media.naturalWidth || media.videoWidth || 16) / (media.naturalHeight || media.videoHeight || 9);
    const frame = d.opts.frame || (ratio < .85 ? 'phone' : 'browser');
    device.classList.add(frame);
    const maxH = el.clientHeight - 28 - (frame === 'phone' ? 22 : 34), maxW = d.items.length ? (frame === 'phone' ? 340 : 700) : 1100;
    const hgt = Math.min(maxH, maxW / ratio);
    box.style.height = hgt + 'px'; box.style.width = hgt * ratio + 'px';
  }};
};

SCENES.people = function (d, el) {
  const wrap = h('div', 'people'), row = h('div', 'persons' + (d.items.length < 4 ? ' few' : ''));
  d.items.forEach((it, i) => {
    const t = tone(it, 'accent'), name = iconOf(it);
    const p = h('div', 'pp ' + tclass(t), h('div', 'disc', name ? icon(name) : initials(it.text)), txt('div', 'label', it.text, 24, 'nlabel'));
    if (it.detail) p.append(txt('div', 'detail', it.detail, 18, 'ndetail'));
    row.append(reveal(p, i));
  });
  wrap.append(row);
  if (d.plus.length) {
    const line = h('div', 'dates');
    d.plus.forEach((it, i) => {
      const x = h('div', 'date ' + tclass(tone(it, 'accent')), txt('div', 'label', it.text, 24, 'dlabel'));
      if (it.detail) x.append(txt('div', 'detail', it.detail, 18, 'ddetail'));
      line.append(reveal(x, d.items.length + i));
    });
    wrap.append(line);
  }
  if (d.opts.ask) {
    const ask = h('div', 'ask', txt('span', '', d.opts.ask, 20), icon('arrow'));
    wrap.append(reveal(ask, d.items.length + d.plus.length));
  }
  el.append(wrap);
};

/* ---------------- charts: to scale, from zero, every number printed */

const num = v => parseFloat(String(v).replace(/[^\d.\-]/g, '')) || 0;
const same = (a, b) => plain(a).trim().toLowerCase() === plain(b).trim().toLowerCase();
const named = (items, name) => items.findIndex(it => name && same(it.text, name));
const withUnit = (v, unit) => !unit ? v : /^([$€£¥]|Rp)$/.test(unit) ? unit + v : unit === '%' ? v + '%' : v + ' ' + unit;
/* keep label centres at least `gap` apart and inside [lo, hi] */
function apart(ys, gap, lo, hi) {
  const order = ys.map((y, i) => i).sort((a, b) => ys[a] - ys[b]), out = [];
  let at = lo - gap;
  order.forEach(i => { at = out[i] = Math.max(ys[i], at + gap); });
  at = hi + gap;
  order.reverse().forEach(i => { at = out[i] = Math.min(out[i], at - gap); });
  return out;
}

SCENES.numbers = function (d, el) {
  const n = d.items.length, row = h('div', 'nums n' + n);
  d.items.forEach((it, i) => {
    const a = it.attrs, change = a.from != null && a.to != null;
    const up = change && num(a.to) > num(a.from), flat = change && num(a.to) === num(a.from);
    const t = a.tone || (change && a.good && !flat ? ((a.good === 'up') === up ? 'good' : 'bad') : 'accent');
    const fig = h('div', 'fig');
    if (change) {
      const arrow = icon('arrow');
      fig.append(txt('div', 'was', a.from, 30, 'was'), arrow, txt('div', 'now', a.to, 48, 'now'));
    } else fig.append(txt('div', 'now', a.value, 48, 'now'));
    const cell = h('div', 'numcell ' + tclass(t), fig, txt('div', 'label', it.text, 24, 'nmlabel'));
    if (it.detail) cell.append(txt('div', 'detail', it.detail, 18, 'nmdetail'));
    if (change && a.good) {
      const dir = icon('arrow');
      dir.style.transform = `rotate(${flat ? 0 : up ? -90 : 90}deg)`;
      cell.append(h('div', 'dir', dir, txt('span', '', a.good === 'down' ? W.lower : W.higher, 18, 'nmdir')));
    }
    row.append(reveal(cell, i));
  });
  el.append(row);
};

SCENES.bars = function (d, el) {
  const n = d.items.length, max = Math.max(...d.items.map(it => num(it.detail))) || 1;
  const across = n > 8 || d.items.some(it => plain(it.text).length > 16);
  const pick = named(d.items, d.opts.mark);
  const box = h('div', 'bars ' + (across ? 'across' : 'up') + ' n' + n);
  const longest = Math.max(...d.items.map(it => plain(it.text).length));
  box.style.setProperty('--names', Math.min(440, Math.max(140, longest * 13 + 30)) + 'px');
  d.items.forEach((it, i) => {
    const v = num(it.detail), part = v / max * 100;
    const t = it.attrs.tone || (pick < 0 || i === pick ? 'accent' : 'mute');
    const fill = h('i', 'fill'), value = txt('div', 'val', withUnit(it.detail, d.opts.unit), 24, 'bval');
    fill.dataset.v = v;
    if (across) { fill.style.width = part + '%'; value.style.insetInlineStart = `calc(${part}% + 14px)`; }
    else { fill.style.height = part + '%'; value.style.bottom = `calc(${part}% + 8px)`; }
    const bar = h('div', 'bar ' + tclass(t) + (i === pick ? ' marked' : ''), h('div', 'plot', h('div', 'scale', fill, value)),
      txt('div', 'name', it.text, 24, 'bname'));
    box.append(reveal(bar, i));
  });
  el.append(box);
};

SCENES.lines = function (d, el) {
  const xs = d.opts.x.split('|').map(t => t.trim()), series = d.items.map(it => it.detail.trim().split(/\s+/));
  const W = 1152, H = Math.min(430, el.clientHeight - 30 || 430), L = 78, R = 250, T = 30, B = 44;
  const max = Math.max(...series.flat().map(num)) || 1;
  const rough = max / 4, mag = Math.pow(10, Math.floor(Math.log10(rough)));
  const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(v => v >= rough), top = Math.ceil(max / step - 1e-9) * step;
  const X = i => L + i * (W - L - R) / (xs.length - 1), Y = v => H - B - v / top * (H - B - T);
  const flip = x => RTL ? W - x : x;
  const box = h('div', 'linechart'), svg = svgBox(W, H);
  box.style.height = H + 'px';
  box.append(svg);
  const put = (node, x, y, ax) => {   // ax: which side of x the text sits on
    node.style.top = y + 'px';
    node.style.left = flip(x) + 'px';
    node.style.transform = `translate(${ax === 'mid' ? -50 : (ax === 'end') !== RTL ? -100 : 0}%,-50%)`;
    box.append(node);
    return node;
  };
  for (let v = 0; v <= top + step / 2; v += step) {
    svg.append(s('path', {d: `M${flip(L)} ${Y(v)}H${flip(W - R)}`, class: v ? 'grid-line' : 'base-line'}));
    put(txt('div', 'tick', withUnit((+v.toFixed(6)).toLocaleString((WORD_TABLE[LANG] ? LANG : 'en') + '-u-nu-latn'), d.opts.unit), 18, 'tick'), L - 30, Y(v), 'end');
  }
  const every = Math.ceil(xs.length / 8);
  xs.forEach((x, i) => { if ((xs.length - 1 - i) % every === 0) put(txt('div', 'xlab', x, 18, 'xlab'), X(i), H - 14, 'mid'); });
  const pick = Math.max(0, named(d.items, d.opts.mark));
  const ends = apart(series.map(vs => Y(num(vs[vs.length - 1]))), 34, T, H - B);
  series.map((vs, i) => i).sort((a, b) => (a === pick) - (b === pick)).forEach(i => {
    const vs = series[i], t = d.items[i].attrs.tone || (i === pick ? 'accent' : 'mute'), on = i === pick;
    const g = s('g', {class: 'series ' + tclass(t) + (on ? ' marked' : ''), 'data-name': plain(d.items[i].text)});
    g.append(s('path', {d: 'M' + vs.map((v, k) => `${flip(X(k))} ${Y(num(v))}`).join('L'), class: 'line'}));
    vs.forEach((v, k) => {
      g.append(s('circle', {cx: flip(X(k)), cy: Y(num(v)), r: on ? 6 : 4, 'data-v': num(v)}));
      if (on && k < vs.length - 1 && (vs.length <= 8 || k % every === 0)) {
        const low = k > 0 && num(vs[k - 1]) > num(v) && num(vs[k + 1]) > num(v);
        put(txt('div', 'pv ' + tclass(t), v, 18, 'pv'), X(k), Y(num(v)) + (low ? 20 : -20), 'mid');
      }
    });
    svg.append(g);
    const last = vs[vs.length - 1];
    const end = txt('div', 'endlab ' + tclass(t), `${d.items[i].text} **${withUnit(last, d.opts.unit)}**`, 24, 'endlab');
    put(end, X(xs.length - 1) + 18, ends[i], 'start').style.maxWidth = (R - 20) + 'px';
  });
  el.append(box);
};

SCENES.share = function (d, el) {
  const n = d.items.length, vals = d.items.map(it => num(it.detail));
  const total = d.opts.total ? num(d.opts.total) : vals.reduce((a, b) => a + b, 0);
  const unit = d.opts.unit || (d.opts.total ? '' : '%');
  const pick = named(d.items, d.opts.mark), lead = pick < 0 ? 0 : pick;
  let shade = 0;
  const tones = d.items.map((it, i) => it.attrs.tone || (i === lead ? 'accent' : 'mute'));
  const paint = d.items.map((it, i) => tones[i] === 'mute'
    ? `color-mix(in srgb,var(--mute) ${[62, 40, 25, 52, 32][shade++ % 5]}%,var(--bg))` : 'var(--tone)');
  const label = (it, i) => {
    const x = h('div', 'part ' + tclass(tones[i]), txt('div', 'val', withUnit(it.detail, unit), 30, 'shval'),
      txt('div', 'label', it.text, 24, 'shlabel'));
    if (it.more[0]) x.append(txt('div', 'detail', it.more[0], 18, 'shdetail'));
    return reveal(x, i);
  };
  const dots = d.opts.as === 'dots';
  const box = h('div', 'share ' + (dots ? 'dots' : 'onebar'));
  el.append(box);
  if (!dots) {
    const bar = h('div', 'whole'), labels = h('div', 'parts');
    const segs = d.items.map((it, i) => {
      const seg = h('i', tclass(tones[i]));
      seg.style.width = vals[i] / total * 100 + '%';
      seg.style.background = paint[i];
      seg.dataset.v = vals[i];
      bar.append(seg);
      return seg;
    });
    const texts = d.items.map(label);
    labels.append(...texts);
    box.append(bar, labels);
    return () => {
      const w = wires(box);
      segs.forEach((seg, i) => {
        const a = rel(seg, box), b = rel(texts[i], box), y = a.b + 16 + (b.y - a.b - 32) / 2;
        w.path(`M${a.cx} ${a.b + 6}V${y}H${b.cx}V${b.y - 6}`, 'w-strong');
      });
    };
  }
  /* 100 dots, rounded so that they add up to 100 */
  const exact = vals.map(v => v / total * 100), count = exact.map(Math.floor);
  exact.map((v, i) => [v - count[i], i]).sort((a, b) => b[0] - a[0]).slice(0, 100 - count.reduce((a, b) => a + b, 0))
    .forEach(([, i]) => count[i]++);
  const P = Math.min(420, el.clientHeight - 30 || 420), st = P / 10, grid = svgBox(P, P), rows = [];
  let at = 0;
  count.forEach((c, i) => {
    const g = s('g', {class: tclass(tones[i]), 'data-count': c});
    const first = at;
    for (let k = 0; k < c; k++, at++) {
      const col = at % 10;
      const dot = s('circle', {cx: ((RTL ? 9 - col : col) + .5) * st, cy: (Math.floor(at / 10) + .5) * st, r: st * .38});
      dot.style.fill = paint[i];
      g.append(dot);
    }
    rows.push((Math.floor(first / 10) + Math.floor(Math.max(first, at - 1) / 10) + 1) / 2 * st);
    grid.append(g);
  });
  const side = h('div', 'side');
  side.style.height = P + 'px';
  const gap = Math.min(P / n, 104), ys = apart(rows, gap, gap / 2, P - gap / 2);
  const texts = d.items.map(label);
  texts.forEach((x, i) => { x.style.top = ys[i] + 'px'; side.append(x); });
  box.append(grid, side);
  return () => {
    const w = wires(box), g = rel(grid, box);
    texts.forEach((x, i) => {
      const b = rel(x, box), from = RTL ? g.x - 8 : g.r + 8, to = RTL ? b.r + 12 : b.x - 12, mid = (from + to) / 2;
      w.path(`M${from} ${g.y + rows[i]}H${mid}L${to} ${b.cy}`, 'w-strong');
    });
  };
};

/* ---------------- order and time */

SCENES.steps = function (d, el) {
  const n = d.items.length, two = n > 4;
  const box = h('div', 'numbered n' + n + (two ? ' two' : ''));
  box.style.setProperty('--cols', two ? Math.ceil(n / 2) : n);
  d.items.forEach((it, i) => {
    const panel = h('div', 'shot');
    const spec = itemArt(it, '');
    if (it.attrs.image) {
      const img = h('img');
      img.src = DATA.media[it.attrs.image] || it.attrs.image;
      img.alt = plain(it.text);
      panel.append(img);
    } else if (spec) panel.append(art(spec, it.attrs.tone));
    else panel.classList.add('bare');
    panel.append(h('span', 'no', String(i + 1)));
    const card = h('div', 'scard ' + tclass(tone(it, 'accent')), panel, txt('div', 'label', it.text, 24, 'stlabel'));
    if (it.detail) card.append(txt('div', 'detail', it.detail, 18, 'stdetail'));
    box.append(reveal(card, i));
  });
  el.append(box);
};

SCENES.timeline = function (d, el) {
  const n = d.items.length, now = named(d.items, d.opts.now);
  const line = h('div', 'timeline n' + n);
  d.items.forEach((it, i) => {
    const state = now >= 0 ? (i < now ? 'done' : i === now ? 'now' : 'planned') : it.attrs.tone === 'planned' ? 'planned' : 'done';
    const next = now >= 0 ? i < now : i + 1 < n && d.items[i + 1].attrs.tone !== 'planned' && state === 'done';
    const dot = h('div', 'dot', state === 'done' ? icon('check') : null);
    const track = h('div', 'track-t' + (next ? ' solid-after' : ''), dot);
    if (state === 'now') track.append(h('span', 'nowtag', W.now));
    const card = h('div', 'what', txt('div', 'label', it.detail, 24, 'tllabel'));
    if (it.more[0]) card.append(txt('div', 'detail', it.more[0], 18, 'tldetail'));
    const own = it.attrs.tone && it.attrs.tone !== 'planned' ? ' toned ' + tclass(it.attrs.tone) : '';
    line.append(reveal(h('div', 'moment ' + state + own, txt('div', 'when', it.text, 24, 'when'), track, card), i));
  });
  el.append(line);
};

const span = v => { const [a, b] = String(v).split('-').map(x => parseInt(x, 10)); return [a, b || a]; };

SCENES.plan = function (d, el) {
  const given = d.opts.over ? d.opts.over.split('|').map(t => t.trim()) : null;
  const n = given ? given.length : Math.max(...d.items.map(it => span(it.detail)[1]));
  const unit = d.opts.unit || W.week;
  const names = given || Array.from({length: n}, (x, i) => String(i + 1));
  let now = -1;
  if (d.opts.now) {
    now = names.findIndex(x => same(x, d.opts.now));
    if (now < 0) now = parseInt(d.opts.now, 10) - 1;
  }
  const box = h('div', 'plan' + (d.items.length < 4 ? ' few' : ''));
  const axis = h('div', 'cols');
  names.forEach((x, i) => axis.append(txt('div', 'col' + (i === now ? ' current' : ''), x, 18, 'plcol')));
  box.append(h('div', 'prow axis', h('div', 'pname', given ? null : h('span', 'unitname', unit)), axis));
  d.items.forEach((it, i) => {
    const [a, b] = span(it.detail);
    const t = tone(it, 'accent');
    const bar = h('i', 'job' + (now >= 0 && a - 1 > now || t === 'planned' ? ' later' : ''));
    bar.style.insetInlineStart = (a - 1) / n * 100 + '%';
    bar.style.width = `calc(${(b - a + 1) / n * 100}% - 8px)`;
    bar.dataset.from = a; bar.dataset.to = b;
    const lane = h('div', 'lane', bar);
    lane.style.backgroundSize = `${100 / n}% 100%`;
    if (now >= 0) {
      const mark = h('u', 'nowline');
      mark.style.insetInlineStart = (now + .5) / n * 100 + '%';
      lane.append(mark);
    }
    const name = h('div', 'pname', txt('div', 'label', it.text, 24, 'pllabel'));
    if (it.more[0]) name.append(txt('div', 'detail', it.more[0], 18, 'pldetail'));
    box.append(reveal(h('div', 'prow ' + tclass(t), name, lane), i));
  });
  if (now >= 0) {
    const tag = h('span', 'nowtag', W.now);
    tag.style.insetInlineStart = (now + .5) / n * 100 + '%';
    box.append(h('div', 'prow foot-now', h('div', 'pname'), h('div', 'lane', tag)));
  }
  el.append(box);
};

SCENES.table = function (d, el) {
  const names = d.opts.columns.split('|').map(x => x.trim());
  const rows = d.items.map(it => [it.text, it.detail, ...it.more]);
  const numeric = names.map((x, c) => c > 0 && rows.every(r => /^\s*(-|n\/a|([$€£¥]|Rp)?\s*-?[\d.,]+\s*(%|[A-Za-z]{1,4})?)\s*$/.test(r[c] || '-')));
  const pickCol = d.opts.pick ? names.findIndex(x => same(x, d.opts.pick)) : -1;
  const pickRow = d.opts.pick && pickCol < 0 ? named(d.items, d.opts.pick) : -1;
  const grid = h('div', 'tbl c' + names.length);
  grid.style.gridTemplateColumns = `minmax(0,1.5fr) repeat(${names.length - 1},minmax(0,1fr))`;
  grid.style.gridTemplateRows = `64px repeat(${rows.length},minmax(min-content,1fr))`;
  grid.style.height = Math.min(430, Math.max(340, 64 + rows.length * 100)) + 'px';
  if (rows.length < 4) grid.classList.add('few');
  const cell = (r, c, text) => {
    let cls = (r < 0 ? 'th' : 'td') + (numeric[c] ? ' num' : '') + (c === 0 ? ' first' : '');
    if (c === pickCol) cls += ' pick col' + (r < 0 ? ' top' : r === rows.length - 1 ? ' end' : '');
    if (r === pickRow && r >= 0) cls += ' pick row' + (c === 0 ? ' head-end' : c === names.length - 1 ? ' tail-end' : '');
    const x = h('div', cls, txt('span', '', text, c === 0 && r >= 0 ? 24 : 18, r < 0 ? 'thead' : 'tcell'));
    grid.append(r < 0 ? x : reveal(x, r));
  };
  names.forEach((x, c) => cell(-1, c, x));
  rows.forEach((row, r) => names.forEach((x, c) => cell(r, c, row[c] || '')));
  el.append(grid);
};

SCENES.stack = function (d, el) {
  const n = d.items.length, box = h('div', 'pile n' + n);
  d.items.forEach((it, i) => {
    const words = h('div', 'words', txt('div', 'label', it.text, 24, 'sklabel'));
    if (it.detail) words.append(txt('div', 'detail', it.detail, 18, 'skdetail'));
    const mark = iconOf(it) ? h('span', 'mk', icon(iconOf(it))) : h('span', 'mk', String(i + 1));
    const block = h('div', 'block ' + tclass(tone(it, 'accent')), mark, words);
    block.style.marginInlineStart = i * (n > 4 ? 44 : 72) + 'px';
    block.style.width = `calc(100% - ${(n - 1) * (n > 4 ? 44 : 72)}px)`;
    box.append(reveal(block, i));
  });
  el.append(box);
};

SCENES.hub = function (d, el) {
  const card = (it, i, t) => {
    const words = h('div', 'words', txt('div', 'label', it.text, 24, 'hblabel'));
    if (it.detail) words.append(txt('div', 'detail', it.detail, 18, 'hbdetail'));
    const c = h('div', 'port ' + tclass(tone(it, t)), iconOf(it) ? icon(iconOf(it)) : null, words);
    return reveal(c, i);
  };
  const left = d.items.map((it, i) => card(it, i, 'accent'));
  const right = d.plus.map((it, i) => card(it, d.items.length + 1 + i, 'good'));
  const core = h('div', 'core', txt('div', 'label', d.opts.center, 24, 'hbcore'));
  (d.opts.rows || '').split('|').map(x => x.trim()).filter(Boolean)
    .forEach(x => core.append(txt('div', 'crow', x, 18, 'hbrow')));
  const box = h('div', 'hub' + (d.items.length > 4 ? ' dense' : ''), h('div', 'side in-side', ...left), reveal(core, d.items.length), h('div', 'side', ...right));
  el.append(box);
  return () => {
    const w = wires(box), c = rel(core, box);
    const link = (port, i, out) => {
      const p = rel(port, box), first = p.cx < c.cx;
      const x0 = first ? p.r : p.x, x1 = first ? c.x : c.r;
      const list = out ? right : left;
      const y1 = c.cy + (list.length > 1 ? (i / (list.length - 1) - .5) * c.h * .6 : 0);
      const [ax, ay, bx, by] = out ? [x1, y1, x0, p.cy] : [x0, p.cy, x1, y1];
      const mid = (ax + bx) / 2, sign = Math.sign(bx - ax);
      const cls = out ? 'w-good' : 'w-strong';
      w.path(`M${ax} ${ay}C${mid} ${ay} ${mid} ${by} ${bx - sign * 9} ${by}`, cls);
      w.head(bx - sign * 1, by, sign > 0 ? 0 : Math.PI, cls);
    };
    left.forEach((x, i) => link(x, i, false));
    right.forEach((x, i) => link(x, i, true));
  };
};

SCENES.system = function (d, el) {
  const n = d.items.length, code = d.code[0];
  const box = h('div', 'system n' + n + (code ? ' with-term' : ''));
  const row = h('div', 'parts');
  d.items.forEach((it, i) => {
    const name = iconOf(it);
    const part = h('div', 'part ' + tclass(tone(it, 'accent')), name ? icon(name) : null, txt('div', 'label', it.text, 24, 'sylabel'));
    if (it.detail) part.append(txt('div', 'detail', it.detail, 18, 'sydetail'));
    row.append(reveal(part, i));
    if (i < n - 1) {
      const link = h('div', 'link');
      if (it.attrs.via) link.append(txt('div', 'via', it.attrs.via, 18, 'syvia'));
      link.append(h('i'));
      row.append(reveal(link, i + 1));
    }
  });
  box.append(row);
  if (code) box.append(reveal(codePanel(code, 'sycode'), n));
  el.append(box);
};

/* a panel of code, one element per line, never read as marks or HTML */
function codePanel(code, group, lit) {
  const panel = h('div', 'term');
  panel.dir = 'ltr';
  if (code.lang) panel.append(h('div', 'lang', code.lang));
  code.text.replace(/\t/g, '  ').split('\n').forEach((text, i) => {
    const line = h('div', 'ln' + (lit ? lit.has(i + 1) ? ' lit' : ' dimmed' : ''), h('span', '', text || ' '));
    line.firstChild.dataset.fit = 18;
    line.firstChild.dataset.group = group;
    panel.append(line);
  });
  return panel;
}

SCENES.matrix = function (d, el) {
  const ends = k => (d.opts[k] || '').split('|').map(x => x.trim());
  const [left, right] = ends('across'), [low, high] = ends('up');
  const picked = named(d.items, d.opts.mark);
  const plot = h('div', 'field');
  const dots = d.items.map((it, i) => {
    const x = num(it.attrs.x), y = num(it.attrs.y);
    const words = h('div', 'words', txt('div', 'label', it.text, 24, 'mxlabel'));
    if (it.detail) words.append(txt('div', 'detail', it.detail, 18, 'mxdetail'));
    const dot = h('div', 'pt' + (i === picked ? ' on' : '') + (x > 60 ? ' flip' : ''), h('i'), words);
    dot.style.left = x + '%';
    dot.style.top = (100 - y) + '%';
    plot.append(reveal(dot, i));
    return dot;
  });
  el.append(h('div', 'matrix',
    h('div', 'yaxis', txt('div', 'end', high, 24, 'mxend'), txt('div', 'end', low, 24, 'mxend')),
    plot, h('div', 'xaxis', txt('div', 'end', left, 24, 'mxend'), txt('div', 'end', right, 24, 'mxend'))));
  /* Names never cover each other or a point: each one takes the nearest free place, the point stays
     where it is true, and a thin line leads to a name that had to move. */
  return () => {
    const W0 = plot.clientWidth, H = plot.clientHeight;
    const at = d.items.map(it => ({x: num(it.attrs.x) / 100 * W0, y: (100 - num(it.attrs.y)) / 100 * H}));
    const hits = (a, o) => Math.max(0, Math.min(a.r, o.r) - Math.max(a.x, o.x)) * Math.max(0, Math.min(a.b, o.b) - Math.max(a.y, o.y));
    const rings = at.map((p, i) => { const k = i === picked ? 18 : 12; return {x: p.x - k, r: p.x + k, y: p.y - k, b: p.y + k}; });
    const taken = [];
    const order = at.map((p, i) => i).sort((a, b) => (b === picked) - (a === picked) || at[a].y - at[b].y || at[a].x - at[b].x);
    order.forEach(i => {
      const dot = dots[i], words = dot.querySelector('.words'), p = at[i], gap = i === picked ? 30 : 20;
      const size = rel(words, plot), flipped = dot.classList.contains('flip');
      let best = null;
      for (let step = 0; step <= 32 && !(best && best.cost <= step * 8); step++) {
        for (const dy of step ? [step * 8, -step * 8] : [0]) {
          for (const dx of [0, 40, 90, 150]) {
            for (const flip of [flipped, !flipped]) {
              const x = flip ? p.x - gap - dx - size.w : p.x + gap + dx, y = p.y - 15 + dy;
              const box = {x: x - 3, r: x + size.w + 3, y, b: y + size.h + 2};
              const out = x < 0 || x + size.w > W0 + 4 || y < -16 || y + size.h > H - 2;
              let over = out ? 1e6 : 0;
              taken.forEach(o => { over += hits(box, o); });
              rings.forEach((o, j) => { if (j !== i) over += hits(box, o); });
              const cost = Math.abs(dy) + dx * 1.2 + (flip !== flipped ? 24 : 0) + (over ? 1e4 + over : 0);
              if (!best || cost < best.cost) best = {cost, dx, dy, flip, box};
            }
          }
        }
      }
      taken.push(best.box);
      dot.classList.toggle('flip', best.flip);
      words.style[best.flip ? 'right' : 'left'] = gap + best.dx + 'px';
      words.style[best.flip ? 'left' : 'right'] = 'auto';
      words.style.top = best.dy - 15 + 'px';
      if (Math.abs(best.dy) > 12 || best.dx) {
        const x = (best.flip ? -1 : 1) * (gap + best.dx - 4), lead = h('u', 'lead');
        lead.style.width = Math.hypot(x, best.dy) + 'px';
        lead.style.transform = `rotate(${Math.atan2(best.dy, x)}rad)`;
        dot.prepend(lead);
      }
    });
  };
};

SCENES.funnel = function (d, el) {
  const max = Math.max(...d.items.map(it => num(it.detail))) || 1;
  const box = h('div', 'funnel n' + d.items.length);
  d.items.forEach((it, i) => {
    const v = num(it.detail), before = i ? num(d.items[i - 1].detail) : 0;
    const name = h('div', 'fname', txt('div', 'label', it.text, 24, 'fnlabel'));
    if (it.more[0]) name.append(txt('div', 'detail', it.more[0], 18, 'fndetail'));
    const bar = h('i', 'fill');
    bar.style.width = v / max * 100 + '%';
    bar.dataset.v = v;
    const value = h('div', 'fval', txt('div', 'value', withUnit(it.detail, d.opts.unit), 24, 'fnvalue'));
    if (i) value.append(txt('div', 'detail', before ? W.step.replace('{p}', percent(v / before)) : W.na, 18, 'fnshare'));
    box.append(reveal(h('div', 'stage-row ' + tclass(tone(it, 'accent')), name, h('div', 'ftrack', bar), value), i));
  });
  el.append(box);
};

SCENES.layers = function (d, el) {
  const picked = named(d.items, d.opts.mark);
  const box = h('div', 'layers n' + d.items.length);
  d.items.forEach((it, i) => {
    const t = i === picked ? 'accent' : tone(it, picked < 0 ? 'accent' : '');
    const layer = h('div', 'layer' + (t ? ' ' + tclass(t) : ' plain') + (i === picked ? ' on' : ''),
      iconOf(it) ? icon(iconOf(it)) : null, txt('div', 'label', it.text, 24, 'lylabel'));
    if (it.detail) layer.append(txt('div', 'detail', it.detail, 18, 'lydetail'));
    box.append(reveal(layer, d.items.length - 1 - i));
  });
  el.append(box);
};

SCENES.tree = function (d, el) {
  const pairs = [];
  let at = 0, deep = 0, leaves = 0;
  const branch = (it, level) => {
    deep = Math.max(deep, level);
    const node = h('div', 'leaf l' + level + ' ' + tclass(tone(it, 'accent')), txt('div', 'label', it.text, 24, 'trlabel'));
    if (it.detail) node.append(txt('div', 'detail', it.detail, 18, 'trdetail'));
    reveal(node, at++);
    const out = h('div', 'branch', h('div', 'spot', node));
    if (it.kids.length) out.append(h('div', 'kids', ...it.kids.map(k => { const b = branch(k, level + 1); pairs.push([node, b.node]); return b.el; })));
    else leaves++;
    return {el: out, node};
  };
  const box = h('div', 'tree');
  d.items.forEach(it => box.append(branch(it, 0).el));
  box.classList.add('d' + deep);
  const flat = !deep && d.items.length > 3;
  const rows = flat && d.items.length > 6 ? Math.ceil(d.items.length / 2) : leaves;
  if (flat) box.classList.add('flat', d.items.length > 6 ? 'two' : 'one');
  else if (leaves > 6) box.classList.add('dense');
  box.style.setProperty('--rows', rows);
  box.style.setProperty('--row', Math.min(108, Math.floor(440 / rows) - 12) + 'px');
  el.append(box);
  return () => {
    const w = wires(box);
    pairs.forEach(([a, b]) => {
      const p = rel(a, box), c = rel(b, box), ltr = c.cx > p.cx;
      const x0 = ltr ? p.r : p.x, x1 = ltr ? c.x : c.r, mid = (x0 + x1) / 2;
      w.path(`M${x0} ${p.cy}C${mid} ${p.cy} ${mid} ${c.cy} ${x1} ${c.cy}`, 'w-strong');
    });
  };
};

function picture(im) {
  const media = h(im.video ? 'video' : 'img');
  media.src = DATA.media[im.src] || im.src;
  if (im.video) { media.controls = true; media.muted = true; media.loop = true; media.playsInline = true; media.setAttribute('aria-label', im.alt); }
  else media.alt = im.alt;
  return media;
}

SCENES.quote = function (d, el) {
  const who = h('div', 'by');
  if (d.opts.by) who.append(txt('div', 'name', d.opts.by, 24));
  if (d.opts.role) who.append(txt('div', 'role', d.opts.role, 18));
  const len = plain(d.title).length;
  const lead = h('figure', 'said' + (len < 70 ? ' short' : ''), h('span', 'qmark'), txt('blockquote', '', d.title, 34), who);
  if (d.opts.tag) lead.prepend(txt('div', 'tag', d.opts.tag));
  el.append(lead);
  if (d.images[0]) el.append(reveal(h('div', 'face', picture(d.images[0])), 1));
};
SCENES.quote.bare = true;

SCENES.agenda = function (d, el) {
  const now = named(d.items, d.opts.now);
  const list = h('div', 'agenda n' + d.items.length);
  d.items.forEach((it, i) => {
    const state = now < 0 ? '' : i < now ? ' done' : i === now ? ' now' : '';
    const row = h('div', 'part-row' + state, h('span', 'no', state === ' done' ? icon('check') : String(i + 1)),
      txt('div', 'label', it.text, 24, 'aglabel'));
    if (it.detail) row.append(txt('div', 'detail', it.detail, 18, 'agdetail'));
    list.append(reveal(row, i));
  });
  el.append(list);
};

SCENES.image = function (d, el) {
  const card = h('div', 'caption', txt('h2', '', d.title, 34));
  if (d.opts.tag) card.prepend(txt('div', 'tag', d.opts.tag));
  if (d.text.length) card.append(txt('p', 'sub', d.text.join(' '), 20));
  el.append(h('div', 'bleed', picture(d.images[0])), reveal(card, 1));
};
SCENES.image.bare = true;

SCENES.split = function (d, el) {
  const words = h('div', 'words');
  if (d.text.length) words.append(txt('p', 'lede', d.text.join(' '), 22));
  d.items.forEach((it, i) => {
    const row = h('div', 'li ' + tclass(tone(it, 'accent')), iconOf(it) ? icon(iconOf(it)) : h('i'));
    const t = h('div', 't', txt('div', 'label', it.text, 24, 'splabel'));
    if (it.detail) t.append(txt('div', 'detail', it.detail, 18, 'spdetail'));
    row.append(t);
    words.append(reveal(row, i));
  });
  const shown = d.images[0] ? h('div', 'shown media', picture(d.images[0])) : h('div', 'shown drawn ' + tclass(d.opts.tone), art(d.opts.art, d.opts.tone));
  el.append(h('div', 'split', words, reveal(shown, 1)));
};

SCENES.code = function (d, el) {
  const code = d.code[0];
  const lit = new Set();
  String(d.opts.lines || '').split(',').forEach(part => {
    const [a, b] = part.split('-').map(Number);
    for (let i = a; a && i <= (b || a); i++) lit.add(i);
  });
  const panel = codePanel(code, 'code', lit.size ? lit : null);
  const n = code.text.split('\n').length;
  panel.classList.add(n <= 7 ? 'few' : n <= 10 ? 'some' : 'many');
  el.append(reveal(panel, 0));
};

SCENES.end = function (d, el) {
  const lead = h('div', 'lead');
  if (d.opts.tag) lead.append(txt('div', 'tag', d.opts.tag));
  lead.append(txt('h2', '', d.title, 40));
  if (d.text.length) lead.append(txt('p', 'sub', d.text.join(' '), 20));
  if (d.items.length) {
    const list = h('div', 'contacts');
    d.items.forEach((it, i) => {
      const row = h('div', 'contact ' + tclass(tone(it, 'accent')), iconOf(it) ? icon(iconOf(it)) : h('i'));
      const words = h('div', 't', txt('div', 'label', it.text, 24, 'enlabel'));
      if (it.detail) words.append(txt('div', 'detail', it.detail, 18, 'endetail'));
      row.append(words);
      list.append(reveal(row, i));
    });
    lead.append(list);
  }
  el.append(lead);
  if (d.opts.qr) {
    let shown = d.opts.qr.replace(/^https?:\/\//, '').replace(/\/$/, '');
    if (shown.length > 34) shown = shown.slice(0, 31) + '...';
    el.append(reveal(h('figure', 'qrbox', qrSvg(d.opts.qr), txt('figcaption', '', shown, 18)), d.items.length));
  }
};
SCENES.end.bare = true;

/* ---------------- custom: the only place where deck text becomes markup */
let customs = 0;
function scopeCss(css, scope) {
  const sheet = new CSSStyleSheet();
  sheet.replaceSync(css);
  const names = [];
  const collect = rules => [...rules].forEach(r => {
    if (r instanceof CSSKeyframesRule) names.push(r.name);
    else if (r.cssRules) collect(r.cssRules);
  });
  collect(sheet.cssRules);
  const tag = scope.replace(/\W+/g, '');
  const renamed = text => names.reduce((t, n) => t.replace(/(animation(?:-name)?\s*:[^;}]*)/g,
    decl => decl.replace(new RegExp('(^|[\\s:,])' + n.replace(/[^\w-]/g, '\\$&') + '(?![\\w-])', 'g'), '$1' + tag + '-' + n)), text);
  const split = sel => {
    const out = [];
    let depth = 0, at = 0, quote = '';
    for (let i = 0; i < sel.length; i++) {
      const c = sel[i];
      if (c === '\\') i++;
      else if (quote) { if (c === quote) quote = ''; }
      else if (c === '"' || c === "'") quote = c;
      else if (c === '(' || c === '[') depth++;
      else if (c === ')' || c === ']') depth--;
      else if (c === ',' && !depth) { out.push(sel.slice(at, i)); at = i + 1; }
    }
    return out.concat(sel.slice(at)).map(x => x.trim());
  };
  const prefix = one => /^(:root|html|body)(?![\w-])/.test(one)
    ? one.replace(/^((:root|html|body)(?![\w-])\s*)+/, scope + ' ').trim() : scope + ' ' + one;
  /* style rules, @media, @supports and @keyframes; everything else could reach the deck and is dropped */
  const walk = rules => [...rules].map(r => {
    if (r instanceof CSSStyleRule) {
      const body = r.cssText.slice(r.cssText.indexOf('{', r.selectorText.length));
      return split(r.selectorText).map(prefix).join(',') + renamed(body);
    }
    if (r instanceof CSSKeyframesRule) return r.cssText.replace(/^@keyframes\s+[^\s{]+/, '@keyframes ' + tag + '-' + r.name);
    if (r instanceof CSSMediaRule) return '@media ' + r.conditionText + '{' + walk(r.cssRules) + '}';
    if (r instanceof CSSSupportsRule) return '@supports ' + r.conditionText + '{' + walk(r.cssRules) + '}';
    return '';
  }).join('\n');
  return walk(sheet.cssRules);
}
function safeMarkup(source, scope) {
  const tpl = document.createElement('template');   // inert: nothing in it runs or loads
  tpl.innerHTML = source;
  tpl.content.querySelectorAll('script,iframe,frame,object,embed,link,meta,base,template,noscript,portal').forEach(e => e.remove());
  tpl.content.querySelectorAll('*').forEach(e => {
    if (/^(animate|set)$/i.test(e.localName) && /href|^on/i.test(e.getAttribute('attributeName') || '')) return e.remove();
    [...e.attributes].forEach(a => {
      const value = a.value.replace(/[\u0000-\u0020]+/g, '').toLowerCase();
      if (/^on/i.test(a.localName) || a.localName === 'srcdoc' || /^(javascript|vbscript|data:text\/html)/.test(value))
        e.removeAttributeNode(a);
    });
  });
  tpl.content.querySelectorAll('style').forEach(st => { st.textContent = scopeCss(st.textContent, scope); });
  return tpl.content;
}
SCENES.custom = function (d, el) {
  const id = String(++customs), box = h('div', 'drawing');
  box.dataset.custom = id;
  box.append(safeMarkup(d.code[0].text, '[data-custom="' + id + '"]'));
  el.append(reveal(h('div', 'custom', box), 0));
};

/* ---------------------------------------------------------------- building the slides */

const deck = document.getElementById('deck');
const cells = [], slides = [], afters = [];

DATA.slides.forEach((d, i) => {
  const slide = h('section', 'slide k-' + d.kind);
  slide.dataset.line = d.line;
  slide.setAttribute('aria-label', `${i + 1}. ${plain(d.title)}`);
  const inner = h('div', 'in'), bodyEl = h('div', 'body');
  const scene = SCENES[d.kind];
  if (!scene.bare) {
    const head = h('header', 'head');
    if (d.opts.tag) head.append(txt('div', 'tag', d.opts.tag));
    head.append(txt('h2', '', d.title, 30));
    inner.append(head);
  }
  const foot = h('footer', 'foot');
  if (d.opts.source) foot.append(md(h('div', 'source src'), 'Source: ' + d.opts.source.replace(/^source:\s*/i, '')));
  const who = h('div', 'who src');
  if (META.footer) who.append(md(h('span'), META.footer));
  if (DATA.logo) { const g = h('img'); g.src = DATA.logo; g.alt = 'logo'; who.append(g); }
  who.append(h('span', '', String(i + 1)));
  foot.append(who);
  inner.append(bodyEl, foot);
  slide.append(inner);
  const frame = h('div', 'frame', slide), cell = h('div', 'cell', frame);
  if (d.notes) {
    const det = h('details', 'note', h('summary', '', W.notes), d.notes);
    cell.append(det);
  }
  deck.append(cell);
  cells.push(cell); slides.push(slide);
});

/* ---------------------------------------------------------------- fit */

const size = el => parseFloat(getComputedStyle(el).fontSize);
function shrink(el, by) {
  const now = size(el), min = +el.dataset.fit;
  if (now <= min + .01) return false;
  el.style.fontSize = Math.max(min, now - by) + 'px';
  return true;
}
const wide = el => el.clientWidth > 0 && el.scrollWidth > el.clientWidth + 1;
function spills(box) {
  const b = box.getBoundingClientRect();
  for (const e of box.querySelectorAll('*')) {
    if (e.ownerSVGElement || e.classList.contains('wires') || e.closest('.node,.person,.netname,.hubnode,.art svg')) continue;
    const r = e.getBoundingClientRect();
    if (!r.width || !r.height) continue;
    if (r.bottom > b.bottom + 1 || r.top < b.top - 1 || r.right > b.right + 1 || r.left < b.left - 1) return true;
  }
  return false;
}
function fit(slide) {
  const all = [...slide.querySelectorAll('[data-fit]')];
  all.forEach(el => { el.dataset.start = size(el); });
  const narrow = el => {
    while (wide(el) && shrink(el, 1));
    if (wide(el)) el.classList.add('brk');
  };
  all.forEach(narrow);
  /* a title takes two lines at most (three on the big title and statement slides) */
  slide.querySelectorAll('h1,h2').forEach(t => {
    const lines = t.tagName === 'H1' ? 3 : 2;
    while (t.offsetHeight > parseFloat(getComputedStyle(t).lineHeight) * lines + 4 && shrink(t, 1));
  });
  const area = slide.querySelector('.body');
  const rest = all.filter(el => area.contains(el));
  while (spills(area)) {
    const big = rest.filter(el => size(el) > +el.dataset.fit + .01);
    if (!big.length) break;
    /* the biggest text gives way first */
    const top = Math.max(...big.map(size));
    big.filter(el => size(el) >= top * .8).forEach(el => shrink(el, 1));
  }
  const groups = {};
  all.forEach(el => { if (el.dataset.group) (groups[el.dataset.group] = groups[el.dataset.group] || []).push(el); });
  Object.values(groups).forEach(g => { const low = Math.min(...g.map(size)); g.forEach(el => { if (size(el) > low) el.style.fontSize = low + 'px'; }); });
}

/* ---------------------------------------------------------------- check (answers in text) */

const canvas = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
canvas.canvas.width = canvas.canvas.height = 1;
const colours = {};
function rgba(css) {
  if (!colours[css]) {
    canvas.clearRect(0, 0, 1, 1); canvas.fillStyle = '#000'; canvas.fillStyle = css; canvas.fillRect(0, 0, 1, 1);
    const p = canvas.getImageData(0, 0, 1, 1).data;
    colours[css] = [p[0], p[1], p[2], p[3] / 255];
  }
  return colours[css];
}
const over = (top, under) => [0, 1, 2].map(i => top[i] * top[3] + under[i] * (1 - top[3]));
function backdrop(el, slide) {
  const stack = [];
  for (let e = el; e && e !== slide; e = e.parentElement) stack.push(rgba(getComputedStyle(e).backgroundColor));
  return stack.reverse().reduce((acc, c) => over(c, acc), rgba(getComputedStyle(slide).backgroundColor).slice(0, 3));
}
function lum(c) {
  const f = v => { v /= 255; return v <= .04045 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); };
  return .2126 * f(c[0]) + .7152 * f(c[1]) + .0722 * f(c[2]);
}
const ratioOf = (a, b) => (Math.max(lum(a), lum(b)) + .05) / (Math.min(lum(a), lum(b)) + .05);
const short = t => { t = t.replace(/\s+/g, ' ').trim(); return '"' + (t.length > 36 ? t.slice(0, 34) + '...' : t) + '"'; };

function texts(slide) {
  const out = [], walk = document.createTreeWalker(slide, NodeFilter.SHOW_TEXT);
  let node;
  while ((node = walk.nextNode())) {
    const el = node.parentElement;
    if (!node.textContent.trim() || getComputedStyle(el).visibility === 'collapse') continue;
    const range = document.createRange(); range.selectNodeContents(node);
    const rects = [...range.getClientRects()].filter(r => r.width > 1 && r.height > 1);
    if (rects.length) out.push({el, node, rects, text: node.textContent});
  }
  return out;
}

function check(opts) {
  const only = opts && opts.contrast, out = [], theme = root.dataset.theme || 'light';
  slides.forEach((slide, i) => {
    const say = (msg, key) => {
      if (!out.some(p => p.n === i + 1 && p.key === key)) out.push({n: i + 1, line: +slide.dataset.line, msg, key});
    };
    const S = slide.getBoundingClientRect(), k = S.width / 1280, items = texts(slide);
    const area = slide.querySelector('.body').getBoundingClientRect();
    for (const t of items) {
      const cs = getComputedStyle(t.el);
      const art = t.el instanceof SVGElement && t.el.closest('.custom') && t.el.getScreenCTM && t.el.getScreenCTM();
      const c = rgba(art ? cs.fill : cs.color), bg = backdrop(t.el, slide), ratio = ratioOf(over(c, bg), bg);
      if (ratio < 4.45) say(`${short(t.text)} has contrast ${ratio.toFixed(1)} to 1 in the ${theme} theme, use a darker or lighter accent`, 'contrast' + theme + t.text);
      if (only) continue;
      const src = t.el.closest('.src'), px = parseFloat(cs.fontSize) * (art ? Math.hypot(art.a, art.b) / k : 1);
      if (px < (src ? 16 : 18) - .01) say(`${short(t.text)} is ${Math.round(px)} px, the smallest readable size is ${src ? 16 : 18}`, 'small' + t.text);
      const box = t.el.getBoundingClientRect(), clipped = src && cs.textOverflow === 'ellipsis';
      for (const r of t.rects) {
        if (r.left < S.left - 1 || r.right > S.right + 1 || r.top < S.top - 1 || r.bottom > S.bottom + 1)
          say(`${short(t.text)} runs off the slide, shorten it`, 'out' + t.text);
        else if (!clipped && (r.left < box.left - 3 * k || r.right > box.right + 3 * k))
          say(`${short(t.text)} leaves its box, shorten it`, 'out' + t.text);
        else if (slide.querySelector('.body').contains(t.el) && (r.bottom > area.bottom + 3 * k || r.top < area.top - 3 * k))
          say(`${short(t.text)} does not fit the slide, cut items or words`, 'out' + t.text);
      }
      const source = slide.querySelector('.source');
      if (src && t.el.classList.contains('source') && source.scrollWidth > source.clientWidth + 1) say('the source line is cut off, shorten it', 'srccut');
    }
    if (only) return;
    for (let a = 0; a < items.length; a++) for (let b = a + 1; b < items.length; b++) {
      const A = items[a], B = items[b];
      if (A.el === B.el || A.el.contains(B.el) || B.el.contains(A.el)) continue;
      const hit = A.rects.some(p => B.rects.some(q => {
        const x = Math.min(p.right, q.right) - Math.max(p.left, q.left);
        const y = Math.min(p.bottom - p.height * .2, q.bottom - q.height * .2) - Math.max(p.top + p.height * .2, q.top + q.height * .2);
        return x > 3 * k && y > 2 * k;
      }));
      if (hit) say(`${short(A.text)} is on top of ${short(B.text)}, shorten one`, 'hit' + A.text + B.text);
    }
    slide.querySelectorAll('[data-fit]').forEach(el => {
      const now = size(el), start = +el.dataset.start;
      if (!el.textContent.trim()) return;
      if (el.classList.contains('brk') || (start && now < start * .74))
        say(`${short(el.textContent)} shrank to ${Math.round(now)} px, shorten it`, 'out' + el.textContent);
    });
    slide.querySelectorAll('.media img').forEach(img => {
      const r = img.getBoundingClientRect();
      if (img.naturalWidth && img.naturalWidth < 1000 && r.width / k > 600)
        say(`the picture is ${img.naturalWidth} px wide and shown large, use one of 1000 px or more`, 'pix');
    });
  });
  return out.map(({n, line, msg}) => ({n, line, msg}));
}

/* ---------------------------------------------------------------- the show */

const Q = new URLSearchParams(location.search);
const bar = document.getElementById('bar'), notesBox = document.getElementById('notes'), stage = document.getElementById('stage');
const listeners = [];
let cur = 0, typed = '', ready = false;
const PHONE = matchMedia('(max-width:700px) and (orientation:portrait)');
const has = c => body.classList.contains(c);

function scale() {
  if (has('show')) {
    deck.style.transform = `translate(-50%,-50%) scale(${Math.min(innerWidth / 1280, innerHeight / 720)})`;
    return;
  }
  deck.style.transform = '';
  if (has('grid') || has('scroll')) {
    const cols = has('scroll') ? 1 : +Q.get('cols') || (innerWidth > 1000 ? 3 : innerWidth > 640 ? 2 : 1);
    const gap = has('scroll') ? 24 : 48 + 20 * (cols - 1);
    const w = Math.floor(Math.min(has('scroll') ? 1280 : 560, (body.clientWidth - gap) / cols));
    deck.style.setProperty('--cols', cols);
    deck.style.setProperty('--w', w + 'px');
    deck.style.setProperty('--s', w / 1280);
  }
}
function mode(name) {
  ['show', 'grid', 'scroll', 'print'].forEach(m => body.classList.toggle(m, m === name));
  scale();
  if (name === 'grid' && !has('still')) cells[cur].scrollIntoView({block: 'nearest'});
  if (name === 'scroll') cells[cur].scrollIntoView();
  if (name === 'show') scrollTo(0, 0);
}
const home = () => Q.has('print') ? 'print' : PHONE.matches ? 'scroll' : 'show';

function go(i) {
  cur = Math.max(0, Math.min(slides.length - 1, i | 0));
  cells.forEach((c, k) => {
    c.classList.toggle('on', k === cur);
    slides[k].classList.toggle('on', k === cur);
    if (k !== cur) c.querySelectorAll('video').forEach(v => v.pause());
  });
  bar.style.transform = `scaleX(${(cur + 1) / slides.length})`;
  notesBox.textContent = DATA.slides[cur].notes || 'No notes on this slide.';
  if (location.hash !== '#' + (cur + 1)) history.replaceState(null, '', '#' + (cur + 1));
  listeners.forEach(f => f(cur));
}
const step = by => { if (has('scroll')) { go(cur + by); cells[cur].scrollIntoView(); } else { if (has('grid')) mode(home()); go(cur + by); } };

addEventListener('keydown', e => {
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.target.closest && e.target.closest('input,textarea,[contenteditable]')) return;
  const k = e.key;
  if (e.target.tagName === 'VIDEO' && k === ' ') return;
  if (/^\d$/.test(k)) { typed = (typed + k).slice(-3); return; }
  if (k === 'Enter' && typed) { if (has('grid')) mode(home()); go(+typed - 1); if (has('scroll')) cells[cur].scrollIntoView(); }
  else if (k === 'b' || k === 'B' || k === '.') { e.preventDefault(); body.classList.toggle('black'); }
  else if (has('black')) body.classList.remove('black');
  else if (k === 'ArrowRight' || k === 'ArrowDown' && has('show') || k === ' ' || k === 'PageDown') { e.preventDefault(); step(RTL && k === 'ArrowRight' ? -1 : 1); }
  else if (k === 'ArrowLeft' || k === 'ArrowUp' && has('show') || k === 'PageUp') { e.preventDefault(); step(RTL && k === 'ArrowLeft' ? 1 : -1); }
  else if (k === 'Enter' && has('grid')) mode(home());
  else if (k === 'Escape') mode(has('grid') ? home() : 'grid');
  else if (k === 'f' || k === 'F') { document.fullscreenElement ? document.exitFullscreen() : root.requestFullscreen && root.requestFullscreen(); }
  else if (k === 't' || k === 'T') root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
  else if (k === 'n' || k === 'N') body.classList.toggle('noting');
  else if (k === 'Home') { e.preventDefault(); go(0); }
  else if (k === 'End') { e.preventDefault(); go(slides.length - 1); }
  typed = '';
});
cells.forEach((c, k) => c.addEventListener('click', () => { if (has('grid')) { mode(home()); go(k); if (has('scroll')) c.scrollIntoView(); } }));
/* click or tap on the right or left third, and swipe */
let touch = null, swiped = false;
stage.addEventListener('click', e => {
  if (!has('show') || swiped || e.target.closest('a,button,video,summary,[data-comments-ui]') || String(getSelection())) return;
  if (has('black')) return body.classList.remove('black');
  const x = e.clientX / innerWidth;
  if (x > 2 / 3) step(RTL ? -1 : 1); else if (x < 1 / 3) step(RTL ? 1 : -1);
});
stage.addEventListener('touchstart', e => { touch = e.touches.length === 1 ? [e.touches[0].clientX, e.touches[0].clientY] : null; swiped = false; }, {passive: true});
stage.addEventListener('touchend', e => {
  if (!touch || !has('show')) return;
  const dx = e.changedTouches[0].clientX - touch[0], dy = e.changedTouches[0].clientY - touch[1];
  if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 1.4) { swiped = true; step((dx < 0) === !RTL ? 1 : -1); }
});
addEventListener('resize', scale);
addEventListener('hashchange', () => { const n = parseInt(location.hash.slice(1), 10); if (n && n - 1 !== cur) go(n - 1); });
PHONE.addEventListener('change', () => { if (ready && !has('grid')) mode(home()); });
/* in the phone page, the slide in view is the current one */
addEventListener('scroll', () => {
  if (!has('scroll')) return;
  const mid = innerHeight / 3;
  const k = cells.findIndex(c => c.getBoundingClientRect().bottom > mid);
  if (k >= 0 && k !== cur) go(k);
}, {passive: true});

window.ArtifactComments = {
  state: () => ({slide: cur + 1}),
  restore: s => go(((s && s.slide) || parseInt(s, 10) || 1) - 1),
  isCurrent: s => s && s.slide != null ? s.slide === cur + 1 : undefined,
  label: s => W.slide + ' ' + ((s && s.slide) || '?'),
  search: test => { const was = cur; for (let k = 0; k < slides.length; k++) { go(k); if (test()) return true; } go(was); return false; }
};

/* ---------------------------------------------------------------- start */

const want = Q.get('theme') || META.theme || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
root.dataset.theme = want === 'dark' ? 'dark' : 'light';
if (Q.has('still') || Q.has('print')) body.classList.add('still');

async function start() {
  body.classList.add('laying');
  const pending = [];
  DATA.slides.forEach((d, i) => {
    afters[i] = SCENES[d.kind](d, slides[i].querySelector('.body')) || {};
    if (typeof afters[i] === 'function') afters[i] = {after: afters[i]};
    if (d.opts.reveal !== 'yes') slides[i].querySelectorAll('.rv').forEach(e => e.classList.remove('rv'));
  });
  await Promise.all([...document.querySelectorAll('img')].map(i => i.decode().catch(() => {})));
  await Promise.all([...document.querySelectorAll('video')].map(v => new Promise(done => {
    if (v.readyState >= 1) return done();
    v.addEventListener('loadedmetadata', done, {once: true}); v.addEventListener('error', done, {once: true}); setTimeout(done, 1500);
  })));
  if (document.fonts) await document.fonts.ready;
  slides.forEach((slide, i) => {
    if (afters[i].before) afters[i].before();
    fit(slide);
    if (afters[i].after) afters[i].after();
  });
  body.classList.remove('laying');
  const n = parseInt(location.hash.slice(1), 10);
  mode(Q.has('grid') ? 'grid' : home());
  go((n || 1) - 1);
  if (Q.has('grid') || has('scroll')) scale();
  ready = true;
  requestAnimationFrame(() => body.classList.add('live'));
  const auto = parseFloat(Q.get('auto'));
  if (auto > 0) setInterval(() => go((cur + 1) % slides.length), auto * 1000);
  return true;
}

window.DECK = {
  data: DATA, slides, cells, go, mode, check, qr: qrMatrix,
  get cur() { return cur; },
  onchange: f => listeners.push(f)
};
window.DECK.ready = start();
})();

/* ======== presenter window (key P): begin ======== */
(function () {
'use strict';
const D = window.DECK, body = document.body, root = document.documentElement;
const isPresenter = new URLSearchParams(location.search).has('presenter');
const id = D.slides.length + '|' + D.data.slides.map(s => s.title).join('|');
const send = (to, msg) => { if (to && !to.closed) to.postMessage(Object.assign({dv: 1, id}, msg), '*'); };
const make = (cls, parent, text) => {
  const e = document.createElement('div'); e.className = cls;
  if (text) e.textContent = text;
  parent.append(e); return e;
};
/* The window's own words, after `lang:`. Other languages get English. */
const PW = /^id\b/i.test(D.data.meta.lang || '') ? {
  blocked: 'Browser memblokir jendela presenter. Izinkan pop-up untuk halaman ini, lalu tekan P lagi.',
  title: 'Presenter: ', reset: 'Ulang waktu', where: 'Slide {n} dari {t}', next: 'Berikutnya', last: 'Ini slide terakhir',
  nonotes: 'Slide ini tidak punya catatan.'
} : {
  blocked: 'The browser blocked the presenter window. Allow pop-ups for this page and press P again.',
  title: 'Presenter: ', reset: 'Reset timer', where: 'Slide {n} of {t}', next: 'Next', last: 'This is the last slide',
  nonotes: 'No notes on this slide.'
};
const onMessage = f => addEventListener('message', e => { if (e.data && e.data.dv === 1 && e.data.id === id) f(e.data, e.source); });
let remote = false;                                   // true while we follow the other window
const follow = n => { if (n !== D.cur) { remote = true; D.go(n); remote = false; } };

function audience() {
  let other = null, timer = 0, toast = null;
  const tell = () => send(other, {say: 'state', cur: D.cur, theme: root.dataset.theme, black: body.classList.contains('black')});
  function open() {
    const url = location.href.split(/[?#]/)[0] + '?presenter&still#' + (D.cur + 1);
    if (other && !other.closed) return other.focus();
    const win = window.open(url, 'dv-presenter-' + location.pathname, 'width=1100,height=700');
    if (win) { other = win; return; }
    if (!toast) { toast = make('dv-toast', body, PW.blocked); toast.setAttribute('role', 'alert'); }
    clearTimeout(timer);
    timer = setTimeout(() => { toast.remove(); toast = null; }, 3000);
  }
  addEventListener('keydown', e => {
    if ((e.key === 'p' || e.key === 'P') && !e.ctrlKey && !e.metaKey && !e.altKey &&
        !(e.target.closest && e.target.closest('input,textarea,[contenteditable]'))) { e.preventDefault(); open(); }
    else setTimeout(tell, 0);                         // theme and black screen
  });
  onMessage((m, source) => {
    other = source;
    if (m.say === 'go') follow(m.cur);
    if (m.say === 'black') body.classList.toggle('black');
    tell();
  });
  D.onchange(() => { if (!remote) tell(); });
}

function presenter() {
  const main = window.opener, slides = D.data.slides, total = slides.length;
  const planned = slides.map(s => Math.max(0, parseFloat(s.opts.time) || 0));
  const sum = planned.reduce((a, b) => a + b, 0), untimed = planned.filter(t => !t).length;
  const rest = Math.max(0, (parseFloat(D.data.meta.minutes) || 0) * 60 - sum);
  const each = planned.map(t => t || (untimed ? rest / untimed : 0));
  const allowed = D.data.meta.minutes ? parseFloat(D.data.meta.minutes) * 60 : sum;
  const clockText = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
  const store = 'dv-start-' + location.pathname;
  let started = 0;
  try { started = +sessionStorage.getItem(store) || 0; } catch (e) {}
  const keep = t => { started = t; try { sessionStorage.setItem(store, t); } catch (e) {} };

  ['show', 'grid', 'scroll', 'print', 'noting', 'black'].forEach(c => body.classList.remove(c));
  body.classList.add('presenter', 'still');
  document.getElementById('deck').style.transform = '';          // left over from the show
  document.title = PW.title + document.title;
  const panel = make('dvp', body), nowBox = make('dvp-now', panel), side = make('dvp-side', panel);
  const row = make('dvp-row', side), elapsed = make('dvp-elapsed', row), clock = make('dvp-clock', row);
  const where = make('dvp-where', side), nextBox = make('dvp-next', side), label = make('dvp-label', side);
  const reset = document.createElement('button');
  reset.textContent = PW.reset; side.append(reset);
  const notes = make('dvp-notes', panel);
  reset.onclick = () => { keep(0); tick(); reset.blur(); };

  function place(cell, box) {
    const r = box.getBoundingClientRect(), s = Math.min(r.width / 1280, r.height / 720);
    Object.assign(cell.style, {left: r.left + 'px', top: r.top + 'px', width: 1280 * s + 'px', height: 720 * s + 'px'});
    cell.style.setProperty('--s', s);
  }
  function draw() {
    const next = D.cells[D.cur + 1];
    D.cells.forEach(c => c.classList.toggle('dv-next', c === next));
    where.textContent = PW.where.replace('{n}', D.cur + 1).replace('{t}', total);
    label.textContent = next ? PW.next : PW.last;
    notes.textContent = slides[D.cur].notes || PW.nonotes;
    notes.scrollTop = 0;
    tick();
    place(D.cells[D.cur], nowBox);                    // after the texts, which move the boxes
    if (next) place(next, nextBox);
  }
  function tick() {
    const spent = started ? (Date.now() - started) / 1000 : 0;
    const due = each.slice(0, D.cur + 1).reduce((a, b) => a + b, 0);
    elapsed.textContent = clockText(spent) + (allowed ? ' / ' + clockText(allowed) : '');
    elapsed.classList.toggle('late', !!due && spent > due + .5);
    clock.textContent = new Date().toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'});
  }
  onMessage((m, source) => {
    if (source !== main || m.say !== 'state') return;
    follow(m.cur);
    root.dataset.theme = m.theme;
    body.classList.toggle('dv-dark', m.black);
  });
  D.onchange(() => {
    if (!started) keep(Date.now());                   // the timer starts with the first move
    if (!remote) send(main, {say: 'go', cur: D.cur});
    draw();
  });
  addEventListener('keydown', e => {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const k = e.key;
    if (k === 'b' || k === 'B' || k === '.') send(main, {say: 'black'});
    else if (['ArrowDown', 'ArrowUp'].includes(k)) D.go(D.cur + (k === 'ArrowDown' ? 1 : -1));
    else if (!['Escape', 'f', 'F', 'n', 'N', 't', 'T'].includes(k)) return;   // the deck handles the rest
    e.preventDefault(); e.stopImmediatePropagation();
  }, true);
  addEventListener('resize', draw);
  matchMedia('(max-width:700px) and (orientation:portrait)').addEventListener('change', () => {
    body.classList.remove('show', 'scroll'); draw();
  });
  setInterval(tick, 500);
  setInterval(() => send(main, {say: 'hello'}), 700);  // finds the deck again after it was reloaded
  send(main, {say: 'hello'});
  draw();
}

D.ready.then(isPresenter ? presenter : audience);
})();
/* ======== presenter window: end ======== */
