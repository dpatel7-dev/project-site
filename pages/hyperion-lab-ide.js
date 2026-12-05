/* The editor around the Hyperion Lab (hyperion-lab.js does the Lab itself: files, runs, the terminal).

   This adds what makes it feel like an editor, and a smart one:
     · the paper behind it: DiceOS's grid, its dots, the giant word and a glow, with the dots rippling out
       in colour when a run starts and ends, and the glow in the colour of what's happening
     · the activity bar down the left: files, find, tests, GitHub, report, board, waves, terminal, help
     · ⌘K (or ⌘P, or the bar at the top): one box for any file, any command, or a line (":42")
     · the next step, worked out from what you've done, in the status bar and as the big welcome card
     · three levels, Simple → Builder → Pro: it starts with just what you need and shows more as you use
       it (a first run unlocks Builder; running your own change unlocks Pro). You can pick one yourself.
   It only talks to the Lab through window.HyperionLab and the page, so the Lab works without it. */
(function () {
  'use strict';
  const $ = (s, root) => (root || document).querySelector(s);
  const $$ = (s, root) => [...(root || document).querySelectorAll(s)];
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private mode */ } },
  };
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const PAL = ['#ff707a', '#ffb547', '#5fd38d', '#4fa8ff', '#9b7bff', '#ff8fd0'];
  const C = { indigo: '#5465ff', sky: '#1c86e8', mint: '#12b886', amber: '#e8a000', rose: '#e64980', violet: '#8b5cf6', copper: '#e8590c', leaf: '#37b24d', bad: '#f03e5e' };
  const lab = () => window.HyperionLab;
  window.HyperionIDE = true;

  // ── the paper: dots that ripple, and a glow ─────────────────────────────────────────────────────
  const dots = $('#p-dots'), dg = dots.getContext('2d'), ripples = [];
  let dirty = true;
  function ripple(x, y, k, pal) {
    if (still) return;
    ripples.push({ x, y, at: performance.now(), k: k || 1, pal: pal || PAL });
    if (ripples.length > 3) ripples.shift();
  }
  function drawDots(now) {
    const w = dots.clientWidth, h = dots.clientHeight, dpr = Math.min(2, devicePixelRatio || 1);
    if (dots.width !== Math.round(w * dpr) || dots.height !== Math.round(h * dpr)) { dots.width = Math.round(w * dpr); dots.height = Math.round(h * dpr); dirty = true; }
    while (ripples.length && now - ripples[0].at > 3200) ripples.shift();
    if (dirty || ripples.length) {
      dirty = !!ripples.length;
      dg.setTransform(dpr, 0, 0, dpr, 0, 0);
      dg.clearRect(0, 0, w, h);
      const step = 24, ox = (w / 2) % step, oy = (h / 2) % step;
      for (let y = oy; y < h; y += step) {
        for (let x = ox; x < w; x += step) {
          let amp = 0, col = null;
          for (const r of ripples) {
            const d = Math.hypot(x - r.x, y - r.y), ph = (now - r.at) / 1000 * 700 - d;
            const a = Math.exp(-(ph * ph) / 9000) * r.k * Math.max(0, 1 - (now - r.at) / 3200);
            if (a > amp) { amp = a; col = r.pal[Math.floor(((Math.atan2(y - r.y, x - r.x) / Math.PI + 1) / 2) * r.pal.length) % r.pal.length]; }
          }
          if (amp > 0.06) { dg.fillStyle = col; dg.globalAlpha = Math.min(1, 0.35 + amp); dg.beginPath(); dg.arc(x, y, 1.4 + amp * 2.8, 0, 6.3); dg.fill(); }
          else { dg.fillStyle = '#111113'; dg.globalAlpha = 0.16; dg.fillRect(Math.round(x) - 1, Math.round(y) - 1, 2, 2); }
        }
      }
      dg.globalAlpha = 1;
    }
    requestAnimationFrame(drawDots);
  }
  requestAnimationFrame(drawDots);
  addEventListener('resize', () => { dirty = true; });
  const glow = $('#p-glow');
  function setGlow(color, x, y) {
    document.body.style.setProperty('--glow', color);
    if (x != null) { glow.style.left = x + '%'; glow.style.top = y + '%'; }
  }
  function rippleFrom(node, pal) {
    const r = (node || $('#run')).getBoundingClientRect();
    ripple(r.left + r.width / 2, r.top + r.height / 2, 1.1, pal);
  }

  // ── levels: Simple, Builder, Pro ────────────────────────────────────────────────────────────────
  const NAMES = { 1: 'Simple', 2: 'Builder', 3: 'Pro' };
  let level = store.get('hyperion-lab-level', 1), manual = store.get('hyperion-lab-level-manual', false);
  function setLevel(n, why) {
    n = Math.max(1, Math.min(3, n | 0));
    const up = n > level;
    level = n; store.set('hyperion-lab-level', n);
    document.body.dataset.level = n;
    $$('#levels button').forEach((b) => b.setAttribute('aria-pressed', String(+b.dataset.level === n)));
    if (n >= 2 && innerWidth > 860) $('#side').classList.remove('shut');
    if (up && why) {
      const b = $('#levels button[data-level="' + n + '"]');
      b.classList.remove('levelup'); void b.offsetWidth; b.classList.add('levelup');
      if (lab()) lab().toast(why);
      rippleFrom(b, n === 3 ? ['#8b5cf6', '#e64980', '#5465ff'] : ['#1c86e8', '#12b886', '#5465ff']);
    }
    syncViews();
  }
  $$('#levels button').forEach((b) => b.addEventListener('click', () => {
    manual = true; store.set('hyperion-lab-level-manual', true);
    setLevel(+b.dataset.level);
  }));
  document.body.dataset.level = level;

  // ── the activity bar ────────────────────────────────────────────────────────────────────────────
  const PANELS = ['term', 'gh', 'tests', 'report', 'board', 'waves'];
  function syncViews() {
    const open = !document.body.classList.contains('side-off');
    const sel = $('.ptab[aria-selected=true]'), p = sel ? sel.dataset.p : 'term';
    $$('#activity button').forEach((b) => {
      const v = b.dataset.view;
      b.setAttribute('aria-pressed', String(v === 'files' ? open : PANELS.includes(v) ? p === v : false));
    });
  }
  $$('#activity button').forEach((b) => b.addEventListener('click', () => {
    const v = b.dataset.view;
    if (v === 'files') { document.body.classList.toggle('side-off'); $('#side').classList.remove('shut'); }
    else if (v === 'find') openPalette('');
    else if (v === 'help') { if (lab()) { lab().panel('term'); lab().command('help'); } }
    else if (PANELS.includes(v) && lab()) lab().panel(v);
    syncViews();
  }));
  $$('.ptab').forEach((t) => t.addEventListener('click', () => setTimeout(syncViews)));
  // a panel tab with something in it shows even in Simple
  const badges = new MutationObserver(() => $$('.ptab').forEach((t) => { const n = t.querySelector('.n'); t.classList.toggle('has', !!(n && !n.hidden && n.textContent.trim())); }));
  $$('.ptab .n').forEach((n) => badges.observe(n, { attributes: true, childList: true, characterData: true, subtree: true }));

  // ── the next step ───────────────────────────────────────────────────────────────────────────────
  let doneSteps = store.get('hyperion-lab-steps', {});
  function mark(step) { if (!doneSteps[step]) { doneSteps[step] = true; store.set('hyperion-lab-steps', doneSteps); } }
  function nextStep(s) {
    if (!s) return { t: 'Getting the Lab ready…', d: 'One moment.', c: C.indigo, go: null };
    if (s.ready === false) return { t: 'Set up the Lab', d: 'This website needs its GitHub token and Lab secret first: the welcome page says how.', c: C.amber, go: () => welcomeTab() };
    if (s.running) return { t: 'Watch it run on GitHub', d: 'Each GitHub computer, and which step it\'s on.', c: C.amber, go: () => lab().panel('gh') };
    if (s.failedSecret) return { t: 'Fix the Lab secret, then ping', d: 'GitHub ran it, but the report\'s signature didn\'t match this website\'s secret.', c: C.bad, go: () => lab().panel('report') };
    if (s.report && !s.report.ok) return { t: 'Open the ' + s.report.failed + ' failing test' + (s.report.failed === 1 ? '' : 's'), d: 'What broke, and the line it points at.', c: C.bad, go: () => lab().panel('tests') };
    if (s.changes && (!s.report || !doneSteps.change)) return { t: 'Run the tests your change uses', d: 'Only the ones that use the ' + s.changes + ' file' + (s.changes === 1 ? '' : 's') + ' you changed.', c: C.indigo, go: () => lab().command('test mine') };
    if (s.report && s.report.ok && s.changes && !s.saved) return { t: 'Save it to GitHub', d: 'It passed: make it a pull request.', c: C.mint, go: () => lab().command('save') };
    if (s.report && s.report.ok && !doneSteps.board) return { t: 'Check it on the Arty', d: 'Its fit on the Arty A7-100T, and the virtual board.', c: C.copper, go: () => lab().command('board') };
    if (!s.runs && !s.report) return { t: 'Run every test', d: 'All of them, on GitHub. The terminal shows each one as it finishes.', c: C.indigo, go: () => lab().command('test all') };
    if (!doneSteps.open) return { t: 'Open a file', d: 'Start with the tile: the heart of the chip.', c: C.sky, go: () => openPalette('hyperion_tile') };
    return { t: 'Change something, and run it', d: '⌘K finds any file. Your changes stay in this browser until you save them.', c: C.violet, go: () => openPalette('') };
  }
  let lastRunning = false, lastReport = '';
  function update() {
    const L = lab(); if (!L) return;
    const s = L.state();
    // what you've done so far
    if (s.report) mark('run');
    if (s.open.length) mark('open');
    if (s.report && s.changes) mark('change');
    if (s.report && s.report.ok && s.board) mark('board');
    if (s.saved) mark('save');
    $$('#wsteps li').forEach((li) => li.classList.toggle('done', !!doneSteps[li.dataset.s]));
    const firstLeft = $$('#wsteps li').find((li) => !doneSteps[li.dataset.s]);
    $$('#wsteps li').forEach((li) => li.classList.toggle('now', li === firstLeft));
    // the next step
    const n = nextStep(s);
    $('#next-text').textContent = n.t;
    $('#next').style.setProperty('--nc', n.c);
    $('#next').style.setProperty('--nc-ink', 'color-mix(in oklab, ' + n.c + ' 70%, #000)');
    $('#w-next-title').textContent = n.t;
    $('#w-next-text').textContent = n.d;
    $('#w-next').style.setProperty('--wc', n.c);
    $('#cmdc-text').textContent = 'Next: ' + n.t + '   ·   or find a file, or type a command';
    current = n;
    // the glow, and ripples when a run starts and ends
    if (s.running) setGlow(C.amber, 50, 8);
    else if (s.report) setGlow(s.report.ok ? C.mint : C.bad, s.report.ok ? 78 : 22, 16);
    else setGlow(C.indigo, 72, 18);
    if (s.running && !lastRunning) rippleFrom($('#run'));
    const rk = s.report ? (s.report.ok ? 'ok' : 'bad') + s.report.total + '/' + s.report.failed : '';
    if (!s.running && lastRunning && rk) rippleFrom($('#st-run'), s.report.ok ? ['#12b886', '#37b24d', '#5fd38d', '#4fa8ff'] : ['#f03e5e', '#e64980', '#ffb547']);
    lastRunning = s.running; lastReport = rk;
    // more of the Lab, as you use it
    if (!manual) {
      if (level < 2 && s.report) setLevel(2, 'Builder unlocked: run options, GitHub live, the report and the board are in the bar now.');
      if (level < 3 && s.report && (doneSteps.change || s.saved)) setLevel(3, 'Pro unlocked: waveforms, the keys, and the Lab key button.');
    }
    syncViews();
  }
  let current = null;
  $('#next').addEventListener('click', () => { if (current && current.go) current.go(); });
  // the big welcome card does the next step (the Lab's own handler is told not to, by data-go="next")
  $('#w-next').dataset.go = 'next';
  $('#w-next').addEventListener('click', () => { if (current && current.go) current.go(); });
  function welcomeTab() { if (lab()) lab().show('welcome'); }

  // ── ⌘K: any file, any command, a line ──────────────────────────────────────────────────────────
  const pal = $('#palette'), pin = $('#pal-in'), plist = $('#pal-list');
  let items = [], sel = 0;
  const CMDS = [
    ['Run every test', 'all of them, with your changes in place', '▶', C.indigo, () => lab().command('test all')],
    ['Run the tests my changes use', 'only the tests that use a file you changed', '▶', C.indigo, () => lab().command('test mine')],
    ['Run the open file\'s tests', 'the tests that use the file you\'re looking at', '▶', C.indigo, () => lab().command('test file')],
    ['Board check', 'the Arty A7-100T fit, each part\'s fit, and the virtual board', '▦', C.copper, () => lab().command('board')],
    ['Check the connection', 'does GitHub have this website\'s Lab secret?', '⇄', C.mint, () => lab().command('ping')],
    ['Stop the run', 'on GitHub too', '■', C.bad, () => lab().command('stop')],
    ['Save to GitHub', 'a pull request with the files that passed', '↑', C.mint, () => lab().command('save')],
    ['Doctor', 'everything the Lab knows about itself', '+', C.leaf, () => lab().command('doctor')],
    ['Compare with GitHub', 'what you changed, line by line', '±', C.violet, () => lab().command('diff')],
    ['New file', 'verilog/, simulation/ or hardware/', '+', C.sky, () => $('#new-file').click()],
    ['Show the terminal', '⌃`', '$', '#111113', () => lab().panel('term')],
    ['Show GitHub, live', 'each computer, and its step', 'G', C.sky, () => lab().panel('gh')],
    ['Show the tests', 'every test, and which passed', 'T', C.leaf, () => lab().panel('tests')],
    ['Show the report', 'the last run, in full', 'R', C.violet, () => lab().panel('report')],
    ['Show the board', 'fit, speed, the virtual board', 'B', C.copper, () => lab().panel('board')],
    ['Show the waveforms', 'what every signal did', 'W', C.rose, () => lab().panel('waves')],
    ['Show or hide the files', 'the explorer on the left', 'F', C.indigo, () => { document.body.classList.toggle('side-off'); syncViews(); }],
    ['Welcome page', 'the next step, and your recent runs', '★', C.amber, () => welcomeTab()],
    ['Notifications on or off', 'tell me when a run finishes', '🔔', C.amber, () => $('#bell').click()],
    ['Simple', 'just what you need to start', '1', C.mint, () => { manual = true; store.set('hyperion-lab-level-manual', true); setLevel(1); }],
    ['Builder', 'run options, GitHub, the report, the board', '2', C.sky, () => { manual = true; store.set('hyperion-lab-level-manual', true); setLevel(2); }],
    ['Pro', 'everything, and the keys', '3', C.violet, () => { manual = true; store.set('hyperion-lab-level-manual', true); setLevel(3); }],
    ['Help', 'every terminal command', '?', C.amber, () => { lab().panel('term'); lab().command('help'); }],
    ['Lock the Lab', 'this browser needs the Sigil again', '⚿', '#111113', () => lab().command('lock')],
  ];
  function score(q, text) {
    // letters of q in order in text: closer together and at word starts is better
    if (!q) return 1;
    const t = text.toLowerCase(), whole = t.indexOf(q.toLowerCase());
    if (whole >= 0) return 40 + q.length * 3 - whole * 0.5 - t.length * 0.05;   // the letters together beat letters spread out
    let at = -1, s = 0, run = 0;
    for (const ch of q.toLowerCase()) {
      const i = t.indexOf(ch, at + 1);
      if (i < 0) return 0;
      run = i === at + 1 ? run + 1 : 0;
      s += 1 + run * 2 + (i === 0 || /[\s/_.-]/.test(t[i - 1]) ? 3 : 0);
      at = i;
    }
    return s - t.length * 0.02;
  }
  function marked(text, q) {
    const out = document.createDocumentFragment();
    if (!q) { out.append(text); return out; }
    let k = 0; const ql = q.toLowerCase();
    for (const ch of text) {
      if (k < ql.length && ch.toLowerCase() === ql[k]) { out.append(el('mark', '', ch)); k++; } else out.append(ch);
    }
    return out;
  }
  function render() {
    const raw = pin.value, L = lab();
    items = [];
    if (raw.startsWith(':')) {
      const n = parseInt(raw.slice(1), 10);
      const s = L && L.state();
      items.push({ t: n ? 'Go to line ' + n : 'Type a line number', d: s && s.active && s.active !== 'welcome' ? s.active : 'open a file first', i: ':', c: C.sky,
        go: () => { if (n && s && s.active && s.active !== 'welcome') L.openFile(s.active, n); } });
    } else {
      const cmdOnly = raw.startsWith('>'), q = (cmdOnly ? raw.slice(1) : raw).trim();
      if (!q && current && current.go) items.push({ t: current.t, d: 'the next step', i: '→', c: current.c, go: current.go, tag: 'next' });
      const cs = CMDS.map(([t, d, i, c, go]) => ({ t, d, i, c, go, s: score(q, t), tag: 'command' })).filter((x) => x.s > 0);
      let fs = [];
      if (!cmdOnly && L) {
        const changed = new Set(L.changed());
        fs = L.files().map((p) => ({ t: p.split('/').pop(), d: p, i: p.startsWith('hardware/') ? 'hw' : p.endsWith('_test.v') || p.startsWith('simulation/') ? 'tb' : 'v',
          c: p.startsWith('hardware/') ? C.copper : p.startsWith('simulation/') ? C.mint : C.indigo, s: Math.max(score(q, p.split('/').pop()) + 2, score(q, p)) + (changed.has(p) ? 1 : 0),
          go: () => { mark('open'); L.openFile(p); }, tag: changed.has(p) ? 'changed' : 'file' })).filter((x) => x.s > 0);
      }
      cs.sort((a, b) => b.s - a.s); fs.sort((a, b) => b.s - a.s);
      items = items.concat(q ? [...fs.slice(0, 8), ...cs.slice(0, 8)].sort((a, b) => b.s - a.s) : [...cs.slice(0, 7), ...fs.slice(0, 6)]);
      if (!cmdOnly && q && /^[a-z]/.test(q)) items.push({ t: 'Type it in the terminal: ' + q, d: 'run it as a Lab command', i: '$', c: '#111113', go: () => { L.panel('term'); L.command(q); }, tag: 'terminal' });
      items.q = q;
    }
    sel = Math.min(sel, Math.max(0, items.length - 1));
    plist.innerHTML = '';
    if (!items.length) { plist.appendChild(el('li', 'pnone', 'Nothing matches. Try fewer letters.')); return; }
    items.forEach((x, k) => {
      const li = el('li'); li.setAttribute('role', 'option'); li.setAttribute('aria-selected', String(k === sel)); li.style.setProperty('--ic', x.c);
      const mid = el('div'), b = el('b'); b.appendChild(marked(x.t, items.q)); mid.append(b, el('small', '', x.d));
      li.append(el('i', '', x.i), mid, el('em', '', x.tag || ''));
      li.addEventListener('mousemove', () => { if (sel !== k) { sel = k; $$('li', plist).forEach((n, j) => n.setAttribute('aria-selected', String(j === sel))); } });
      li.addEventListener('click', () => choose(k));
      plist.appendChild(li);
    });
  }
  function choose(k) {
    const x = items[k]; if (!x) return;
    closePalette();
    try { x.go && x.go(); } catch (e) { /* the Lab says what went wrong itself */ }
    setTimeout(syncViews);
  }
  let before = null;
  function openPalette(q) {
    before = document.activeElement;
    pal.hidden = false; pin.value = q || ''; sel = 0; render(); pin.focus(); pin.select();
  }
  function closePalette() { pal.hidden = true; if (before && before.focus) before.focus(); }
  pin.addEventListener('input', () => { sel = 0; render(); });
  pin.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); sel = (sel + 1) % Math.max(1, items.length); render(); scrollSel(); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); sel = (sel - 1 + items.length) % Math.max(1, items.length); render(); scrollSel(); }
    else if (e.key === 'Enter') { e.preventDefault(); choose(sel); }
    else if (e.key === 'Escape') { e.preventDefault(); closePalette(); }
  });
  function scrollSel() { const n = $('li[aria-selected=true]', plist); if (n) n.scrollIntoView({ block: 'nearest' }); }
  pal.addEventListener('mousedown', (e) => { if (e.target === pal) closePalette(); });
  $('#cmdc').addEventListener('click', () => openPalette(''));
  addEventListener('keydown', (e) => {
    const k = e.key.toLowerCase();
    if ((e.metaKey || e.ctrlKey) && (k === 'k' || k === 'p')) { e.preventDefault(); e.stopImmediatePropagation(); if (pal.hidden) openPalette(e.shiftKey ? '>' : ''); else closePalette(); }
    else if ((e.metaKey || e.ctrlKey) && k === 'g') { e.preventDefault(); e.stopImmediatePropagation(); openPalette(':'); }
    else if ((e.metaKey || e.ctrlKey) && k === 'b') { e.preventDefault(); e.stopImmediatePropagation(); document.body.classList.toggle('side-off'); syncViews(); }
  }, true);

  // clicking a file in the tree counts as opening one
  $('#tree').addEventListener('click', (e) => { if (e.target.closest('button:not(.fold)')) { mark('open'); setTimeout(update, 50); } });
  // the board check, run from anywhere, counts as building it for the board
  document.addEventListener('lab:status', update);
  document.addEventListener('lab:ready', () => { setLevel(level); update(); });
  if (lab()) { setLevel(level); update(); }
  else setLevel(level);
  // a click on the paper (between things) ripples, like the DiceOS page
  addEventListener('pointerdown', (e) => { if (e.target === document.body || e.target.closest('.p-grid, .paper')) ripple(e.clientX, e.clientY, 0.8); });
  setTimeout(() => ripple(innerWidth * 0.5, innerHeight * 0.4, 0.9), 350);
})();
