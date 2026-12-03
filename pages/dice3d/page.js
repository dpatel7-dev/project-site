// The DiceOS page's story and its computers. A plain old web page slides away; underneath, the die, on
// paper. Scrolling, one piece of it at a time comes out with a part of DiceOS on it, and goes back. Then it
// bursts into its 27 little cubes with everything DiceOS does round it, snaps back together, and, as you
// scroll on, flies down into the processor of the Raspberry Pi (or the PC) under "Watch it work".
// One canvas (fixed, behind the words) draws all of it: see stage.js, cube.js and rigs.js.
(function () {
  'use strict';
  const G = window.DiceGfx, $ = (id) => document.getElementById(id);
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const seg = (x, a, b) => clamp((x - a) / (b - a), 0, 1);
  const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
  const outE = (t) => 1 - Math.pow(1 - t, 3);
  const lerp = (a, b, t) => a + (b - a) * t;
  const hex = (c) => '#' + c.map((v) => Math.round(clamp(v, 0, 1) * 255).toString(16).padStart(2, '0')).join('');
  const story = $('story'), pin = $('pin'), plain = $('plain'), bg = $('stbg'), dotsEl = $('dots'), glc = $('gl');
  if (!story) return;

  // ---------------------------------------------------------------- the canvas, and what's drawn on it
  let stage = null, cube = null, rig = null;
  try { stage = window.DiceStage ? DiceStage.create(glc, { maxDpr: 2 }) : null; } catch (e) { stage = null; }
  if (stage) {
    try { cube = DiceCube.create(stage, { still }); } catch (e) { cube = null; }
    try { rig = DiceRig.create(stage, { still }); } catch (e) { rig = null; }
  }
  if (!cube) {
    // no WebGL: the pixel-art die, still, in the middle (everything else works the same)
    glc.style.display = 'none';
    pin.classList.add('st-fallback');
    const c = document.createElement('canvas'); c.className = 'st-pixdie'; c.width = 64; c.height = 64;
    if (G) c.getContext('2d').drawImage(G.die(64, null, { key: 'story' }), 0, 0);
    pin.appendChild(c);
  }
  const V = window.DiceStage ? DiceStage.V : null, Q = window.DiceStage ? DiceStage.Q : null;

  // ---------------------------------------------------------------- the plain old page
  $('pl-date').textContent = new Date().toLocaleDateString('en-US');
  $('pl-form').addEventListener('submit', (e) => { e.preventDefault(); scrollTo({ top: story.offsetTop + innerHeight * 1.2, behavior: still ? 'auto' : 'smooth' }); });

  // ---------------------------------------------------------------- the plain old page breaks
  // Scrolling, the old page cracks out from the middle, where the die is behind it, along lines like broken
  // glass; then it breaks, and its pieces fly out past you as the die punches through, spinning, with a ring
  // going out round it. All of it follows the scroll (back up, and it mends). The pieces are copies of the
  // page itself, each cut to its shape and only as big as itself.
  const SH = (function () {
    if (still) return null;
    const NS = 'http://www.w3.org/2000/svg';
    const box = document.createElement('div'); box.className = 'st-shards'; box.setAttribute('aria-hidden', 'true');
    const crack = document.createElementNS(NS, 'svg'); crack.setAttribute('class', 'st-crack'); crack.setAttribute('aria-hidden', 'true');
    const shock = document.createElement('div'); shock.className = 'st-shock'; shock.setAttribute('aria-hidden', 'true');
    pin.appendChild(box); pin.appendChild(crack); pin.appendChild(shock);
    let pieces = [], cracks = [], Wd = 0, Ht = 0, hit = [0, 0], far = 1, snap = null;
    const rnd = (seed) => () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    function build() {
      Wd = pin.clientWidth; Ht = pin.clientHeight;
      if (!Wd || !Ht) return;
      hit = [Wd * 0.5, Ht * 0.52]; far = Math.hypot(Wd / 2, Ht / 2);
      box.innerHTML = ''; crack.innerHTML = ''; pieces = []; cracks = [];
      crack.setAttribute('viewBox', '0 0 ' + Wd + ' ' + Ht);
      const r = rnd(9), N = Wd < 700 ? 9 : 12, RINGS = [0.07, 0.17, 0.32, 0.54, 0.84, 1.3];
      // the corners: rays out from where it's hit, crossed by rings (each a little out of true)
      const th = [...Array(N)].map((_, k) => (k + (r() - 0.5) * 0.55) / N * Math.PI * 2);
      const V = [Array(N).fill(hit)].concat(RINGS.map((rad) => th.map((a) => { const d = rad * far * (1 + (r() - 0.5) * 0.3); return [hit[0] + Math.cos(a) * d, hit[1] + Math.sin(a) * d]; })));
      const tpl = plain.cloneNode(true);
      tpl.removeAttribute('id'); tpl.classList.remove('peel'); tpl.style.cssText = '';
      tpl.querySelectorAll('[id]').forEach((e) => e.removeAttribute('id'));
      tpl.querySelectorAll('canvas').forEach((c) => { const im = document.createElement('img'); im.className = 'pl-snap'; im.alt = ''; c.replaceWith(im); });
      tpl.querySelectorAll('input, button, a').forEach((e) => { e.tabIndex = -1; });
      for (let m = 0; m < RINGS.length; m++) {
        for (let k = 0; k < N; k++) {
          const k2 = (k + 1) % N, poly = m === 0 ? [hit, V[1][k], V[1][k2]] : [V[m][k], V[m + 1][k], V[m + 1][k2], V[m][k2]];
          const xs = poly.map((q) => q[0]), ys = poly.map((q) => q[1]);
          const bx = Math.max(0, Math.floor(Math.min(...xs))), by = Math.max(0, Math.floor(Math.min(...ys)));
          const bx2 = Math.min(Wd, Math.ceil(Math.max(...xs))), by2 = Math.min(Ht, Math.ceil(Math.max(...ys)));
          if (bx2 - bx < 2 || by2 - by < 2) continue; // (off the screen)
          const el = document.createElement('div'); el.className = 'st-shard';
          el.style.cssText = 'left:' + bx + 'px;top:' + by + 'px;width:' + (bx2 - bx) + 'px;height:' + (by2 - by) + 'px;clip-path:polygon(' +
            poly.map((q) => (q[0] - bx).toFixed(1) + 'px ' + (q[1] - by).toFixed(1) + 'px').join(',') + ')';
          const c = tpl.cloneNode(true);
          c.style.cssText = 'position:absolute;left:' + (-bx) + 'px;top:' + (-by) + 'px;width:' + Wd + 'px;height:' + Ht + 'px';
          el.appendChild(c);
          // (a shade over it, darker as it turns away from the light: they read as flat pieces, tumbling)
          const shade = document.createElement('i'); shade.className = 'st-shade';
          el.appendChild(shade);
          box.appendChild(el);
          const cx = xs.reduce((a, b) => a + b, 0) / xs.length, cy = ys.reduce((a, b) => a + b, 0) / ys.length;
          el.style.transformOrigin = (cx - bx).toFixed(1) + 'px ' + (cy - by).toFixed(1) + 'px';
          const dx = cx - hit[0], dy = cy - hit[1], dl = Math.hypot(dx, dy) || 1;
          const sp = 0.45 + r() * 0.6;
          pieces.push({ el, shade, d: dl / far, dir: [dx / dl + (r() - 0.5) * 0.5, dy / dl + (r() - 0.5) * 0.5], sp, z: 260 + r() * 820,
            ax: [r() - 0.5, r() - 0.5, (r() - 0.5) * 0.6], turn: 80 + r() * 300, drop: 0.12 + r() * 0.22 });
        }
      }
      // the cracks: along the rays first, out from the middle, then round the rings
      const seg2 = (a, b, at) => {
        const p = document.createElementNS(NS, 'path'), len = Math.hypot(b[0] - a[0], b[1] - a[1]);
        p.setAttribute('d', 'M' + a[0].toFixed(1) + ' ' + a[1].toFixed(1) + 'L' + b[0].toFixed(1) + ' ' + b[1].toFixed(1));
        p.style.strokeDasharray = len.toFixed(1); p.style.strokeDashoffset = len.toFixed(1);
        crack.appendChild(p); cracks.push({ p, len, at });
      };
      for (let m = 0; m < RINGS.length; m++) for (let k = 0; k < N; k++) {
        seg2(V[m][k], V[m + 1][k], m / RINGS.length * 0.75);
        if (m > 0 && m < 4) seg2(V[m][k], V[m][(k + 1) % N], 0.25 + m / RINGS.length * 0.75);
      }
      shock.style.left = hit[0] + 'px'; shock.style.top = hit[1] + 'px';
    }
    let crossed = false, built = false, size = '';
    // p: 0, the old page whole; .14, cracked all over; after that, broken and flying; 1, gone
    function set(p) {
      const key = pin.clientWidth + 'x' + pin.clientHeight;
      if (p > 0 && (!built || key !== size)) { build(); built = true; size = key; }
      if (!built) return;
      const C = 0.14;
      // cracking
      const ck = seg(p, 0.005, C);
      crack.style.opacity = p < C ? 1 : 0;
      for (const c of cracks) c.p.style.strokeDashoffset = (c.len * (1 - clamp((ck - c.at) / 0.25, 0, 1))).toFixed(1);
      // the old page shivers, just before it goes
      const shiver = seg(p, C - 0.05, C) * (p < C ? 1 : 0);
      plain.style.transform = shiver ? 'translate(' + (Math.sin(p * 900) * 3 * shiver).toFixed(2) + 'px,' + (Math.cos(p * 1300) * 2 * shiver).toFixed(2) + 'px)' : '';
      const broken = p >= C && p < 1;
      plain.style.visibility = p >= C ? 'hidden' : 'visible';
      plain.setAttribute('aria-hidden', p >= C ? 'true' : 'false');
      box.style.visibility = broken ? 'visible' : 'hidden';
      if (broken && !snap) {
        // the spinning die of 1998, as it was when it broke
        try { snap = $('pl-spin').toDataURL(); box.querySelectorAll('.pl-snap').forEach((im) => { im.src = snap; }); } catch (e) { snap = 'none'; }
      }
      if (!broken) snap = null;
      if (broken) {
        for (const q of pieces) {
          const t = clamp((p - C - q.d * 0.2) / 0.62, 0, 1), e = Math.pow(t, 1.25);
          if (!t) { q.el.style.transform = ''; q.el.style.opacity = '1'; continue; }
          const x = q.dir[0] * e * Wd * q.sp, y = q.dir[1] * e * Ht * q.sp + e * e * Ht * q.drop;
          q.el.style.transform = 'translate3d(' + x.toFixed(1) + 'px,' + y.toFixed(1) + 'px,' + (e * q.z).toFixed(1) + 'px) rotate3d(' + q.ax.map((v) => v.toFixed(3)).join(',') + ',' + (e * q.turn).toFixed(1) + 'deg)';
          q.el.style.opacity = (1 - seg(t, 0.5, 1)).toFixed(3);
          q.shade.style.opacity = (Math.abs(Math.sin(e * q.turn * Math.PI / 180)) * 0.38).toFixed(3);
        }
      }
      // the ring that goes out as it breaks
      const sk = seg(p, C, C + 0.42);
      shock.style.opacity = sk > 0 && sk < 1 ? ((1 - sk) * 0.9).toFixed(3) : '0';
      shock.style.transform = 'translate(-50%, -50%) scale(' + (0.15 + outE(sk) * 5).toFixed(3) + ')';
      // the moment it goes: the die gets a shove, and the paper's dots ripple out
      if (p >= C && !crossed) {
        crossed = true;
        if (cube) cube.spin = [0.42, 0.16];
        ripple(hit[0], hit[1], 1.5);
      } else if (p < C - 0.02) crossed = false;
    }
    addEventListener('resize', () => { built = false; });
    return { set };
  })();

  // ---------------------------------------------------------------- the pieces, and what's on each
  // (the points are on each thing, in its own space: y up from the face it stands on, about 1 high)
  const FEAT = [
    { name: 'Linux and Prism', line: 'The engine', text: 'Debian underneath (Raspberry Pi OS on a Pi), with the drivers, Wi-Fi, Bluetooth and sound. On top, Prism, DiceOS\'s helper, does the real things: Wi-Fi, sound, files, power, updates and apps.',
      pts: [[[0.5, 0.62, 0.2], 'Debian underneath'], [[0.2, 0.32, 0.06], 'Drivers, Wi-Fi, Bluetooth, sound'], [[0, 1.0, 0], 'Prism, its helper']] },
    { name: 'The desktop', line: 'DiceWeb', text: 'Windows that snap, four desktops, the dock, widgets and the Dice Bar. On a TV it\'s DiceTV, made for the sofa.',
      pts: [[[-0.42, 0.98, 0.16], 'Windows that snap'], [[0.62, 0.86, -0.13], 'Four desktops'], [[0.26, 0.19, 0.5], 'The dock and widgets']] },
    { name: 'Lens', line: 'The browser', text: 'A real browser, in Dice\'s colours. Every site works, signing in and videos too, and every new tab is Dice\'s start page. Hold Esc and you\'re back.',
      pts: [[[-0.48, 0.84, 0.05], 'Every site works'], [[0.62, 0.32, 0.04], 'Dice\'s start page'], [[0.95, 0.95, 0.3], 'Hold Esc to come back']] },
    { name: 'Shield', line: 'Blocks what you don\'t want', text: 'No ads, pop-ups or trackers, in every website and every app. YouTube\'s too.',
      pts: [[[0, 0.62, 0.08], 'No ads, no pop-ups'], [[0.6, 0.55, 0.42], 'No trackers'], [[0, 0.86, 0], 'In every app']] },
    { name: 'Deuce', line: 'Your assistant', text: 'Ask anything, or tell it what to do. It listens and thinks on the computer itself.',
      pts: [[[0, 0.86, 0], 'Ask anything'], [[-0.42, 0.62, 0.15], 'Tell it what to do'], [[0.34, 0.09, 0], 'On the computer itself']] },
    { name: 'DiceLink', line: 'Your PC, anywhere', text: 'Your Dice PC on your laptop, from anywhere. Ring its doorbell and it wakes up, even when it\'s really off: a Raspberry Pi at home wakes it.',
      pts: [[[-0.2, 0.62, -0.1], 'Your PC, on your laptop'], [[0.3, 1.0, 0.2], 'From anywhere'], [[0.58, 0.16, 0.26], 'Ring to wake it']] },
    { name: 'The Store', line: 'Apps from Flathub', text: 'Apps from Flathub, in one click. Pick them on this page, and DiceOS installs them by itself the first time it\'s online.',
      pts: [[[0, 0.6, 0], 'Apps from Flathub'], [[0.41, 0.26, 0.41], 'Installed on the first start'], [[-0.62, 0.08, 0.6], 'Steam and games too']] },
    { name: 'Dice Cloud', line: 'Yours everywhere', text: 'Notes, Axiom and more, the same on every computer, locked with your own code.',
      pts: [[[0, 1.06, 0], 'On every computer'], [[0, 0.22, 0.26], 'Locked with your code'], [[-0.66, 0.36, 0.22], 'Notes, Axiom and more']] },
  ];
  const COLS = window.DiceCube ? DiceCube.COLS : FEAT.map(() => [[0.5, 0.5, 0.5]]);
  const FCOL = COLS.map((c) => hex(c[0]));
  // and everything it does: the ring round it when it bursts
  const FEATURES = [
    ['app', 'browser', 'Lens', 'A real browser, in Dice\'s colours'], ['app', 'store', 'Store', 'Apps from Flathub, in one click'],
    ['app', 'terminal', 'Terminal', 'A real one, and Dhruv\'s apps'], ['glyph', 'loop', 'Oops', 'Undo anything: a setting, a window, a file', '#ef5f74'],
    ['app', 'files', 'Files', 'Your files, the Trash, USB sticks'], ['glyph', 'search', 'Dice Bar', 'Ctrl + Space: apps, sums, timers', '#5a6cf0'],
    ['app', 'music', 'Music', 'Your songs, playing everywhere'], ['glyph', 'tv', 'DiceTV', 'Your world, full screen, for the sofa', '#7a4fd8'],
    ['app', 'notes', 'Notes', 'Notes that follow you round'], ['glyph', 'desktop', 'Four desktops', 'Room for everything you\'re doing', '#2f9e6e'],
    ['app', 'calendar', 'Axiom', 'Classes, homework, what\'s due'], ['glyph', 'bell', 'Lookouts', 'Keeps watch, and tells you when', '#e9a23b'],
    ['app', 'weather', 'Weather', 'Today, the hours, the week'], ['glyph', 'home', 'Dice Home', 'A clock and your lights, on the wall', '#2f9e6e'],
    ['app', 'channels', 'Live TV', 'Antenna channels, and the news live'], ['glyph', 'pad', 'Controllers', 'Xbox, PlayStation and Switch pads', '#3f6fd6'],
    ['app', 'gaming', 'Dice Gaming', 'Games from your own PC, streamed'], ['glyph', 'spark', 'Traced mode', 'Your world, painted by hand', '#c99a10'],
    ['app', 'photos', 'Photos', 'Your pictures, in albums'], ['glyph', 'warm', 'Night light', 'Warmer colours in the evening', '#ef6a1f'],
    ['app', 'sketch', 'Sketch', 'Draw, pixel by pixel'], ['glyph', 'chart', 'Smooth', 'Full speed, even on a Raspberry Pi', '#3a9d68'],
    ['app', 'code', 'Code', 'Write your own apps for Dice'], ['glyph', 'link', 'Dice Drop', 'Send a link to the TV', '#4f7fe0'],
    ['app', 'inputs', 'Inputs', 'Switch the TV to your PlayStation'], ['glyph', 'friends', 'gossip', 'Chat with friends, in the Terminal', '#d45d9a'],
    ['app', 'clock', 'Clock', 'Alarms, timers, the world\'s time'], ['glyph', 'keys', 'Shortcuts', 'A key for everything you do', '#66789c'],
    ['app', 'calculator', 'Calculator', 'Sums, units and money'], ['app', 'settings', 'Settings', 'Everything, in plain words'],
  ];
  const ring = $('ring'), labsEl = $('labs'), leads = $('leads');
  const glyphImg = (name, scale) => { const i = G.icon(name, '#ffffff', null, scale); const img = new Image(); img.src = i.url; img.alt = ''; return img; };
  const cards = G ? FEATURES.map(([kind, id, name, line, c], i) => {
    const el = document.createElement('div');
    el.className = 'fcard';
    if (kind === 'app') el.appendChild(G.appIconEl(id, 48));
    else { const t = document.createElement('div'); t.className = 'gtile'; t.style.background = 'linear-gradient(180deg, color-mix(in srgb, ' + c + ' 84%, #fff), ' + c + ')'; t.appendChild(glyphImg(id, 3)); el.appendChild(t); }
    const b = document.createElement('b'); b.textContent = name;
    const sp = document.createElement('span'); sp.textContent = line;
    el.append(b, sp);
    ring.appendChild(el);
    return { el, i };
  }) : [];
  $('c-ring-n').textContent = FEATURES.length + ' things, all of them in there the first time you switch it on.';
  // the names on each thing, with a line to what they name
  const NS = 'http://www.w3.org/2000/svg';
  const labs = [0, 1, 2].map(() => {
    const el = document.createElement('div');
    el.className = 'st-lab'; el.innerHTML = '<i></i><span></span>';
    labsEl.appendChild(el);
    const halo = document.createElementNS(NS, 'path'), line = document.createElementNS(NS, 'path'), dot = document.createElementNS(NS, 'circle');
    halo.setAttribute('class', 'halo'); dot.setAttribute('r', '3.5');
    leads.append(halo, line, dot);
    return { el, halo, line, dot };
  });
  // the rail down the side: one stop for each piece (click to go to it)
  const rail = $('rail');
  const F0 = 2.35, FD = 0.95, NF = FEAT.length, FEND = F0 + NF * FD, B0 = FEND, B1 = FEND + 1.6;
  const stops = FEAT.map((f, i) => {
    const b = document.createElement('button');
    b.type = 'button'; b.style.setProperty('--fc', FCOL[i]);
    b.innerHTML = '<span></span><i></i>';
    b.querySelector('span').textContent = f.name;
    b.setAttribute('aria-label', 'Go to ' + f.name);
    b.addEventListener('click', () => scrollTo({ top: story.offsetTop + (F0 + (i + 0.45) * FD) * innerHeight, behavior: still ? 'auto' : 'smooth' }));
    rail.appendChild(b);
    return b;
  });

  // ---------------------------------------------------------------- the dots on the paper
  // (they ripple out from the die when you throw it, and from each piece as it comes out, in its colours)
  const dg = dotsEl.getContext('2d');
  const ripples = [];
  let dotsDirty = true;
  function ripple(x, y, strength, pal) {
    if (still) return;
    ripples.push({ x, y, at: performance.now(), k: strength || 1, pal: pal || FCOL });
    if (ripples.length > 3) ripples.shift();
  }
  function drawDots(now) {
    const w = dotsEl.clientWidth, h = dotsEl.clientHeight, dpr = Math.min(2, devicePixelRatio || 1);
    if (dotsEl.width !== Math.round(w * dpr)) { dotsEl.width = Math.round(w * dpr); dotsEl.height = Math.round(h * dpr); dotsDirty = true; }
    while (ripples.length && now - ripples[0].at > 3200) ripples.shift();
    if (!dotsDirty && !ripples.length) return;
    dotsDirty = !!ripples.length;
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

  // ---------------------------------------------------------------- turning the die by hand
  let drag = null, scrolled = 0, hintSeen = false, revealed = false;
  pin.addEventListener('pointerdown', (e) => {
    if (!cube || e.button !== 0 || e.target.closest('a, button, input, form, .plain') || scrolled < 0.6) return;
    drag = { x: e.clientX, y: e.clientY, moved: 0, id: e.pointerId };
    try { pin.setPointerCapture(e.pointerId); } catch (er) { /* fine */ }
    pin.classList.add('grabbing');
  });
  pin.addEventListener('pointermove', (e) => {
    if (!drag || e.pointerId !== drag.id) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    drag.x = e.clientX; drag.y = e.clientY; drag.moved += Math.abs(dx) + Math.abs(dy);
    cube.drag(dx, dy);
    hintSeen = true;
  });
  const endDrag = (e) => {
    if (!drag || (e && e.pointerId !== drag.id)) return;
    cube.release();
    const c = cube.project(cube.place);
    if (drag.moved < 5) { cube.spin = [0.09, 0.03]; ripple(c[0], c[1], 1); }
    else if (Math.hypot(cube.spin[0], cube.spin[1]) > 0.03) ripple(c[0], c[1], Math.min(1.2, Math.hypot(cube.spin[0], cube.spin[1]) * 8));
    drag = null;
    pin.classList.remove('grabbing');
  };
  pin.addEventListener('pointerup', endDrag);
  pin.addEventListener('pointercancel', endDrag);

  // ---------------------------------------------------------------- where everything is, for how far down you are
  const copies = { hero: $('c-hero'), intro: $('c-intro'), feat: $('c-feat'), ring: $('c-ring'), end: $('c-end') };
  const show = (el, a, dy) => {
    el.style.opacity = a.toFixed(3);
    el.style.transform = (el.dataset.x || '') + 'translateY(' + ((1 - a) * (dy || 24)).toFixed(1) + 'px)';
    el.style.visibility = a > 0.01 ? 'visible' : 'hidden';
  };
  copies.end.dataset.x = 'translateX(-50%) ';
  let saying = -1, lastT = -1, lastI = -1, storyBox = { left: 0, top: 0, width: 1, height: 1 };
  const glow = $('stglow');
  function layout() {
    const r = story.getBoundingClientRect(), w = innerWidth, h = innerHeight, narrow = w < 760 || w < h * 0.9;
    const s = scrolled = clamp(-r.top / h, 0, 30);
    copies.feat.dataset.x = narrow ? '' : 'translateY(-50%) ';
    storyBox = { left: 0, top: 0, width: glc.clientWidth || w, height: glc.clientHeight || h };
    // the plain old page breaks (and the real header and dock come in); with less motion, it just fades
    const p0 = seg(s, 0.01, 0.95);
    if (SH) SH.set(p0);
    else {
      plain.style.opacity = (1 - p0).toFixed(3);
      plain.style.visibility = p0 >= 1 ? 'hidden' : 'visible';
      plain.setAttribute('aria-hidden', p0 >= 1 ? 'true' : 'false');
    }
    document.body.classList.toggle('plain-on', s < 0.55);
    // the paper's grid and dots only while the story's on the screen
    bg.style.opacity = (1 - seg(-r.bottom / h, -0.6, -0.1)).toFixed(3);
    const word = $('stword');
    word.style.opacity = (seg(s, 0.35, 1.05) * (1 - seg(s, 1.6, 2.1))).toFixed(3);
    word.style.transform = 'translateY(' + (-54 - (s - 1) * 6).toFixed(2) + '%)';
    // which piece is out, and how far along
    const inFeat = s >= F0 && s < FEND;
    const fi = inFeat ? Math.floor((s - F0) / FD) : -1, ft = inFeat ? (s - F0) / FD - fi : 0;
    const kL = ease(seg(s, 1.85, F0)) * (1 - ease(seg(s, FEND - 0.05, FEND + 0.35)));
    const burst = ease(seg(s, B0 + 0.1, B0 + 0.6)) * (1 - ease(seg(s, B1 - 0.45, B1)));
    const ringK = seg(s, B0 + 0.25, B0 + 0.6) * (1 - seg(s, B1 - 0.45, B1 - 0.1));
    const endK = ease(seg(s, B1, B1 + 0.35));
    const punch = seg(s, 0.13, 0.8), backOut = (t) => 1 + 2.4 * Math.pow(t - 1, 3) + 1.4 * Math.pow(t - 1, 2);
    let zoom = still ? lerp(0.62, 1, outE(seg(s, 0.2, 1.1))) : lerp(0.3, 1, backOut(punch));
    zoom = lerp(zoom, narrow ? 0.74 : 0.88, kL);
    zoom = lerp(zoom, 0.74, burst);
    zoom = lerp(zoom, 0.62, endK);
    zoom *= Math.min(1, (w / h) * (narrow ? 1.25 : 1.05));
    if (cube) {
      cube.feature(fi, ft);
      cube.place = V.lerp([0, 0, 0], narrow ? [-1.55, -0.3, 0] : [-1.3, 0, 0], kL);
      cube.hero = narrow ? [1.45, -0.1, 0.3] : [1.78, 0.2, 0.3];
      cube.burst = burst;
      cube.pitch = lerp(lerp(0.44, 0.5, kL), 0.38, burst);
      cube.zoom = zoom;
      cube.size = 1; cube.visible = true;
      cube.idle = !inFeat || fi < 0;
      cube.shift = [narrow ? 0 : w * (0.045 * kL + 0.08 * ringK), h * (narrow ? -0.15 * kL : 0.03) + h * 0.07 * ringK + h * 0.1 * endK];
    }
    // the words
    show(copies.hero, seg(s, 0.8, 1.15) * (1 - seg(s, 1.55, 1.8)));
    show(copies.intro, seg(s, 1.85, 2.05) * (1 - seg(s, 2.3, 2.45)));
    show(copies.ring, seg(s, B0 + 0.4, B0 + 0.65) * (1 - seg(s, B1 - 0.45, B1 - 0.25)));
    show(copies.end, seg(s, B1 + 0.05, B1 + 0.3), 30);
    $('hint').style.opacity = (hintSeen ? 0 : seg(s, 0.95, 1.2) * (1 - seg(s, 1.7, 1.9))).toFixed(3);
    // the piece that's out: its name, what it is, its colours on the page
    const fa = inFeat ? seg(ft, 0.18, 0.3) * (1 - seg(ft, 0.7, 0.82)) : 0;
    if (fi >= 0 && fi !== saying) {
      saying = fi;
      const f = FEAT[fi];
      $('c-feat-no').textContent = (fi + 1) + ' of ' + NF;
      $('c-feat-n').textContent = f.name; $('c-feat-l').textContent = f.line; $('c-feat-p').textContent = f.text;
      $('c-feat-c').innerHTML = '';
      f.pts.forEach(([, t]) => { const c = document.createElement('span'); c.textContent = t; $('c-feat-c').appendChild(c); });
      pin.style.setProperty('--fc', FCOL[fi]);
      bg.style.setProperty('--fc', FCOL[fi]);
    }
    show(copies.feat, fa);
    stops.forEach((b, i) => b.setAttribute('aria-current', String(i === fi)));
    rail.style.opacity = (seg(s, F0 - 0.25, F0) * (1 - seg(s, FEND - 0.1, FEND + 0.15))).toFixed(3);
    rail.style.visibility = s > F0 - 0.25 && s < FEND + 0.15 ? 'visible' : 'hidden';
    // a ripple from each piece as it comes out to face you
    if (cube && fi >= 0 && fi === lastI && lastT < 0.3 && ft >= 0.3) { const c = cube.project(cube.hero); ripple(c[0], c[1], 1, [FCOL[fi], hex(COLS[fi][1]), hex(COLS[fi][2])]); }
    lastT = ft; lastI = fi;
    if (!revealed && s > 0.85 && cube && !SH) { revealed = true; const c = cube.project(cube.place); ripple(c[0], c[1], 1.1); }
    // a soft light of its colour behind it
    if (cube && fi >= 0) {
      const c = cube.project(cube.hero);
      glow.style.transform = 'translate(' + c[0].toFixed(1) + 'px,' + c[1].toFixed(1) + 'px)';
    }
    glow.style.opacity = (fa * 0.9).toFixed(3);
    // the names on the thing, each with a line to it
    const named = inFeat && cube && cube.pose() ? seg(ft, 0.32, 0.42) * (1 - seg(ft, 0.6, 0.66)) : 0;
    if (named > 0 && !narrow) {
      // each name above its point, with a line down to it; if it would cover another, it goes up a row
      const f = FEAT[fi], done = [];
      const pts = f.pts.map(([o]) => cube.point(o));
      const order = [0, 1, 2].sort((a, b) => pts[a][1] - pts[b][1]);
      for (const i of order) {
        const lb = labs[i], [ax, ay] = pts[i];
        lb.el.querySelector('span').textContent = f.pts[i][1];
        lb.el.style.setProperty('--pc', FCOL[fi]);
        const tw = lb.el.offsetWidth, th = lb.el.offsetHeight;
        const left = clamp(ax - tw / 2, 8, w - tw - 70);
        let ly = ay - 40;
        for (let k = 0; k < 6 && done.some((r) => left < r[2] + 8 && left + tw > r[0] - 8 && ly > r[1] - 6 && ly - th < r[3] + 6); k++) ly -= th + 10;
        done.push([left, ly - th, left + tw, ly]);
        const grow = clamp(named * 1.6 - i * 0.15, 0, 1), ey = ay + (ly - ay) * grow;
        const dd = 'M' + ax.toFixed(1) + ' ' + ay.toFixed(1) + 'L' + clamp(ax, left + 8, left + tw - 8).toFixed(1) + ' ' + ey.toFixed(1);
        lb.line.setAttribute('d', dd); lb.halo.setAttribute('d', dd);
        lb.dot.setAttribute('cx', ax.toFixed(1)); lb.dot.setAttribute('cy', ay.toFixed(1));
        lb.el.style.transform = 'translate(' + left.toFixed(1) + 'px,' + (ly - th).toFixed(1) + 'px)';
        lb.el.style.opacity = seg(grow, 0.7, 1).toFixed(3);
      }
      leads.style.opacity = '1';
    } else { leads.style.opacity = '0'; labs.forEach((lb) => { lb.el.style.opacity = '0'; }); }
    // the ring of everything it does, round it as it bursts
    const R = seg(s, B0 + 0.3, B1 - 0.1), ringIn = seg(s, B0 + 0.3, B0 + 0.6) * (1 - seg(s, B1 - 0.4, B1 - 0.1));
    const n = cards.length, half = Math.ceil(n / 2), rad = clamp(w * 0.4, 300, 700), rowY = w < 700 ? 100 : 112;
    const turn = -R * 250 - 30;
    ring.style.left = narrow ? '' : 'calc(50% + ' + (0.08 * w * ringK).toFixed(1) + 'px)';
    ring.style.top = narrow ? '' : 'calc(60% + ' + (h * 0.03 * ringK).toFixed(1) + 'px)';
    ring.style.transform = (w < 700 ? 'scale(.68) ' : '') + 'translateZ(' + (-rad * 0.95).toFixed(0) + 'px) rotateX(-7deg) rotateY(' + turn.toFixed(2) + 'deg)';
    ring.parentNode.style.opacity = ringIn.toFixed(3);
    ring.parentNode.style.visibility = ringIn > 0.01 ? 'visible' : 'hidden';
    if (ringIn > 0.01) {
      for (const cd of cards) {
        const row = cd.i % 2, a = Math.floor(cd.i / 2) * (360 / half) + row * (180 / half);
        cd.el.style.transform = 'rotateY(' + a.toFixed(2) + 'deg) translateZ(' + rad.toFixed(0) + 'px) translateY(' + ((row ? 1 : -1) * rowY) + 'px)';
        cd.el.style.opacity = (0.15 + 0.85 * Math.max(0, Math.cos((a + turn) * Math.PI / 180))).toFixed(3);
      }
    }
    return s;
  }

  // ---------------------------------------------------------------- after the story: down into the computer
  const work = $('work'), stageEl = $('bstage');
  let landed = false, landBox = null;
  function landing(s) {
    if (!cube) return 1;
    const h = innerHeight, wt = work.getBoundingClientRect().top;
    const L = clamp((h - wt) / (h * 0.85), 0, 1);
    if (L <= 0 || !rig) return L;
    const sb = stageEl.getBoundingClientRect();
    rig.setBox({ left: sb.left, top: sb.top, width: sb.width, height: sb.height });
    const hrt = rig.heart();
    const e = ease(L);
    // from where it was at the end of the story, along a curve, getting smaller, into the heart of the computer
    const z0 = cube.zoom, sh0 = cube.shift.slice(), c0 = cube.project(cube.place);
    const u0 = cube.unit();
    const tx = sb.left + hrt.x, ty = sb.top + hrt.y;
    const bend = Math.sin(e * Math.PI) * innerWidth * 0.06;
    const x = lerp(c0[0], tx, e) + bend, y = lerp(c0[1], ty, e);
    const u = u0 * Math.pow(Math.max(0.0001, hrt.r) / u0, e);
    cube.zoom = z0 * u / u0;
    cube.shift = [sh0[0] + x - c0[0], sh0[1] + y - c0[1]];
    cube.idle = false;
    if (Q) cube.q = Q.slerp(cube.q, Q.mul(Q.axis([0, 1, 0], e * Math.PI * 1.5), DiceCube.REST), 0.2);
    cube.visible = L < 0.985;
    return L;
  }

  // ---------------------------------------------------------------- watch it work: the Pi, or the PC
  const W = initWork();

  // ---------------------------------------------------------------- one loop draws it all, while any of it is on the screen
  let raf = 0, storyOn = true, workOn = false, cleared = false;
  function loop(now) {
    raf = 0;
    const s = layout();
    const L = s > B1 - 0.1 ? landing(s) : 0;
    if (L >= 0.985 && !landed) { landed = true; if (rig) rig.flash = 1.2; W.landed(); }
    if (L < 0.9) landed = false;
    const flying = cube && L > 0 && L < 0.985;
    if (!storyOn && !workOn && !flying) {
      if (stage && !cleared) { stage.begin(now); cleared = true; }
      return;
    }
    cleared = false;
    if (stage && stage.begin(now)) {
      if (workOn && rig) W.frame(now);
      if (cube && (storyOn || flying)) cube.frame(now, storyBox);
    }
    drawDots(now);
    raf = requestAnimationFrame(loop);
  }
  const kick = () => { if (!raf) raf = requestAnimationFrame(loop); };
  new IntersectionObserver((es) => { storyOn = es[0].isIntersecting; kick(); }).observe(story);
  new IntersectionObserver((es) => { workOn = es[0].isIntersecting; kick(); W.visible(workOn); }, { threshold: 0.01 }).observe(stageEl);
  addEventListener('scroll', kick, { passive: true });
  addEventListener('resize', () => { dotsDirty = true; kick(); });
  // the PC's drawing is big: get it ready while the page is quiet
  if (rig) setTimeout(() => { (window.requestIdleCallback || setTimeout)(() => { try { rig.prepare(); } catch (e) { /* later */ } }); }, 2500);
  kick();

  // =====================================================================================================
  function initWork() {
    const none = { frame() {}, visible() {}, landed() {} };
    const tagsEl = $('rtags'), lines = $('rlines'), log = $('log'), tvs = $('tvs'), desk = $('desk'), win = $('win'), toast = $('toast');
    if (!stageEl) return none;
    if (!rig) stageEl.classList.add('nogl');
    // the parts that do things: which light they are in the drawing, a name, a point to name it from (and
    // which way it moves when the PC's taken apart)
    const OFF = { ram: [0, 0, 1.05], pump: [0, 0, 1.35], gpu: [0, -0.05, 1.65], rad: [0, 0.2, 2.1], front: [-1.05, 0, 0], shroud: [0, -0.02, 1.45] };
    const DEV = {
      pi: {
        name: 'Raspberry Pi 4', scan: [0.2, 0.75, 1],
        parts: {
          soc: [0, 'Processor', [-1.2, 0.2, -0.1]], ram: [1, 'Memory', [0.55, 0.12, -0.1]], wifi: [2, 'Wi-Fi and Bluetooth', [-3.1, 0.16, -1.25]],
          usb1: [3, 'USB', [3.6, 1.62, -1.75]], kb: [3, 'Keyboard', [6.4, 1.3, -1.75]], usb2: [4, 'USB 3', [3.6, 1.62, 0.02]], eth: [5, 'Ethernet', [3.55, 1.38, 1.82]],
          usbc: [6, 'Power (USB-C)', [-3.13, 0.34, 2.45]], hdmi0: [7, 'HDMI, to the TV', [-1.65, 0.32, 2.45]], audio: [8, 'Sound', [1.15, 0.62, 2.25]],
          sd: [9, 'microSD card', [-4.55, -0.2, 0]], gpio: [10, 'The pins', [-1.0, 0.86, -2.45]],
        },
        tbit: { pwr: 0, sd: 1, ram: 2, wifi: 3, usb: 4, usb2: 5, eth: 6, hdmi: 7, audio: 8, gpio: 9 },
        act: 11,
        scen: [
          { key: 'on', name: 'Switch it on', c: '#f06b1f', steps: [
            ['0.0 s', ['usbc'], ['pwr'], 'Power: 5 volts come in through USB-C', { tv: 'off', pwr: 1 }],
            ['0.4 s', ['soc', 'sd'], ['sd'], 'The processor wakes up and reads the microSD card', { act: 1 }],
            ['2.1 s', ['soc', 'ram'], ['ram', 'sd'], 'Linux starts, in the memory', { tv: 'boot', act: 1 }],
            ['4.8 s', ['soc', 'wifi', 'usb1', 'usb2'], ['wifi', 'usb', 'usb2'], 'Linux finds the Wi-Fi, the USB ports and the screen', { tv: 'boot' }],
            ['9.5 s', ['soc', 'ram'], ['ram'], 'Prism, DiceOS\'s helper, starts', { tv: 'boot', act: 1 }],
            ['14 s', ['soc', 'hdmi0'], ['hdmi'], 'The graphics part of the processor draws the desktop', { tv: 'desk' }],
            ['19 s', ['hdmi0'], ['hdmi'], 'DiceWeb is on the TV', { tv: 'desk' }]] },
          { key: 'key', name: 'Press a key', c: '#2f8fe0', steps: [
            ['0 ms', ['kb'], [], 'You press D on the keyboard', { tv: 'desk', win: 'type', text: '' }],
            ['1 ms', ['usb1', 'soc'], ['usb'], 'USB tells the processor (it asks a thousand times a second)', {}],
            ['3 ms', ['soc', 'ram'], ['ram'], 'Linux hands the key to cage, the screen\'s keeper, then to Chromium', {}],
            ['6 ms', ['soc', 'ram'], ['ram'], 'DiceWeb puts a D in the box you\'re typing in', {}],
            ['11 ms', ['soc', 'hdmi0'], ['hdmi'], 'The graphics part draws it', { text: 'D' }],
            ['16 ms', ['hdmi0'], ['hdmi'], 'It\'s on the TV, one frame after you pressed it', { text: 'D' }]] },
          { key: 'web', name: 'Open a website', c: '#6fbf4a', steps: [
            ['0 ms', ['kb', 'usb1', 'soc'], ['usb'], 'You type an address into Lens', { tv: 'desk', win: 'web0' }],
            ['20 ms', ['soc', 'wifi'], ['wifi'], 'The Wi-Fi asks the website for its page', {}],
            ['180 ms', ['wifi', 'soc', 'ram'], ['wifi', 'ram'], 'The page comes back, and Shield takes out the ads and trackers', {}],
            ['260 ms', ['soc', 'ram'], ['ram'], 'Chromium lays it out, in a Lens tab', {}],
            ['300 ms', ['soc', 'hdmi0'], ['hdmi'], 'And draws it', { win: 'web' }]] },
          { key: 'video', name: 'Play a video', c: '#b07de8', steps: [
            ['0 s', ['wifi', 'soc'], ['wifi'], 'The video streams in over Wi-Fi, a few seconds ahead', { tv: 'desk', win: '' }],
            ['0.1 s', ['soc', 'ram'], ['ram'], 'The video part of the processor unpacks each picture', {}],
            ['0.2 s', ['soc', 'hdmi0'], ['hdmi'], '60 pictures a second go out to the TV', { tv: 'video' }],
            ['0.2 s', ['hdmi0', 'audio'], ['hdmi', 'audio'], 'The sound goes with them, down the same cable', { tv: 'video' }]] },
          { key: 'bell', name: 'Ring the doorbell', c: '#f2607a', steps: [
            ['0 s', ['wifi'], ['wifi'], 'Your laptop rings DiceLink\'s doorbell, from far away', { tv: 'off', win: '' }],
            ['2 s', ['wifi', 'soc'], ['wifi'], 'Prism hears it, even with the screen off', {}],
            ['2.1 s', ['soc', 'hdmi0'], ['hdmi'], 'It wakes the TV, over the HDMI cable', { tv: 'desk' }],
            ['3 s', ['soc', 'hdmi0'], ['hdmi'], 'Ding-dong: "someone rang the doorbell"', { toast: 'DiceLink: someone rang the doorbell. You\'ll be asked before it connects.' }],
            ['9 s', ['wifi', 'soc'], ['wifi'], 'You say yes, and your laptop shows this screen', { toast: '' }]] },
          { key: 'app', name: 'Install an app', c: '#1fb5a5', steps: [
            ['0 s', ['kb', 'usb1', 'soc'], ['usb'], 'You pick an app in the Store', { tv: 'desk', win: 'store', prog: 0 }],
            ['0.3 s', ['wifi', 'soc'], ['wifi'], 'Prism asks Flathub for it', { prog: 12 }],
            ['4 s', ['wifi', 'soc', 'ram'], ['wifi', 'ram'], 'It comes down over Wi-Fi', { prog: 55 }],
            ['31 s', ['soc', 'sd'], ['sd'], 'And goes onto the microSD card', { prog: 90, act: 1 }],
            ['38 s', ['soc', 'hdmi0'], ['hdmi'], 'Installed. It\'s with your apps', { prog: 100 }]] },
        ],
        specs: [
          ['4', 'cores', 'Processor', 'Broadcom BCM2711: four 64-bit Cortex-A72 cores at 1.8 GHz', '#f06b1f'],
          ['8', 'GB at most', 'Memory', '1, 2, 4 or 8 GB of LPDDR4', '#e5544a'],
          ['4K', '', 'Screens', 'Two micro HDMI ports, up to 4K at 60 frames a second', '#6fbf4a'],
          ['5', 'Wi-Fi', 'Connections', 'Wi-Fi 5, Bluetooth 5.0, Gigabit Ethernet, two USB 3 ports', '#2f8fe0'],
        ],
      },
      pc: {
        name: 'Gaming PC', scan: [1, 0.35, 0.75],
        parts: {
          cpu: [0, 'Ryzen 7 9850X3D', [1.15, 3.95, -0.3], 'pump'], ram: [1, 'Corsair RGB DDR5, 32 GB', [0.56, 4.55, -0.26], 'ram'],
          gpu: [2, 'GeForce RTX 5080', [0.1, 2.84, 0.6], 'gpu'], out: [2, 'To the screen', [2.15, 2.6, 0.35], 'gpu'],
          ssd: [3, 'NVMe drive (DiceOS)', [1.42, 3.18, -0.69]], psu: [4, 'Power supply', [-0.6, 1.17, 0.9], 'shroud'],
          board: [5, 'ASUS motherboard', [0.45, 2.1, -0.66]], io: [6, 'USB and Ethernet, at the back', [1.87, 4.45, -0.4]],
          fans: [8, 'Fans', [-1.99, 4.15, 0.45], 'front'], cooler: [10, 'Liquid cooler, 360 mm', [-0.6, 4.45, 0.85], 'rad'],
        },
        tbit: { pwr: 0, ram: 1, pcie: 2, m2: 3, chip: 4, usb: 5, net: 6 },
        act: -1,
        scen: [
          { key: 'on', name: 'Switch it on', c: '#f06b1f', steps: [
            ['0.0 s', ['psu', 'board'], ['pwr'], 'You press the button: the power supply wakes the board', { tv: 'off', on: 0 }],
            ['0.3 s', ['fans', 'cooler'], ['pwr'], 'The fans and the pump spin up, and the lights come on', { on: 1 }],
            ['1 s', ['cpu', 'ram'], ['ram'], 'The board checks the processor and the 32 GB of memory', {}],
            ['6 s', ['cpu', 'ssd'], ['m2'], 'It finds DiceOS on the NVMe drive, and starts it', { tv: 'boot' }],
            ['8 s', ['cpu', 'ram'], ['ram'], 'Linux starts in the memory, then Prism, DiceOS\'s helper', { tv: 'boot' }],
            ['11 s', ['cpu', 'gpu'], ['pcie'], 'The RTX 5080 draws the desktop', { tv: 'desk' }],
            ['12 s', ['gpu', 'out'], ['pcie'], 'DiceWeb is on the screen', { tv: 'desk' }]] },
          { key: 'game', name: 'Play a game', c: '#e5544a', steps: [
            ['0 ms', ['io', 'cpu'], ['usb'], 'A game from Steam (it\'s on Flathub). You move the mouse: USB tells the processor', { tv: 'game' }],
            ['1 ms', ['cpu', 'ram'], ['ram'], 'The game works out what happens next; 96 MB of cache on the processor keeps it close', {}],
            ['2 ms', ['cpu', 'gpu'], ['pcie'], 'It hands the picture to the graphics card', {}],
            ['4 ms', ['gpu'], ['pcie'], '10,752 cores draw it, lights, shadows and all', {}],
            ['7 ms', ['gpu', 'out'], [], 'It goes out to the screen, and the next one\'s already on its way', { tv: 'game' }]] },
          { key: 'web', name: 'Open a website', c: '#6fbf4a', steps: [
            ['0 ms', ['io', 'cpu'], ['usb'], 'You type an address into Lens', { tv: 'desk', win: 'web0' }],
            ['15 ms', ['cpu', 'io'], ['net'], 'Ethernet asks the website for its page', {}],
            ['120 ms', ['io', 'cpu', 'ram'], ['net', 'ram'], 'The page comes back, and Shield takes out the ads and trackers', {}],
            ['150 ms', ['cpu', 'ram'], ['ram'], 'Chromium lays it out, in a Lens tab', {}],
            ['170 ms', ['gpu', 'out'], ['pcie'], 'And the graphics card draws it', { win: 'web' }]] },
          { key: 'bell', name: 'Ring the doorbell', c: '#f2607a', steps: [
            ['0 s', [], [], 'The PC is off. Your laptop rings DiceLink\'s doorbell, from far away', { tv: 'off', win: '', on: 0 }],
            ['1 s', ['io'], ['net'], 'A Raspberry Pi at home sends it a Wake-on-LAN packet, down the Ethernet cable', {}],
            ['1.2 s', ['psu', 'board'], ['pwr', 'chip'], 'The board wakes, and switches the power on', { on: 1 }],
            ['14 s', ['cpu', 'ssd'], ['m2'], 'DiceOS starts', { tv: 'boot' }],
            ['22 s', ['gpu', 'out'], ['pcie'], 'Ding-dong: "someone rang the doorbell"', { tv: 'desk', toast: 'DiceLink: someone rang the doorbell. You\'ll be asked before it connects.' }],
            ['24 s', ['io', 'cpu'], ['net'], 'You say yes, and your laptop shows this screen', { toast: '' }]] },
          { key: 'app', name: 'Install an app', c: '#1fb5a5', steps: [
            ['0 s', ['io', 'cpu'], ['usb'], 'You pick an app in the Store', { tv: 'desk', win: 'store', prog: 0 }],
            ['0.2 s', ['io', 'cpu'], ['net', 'chip'], 'Prism asks Flathub for it', { prog: 12 }],
            ['2 s', ['io', 'ram'], ['net', 'ram'], 'It comes down over Ethernet', { prog: 60 }],
            ['6 s', ['cpu', 'ssd'], ['m2'], 'And goes onto the NVMe drive', { prog: 92 }],
            ['7 s', ['gpu', 'out'], ['pcie'], 'Installed. It\'s with your apps', { prog: 100 }]] },
          { key: 'key', name: 'Press a key', c: '#2f8fe0', steps: [
            ['0 ms', ['io'], ['usb'], 'You press D on the keyboard', { tv: 'desk', win: 'type', text: '' }],
            ['1 ms', ['io', 'cpu'], ['usb'], 'USB tells the processor', {}],
            ['2 ms', ['cpu', 'ram'], ['ram'], 'Linux hands the key to cage, the screen\'s keeper, then to Chromium', {}],
            ['4 ms', ['cpu', 'ram'], ['ram'], 'DiceWeb puts a D in the box you\'re typing in', {}],
            ['6 ms', ['gpu', 'out'], ['pcie'], 'The graphics card draws it', { text: 'D' }],
            ['8 ms', ['gpu', 'out'], ['pcie'], 'It\'s on the screen, about a frame after you pressed it', { text: 'D' }]] },
        ],
        specs: [
          ['8', 'cores', 'AMD Ryzen 7 9850X3D', '16 threads, up to 5.6 GHz, 96 MB of L3 cache (3D V-Cache), 120 W', '#f06b1f'],
          ['10,752', 'CUDA cores', 'NVIDIA GeForce RTX 5080', '16 GB of GDDR7 at 960 GB/s, 360 W', '#7ac943'],
          ['32', 'GB', 'Corsair RGB DDR5', 'Two 16 GB sticks, each with a light bar', '#b07de8'],
          ['AM5', '', 'ASUS motherboard', 'A PCIe x16 slot for the card, M.2 for the NVMe drive', '#2f8fe0'],
        ],
      },
    };
    let dev = 'pi', D = DEV.pi;
    const tags = {};
    function makeTags() {
      tagsEl.innerHTML = ''; lines.innerHTML = '';
      for (const k of Object.keys(tags)) delete tags[k];
      for (const [k, [, name]] of Object.entries(D.parts)) {
        const t = document.createElement('div'); t.className = 'ptag'; t.textContent = name; tagsEl.appendChild(t);
        const l = document.createElementNS(NS, 'path'); lines.appendChild(l);
        tags[k] = { t, l };
      }
    }
    let lit = [];
    function anchor(k) {
      const a = D.parts[k][2], o = D.parts[k][3];
      if (!o || !rig) return a;
      const off = OFF[o], x = rig.explode;
      return [a[0] + off[0] * x, a[1] + off[1] * x, a[2] + off[2] * x];
    }
    function place() {
      if (!rig) return;
      const Wd = stageEl.clientWidth, done = [];
      const showing = rig.kind === dev && rig.build > 0.9;
      const on = Object.entries(tags).filter(([k, { t, l }]) => {
        const yes = showing && lit.includes(k);
        t.classList.toggle('on', yes); l.style.opacity = yes ? '1' : '0';
        return yes;
      }).map(([k, tg]) => ({ k, ...tg, at: rig.project(anchor(k)) })).sort((a, b) => a.at[1] - b.at[1]);
      // each name sits above its part; if it would cover one already placed, it goes up a row
      for (const g of on) {
        const [x, y] = g.at, tw = g.t.offsetWidth, th = g.t.offsetHeight;
        const left = Math.max(4, Math.min(Wd - tw - 4, x - tw / 2));
        let ly = y - 46;
        for (let n = 0; n < 6 && done.some((r) => left < r[2] + 6 && left + tw > r[0] - 6 && ly > r[1] - 4 && ly - th < r[3] + 4); n++) ly -= th + 8;
        ly = Math.max(ly, th + 4);   // (never above its box, over the buttons)
        done.push([left, ly - th, left + tw, ly]);
        g.t.style.transform = 'translate(' + left.toFixed(1) + 'px,' + (ly - th).toFixed(1) + 'px)';
        g.l.setAttribute('d', 'M' + x.toFixed(1) + ' ' + y.toFixed(1) + 'V' + ly.toFixed(1));
      }
    }
    // ---- the TV ----
    const tvd = $('tvdie');
    if (tvd && G) tvd.getContext('2d').drawImage(G.die(16, null, { key: 'tv' }), 0, 0);
    $('tvdock').innerHTML = ['#ff707a', '#f5c431', '#8fd16a', '#2bc4b2', '#3a9be8', '#d39cf5'].map((c) => '<i style="background:linear-gradient(180deg,color-mix(in srgb,' + c + ' 80%,#fff),' + c + ')"></i>').join('');
    // ---- turning it ----
    let dragging = null;
    stageEl.addEventListener('pointerdown', (e) => { if (!rig || e.button !== 0 || e.target.closest('button')) return; dragging = { x: e.clientX, y: e.clientY }; rig.drag = true; try { stageEl.setPointerCapture(e.pointerId); } catch (er) { /* fine */ } stageEl.classList.add('grabbing'); });
    stageEl.addEventListener('pointermove', (e) => { if (!dragging) return; rig.drag2(e.clientX - dragging.x, e.clientY - dragging.y); dragging.x = e.clientX; dragging.y = e.clientY; });
    const up = () => { if (!dragging) return; dragging = null; rig.drag = false; stageEl.classList.remove('grabbing'); };
    stageEl.addEventListener('pointerup', up); stageEl.addEventListener('pointercancel', up);
    // ---- the computer, and the things to do on it ----
    const buttons = $('scen'), devBtns = $('devs'), pcctl = $('pcctl'), specs = $('specs');
    let cur = -1, step = -1, timer = 0, visible = false, chosen = false;
    const state = { tv: 'off', win: '', text: '', toast: '', prog: 0, pwr: 0, act: 0, on: 1 };
    function tv() {
      for (const el of tvs.children) el.classList.toggle('on', el.dataset.s === state.tv);
      if (state.win) desk.setAttribute('data-w', state.win); else desk.removeAttribute('data-w');
      if (state.toast) { desk.setAttribute('data-toast', ''); toast.textContent = state.toast; } else desk.removeAttribute('data-toast');
      if (state.win === 'type') { win.innerHTML = '<div>Notes</div><div class="box"></div>'; win.querySelector('.box').textContent = state.text; }
      else if (state.win === 'web0' || state.win === 'web') win.innerHTML = state.win === 'web' ? '<div class="page"><i></i><i></i><i></i><i style="width:70%"></i><i></i></div>' : '<div class="box">djp7.pythonanywhere.com</div>';
      else if (state.win === 'store') win.innerHTML = '<div>Store</div><div style="font-weight:400;color:#555">Installing…</div><div class="prog"><i style="--p:' + state.prog + '%"></i></div>';
    }
    function scenButtons() {
      buttons.innerHTML = '';
      D.scen.forEach((sc, i) => {
        const b = document.createElement('button');
        b.type = 'button'; b.textContent = sc.name;
        b.addEventListener('click', () => { play(i, true); });
        buttons.appendChild(b);
      });
    }
    // the spec sheet, its numbers counting up
    function specSheet() {
      specs.innerHTML = '';
      D.specs.forEach(([big, unit, what, more, c]) => {
        const d = document.createElement('div'); d.className = 'spec'; d.style.setProperty('--sc', c);
        d.innerHTML = '<b><span class="n"></span><small></small></b><span class="what"></span><span class="more"></span>';
        d.querySelector('.n').textContent = big; d.querySelector('.n').dataset.to = big;
        d.querySelector('small').textContent = unit;
        d.querySelector('.what').textContent = what; d.querySelector('.more').textContent = more;
        specs.appendChild(d);
      });
      countUp();
    }
    function countUp() {
      if (still) return;
      const els = [...specs.querySelectorAll('.n')].filter((el) => /^[\d,.]+$/.test(el.dataset.to));
      const t0 = performance.now();
      const tick = (now) => {
        const k = ease(Math.min(1, (now - t0) / 1100));
        for (const el of els) {
          const to = parseFloat(el.dataset.to.replace(/,/g, '')), dec = (el.dataset.to.split('.')[1] || '').length;
          const v = to * k;
          el.textContent = dec ? v.toFixed(dec) : Math.round(v).toLocaleString('en-US');
        }
        if (k < 1) requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    }
    function setDev(d) {
      if (!DEV[d]) return;
      dev = d; D = DEV[d];
      devBtns.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.d === d)));
      pcctl.hidden = d !== 'pc';
      stageEl.setAttribute('aria-label', d === 'pc' ? 'A gaming PC, in 3D: drag it to turn it round.' : 'A Raspberry Pi 4, in 3D: drag it to turn it round.');
      $('work-p').textContent = d === 'pc'
        ? 'A gaming PC running DiceOS: a GeForce RTX 5080, a Ryzen 7 9850X3D and 32 GB of Corsair RGB memory on an ASUS board. Pick something to do, or watch it go through them.'
        : 'A Raspberry Pi running DiceOS, and what happens inside it when you use it. Pick something to do, or watch it go through them.';
      if (rig) { rig.show(d); rig.scan = D.scan; rig.on = 1; rig.explodeTo = 0; }
      $('apart').setAttribute('aria-pressed', 'false');
      makeTags(); scenButtons(); specSheet();
      play(0, false);
    }
    devBtns.querySelectorAll('button').forEach((b) => b.addEventListener('click', () => { chosen = true; setDev(b.dataset.d); }));
    // the PC's lights, and taking it apart
    const hexRGB = (c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16) / 255);
    const modes = $('lights');
    modes.querySelectorAll('button').forEach((b) => b.addEventListener('click', () => {
      modes.querySelectorAll('button').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
      if (rig) rig.mode = +b.dataset.m;
      $('swatches').hidden = b.dataset.m !== '2';
    }));
    $('swatches').querySelectorAll('button').forEach((b) => b.addEventListener('click', () => {
      $('swatches').querySelectorAll('button').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
      if (rig) { rig.rgb = hexRGB(b.dataset.c); rig.mode = 2; }
    }));
    $('apart').addEventListener('click', (e) => {
      const on = e.currentTarget.getAttribute('aria-pressed') !== 'true';
      e.currentTarget.setAttribute('aria-pressed', String(on));
      e.currentTarget.textContent = on ? 'Put it back together' : 'Take it apart';
      if (rig) rig.explodeTo = on ? 1 : 0;
    });
    function play(i, byHand) {
      clearTimeout(timer);
      chosen = !!byHand || chosen;
      cur = i; step = -1;
      const sc = D.scen[i];
      if (rig) rig.col = hexRGB(sc.c);
      log.style.setProperty('--pc', sc.c);
      stageEl.style.setProperty('--pc', sc.c);
      buttons.querySelectorAll('button').forEach((b, k) => b.setAttribute('aria-pressed', String(k === i)));
      log.innerHTML = '';
      if (sc.key === 'on') Object.assign(state, { tv: 'off', win: '', text: '', toast: '', prog: 0, pwr: 0 });
      else state.pwr = 1;
      next();
    }
    function next() {
      const sc = D.scen[cur];
      step++;
      if (step >= sc.steps.length) {
        timer = setTimeout(() => { if (visible) play((cur + 1) % D.scen.length); }, chosen ? 4200 : 1800);
        return;
      }
      const [at, parts, trs, words, st] = sc.steps[step];
      state.act = 0;
      Object.assign(state, st);
      lit = parts;
      if (rig) {
        let m = 0;
        for (const k of parts) m |= 1 << D.parts[k][0];
        if (state.act && D.act >= 0) m |= 1 << D.act;
        rig.lit = m;
        rig.tr = trs.reduce((a, k) => a | (1 << D.tbit[k]), 0);
        if (dev === 'pc') rig.on = state.on ? 1 : 0;
      }
      tv();
      const li = document.createElement('li');
      li.innerHTML = '<time></time><span></span>';
      li.querySelector('time').textContent = at;
      li.querySelector('span').textContent = words;
      log.appendChild(li);
      while (log.children.length > 6) log.firstChild.remove();
      timer = setTimeout(next, still ? 2200 : 1700);
    }
    setDev('pi');
    let specsSeen = false;
    return {
      frame(now) {
        const b = stageEl.getBoundingClientRect();
        rig.frame(now, { left: b.left, top: b.top, width: b.width, height: b.height });
        place();
      },
      visible(v) {
        visible = v;
        if (v && !specsSeen) { specsSeen = true; countUp(); }
        if (v && step >= D.scen[cur].steps.length) play((cur + 1) % D.scen.length);
      },
      // the die has just gone into the processor: it starts up
      landed() { if (!chosen) play(0, false); },
    };
  }

  // =====================================================================================================
  // Feel the speed: the same thing at 30 frames a second, with keys showing after 76 ms, and at 60, after 29
  (function () {
    const lanes = [...document.querySelectorAll('.lane')], input = $('speedin');
    if (!lanes.length || !input) return;
    const img = G ? G.die(64, null, { key: 'speed' }) : null;
    const L = lanes.map((el) => ({ el, fps: +el.dataset.fps, ms: +el.dataset.ms, cv: el.querySelector('canvas'), echo: el.querySelector('.echo'), last: 0, a: 0 }));
    let on = false, raf = 0;
    function draw(now) {
      raf = 0;
      if (!on) return;
      for (const l of L) {
        if (now - l.last < 1000 / l.fps - 1) continue;
        l.last = now;
        const c = l.cv, w = c.clientWidth, h = c.clientHeight, dpr = Math.min(2, devicePixelRatio || 1);
        if (c.width !== Math.round(w * dpr)) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr); }
        const g = c.getContext('2d');
        g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, h);
        const t = still ? 0 : now / 1000;
        // a die tumbling along a line, and a bar going back and forth: where the stutter shows
        g.save(); g.translate(w / 2 + Math.sin(t * 1.6) * w * 0.3, h * 0.42); g.rotate(t * 2.4);
        g.imageSmoothingEnabled = false;
        if (img) g.drawImage(img, -32, -32, 64, 64);
        g.restore();
        g.fillStyle = l.fps >= 60 ? '#1fb5a5' : '#e5544a';
        const bx = (Math.sin(t * 3.1) * 0.5 + 0.5) * (w - 60) + 10;
        g.fillRect(bx, h * 0.82, 40, 6);
        g.fillStyle = 'rgba(17,17,19,.12)'; g.fillRect(10, h * 0.82 + 2, w - 20, 2);
      }
      raf = requestAnimationFrame(draw);
    }
    new IntersectionObserver((es) => { on = es[0].isIntersecting; if (on && !raf) raf = requestAnimationFrame(draw); }).observe($('speed'));
    // what you type shows in each, after its delay
    input.addEventListener('input', () => {
      const v = input.value;
      for (const l of L) setTimeout(() => { l.echo.textContent = v; }, l.ms);
    });
  })();

  // Try it right here: the real DiceWeb, started when you ask for it
  (function () {
    const go = $('trygo'), frame = $('tryframe');
    if (!go || !frame) return;
    go.addEventListener('click', () => { frame.src = '/diceweb/'; frame.hidden = false; go.hidden = true; $('trynote').hidden = true; });
  })();
})();
