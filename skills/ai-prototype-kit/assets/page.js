/* Small extras. The page is complete without this file. */
(function () {
  var doc = document, root = doc.documentElement;
  var all = function (q) { return Array.prototype.slice.call(doc.querySelectorAll(q)); };

  var button = doc.querySelector('.p-theme');
  var dark = function () {
    var t = root.getAttribute('data-theme');
    return t ? t === 'dark' : window.matchMedia('(prefers-color-scheme: dark)').matches;
  };
  try {
    var saved = localStorage.getItem('kit-theme');
    if (saved === 'light' || saved === 'dark') root.setAttribute('data-theme', saved);
  } catch (e) { /* storage can be blocked */ }
  button.hidden = false;
  button.addEventListener('click', function () {
    var next = dark() ? 'light' : 'dark';
    root.setAttribute('data-theme', next);
    try { localStorage.setItem('kit-theme', next); } catch (e) { /* fine */ }
  });

  /* the contents list marks where the reader is */
  var links = all('.p-toc a');
  if (links.length) {
    var sections = links.map(function (a) { return doc.getElementById(decodeURIComponent(a.hash.slice(1))); });
    var mark = function () {
      var at = 0;
      sections.forEach(function (s, i) { if (s.getBoundingClientRect().top < window.innerHeight * 0.35) at = i; });
      links.forEach(function (a, i) {
        if (i === at) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current');
      });
    };
    window.addEventListener('scroll', mark, { passive: true });
    mark();
  }

  /* a click on a heading mark copies the link */
  all('.p-anchor').forEach(function (a) {
    a.addEventListener('click', function () {
      if (!navigator.clipboard) return;
      navigator.clipboard.writeText(location.href.split('#')[0] + a.getAttribute('href')).then(function () {
        a.textContent = '\u2713';
        setTimeout(function () { a.textContent = '#'; }, 1200);
      }, function () {});
    });
  });

  /* collapsed parts print open */
  var closed = [];
  window.addEventListener('beforeprint', function () {
    closed = all('details:not([open])');
    closed.forEach(function (d) { d.open = true; });
  });
  window.addEventListener('afterprint', function () { closed.forEach(function (d) { d.open = false; }); });

  /* comments: a pin remembers which answers were open, and names its section */
  window.ArtifactComments = window.ArtifactComments || {
    state: function () { return { open: all('details[open]').map(function (d) { return d.id; }) }; },
    restore: function (st) {
      if (!st || !st.open) return;
      all('details').forEach(function (d) { d.open = st.open.indexOf(d.id) >= 0; });
    },
    search: function (test) {
      all('details').forEach(function (d) { d.open = true; });
      return test();
    },
    label: function (el) {
      var s = el.closest('.p-sec');
      return s ? 'Section: ' + s.getAttribute('data-label') : el.closest('.p-hero') ? 'Top of the page' : '';
    }
  };
})();
