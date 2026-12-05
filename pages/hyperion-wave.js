/* Hyperion Lab: a waveform viewer. What every signal in a test did, over time, drawn on a canvas.
   HyperionWave.view(wave) gives an element to put on the page. wave comes from tools/lab.py:
     {timescale: '1ps', start, end, cut, more, signals: [{name, w, c: [t0, v0, t1, v1, ...]} or {name, w: 1, clock: {half, t0, v0, start}}]}
   Values: '0' '1' 'x' 'z' for one bit, hex for a bus ('3f'), 'u10x1' when some bits are unknown, 'x' or 'z' for a bus
   that's all unknown, and 'r1.5' for a real.
   Drag to move along, the buttons (or Ctrl + scroll) to zoom, arrow keys and + / - when it's focused. */
(function () {
  'use strict';
  const UNITS = { s: 1, ms: 1e-3, us: 1e-6, ns: 1e-9, ps: 1e-12, fs: 1e-15 };
  const ROW = 26, AXIS = 26, PAD = 10;

  function tickSeconds(ts) {
    const m = /^(\d+)\s*(s|ms|us|ns|ps|fs)$/.exec(String(ts || '').trim());
    return m ? Number(m[1]) * UNITS[m[2]] : 1e-9;
  }
  function fmtTime(ticks, sec, span) {
    const s = ticks * sec, ref = Math.max(Math.abs(span * sec), Math.abs(s));
    const [u, f] = ref >= 1e-1 ? ['s', 1] : ref >= 1e-4 ? ['ms', 1e3] : ref >= 1e-7 ? ['µs', 1e6] : ref >= 1e-10 ? ['ns', 1e9] : ['ps', 1e12];
    let v = s * f;
    v = Math.abs(v) >= 100 ? Math.round(v) : Math.abs(v) >= 10 ? Math.round(v * 10) / 10 : Math.round(v * 100) / 100;
    return v + ' ' + u;
  }
  function nice(x) {
    const p = Math.pow(10, Math.floor(Math.log10(x))), n = x / p;
    return (n < 1.5 ? 1 : n < 3.5 ? 2 : n < 7.5 ? 5 : 10) * p;
  }
  function flip(v) { return v === '1' ? '0' : v === '0' ? '1' : v; }

  // the value of a signal at time t
  function valueAt(sig, t) {
    if (sig.clock) {
      const k = sig.clock;
      if (t < k.t0) return k.start;
      const n = Math.floor((t - k.t0) / k.half);
      return n % 2 === 0 ? k.v0 : flip(k.v0);
    }
    const c = sig.c || [];
    if (!c.length || t < c[0]) return null;
    let lo = 0, hi = c.length / 2 - 1;
    while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (c[mid * 2] <= t) lo = mid; else hi = mid - 1; }
    return c[lo * 2 + 1];
  }
  function firstIndexAfter(c, t) {  // the first change at or after t
    let lo = 0, hi = c.length / 2;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (c[mid * 2] < t) lo = mid + 1; else hi = mid; }
    return lo;
  }
  function shown(v, w) {
    if (v == null) return '';
    if (w === 1 || v === 'x' || v === 'z') return v;
    if (v[0] === 'u' || v[0] === 'r') return v.slice(1);
    if (/^[0-9a-f]+$/.test(v)) { const n = parseInt(v, 16); return n < 10 ? String(n) : '0x' + v + (n < 100000 ? ' ' + n : ''); }
    return v;
  }
  function short(v, w) {
    if (v == null) return '';
    if (w === 1 || v === 'x' || v === 'z') return v;
    if (v[0] === 'u' || v[0] === 'r') return v.slice(1);
    return /^[0-9a-f]+$/.test(v) && parseInt(v, 16) < 10 ? String(parseInt(v, 16)) : v;
  }
  const unknown = (v) => v === 'x' || v === 'z' || (v && v[0] === 'u');

  function view(wave) {
    const box = document.createElement('div');
    box.className = 'wave';
    if (!wave || wave.error || !wave.signals || !wave.signals.length) {
      box.textContent = (wave && wave.error) || 'No signals were recorded.';
      box.classList.add('wave-none');
      return box;
    }
    const sec = tickSeconds(wave.timescale);
    const sigs = wave.signals.slice();
    const top = sigs.length && sigs[0].name.includes('.') ? sigs[0].name.split('.')[0] + '.' : '';
    const label = (s) => (top && s.name.startsWith(top) ? s.name.slice(top.length) : s.name);
    const lo = wave.start || 0, hi = Math.max(wave.end || 0, lo + 1);
    let a = lo, b = hi, cursor = null;

    // the bar above: what it is, and the buttons
    const bar = document.createElement('div'); bar.className = 'wave-bar';
    const title = document.createElement('span');
    title.textContent = 'Waveform · ' + sigs.length + ' signals' + (wave.more ? ' (+' + wave.more + ' more not shown)' : '') +
      (wave.cut ? ' · the last part of the run, from ' + fmtTime(lo, sec, hi - lo) : '');
    const btns = document.createElement('span'); btns.className = 'wave-btns';
    const mk = (text, aria, fn) => { const x = document.createElement('button'); x.type = 'button'; x.textContent = text; x.setAttribute('aria-label', aria); x.addEventListener('click', fn); btns.appendChild(x); return x; };
    mk('−', 'Zoom out', () => zoom(2));
    mk('+', 'Zoom in', () => zoom(0.5));
    mk('All', 'Show the whole run', () => { a = lo; b = hi; draw(); });
    mk('The end', 'Show the end of the run, where it stopped', () => { const span = (hi - lo) / 8; a = hi - span; b = hi; draw(); });
    bar.append(title, btns);

    const holder = document.createElement('div'); holder.className = 'wave-scroll';
    const cv = document.createElement('canvas');
    cv.tabIndex = 0;
    cv.setAttribute('role', 'img');
    cv.setAttribute('aria-label', 'Waveform of ' + sigs.length + ' signals. At the end: ' +
      sigs.filter((s) => !s.clock).slice(0, 8).map((s) => label(s) + ' = ' + shown(valueAt(s, hi), s.w)).join(', '));
    holder.appendChild(cv);
    const help = document.createElement('div'); help.className = 'wave-help';
    help.textContent = 'Drag to move along · Ctrl + scroll or the buttons to zoom · point at a moment to read every value';
    box.append(bar, holder, help);

    const css = getComputedStyle(document.body);
    const col = (n, d) => (css.getPropertyValue(n) || '').trim() || d;
    // it's drawn on the Terminal's dark glass, day or night, so it uses the Terminal's colours
    const C = { ink: col('--term-ink', '#eef1ff'), muted: col('--term-dim', '#a4abc6'), faint: col('--term-dim', '#6c7494'), line: 'rgba(186,198,255,.14)',
      bit: col('--mint', '#5fe3c0'), bus: col('--sky', '#6fc3ff'), clock: col('--indigo', '#7b8cff'), x: col('--bad', '#ff6b6b'), z: col('--amber', '#f5c431'),
      cursor: col('--amber', '#f5c431'), bg: col('--term', '#070a13') };
    const mono = (css.getPropertyValue('--mono') || '').trim() || 'ui-monospace, Menlo, monospace';

    let W = 0, nameW = 200;
    const H = AXIS + sigs.length * ROW + PAD;
    const plotW = () => Math.max(40, W - nameW - PAD);
    const xOf = (t) => nameW + (t - a) / (b - a) * plotW();
    const tOf = (x) => a + (x - nameW) / plotW() * (b - a);

    function size() {
      W = holder.clientWidth || 600;
      nameW = Math.min(250, Math.max(140, Math.round(W * 0.34)));
      const r = window.devicePixelRatio || 1;
      cv.width = Math.round(W * r); cv.height = Math.round(H * r);
      cv.style.width = W + 'px'; cv.style.height = H + 'px';
      cv.getContext('2d').setTransform(r, 0, 0, r, 0, 0);
    }

    function clampView() {
      const span = Math.max(b - a, Math.max(1, (hi - lo) / 1e7));
      const room = (hi - lo) * 0.05;
      if (a < lo - room) { a = lo - room; b = a + span; }
      if (b > hi + room) { b = hi + room; a = b - span; }
      if (b - a < span) b = a + span;
    }
    function zoom(f, at) {
      const mid = at == null ? (cursor != null ? cursor : (a + b) / 2) : at;
      const span = Math.min((hi - lo) * 1.1, Math.max((b - a) * f, Math.max(4, (hi - lo) / 1e7)));
      const k = (mid - a) / (b - a);
      a = mid - span * k; b = a + span;
      clampView(); draw();
    }

    function draw() {
      const g = cv.getContext('2d');
      g.clearRect(0, 0, W, H);
      g.font = '600 12px ' + mono;
      g.textBaseline = 'middle';
      // time along the top
      const span = b - a, step = nice(span / Math.max(2, plotW() / 110));
      g.fillStyle = C.faint; g.strokeStyle = C.line; g.lineWidth = 1;
      for (let t = Math.ceil(a / step) * step; t <= b; t += step) {
        const x = Math.round(xOf(t)) + 0.5;
        g.beginPath(); g.moveTo(x, AXIS - 6); g.lineTo(x, H - PAD); g.stroke();
        g.fillText(fmtTime(t, sec, span), x + 4, AXIS / 2);
      }
      // the rows
      sigs.forEach((s, i) => {
        const y0 = AXIS + i * ROW, top = y0 + 5, bot = y0 + ROW - 5, mid = (top + bot) / 2;
        if (i % 2 === 0) { g.fillStyle = 'rgba(255,255,255,.025)'; g.fillRect(0, y0, W, ROW); }
        // the name, and the value where you're pointing (or at the end)
        const at = cursor != null ? cursor : Math.min(b, hi);
        const v = valueAt(s, at);
        g.save(); g.beginPath(); g.rect(0, y0, nameW - 8, ROW); g.clip();
        g.fillStyle = C.muted; g.textAlign = 'left';
        g.fillText(label(s) + (s.w > 1 ? '[' + (s.w - 1) + ':0]' : ''), 8, mid);
        const vt = shown(v, s.w);
        if (vt) {
          const tw = g.measureText(vt).width;
          g.fillStyle = 'rgba(7,10,19,.92)'; g.fillRect(nameW - 14 - tw, top, tw + 8, bot - top);
          g.fillStyle = unknown(v) ? C.x : C.ink; g.textAlign = 'right'; g.fillText(vt, nameW - 10, mid);
        }
        g.restore();
        g.save(); g.beginPath(); g.rect(nameW, y0, plotW(), ROW); g.clip();
        if (s.clock) drawClock(g, s, top, bot, mid);
        else if (s.w === 1) drawBit(g, s, top, bot);
        else drawBus(g, s, top, bot, mid);
        g.restore();
      });
      // where you're pointing
      if (cursor != null && cursor >= a && cursor <= b) {
        const x = Math.round(xOf(cursor)) + 0.5;
        g.strokeStyle = C.cursor; g.lineWidth = 1; g.beginPath(); g.moveTo(x, AXIS - 4); g.lineTo(x, H - PAD); g.stroke();
        const t = fmtTime(cursor, sec, b - a), tw = g.measureText(t).width;
        const lx = Math.min(x + 4, W - tw - 10);
        g.fillStyle = C.cursor; g.fillRect(lx - 3, 3, tw + 8, AXIS - 8);
        g.fillStyle = '#0a0d18'; g.textAlign = 'left'; g.fillText(t, lx + 1, AXIS / 2 - 1);
      }
      g.strokeStyle = C.line; g.beginPath(); g.moveTo(nameW - 0.5, 0); g.lineTo(nameW - 0.5, H); g.stroke();
    }

    function drawClock(g, s, top, bot, mid) {
      const k = s.clock, pxHalf = k.half / (b - a) * plotW();
      g.strokeStyle = C.clock; g.lineWidth = 1.5;
      if (pxHalf < 3) {  // too fast to draw each tick: a band
        const x0 = Math.max(nameW, xOf(Math.max(a, k.t0)));
        g.fillStyle = 'rgba(123,140,255,.18)'; g.fillRect(x0, top, W - x0, bot - top);
        const hz = 1 / (2 * k.half * sec), txt = 'clock · ' + (hz >= 1e6 ? +(hz / 1e6).toFixed(2) + ' MHz' : hz >= 1e3 ? +(hz / 1e3).toFixed(2) + ' kHz' : Math.round(hz) + ' Hz');
        g.fillStyle = C.clock; g.textAlign = 'left'; g.fillText(txt, x0 + 6, mid);
        return;
      }
      let v = valueAt(s, a), x = nameW;
      g.beginPath(); g.moveTo(x, v === '1' ? top : bot);
      let n = a < k.t0 ? 0 : Math.floor((a - k.t0) / k.half) + 1;
      for (let t = k.t0 + n * k.half; t <= b; t += k.half, n++) {
        if (t < a) continue;
        const nx = xOf(t), nv = n % 2 === 0 ? k.v0 : flip(k.v0);
        g.lineTo(nx, v === '1' ? top : bot); g.lineTo(nx, nv === '1' ? top : bot);
        v = nv;
      }
      g.lineTo(W, v === '1' ? top : bot); g.stroke();
    }

    function segments(s, fn) {
      const c = s.c || [];
      if (!c.length) return;
      let i = Math.max(0, firstIndexAfter(c, a) - 1);
      const n = c.length / 2;
      for (; i < n; i++) {
        const t0 = c[i * 2], t1 = i + 1 < n ? c[i * 2 + 2] : Math.max(hi, b);
        if (t0 > b) break;
        if (t1 < a) continue;
        fn(Math.max(nameW, xOf(t0)), Math.min(W, xOf(t1)), c[i * 2 + 1], xOf(t0) >= nameW);
      }
    }

    function drawBit(g, s, top, bot) {
      g.lineWidth = 1.5;
      let last = null;
      segments(s, (x0, x1, v, edge) => {
        if (v === 'x' || v === 'z') {
          g.fillStyle = v === 'x' ? 'rgba(255,107,107,.25)' : 'rgba(245,196,49,.2)';
          g.fillRect(x0, top, Math.max(1, x1 - x0), bot - top);
          g.strokeStyle = v === 'x' ? C.x : C.z;
          g.beginPath(); g.moveTo(x0, (top + bot) / 2); g.lineTo(x1, (top + bot) / 2); g.stroke();
          last = null;
          return;
        }
        const y = v === '1' ? top : bot;
        g.strokeStyle = C.bit; g.beginPath();
        if (edge && last != null && last !== y) { g.moveTo(x0, last); g.lineTo(x0, y); } else g.moveTo(x0, y);
        g.lineTo(x1, y); g.stroke();
        last = y;
      });
    }

    function drawBus(g, s, top, bot, mid) {
      g.lineWidth = 1.2;
      segments(s, (x0, x1, v) => {
        const bad = unknown(v), w = x1 - x0, e = Math.min(4, w / 2);
        g.strokeStyle = bad ? C.x : C.bus;
        g.fillStyle = bad ? 'rgba(255,107,107,.16)' : 'rgba(111,195,255,.1)';
        g.beginPath();
        g.moveTo(x0, mid); g.lineTo(x0 + e, top); g.lineTo(x1 - e, top); g.lineTo(x1, mid); g.lineTo(x1 - e, bot); g.lineTo(x0 + e, bot); g.closePath();
        g.fill(); g.stroke();
        const t = short(v, s.w);
        if (t && w > 16) {
          const fit = g.measureText(t).width <= w - 10 ? t : t.slice(0, Math.max(1, Math.floor((w - 16) / 7.3))) + '…';
          if (w > 22 || fit === t) { g.fillStyle = bad ? C.x : C.ink; g.textAlign = 'left'; g.fillText(fit, x0 + 6, mid); }
        }
      });
    }

    // moving around
    let drag = null;
    cv.addEventListener('pointerdown', (e) => { if (e.offsetX < nameW) return; drag = { x: e.clientX, a, b }; cv.setPointerCapture(e.pointerId); cv.classList.add('dragging'); });
    cv.addEventListener('pointermove', (e) => {
      const x = e.offsetX;
      if (drag) {
        const dt = (e.clientX - drag.x) / plotW() * (drag.b - drag.a);
        a = drag.a - dt; b = drag.b - dt; clampView();
      }
      cursor = x >= nameW ? tOf(x) : null;
      draw();
    });
    const stop = () => { drag = null; cv.classList.remove('dragging'); };
    cv.addEventListener('pointerup', stop);
    cv.addEventListener('pointercancel', stop);
    cv.addEventListener('pointerleave', () => { if (!drag) { cursor = null; draw(); } });
    cv.addEventListener('wheel', (e) => {
      if (!(e.ctrlKey || e.metaKey)) return;  // plain scrolling still scrolls the page
      e.preventDefault();
      zoom(e.deltaY > 0 ? 1.25 : 0.8, e.offsetX >= nameW ? tOf(e.offsetX) : null);
    }, { passive: false });
    cv.addEventListener('keydown', (e) => {
      const span = b - a;
      if (e.key === 'ArrowLeft') { a -= span / 8; b -= span / 8; }
      else if (e.key === 'ArrowRight') { a += span / 8; b += span / 8; }
      else if (e.key === '+' || e.key === '=') { zoom(0.5); return e.preventDefault(); }
      else if (e.key === '-' || e.key === '_') { zoom(2); return e.preventDefault(); }
      else if (e.key === 'Home') { a = lo; b = hi; }
      else if (e.key === 'End') { a = hi - span; b = hi; }
      else return;
      e.preventDefault(); clampView(); draw();
    });

    const redraw = () => { size(); draw(); };
    if (window.ResizeObserver) new ResizeObserver(redraw).observe(holder);
    requestAnimationFrame(redraw);
    return box;
  }

  window.HyperionWave = { view, valueAt, tickSeconds, fmtTime };
})();
