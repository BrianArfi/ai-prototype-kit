/* ai-prototype-kit: the engine of a clickable mockup. No library, no network. */
(function () {
  'use strict';
  var doc = document, $ = function (s, el) { return (el || doc).querySelector(s); };
  var $$ = function (s, el) { return Array.prototype.slice.call((el || doc).querySelectorAll(s)); };
  var data = JSON.parse($('#kit-data').textContent), ids = data.screens.map(function (s) { return s.id; });
  var app = $('#app'), device = $('#device'), initial = app.innerHTML;
  var SIZES = { phone: [390, 844], tablet: [834, 1112], desktop: [1200, 760], kiosk: [720, 1280] };
  var cur = ids[0], over = '', vars = {}, stack = [], timers = [], checking = false, toastTimer = 0;
  var errors = [];
  window.addEventListener('error', function (e) { errors.push(String(e.message)); });

  var screenEl = function (id) { return $('.screen[data-id="' + id + '"]', app); };
  var overEl = function (id) { return $('.overlay[data-id="' + id + '"]', app); };
  var activeRoot = function () { return (over && overEl(over)) || screenEl(cur); };

  function holds(expr) {
    return expr.split(',').every(function (p) {
      p = p.trim();
      var m = p.match(/^([\w-]+)(!?=)(.*)$/);
      if (m) return (String(vars[m[1]] || '') === m[3]) === (m[2] === '=');
      if (p.charAt(0) === '!') return !vars[p.slice(1)];
      return !!vars[p];
    });
  }

  function apply() {
    $$('[data-when]', app).forEach(function (el) { el.hidden = !checking && !holds(el.getAttribute('data-when')); });
    $$('[data-done]', app).forEach(function (el) { el.classList.toggle('done', holds(el.getAttribute('data-done'))); });
    $$('[data-count]', app).forEach(function (el) {
      var keys = el.getAttribute('data-count').split(',');
      var n = keys.filter(function (k) { return !!vars[k]; }).length;
      $('.prog-head b', el).textContent = n + ' of ' + keys.length;
      $('.track i', el).style.width = (100 * n / keys.length) + '%';
      el.classList.toggle('full', n === keys.length);
    });
    $$('.c-tabs', app).forEach(function (bar) {
      var on = $('.tabbtn.on', bar), name = on && on.getAttribute('data-tabname');
      $$('[data-tab]', bar.closest('.screen, .overlay')).forEach(function (el) {
        el.classList.toggle('tab-off', !checking && el.getAttribute('data-tab') !== name);
      });
    });
  }

  function fit() {
    var kind = screenEl(cur).getAttribute('data-device');
    var full = !checking && kind === 'phone' && window.innerWidth <= 600;
    device.className = 'device ' + kind + (full ? ' full' : '');
    doc.body.classList.toggle('phone-full', full);
    var s = SIZES[kind] || SIZES.phone;
    var k = full || checking ? 1 : Math.min(1, (window.innerWidth - 48) / (s[0] + 20), (window.innerHeight - 96) / (s[1] + 20));
    device.style.setProperty('--scale', Math.max(0.2, k));
  }

  function render() {
    $$('.screen', app).forEach(function (el) { el.classList.toggle('on', el.getAttribute('data-id') === cur); });
    $$('.overlay', app).forEach(function (el) { el.classList.toggle('on', el.getAttribute('data-id') === over); });
    fit();
    apply();
    var i = ids.indexOf(cur);
    $('#where').textContent = (i + 1) + ' / ' + ids.length + '  ' + data.screens[i].name;
    $('#notes').textContent = data.screens[i].notes || 'No notes on this screen.';
    if (!checking) {
      try { history.replaceState(null, '', '#' + cur); } catch (e) { /* a sandboxed viewer */ }
    }
    doc.dispatchEvent(new CustomEvent('kit:show', { detail: { screen: cur, overlay: over } }));
  }

  function stopTimers() {
    timers.forEach(clearInterval);
    timers = [];
    $$('.c-voice.rec', app).forEach(function (v) { v.classList.remove('rec'); });
  }

  function show(id, push) {
    if (ids.indexOf(id) < 0) return;
    if (push !== false && id !== cur) stack.push(cur);
    cur = id;
    over = '';
    stopTimers();
    render();
    $('.body', screenEl(cur)).scrollTop = 0;
  }

  function toast(text) {
    var t = $('#toast');
    t.textContent = text;
    t.classList.add('on');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.classList.remove('on'); }, 2400);
  }

  function back() {
    if (over) { over = ''; render(); return; }
    var i = ids.indexOf(cur);
    show(stack.length ? stack.pop() : ids[Math.max(0, i - 1)], false);
  }

  function follow(el) {
    var kind = el.getAttribute('data-go'), to = el.getAttribute('data-to'), set = el.getAttribute('data-set');
    if (set) {
      var pairs = JSON.parse(set), off = el.getAttribute('aria-checked') === 'false' && el.getAttribute('role') !== 'radio';
      Object.keys(pairs).forEach(function (k) { if (off) delete vars[k]; else vars[k] = pairs[k]; });
      if (off) { apply(); return; }
    }
    if (kind === 'screen') show(to);
    else if (kind === 'back') back();
    else if (kind === 'next') show(ids[Math.min(ids.length - 1, ids.indexOf(cur) + 1)]);
    else if (kind === 'sheet' || kind === 'dialog') { over = to; render(); }
    else if (kind === 'toast') { over = ''; render(); toast(to); }
    else apply();
  }

  function voice(btn) {
    var box = btn.closest('.c-voice'), time = $('.time', box), max = +box.getAttribute('data-max');
    if (box.classList.contains('rec')) {
      stopTimers();
      if (btn.hasAttribute('data-go')) follow(btn);
      return;
    }
    var start = Date.now();
    box.classList.add('rec');
    time.textContent = '0:00';
    timers.push(setInterval(function () {
      var s = Math.min(max, Math.floor((Date.now() - start) / 1000));
      time.textContent = Math.floor(s / 60) + ':' + ('0' + (s % 60)).slice(-2);
      if (s >= max) voice(btn);
    }, 250));
  }

  /* ---------- controls a person sets. The value lives in the page, so it stays across screens. */
  var round = function (v) { return Math.round(v * 10000) / 10000; };

  /* A target that runs when the control is complete. */
  function done(box) {
    var go = $('.next-go', box);
    if (go) follow(go);
  }

  function step(box, dir) {
    var out = $('output', box), min = +box.getAttribute('data-min'), max = +box.getAttribute('data-max');
    var v = Math.max(min, Math.min(max, round(+out.textContent + dir * +box.getAttribute('data-inc'))));
    out.textContent = v;
    $$('[data-step]', box).forEach(function (b) { b.disabled = v === (+b.getAttribute('data-step') < 0 ? min : max); });
  }

  function rate(box, n) {
    $$('[data-star]', box).forEach(function (b) {
      var i = +b.getAttribute('data-star');
      b.classList.toggle('on', i <= n);
      b.setAttribute('aria-checked', i === n);
      b.tabIndex = i === n ? 0 : -1;
    });
  }

  function pickDay(btn) {
    var box = btn.closest('.c-calendar'), days = $$('[data-day]', box), n = +btn.getAttribute('data-day');
    var range = box.hasAttribute('data-range'), lo = n, hi = n, open = false;
    if (range && box.hasAttribute('data-from') && n > +box.getAttribute('data-from')) lo = +box.getAttribute('data-from');
    else open = range;
    /* a range never runs over a closed day */
    if (days.some(function (b) { var d = +b.getAttribute('data-day'); return b.disabled && d > lo && d < hi; })) {
      lo = n; open = true;
    }
    if (open) box.setAttribute('data-from', n); else box.removeAttribute('data-from');
    days.forEach(function (b) {
      var d = +b.getAttribute('data-day');
      b.classList.toggle('sel', d === lo || d === hi);
      b.classList.toggle('in', d > lo && d < hi);
      b.setAttribute('aria-pressed', d >= lo && d <= hi);
      b.tabIndex = d === n ? 0 : -1;
    });
    $('output', box).textContent = (lo === hi ? lo : lo + ' \u2192 ' + hi) + ' ' + box.getAttribute('data-month');
    if (!open) done(box);
  }

  /* Put the digits of text into the boxes, starting at one of them. */
  function typeCode(input, text) {
    var box = input.closest('.c-code'), all = $$('input', box), at = all.indexOf(input);
    var digits = text.replace(/\D/g, '').split('');
    if (digits.length >= all.length) at = 0;
    if (!digits.length) input.value = '';
    digits.slice(0, all.length - at).forEach(function (d, i) { all[at + i].value = d; });
    var full = all.every(function (x) { return x.value; }), was = box.classList.contains('full');
    box.classList.toggle('full', full);
    if (digits.length) all[Math.min(all.length - 1, at + digits.length)].focus({ preventScroll: true });
    if (full && !was) done(box);
  }

  /* Keys inside a control stay in the control. True when the key is used up. */
  function controlKey(e, t) {
    var box = t.closest && t.closest('.c-slider, .c-stepper, .c-rating, .c-code, .c-calendar');
    if (!box) return false;
    if ((e.key === ' ' || e.key === 'Enter') && t.matches(':focus-visible')) return true;
    var arrow = /^Arrow/.test(e.key), up = e.key === 'ArrowUp', down = e.key === 'ArrowDown';
    var side = e.key === 'ArrowLeft' ? -1 : e.key === 'ArrowRight' ? 1 : 0;
    if (t.matches('input')) {
      if (box.classList.contains('c-code')) {
        var all = $$('input', box), at = all.indexOf(t);
        if (e.key === 'Backspace' && !t.value && at) {
          e.preventDefault();
          all[at - 1].value = ''; all[at - 1].focus(); box.classList.remove('full');
        } else if (side) {
          e.preventDefault();
          if (all[at + side]) all[at + side].focus();
        }
      }
      return true;                       /* the browser moves a slider by itself */
    }
    if (!arrow) return false;
    e.preventDefault();
    var one = side || (up ? 1 : -1);     /* up counts up */
    if (box.classList.contains('c-stepper')) step(box, one);
    else if (box.classList.contains('c-rating')) {
      var stars = $$('[data-star]', box), now = $$('[data-star].on', box).length;
      var n = Math.max(1, Math.min(stars.length, now + one));
      rate(box, n); stars[n - 1].focus();
    } else if (t.hasAttribute('data-day')) {
      var days = $$('[data-day]', box), move = side || (up ? -7 : down ? 7 : 0), i = days.indexOf(t) + move;
      while (days[i] && days[i].disabled) i += move;
      if (days[i]) { t.tabIndex = -1; days[i].tabIndex = 0; days[i].focus(); }
    }
    return true;
  }

  app.addEventListener('paste', function (e) {
    if (!e.target.closest('.c-code')) return;
    e.preventDefault();
    typeCode(e.target, e.clipboardData.getData('text'));
  });

  app.addEventListener('click', function (e) {
    var el = e.target.closest('button, [data-go], input, select, textarea, label, a');
    if (!el || !app.contains(el)) return dead();
    if (el.hasAttribute('data-mic')) return voice(el);
    if (el.hasAttribute('data-step')) return step(el.closest('.c-stepper'), +el.getAttribute('data-step'));
    if (el.hasAttribute('data-day')) return pickDay(el);
    if (el.hasAttribute('data-star')) {
      rate(el.closest('.c-rating'), +el.getAttribute('data-star'));
      return done(el.closest('.c-rating'));
    }
    if (el.hasAttribute('data-switch') || el.hasAttribute('data-check')) {
      el.setAttribute('aria-checked', el.getAttribute('aria-checked') !== 'true');
    } else if (el.hasAttribute('data-radio')) {
      $$('[data-radio]', el.closest('.c-radio')).forEach(function (r) { r.setAttribute('aria-checked', r === el); });
    } else if (el.hasAttribute('data-chip')) {
      var group = el.closest('.c-chips');
      if (group.hasAttribute('data-multi')) el.setAttribute('aria-pressed', el.classList.toggle('on'));
      else $$('.chip', group).forEach(function (c) { c.classList.toggle('on', c === el); c.setAttribute('aria-pressed', c === el); });
    } else if (el.hasAttribute('data-tabname')) {
      $$('.tabbtn', el.parentNode).forEach(function (t) { t.classList.toggle('on', t === el); });
      apply();
    }
    if (el.hasAttribute('data-go')) follow(el);
  });

  app.addEventListener('input', function (e) {
    var t = e.target;
    /* a box that already had a digit keeps the new one; a longer text is an autofill */
    if (t.closest('.c-code')) return typeCode(t, t.value.length === 2 ? t.value.slice(e.data === t.value[0] ? 0 : 1).slice(0, 1) : t.value);
    if (t.type === 'range') {
      var box = t.closest('.c-slider'), unit = box.getAttribute('data-unit');
      t.setAttribute('value', t.value);
      $('output', box).textContent = /^([$€£¥]|Rp)$/.test(unit) ? unit + t.value : t.value + (unit ? ' ' + unit : '');
      return;
    }
    if (!t.classList.contains('filter')) return;
    var q = e.target.value.toLowerCase();
    $$('.rows .row, .c-table tbody tr', e.target.closest('.screen, .overlay')).forEach(function (r) {
      r.classList.toggle('filtered', r.textContent.toLowerCase().indexOf(q) < 0);
    });
  });

  function dead() {
    device.classList.remove('flash');
    void device.offsetWidth;
    device.classList.add('flash');
    setTimeout(function () { device.classList.remove('flash'); }, 700);
  }

  /* Space plays the marked path: tick what is open, record, then the main button, then the next screen. */
  function play() {
    var r = activeRoot();
    var seen = function (sel) { return $$(sel, r).filter(function (el) { return el.offsetParent !== null; })[0]; };
    var code = seen('.c-code:not(.full)');
    if (code) return typeCode($('input', code), '123456'.slice(0, $$('input', code).length));
    var el = seen('[data-check][aria-checked="false"]') || seen('[data-mic]') || seen('.btn.primary[data-go]') ||
      seen('.row[data-go]:not(.done), tr[data-go], .gtile[data-go], .event[data-go], .c-empty [data-go], .pin-label[data-go]');
    if (el) el.click();
    else if (ids.indexOf(cur) < ids.length - 1) show(ids[ids.indexOf(cur) + 1]);
  }

  function restart() {
    stopTimers();
    vars = {}; stack = []; over = ''; cur = ids[0];
    app.innerHTML = initial;
    $('#map').hidden = true;
    render();
    doc.dispatchEvent(new CustomEvent('kit:restart'));
  }

  /* ---------- the map: every screen side by side. The contact sheet is the same view. */
  var SCALE = { phone: 0.62, tablet: 0.4, desktop: 0.34, kiosk: 0.4 };

  function tile(info, n, k, isOver) {
    var base = isOver ? $$('[data-go][data-to="' + info.id + '"]', app).map(function (b) { return b.closest('.screen'); })
      .filter(Boolean)[0] || screenEl(ids[0]) : screenEl(info.id);
    var kind = base.getAttribute('data-device'), size = SIZES[kind], scale = k || SCALE[kind];
    var t = doc.createElement('figure');
    t.className = 'tile';
    t.setAttribute('data-tile', info.id);
    t.innerHTML = '<figcaption><b></b><span></span></figcaption><div class="frame"><div class="device mini ' + kind +
      '"><div class="app"></div></div></div>';
    $('b', t).textContent = String(isOver ? info.kind : n);
    $('span', t).textContent = info.name;
    var frame = $('.frame', t), dev = $('.device', t), inner = $('.app', t);
    frame.style.width = (size[0] + 20) * scale + 'px';
    frame.style.height = (size[1] + 20) * scale + 'px';
    dev.style.setProperty('--scale', scale);
    dev.insertBefore($('.statusbar', device).cloneNode(true), inner);
    var copy = base.cloneNode(true);
    copy.classList.add('on');
    inner.appendChild(copy);
    if (isOver) { var o = overEl(info.id).cloneNode(true); o.classList.add('on'); inner.appendChild(o); }
    return t;
  }

  /* Arrows run in the gutters, never over a screen: out of the frame at the height of the button, through the
     column gap and the row gap, into the next screen from above. A long way carries the words of its button. */
  function arrows(grid) {
    var NS = 'http://www.w3.org/2000/svg', svg = doc.createElementNS(NS, 'svg'), box = grid.getBoundingClientRect();
    var at = {}, order = [], done = {}, sides = {}, lanes = {};
    function add(name, attrs, text) {
      var e = doc.createElementNS(NS, name);
      Object.keys(attrs).forEach(function (k) { e.setAttribute(k, attrs[k]); });
      if (text) e.textContent = text;
      svg.appendChild(e);
    }
    svg.setAttribute('class', 'arrows');
    svg.setAttribute('width', grid.scrollWidth);
    svg.setAttribute('height', grid.scrollHeight);
    svg.innerHTML = '<defs><marker id="tip" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto">' +
      '<path d="M0 0L8 4L0 8z"/></marker></defs>';
    $$('.tile', grid).forEach(function (t) {
      var f = $('.device', t).getBoundingClientRect(), top = t.getBoundingClientRect().top - box.top;
      var a = { left: f.left - box.left, right: f.right - box.left, top: top, el: t };
      a.mid = (a.left + a.right) / 2;
      order.push(at[t.getAttribute('data-tile')] = a);
    });
    $$('.tile', grid).forEach(function (t) {
      var from = t.getAttribute('data-tile'), a = at[from];
      $$('[data-go]', t).forEach(function (el) {
        var go = el.getAttribute('data-go'), to = el.getAttribute('data-to'), r = (el.hidden ? el.parentNode : el).getBoundingClientRect();
        if (go === 'next') to = ids[ids.indexOf(from) + 1];
        if (!/^(screen|sheet|dialog|next)$/.test(go) || !at[to] || to === from || done[from + '>' + to] || el.closest('.nav') || !r.width) return;
        done[from + '>' + to] = 1;
        var b = at[to], y = r.top + r.height / 2 - box.top, row = Math.round(b.top);
        add('circle', { cx: a.right, cy: y, r: 4 });
        if (order.indexOf(b) === order.indexOf(a) + 1 && Math.abs(a.top - b.top) < 4) {
          add('path', { d: 'M' + a.right + ' ' + y + 'H' + (b.left - 3), 'marker-end': 'url(#tip)' });
          return;
        }
        var side = sides[Math.round(a.right)] = (sides[Math.round(a.right)] || 0) + 1, lane = lanes[row] = (lanes[row] || 0) + 1;
        var x = a.right + 8 + (side - 1) % 6 * 8, gap = b.top - 10 - ((lane - 1) % 5 + 1) * 16;
        var end = b.mid + ((lane - 1) % 5 - 2) * 14, h = end > x ? 1 : -1, v = gap > y ? 1 : -1, q = 6;
        add('path', { d: 'M' + a.right + ' ' + y + 'H' + (x - q) + 'Q' + x + ' ' + y + ' ' + x + ' ' + (y + v * q) + 'V' + (gap - v * q) +
          'Q' + x + ' ' + gap + ' ' + (x + h * q) + ' ' + gap + 'H' + (end - h * q) + 'Q' + end + ' ' + gap + ' ' + end + ' ' + (gap + q) +
          'V' + (b.top - 3), 'marker-end': 'url(#tip)' });
        var words = (el.hidden ? el.parentNode : $('b', el) || $('span', el) || el).textContent.trim().replace(/\s+/g, ' ');
        if (words) add('text', { x: b.mid - h * 44, y: gap + 4, 'text-anchor': h > 0 ? 'end' : 'start' }, words.length > 26 ? words.slice(0, 25) + '\u2026' : words);
      });
    });
    grid.appendChild(svg);
  }

  function buildMap(opts) {
    var map = $('#map');
    map.innerHTML = '<header><h2></h2><p></p></header><div class="grid"></div>';
    $('h2', map).textContent = doc.title;
    $('p', map).textContent = data.screens.length + ' screens' + (data.overlays.length ? ', ' + data.overlays.length + (data.overlays.length > 1 ? ' overlays' : ' overlay') : '');
    var grid = $('.grid', map);
    var count = data.screens.length + data.overlays.length;
    if (opts.cols) grid.style.gridTemplateColumns = 'repeat(' + Math.min(opts.cols, count) + ', max-content)';
    data.screens.forEach(function (s, i) { grid.appendChild(tile(s, i + 1, opts.scale, false)); });
    data.overlays.forEach(function (s) { grid.appendChild(tile(s, 0, opts.scale, true)); });
    if (!opts.cols) {                   // as many columns as fit, each as wide as the widest screen
      var wide = Math.max.apply(0, $$('.frame', grid).map(function (f) { return parseFloat(f.style.width); }));
      grid.style.gridTemplateColumns = 'repeat(auto-fill, ' + Math.ceil(wide) + 'px)';
    }
    map.hidden = false;
    if (opts.arrows) arrows(grid);
  }

  function toggleMap() {
    var map = $('#map');
    if (!map.hidden) { map.hidden = true; return; }
    buildMap({ arrows: true });
  }

  $('#map').addEventListener('click', function (e) {
    var t = e.target.closest('.tile');
    if (!t) return;
    $('#map').hidden = true;
    var id = t.getAttribute('data-tile');
    if (ids.indexOf(id) >= 0) show(id);
    else { over = id; render(); }
  });

  function tool(name) {
    var i = ids.indexOf(cur);
    if (name === 'prev') show(ids[Math.max(0, i - 1)]);
    else if (name === 'next') show(ids[Math.min(ids.length - 1, i + 1)]);
    else if (name === 'map') toggleMap();
    else if (name === 'notes') $('#notes').hidden = !$('#notes').hidden;
    else if (name === 'restart') restart();
    else if (name === 'hide') { doc.body.classList.toggle('bare'); $('#notes').hidden = true; }
  }

  $('#tools').addEventListener('click', function (e) {
    var b = e.target.closest('[data-tool]');
    if (b) { tool(b.getAttribute('data-tool')); b.blur(); }
  });

  var KEYS = { ArrowLeft: 'prev', ArrowRight: 'next', m: 'map', n: 'notes', h: 'hide', r: 'restart' };
  doc.addEventListener('keydown', function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    var t = e.target, typing = t.closest && t.closest('input, textarea, select, [contenteditable="true"]');
    if (e.key === 'Escape') {
      if (!$('#map').hidden) $('#map').hidden = true;
      else if (over) back();
      return;
    }
    if (controlKey(e, t)) return;
    if (typing) return;
    if (e.key === 'Enter' && t.matches && t.matches('tr[data-go]')) { t.click(); return; }
    var name = KEYS[e.key.length === 1 ? e.key.toLowerCase() : e.key];
    if (name) { e.preventDefault(); tool(name); }
    else if (e.key === ' ') { e.preventDefault(); play(); }
    else if (/^[1-9]$/.test(e.key) && ids[e.key - 1]) show(ids[e.key - 1]);
  });

  window.addEventListener('resize', fit);
  window.addEventListener('hashchange', function () {
    var id = location.hash.slice(1);
    if (id !== cur) show(id);
  });

  /* ---------- comments: a pin remembers the screen, the open sheet and what was set. */
  window.ArtifactComments = window.ArtifactComments || {
    state: function () { return { s: cur, o: over, v: Object.assign({}, vars) }; },
    restore: function (st) {
      if (!st || ids.indexOf(st.s) < 0) return;
      $('#map').hidden = true;
      vars = Object.assign({}, st.v || {});
      show(st.s);
      over = st.o || '';
      render();
    },
    isCurrent: function (st) { return st && st.s ? st.s === cur && (st.o || '') === over : undefined; },
    search: function (test) {
      var i;
      for (i = 0; i < ids.length; i++) { show(ids[i], false); if (test()) return true; }
      for (i = 0; i < data.overlays.length; i++) { over = data.overlays[i].id; render(); if (test()) return true; }
      return false;
    },
    label: function (el) {
      var box = el.closest('.overlay') || el.closest('.screen'), id = box && box.getAttribute('data-id');
      var hit = data.screens.concat(data.overlays).filter(function (x) { return x.id === id; })[0];
      return hit ? 'Screen: ' + hit.name : '';
    },
    pause: stopTimers
  };

  /* ---------- the check, run by kit.py in a headless browser. */
  var known = {}, paint;
  function colour(c) {                  // also color(srgb ...), which is what color-mix() turns into
    if (known[c]) return known[c];
    var m = /^rgb/.test(c) && c.match(/[\d.]+/g);
    if (!m) {
      paint = paint || doc.createElement('canvas').getContext('2d', { willReadFrequently: true });
      paint.clearRect(0, 0, 1, 1);
      paint.fillStyle = c;
      paint.fillRect(0, 0, 1, 1);
      m = Array.from(paint.getImageData(0, 0, 1, 1).data);
      m[3] /= 255;
    }
    return known[c] = { r: +m[0], g: +m[1], b: +m[2], a: m.length > 3 ? +m[3] : 1 };
  }
  function lum(c) {
    var f = function (v) { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b);
  }
  function behind(el) {
    for (; el && el !== doc.documentElement; el = el.parentElement) {
      var c = colour(getComputedStyle(el).backgroundColor);
      if (c.a > 0.5) return c;
    }
    return { r: 255, g: 255, b: 255, a: 1 };
  }

  function check() {
    var out = [], seen = {};
    function add(el, msg) {
      var at = el && el.closest('[data-line]'), line = at ? +at.getAttribute('data-line') : 0;
      if (!seen[line + msg]) { seen[line + msg] = 1; out.push({ line: line, msg: msg }); }
    }
    checking = true;
    doc.body.classList.add('checking');
    data.screens.concat(data.overlays).forEach(function (info) {
      var isOver = ids.indexOf(info.id) < 0;
      cur = isOver ? ids[0] : info.id;
      over = isOver ? info.id : '';
      render();
      var limit = app.getBoundingClientRect();
      $$('*', activeRoot()).forEach(function (el) {
        if (el.closest('svg, .wave, .scrim') || !el.getClientRects().length) return;
        var st = getComputedStyle(el), r = el.getBoundingClientRect();
        var text = Array.prototype.filter.call(el.childNodes, function (n) { return n.nodeType === 3 && n.textContent.trim(); })
          .map(function (n) { return n.textContent.trim(); }).join(' ');
        var short = '"' + (text || el.textContent.trim()).slice(0, 32) + '"';
        var row = el.closest('.c-chips, .c-tabs');
        if (row) {
          if (el === row && row.scrollWidth > row.clientWidth + 1) {
            add(el, 'the row of ' + (row.classList.contains('c-tabs') ? 'tabs' : 'chips') + ' does not fit. Use fewer or shorter words');
          }
        } else if (text && st.display !== 'inline' && el.clientWidth && el.scrollWidth > el.clientWidth + 1) {
          add(el, 'text does not fit: ' + short + '. Shorten it');
        } else if (r.width && (r.right > limit.right + 1 || r.left < limit.left - 1)) {
          add(el, 'sticks out of the screen: ' + short + '. Shorten it or use fewer items');
        }
        if (text && st.visibility !== 'hidden') {
          var bg = behind(el), fg = colour(st.color), a = lum(fg), b = lum(bg);
          var ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05), px = parseFloat(st.fontSize);
          var need = px >= 24 || (px >= 18.6 && +st.fontWeight >= 700) ? 3 : 4.5;
          if (ratio < need) add(el, 'low contrast ' + ratio.toFixed(1) + ':1 (needs ' + need + '): ' + short + '. Change the accent or the colours');
        }
        if (el.matches('button, [data-go], input, select, textarea')) {
          var box = el.matches('input, select, textarea') ? el.closest('.input') || el : el;
          var br = box.getBoundingClientRect();
          if (br.width < 43.5 || br.height < 43.5) {
            add(el, 'tap target is ' + Math.round(br.width) + 'x' + Math.round(br.height) + ' px (needs 44): ' + short + '. Use a longer label');
          }
        }
      });
    });
    errors.forEach(function (m) { out.push({ line: 0, msg: 'script error: ' + m }); });
    performance.getEntriesByType('resource').forEach(function (e) {
      if (/^(https?|wss?):/.test(e.name)) out.push({ line: 0, msg: 'loads from the network: ' + e.name.slice(0, 80) });
    });
    checking = false;
    doc.body.classList.remove('checking');
    cur = ids[0];
    over = '';
    render();
    return out;
  }

  function sheet(cols) {
    doc.body.classList.add('sheet');
    var wide = SIZES[screenEl(ids[0]).getAttribute('data-device')][0] > 600;
    buildMap({ cols: cols || (wide ? 3 : 6), scale: wide ? 0.4 : 0.75 });
    var map = $('#map');
    return [Math.ceil(map.scrollWidth), Math.ceil(map.scrollHeight)];
  }

  window.kit = {
    show: show, back: back, restart: restart, check: check, sheet: sheet,
    state: function () { return { screen: cur, overlay: over, set: Object.assign({}, vars) }; },
    set: function (k, v) { vars[k] = v; apply(); }
  };

  var start = location.hash.slice(1);
  if (ids.indexOf(start) >= 0) cur = start;
  render();
})();
