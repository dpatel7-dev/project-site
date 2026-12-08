// Go: press G (or the Go button) on any page, and every place on the site is a key or two away.
// What you'll most likely want comes first: the pages that belong with this one, the ones you were
// just on, and the parts of this page. Type to find anything (an app by what it does, too), press a
// number to go straight there, or Enter for the top one. Everything it remembers (the pages you went
// to, and how often) stays in this browser.
(function () {
  'use strict';
  const G = window.GOTO;
  if (!G || window.gotoOpen) return;
  const root = document.documentElement;
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  const fine = matchMedia('(pointer: fine)');
  const norm = (p) => (p || '/').replace(/\/index\.html$/, '/').replace(/(.)\/+$/, '$1');
  const fams = {};
  G.families.forEach(([id, title]) => { fams[id] = title; });
  const places = G.places;
  const byPath = {};
  places.forEach((p) => { byPath[norm(p.path)] = p; });
  const here = byPath[norm(location.pathname)] || null;

  // ── what this browser remembers: the last pages, and how often each one ──
  const KEY = 'djp7-go';
  function memory() {
    try {
      const m = JSON.parse(localStorage.getItem(KEY));
      return m && Array.isArray(m.r) && m.v && typeof m.v === 'object' ? m : { r: [], v: {} };
    } catch (e) { return { r: [], v: {} }; }
  }
  const mem = memory();
  if (here) {
    const k = norm(here.path);
    mem.r = [k].concat(mem.r.filter((p) => p !== k && byPath[p])).slice(0, 12);
    mem.v[k] = Math.min(9999, (mem.v[k] || 0) + 1);
    try { localStorage.setItem(KEY, JSON.stringify(mem)); } catch (e) { /* this browser won't remember: Go still works */ }
  }
  const visits = (p) => mem.v[norm(p.path)] || 0;

  // ── close by: the pages that belong with this one ──
  function near() {
    if (!here) return G.main.filter((p) => p !== '/').map((p) => byPath[norm(p)]).filter(Boolean).slice(0, 4);
    let out;
    if (here.fam === 'apps') {
      const apps = places.filter((p) => p.app && p.fam === 'apps');
      const i = apps.indexOf(here);
      const pages = places.filter((p) => !p.app && p.fam === 'apps' && p !== here);
      out = i >= 0 ? [apps[i + 1], apps[i - 1]].concat(pages)
        : pages.concat(apps.filter((p) => visits(p) > 0).sort((a, b) => visits(b) - visits(a)).slice(0, 2));
    } else {
      // the rest of the family, the ones you go to most first (and otherwise in the site's own order)
      const fam = places.filter((p) => p.fam === here.fam && p !== here);
      out = fam.map((p, i) => [p, i]).sort((a, b) => visits(b[0]) - visits(a[0]) || a[1] - b[1]).map((x) => x[0]);
    }
    return out.filter((p, i) => p && out.indexOf(p) === i).slice(0, 5);
  }

  // ── the parts of this page: its headings, each one a jump ──
  function parts() {
    const seen = new Set();
    const out = [];
    document.querySelectorAll('h2').forEach((h) => {
      if (out.length >= 8 || h.closest('.goto, .dk-sheet, .dk, nav, header.stop, header.dtop, header.top, footer, dialog, [hidden], [aria-hidden="true"]') || !h.getClientRects().length) return;
      const name = h.textContent.replace(/\s+/g, ' ').trim();
      if (name.length < 2 || name.length > 80 || seen.has(name.toLowerCase())) return;
      seen.add(name.toLowerCase());
      out.push({ name, line: 'On this page', el: h, c: getComputedStyle(h).getPropertyValue('--k').trim() || '' });
    });
    return out.length >= 2 ? out : [];
  }
  function anchor(part) {
    const h = part.el;
    const sec = h.closest('section[id]');
    if (h.id) return h.id;
    if (sec && sec.querySelector('h2') === h) return sec.id;
    let id = 'goto-' + part.name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 40);
    while (document.getElementById(id)) id += '-';
    h.id = id;
    return id;
  }

  // ── finding: names first, then what each one does ──
  const escRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  function score(p, q) {
    const name = p.name.toLowerCase();
    const hay = ((p.line || '') + ' ' + (p.words || '') + ' ' + (p.path || '') + ' ' + (p.fam ? fams[p.fam] : '')).toLowerCase();
    let s = 0;
    if (name === q) s += 300;
    else if (name.startsWith(q)) s += 200;
    else if (name.split(/[^a-z0-9']+/).some((w) => w.startsWith(q))) s += 140;
    else if (q.length > 1 && name.includes(q)) s += 90;
    q.split(/\s+/).filter(Boolean).forEach((w) => {
      if (new RegExp('(^|[^a-z0-9])' + escRe(w)).test(hay)) s += 30;
      else if (w.length > 2 && hay.includes(w)) s += 10;
    });
    return s > 0 ? s + Math.min(20, visits(p) * 2) : 0;
  }

  // ── the menu (built from elements, never from HTML text) ──
  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text) e.textContent = text;
    return e;
  }
  function said(parts, cls) {        // ['plain words', ['kbd', 'Enter'], ['b', 'bold'], ...]
    const e = el(cls ? 'p' : 'span', cls);
    parts.forEach((x) => e.append(typeof x === 'string' ? document.createTextNode(x) : el(x[0], '', x[1])));
    return e;
  }
  let box = null;
  let input;
  let list;
  let rows = [];
  let at = 0;
  let back = null;

  function build() {
    box = document.createElement('div');
    box.className = 'goto';
    box.id = 'goto';
    box.hidden = true;
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-modal', 'true');
    box.setAttribute('aria-label', 'Go to a page');
    const panel = document.createElement('div');
    panel.className = 'goto-box';
    const find = document.createElement('label');
    find.className = 'goto-find';
    const sign = document.createElement('span');
    sign.className = 'goto-sign';
    sign.setAttribute('aria-hidden', 'true');
    if (G.sign) sign.style.backgroundImage = 'url("' + G.sign + '")';
    input = document.createElement('input');
    input.type = 'search';
    input.setAttribute('autocomplete', 'off');
    input.setAttribute('autocapitalize', 'off');
    input.spellcheck = false;
    input.placeholder = 'Where to? Type a page or an app';
    input.setAttribute('aria-label', 'Where to?');
    input.setAttribute('role', 'combobox');
    input.setAttribute('aria-controls', 'goto-list');
    input.setAttribute('aria-expanded', 'true');
    const esc = document.createElement('button');
    esc.type = 'button';
    esc.className = 'goto-x';
    esc.append(el('span', '', 'Close'), document.createTextNode(' '), el('kbd', '', 'esc'));
    find.append(sign, input);
    const top = document.createElement('div');
    top.className = 'goto-top';
    top.append(find, esc);
    list = document.createElement('div');
    list.className = 'goto-list';
    list.id = 'goto-list';
    list.setAttribute('role', 'listbox');
    const foot = el('p', 'goto-foot');
    foot.append(said([['kbd', '↑'], ['kbd', '↓'], ' choose']), said([['kbd', 'Enter'], ' go']),
      said([['kbd', '1'], '–', ['kbd', '9'], ' straight there']), said([['kbd', 'G'], ' on any page']));
    panel.append(top, list, foot);
    box.append(panel);
    document.body.appendChild(box);
    input.addEventListener('input', () => draw());
    input.addEventListener('keydown', keys);
    esc.addEventListener('click', close);
    box.addEventListener('mousedown', (e) => { if (e.target === box) close(); });
    box.addEventListener('keydown', (e) => {
      if (e.key !== 'Tab') return;
      const can = [...box.querySelectorAll('input, button, a[href]')].filter((x) => x.getClientRects().length);
      if (!can.length) return;
      if (e.shiftKey && document.activeElement === can[0]) { e.preventDefault(); can[can.length - 1].focus(); }
      else if (!e.shiftKey && document.activeElement === can[can.length - 1]) { e.preventDefault(); can[0].focus(); }
    });
  }

  function row(p, n) {
    const a = document.createElement('a');
    a.className = 'goto-row';
    a.setAttribute('role', 'option');
    a.id = 'goto-o' + rows.length;
    const c = p.c || '';
    if (c) a.style.setProperty('--c', c);
    if (p.el) {
      a.href = '#' + anchor(p);
      const m = document.createElement('i');
      m.className = 'goto-mark';
      m.textContent = '#';
      a.append(m);
    } else {
      a.href = p.path;
      const img = document.createElement('img');
      img.src = p.icon;
      img.alt = '';
      img.width = 28;
      img.height = 28;
      img.loading = 'lazy';
      a.append(img);
    }
    const t = document.createElement('span');
    t.className = 'goto-t';
    const b = document.createElement('b');
    b.textContent = p.name;
    const sm = document.createElement('small');
    sm.textContent = p === here ? 'You\'re here' : p.line;
    t.append(b, sm);
    a.append(t);
    if (p === here) a.setAttribute('aria-current', 'page');
    if (n) {
      const k = document.createElement('kbd');
      k.textContent = n;
      a.append(k);
      a.dataset.n = n;
    }
    a.addEventListener('click', (e) => { if (!e.metaKey && !e.ctrlKey && !e.shiftKey) { e.preventDefault(); go(p); } });
    a.addEventListener('mousemove', () => { const i = rows.findIndex((r) => r.el === a); if (i >= 0 && i !== at) light(i); });
    rows.push({ el: a, p });
    return a;
  }

  function chip(p) {
    const a = document.createElement('a');
    a.className = 'goto-chip';
    a.href = p.path;
    a.id = 'goto-o' + rows.length;
    a.setAttribute('role', 'option');
    if (p.c) a.style.setProperty('--c', p.c);
    const img = document.createElement('img');
    img.src = p.icon;
    img.alt = '';
    img.width = 18;
    img.height = 18;
    a.append(img, document.createTextNode(p.name));
    if (p === here) a.setAttribute('aria-current', 'page');
    a.addEventListener('click', (e) => { if (!e.metaKey && !e.ctrlKey && !e.shiftKey) { e.preventDefault(); go(p); } });
    rows.push({ el: a, p });
    return a;
  }

  function section(title, items, chips) {
    if (!items.length) return null;
    // (plain divs: a page's own styles for section and h3 mustn't reach into the menu)
    const s = document.createElement('div');
    s.className = 'goto-sec';
    s.setAttribute('role', 'group');
    s.setAttribute('aria-label', title);
    const h = document.createElement('div');
    h.className = 'goto-h';
    h.setAttribute('aria-hidden', 'true');
    h.textContent = title;
    s.append(h);
    const wrap = document.createElement('div');
    wrap.className = chips ? 'goto-chips' : 'goto-rows';
    s.append(wrap);
    return [s, wrap];
  }

  function draw() {
    const q = input.value.trim().toLowerCase();
    rows = [];
    list.textContent = '';
    let n = 0;
    const num = () => (n < 9 ? String(++n) : '');
    if (!q) {
      const shown = new Set(here ? [here] : []);
      const nearby = near();
      nearby.forEach((p) => shown.add(p));
      const lately = mem.r.map((k) => byPath[k]).filter((p) => p && !shown.has(p)).slice(0, 4);
      lately.forEach((p) => shown.add(p));
      const bits = [
        [here ? (here.fam === 'apps' && here.app ? 'Next to ' + here.name : 'More of ' + fams[here.fam]) : 'Start with', nearby],
        ['Lately', lately],
        ['On this page', parts()],
      ];
      bits.forEach(([title, items]) => {
        const s = section(title, items);
        if (!s) return;
        items.forEach((p) => s[1].append(row(p, num())));
        list.append(s[0]);
      });
      const main = G.main.map((k) => byPath[norm(k)]).filter(Boolean);
      const s = section('Everywhere', main, true);
      main.forEach((p) => s[1].append(chip(p)));
      list.append(s[0]);
    } else {
      const found = places.concat(parts()).map((p, i) => [score(p, q) * (p.el ? 0.9 : 1), i, p]).filter((x) => x[0] > 0)
        .sort((a, b) => b[0] - a[0] || a[1] - b[1]).slice(0, 12).map((x) => x[2]);
      if (found.length) {
        const s = section(found.length === 1 ? 'This one' : 'Best first', found);
        found.forEach((p) => s[1].append(row(p, num())));
        list.append(s[0]);
      } else {
        list.append(said([['b', 'Nothing called that.'], ' Try a page (', ['b', 'hyperion'], ', ', ['b', 'dice'], ') or what you want to do (',
          ['b', 'music'], ', ', ['b', 'chat'], ', ', ['b', 'study'], ').'], 'goto-none'));
      }
    }
    light(0);
  }

  function light(i) {
    if (!rows.length) { input.removeAttribute('aria-activedescendant'); return; }
    at = Math.max(0, Math.min(rows.length - 1, i));
    rows.forEach((r, j) => { r.el.classList.toggle('on', j === at); r.el.setAttribute('aria-selected', String(j === at)); });
    input.setAttribute('aria-activedescendant', rows[at].el.id);
    const el = rows[at].el;
    const lr = list.getBoundingClientRect();
    const er = el.getBoundingClientRect();
    if (er.top < lr.top) list.scrollTop -= lr.top - er.top + 8;
    else if (er.bottom > lr.bottom) list.scrollTop += er.bottom - lr.bottom + 8;
  }

  function keys(e) {
    if (e.key === 'Escape') { e.preventDefault(); close(); return; }
    if (e.key === 'ArrowDown') { e.preventDefault(); light(at + 1 >= rows.length ? 0 : at + 1); return; }
    if (e.key === 'ArrowUp') { e.preventDefault(); light(at - 1 < 0 ? rows.length - 1 : at - 1); return; }
    if (e.key === 'Enter') { e.preventDefault(); if (rows[at]) go(rows[at].p, e.metaKey || e.ctrlKey); return; }
    if (/^[1-9]$/.test(e.key) && !e.metaKey && !e.ctrlKey && !e.altKey) {
      const r = rows.find((x) => x.el.dataset.n === e.key);
      if (r) { e.preventDefault(); go(r.p); }
    }
  }

  function go(p, newTab) {
    if (p.el) {
      const id = anchor(p);
      close(true);
      p.el.scrollIntoView({ behavior: still.matches ? 'auto' : 'smooth', block: 'start' });
      try { history.replaceState(history.state, '', '#' + id); } catch (e) { /* fine */ }
      return;
    }
    if (newTab) { window.open(p.path, '_blank', 'noopener'); return; }
    if (p === here) { close(); return; }
    location.href = p.path;
  }

  // a page as dark as Hyperion's gets the menu at night too
  function darkPage() {
    for (const el of [document.body, root]) {
      const m = (getComputedStyle(el).backgroundColor.match(/[\d.]+/g) || []).map(Number);
      if (m.length >= 3 && (m.length < 4 || m[3] > 0.5)) return 0.2126 * m[0] + 0.7152 * m[1] + 0.0722 * m[2] < 90;
    }
    return false;
  }

  function open(typed, typing) {
    if (!box) build();
    const sheet = document.getElementById('dk-sheet');
    if (sheet && !sheet.hidden && typeof window.closeAllApps === 'function') window.closeAllApps();
    if (!box.hidden) { input.focus(); return; }
    back = document.activeElement;
    box.classList.toggle('goto-night', darkPage());
    input.value = typed || '';
    box.hidden = false;
    root.classList.add('dk-lock');
    document.querySelectorAll('[data-goto]').forEach((b) => b.setAttribute('aria-expanded', 'true'));
    draw();
    list.scrollTop = 0;
    box.classList.remove('open');
    void box.offsetWidth;
    box.classList.add('open');
    // (on a phone, a tap on the button shouldn't throw the keyboard over the list: tap the box to type)
    if (typing || fine.matches) input.focus();
    else box.querySelector('.goto-x').focus();
  }
  function close(keepFocus) {
    if (!box || box.hidden) return;
    box.hidden = true;
    root.classList.remove('dk-lock');
    document.querySelectorAll('[data-goto]').forEach((b) => b.setAttribute('aria-expanded', 'false'));
    if (!keepFocus && back && back.focus && document.contains(back)) back.focus();
  }
  window.gotoOpen = open;
  window.gotoClose = close;
  // back to a page the browser kept as it was: not with the menu still open on it
  addEventListener('pageshow', (e) => { if (e.persisted) close(true); });

  // ── the Go buttons: in the bar along the top (and the dock, where there's no bar) ──
  function hook(b) {
    if (b.dataset.gotoHooked) return;
    b.dataset.gotoHooked = '1';
    b.setAttribute('aria-expanded', 'false');
    b.addEventListener('click', (e) => { e.preventDefault(); open('', e.detail === 0); });
  }
  // pages with a bar of their own (DiceOS's, the Forge's, Dhruv's) get the button there too
  document.querySelectorAll('header.dtop, header.top').forEach((bar) => {
    if (bar.querySelector('[data-goto]') || bar.id === 'labtop') return;
    const b = el('button', 'goto-btn');
    b.type = 'button';
    b.setAttribute('data-goto', '');
    b.setAttribute('aria-haspopup', 'dialog');
    b.setAttribute('aria-controls', 'goto');
    b.title = 'Go anywhere on this site (G)';
    b.append(el('span', '', 'Go to'), el('kbd', '', 'G'));
    bar.append(b);
  });
  document.querySelectorAll('[data-goto]').forEach(hook);

  // ── the keys: G (or / or Ctrl+K) anywhere; on the pages with the dock, any letter starts finding ──
  document.addEventListener('keydown', (e) => {
    if (e.defaultPrevented || e.isComposing || !G.keys) return;
    if (box && !box.hidden) return;
    const k = e.key;
    if ((e.metaKey || e.ctrlKey) && !e.altKey && !e.shiftKey && (k === 'k' || k === 'K')) { e.preventDefault(); open('', true); return; }
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const el = document.activeElement;
    if (el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT|IFRAME|CANVAS|VIDEO|AUDIO)$/.test(el.tagName))) return;
    const sheet = document.getElementById('dk-sheet');
    if (sheet && !sheet.hidden) return;
    if (k === 'g' || k === 'G' || k === '/') { e.preventDefault(); open('', true); return; }
    if (!G.typing || k.length !== 1 || !/[a-z0-9]/i.test(k)) return;
    // a page can take the typing for itself first (the apps page's Terminal does, while you can see it)
    if (typeof window.DOCK_TYPE === 'function' && window.DOCK_TYPE(k)) { e.preventDefault(); return; }
    e.preventDefault();
    open(k, true);
  });
})();
