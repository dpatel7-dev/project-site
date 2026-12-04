/* Hyperion's die, as pixel art: the square of silicon at the middle of the chip, with every part
   of Hyperion in its own colour, doing what it does. Shared by the front page, the Hyperion page and
   the Lab.

     const chip = HyperionChip.create(canvas, { pick: true, onPick(id) {}, onHover(id) {} });
     chip.select('lora');          // light one part up (or null)
     HyperionChip.PARTS            // what's on the die: id, name, colour, where

   Drawn at 128 × 128 and scaled up with crisp pixels. Pauses when it's off screen, and holds still
   for anyone who asked for less motion. */
(function () {
  'use strict';
  const S = 128;
  const C = {
    pkg: '#121729', pkg2: '#1a2135', die: '#0d1222', dieRim: '#2a3352', pin: '#c98a45', pinHi: '#f2bd7a', trace: '#6b4a2a', traceHi: '#e2a35c',
    indigo: '#7b8cff', sky: '#6fc3ff', rose: '#ff7aa8', amber: '#f5c431', mint: '#5fe3c0', violet: '#b48cff', copper: '#e2a35c', leaf: '#8fd16a',
    dim: '#262e4a', off: '#1a2034', white: '#f4f6ff',
  };
  // every part of Hyperion on the die: x, y, w, h in the 128 × 128 picture
  const PARTS = [
    { id: 'sys', name: 'Systolic array', c: C.indigo, r: [18, 18, 49, 49] },
    { id: 'attn', name: 'Attention', c: C.sky, r: [70, 18, 40, 21] },
    { id: 'lora', name: 'LoRA', c: C.rose, r: [70, 42, 19, 25] },
    { id: 'bf16', name: 'BF16 numbers', c: C.amber, r: [91, 42, 19, 25] },
    { id: 'apc', name: 'Adaptive precision', c: C.mint, r: [18, 70, 49, 9] },
    { id: 'loop', name: 'Training loop', c: C.violet, r: [70, 70, 40, 19] },
    { id: 'mem', name: 'Memory', c: C.copper, r: [18, 82, 49, 27] },
    { id: 'io', name: 'Talking to a computer', c: C.leaf, r: [70, 92, 40, 17] },
  ];
  // how big each of the 12 layers' gradients are as training goes on (from Hyperion's own test)
  const GRADS = [
    [800, 750, 900, 820, 780, 860, 840, 790, 810, 870, 830, 760],
    [50, 80, 120, 200, 350, 420, 580, 650, 720, 780, 820, 850],
    [5, 8, 12, 20, 30, 45, 90, 150, 280, 420, 580, 700],
    [2, 3, 4, 5, 6, 8, 10, 15, 20, 30, 50, 80],
  ];
  function grads(p) {  // p: 0 (start of training) .. 1 (nearly done), in between the test's four moments
    const x = Math.max(0, Math.min(1, p)) * (GRADS.length - 1), i = Math.min(GRADS.length - 2, Math.floor(x)), t = x - i;
    return GRADS[i].map((g, k) => Math.exp(Math.log(g) * (1 - t) + Math.log(GRADS[i + 1][k]) * t));
  }
  const precision = (g) => (g >= 500 ? 'bf16' : g >= 100 ? 'int8' : 'skip');

  // copper traces between the parts: [x1, y1, x2, y2], straight lines
  const TRACES = [[42, 67, 42, 70], [42, 79, 42, 82], [67, 28, 70, 28], [67, 54, 70, 54], [89, 40, 89, 42], [67, 74, 70, 74], [90, 89, 90, 92],
    [110, 100, 113, 100], [14, 95, 18, 95], [110, 28, 113, 28]];

  function create(canvas, opts) {
    opts = opts || {};
    canvas.width = S; canvas.height = S;
    const g = canvas.getContext('2d');
    const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
    let picked = opts.selected || null, hover = null, visible = true, last = 0, t0 = performance.now();
    const px = (x, y, w, h, c) => { g.fillStyle = c; g.fillRect(x, y, w || 1, h || 1); };

    function pkg() {
      px(0, 0, S, S, C.pkg);
      px(4, 4, S - 8, S - 8, C.pkg2);
      px(5, 5, S - 10, S - 10, C.pkg);
      for (let k = 12; k <= S - 16; k += 6) {  // the pins all round
        px(k, 0, 3, 4, C.pin); px(k, 0, 1, 4, C.pinHi);
        px(k, S - 4, 3, 4, C.pin); px(k, S - 4, 1, 4, C.pinHi);
        px(0, k, 4, 3, C.pin); px(0, k, 4, 1, C.pinHi);
        px(S - 4, k, 4, 3, C.pin); px(S - 4, k, 4, 1, C.pinHi);
      }
      px(12, 12, S - 24, S - 24, C.dieRim);
      px(13, 13, S - 26, S - 26, C.die);
      px(13, 13, 3, 1, C.pinHi); px(13, 13, 1, 3, C.pinHi);  // the corner that says which way is up
    }

    function traces(t) {
      TRACES.forEach(([x1, y1, x2, y2], i) => {
        const len = Math.max(Math.abs(x2 - x1), Math.abs(y2 - y1)) || 1;
        for (let s = 0; s <= len; s++) px(x1 + Math.sign(x2 - x1) * s, y1 + Math.sign(y2 - y1) * s, 1, 1, C.trace);
        const s = Math.floor(((t * 9 + i * 7) % (len + 6)));
        if (s <= len) px(x1 + Math.sign(x2 - x1) * s, y1 + Math.sign(y2 - y1) * s, 1, 1, C.traceHi);
      });
    }

    function frameOf(p, on) {  // the outline of a part: lit when picked or pointed at
      const [x, y, w, h] = p.r;
      const col = on === 2 ? C.white : on === 1 ? p.c : C.dim;
      px(x - 1, y - 1, w + 2, 1, col); px(x - 1, y + h, w + 2, 1, col); px(x - 1, y, 1, h, col); px(x + w, y, 1, h, col);
    }
    const mix = (a, b, t) => {  // two #rrggbb colours, t of the way from a to b
      const pa = parseInt(a.slice(1), 16), pb = parseInt(b.slice(1), 16);
      const ch = (s) => Math.round(((pa >> s) & 255) * (1 - t) + ((pb >> s) & 255) * t);
      return 'rgb(' + ch(16) + ',' + ch(8) + ',' + ch(0) + ')';
    };

    function draw(now) {
      const t = still ? 2.4 : (now - t0) / 1000;
      pkg();
      traces(t);
      PARTS.forEach((p) => {
        const [x, y, w, h] = p.r;
        const lit = picked === p.id || hover === p.id;
        const fade = picked && !lit ? 0.45 : 1;  // the rest dims a little while one part is picked
        g.globalAlpha = fade;
        px(x, y, w, h, '#111832');
        if (p.id === 'sys') {  // 16 × 16 multiply-adds, a wave of numbers passing through
          for (let i = 0; i < 16; i++) for (let j = 0; j < 16; j++) {
            const d = ((i + j) - t * 7) % 34, wave = d < 0 ? d + 34 : d;
            const hot = wave < 1.5 ? 1 : wave < 4 ? 0.55 : wave < 7 ? 0.25 : 0;
            px(x + 1 + j * 3, y + 1 + i * 3, 2, 2, hot ? mix('#2b3566', i % 2 ? C.mint : C.white, hot) : '#2b3566');
          }
        } else if (p.id === 'attn') {  // 4 heads, and softmax along the bottom
          for (let k = 0; k < 4; k++) {
            const hgt = 6 + Math.round(5 * (0.5 + 0.5 * Math.sin(t * 2.2 + k * 1.7)));
            px(x + 3 + k * 9, y + 3 + (11 - hgt), 6, hgt, k % 2 ? C.sky : '#9fd8ff');
          }
          const sm = Math.floor((t * 14) % (w - 6));
          px(x + 3, y + 16, w - 6, 2, '#24406a'); px(x + 3, y + 16, sm, 2, C.sky);
        } else if (p.id === 'lora') {  // a big frozen W, and the thin A and B that learn
          px(x + 2, y + 2, 10, 10, '#2a3150'); px(x + 5, y + 5, 4, 4, '#3a4366');  // W, with a lock in it
          px(x + 6, y + 4, 2, 1, '#5a6488');
          const glow = 0.6 + 0.4 * Math.sin(t * 3);
          px(x + 14, y + 2, 3, 10, mix('#5a2a40', C.rose, glow));          // A, tall and thin
          px(x + 2, y + 15, 10, 3, mix('#5a2a40', C.rose, 1 - glow * 0.5)); // B, wide and thin
          px(x + 14, y + 15, 3, 3, C.white);                              // W·x + B·A·x
          px(x + 2, y + 21, 15, 1, '#3a2030');
        } else if (p.id === 'bf16') {  // 1 sign, 8 exponent, 7 mantissa: a row of bits that changes
          for (let row = 0; row < 3; row++) {
            for (let b = 0; b < 16; b++) {
              const on = ((Math.floor(t * 2) * 7 + row * 13 + b * 5) % 9) > 3;
              const col = b === 0 ? C.rose : b <= 8 ? C.amber : C.sky;
              px(x + 1 + b, y + 3 + row * 7, 1, 4, on ? col : '#2a2a1c');
            }
          }
        } else if (p.id === 'apc') {  // the 12 layers: BF16, INT8, or skipped
          const gr = grads((t / 14) % 1.25);
          gr.forEach((v, k) => {
            const m = precision(v);
            px(x + 1 + k * 4, y + 2, 3, 5, m === 'bf16' ? C.indigo : m === 'int8' ? C.amber : '#2a3148');
          });
        } else if (p.id === 'loop') {  // forward, loss, backward, update, round and round
          const cols = [C.indigo, C.amber, C.rose, C.mint], at = Math.floor(t * 2.5) % 4;
          for (let k = 0; k < 4; k++) {
            px(x + 3 + k * 9, y + 6, 7, 7, k === at ? cols[k] : mix('#1a2034', cols[k], 0.25));
            if (k < 3) px(x + 10 + k * 9, y + 9, 2, 1, '#3a4366');
          }
          px(x + 3, y + 15, w - 6, 1, '#3a4366');
        } else if (p.id === 'mem') {  // banks of memory, numbers coming and going
          for (let bank = 0; bank < 4; bank++) for (let r = 0; r < 5; r++) for (let c = 0; c < 10; c++) {
            const on = ((c * 7 + r * 11 + bank * 5 + Math.floor(t * 6)) % 13) < 3;
            px(x + 2 + bank * 12 + c, y + 2 + r * 5, 1, 3, on ? C.copper : '#3a2a1a');
          }
        } else if (p.id === 'io') {  // bits going out to the pins (and so to a computer)
          for (let k = 0; k < 6; k++) {
            const sx = Math.floor((t * 16 + k * 7) % (w - 4));
            px(x + 2 + sx, y + 3 + (k % 3) * 4, 2, 2, k % 2 ? C.leaf : '#c8f0a8');
          }
          px(x + 2, y + 15, w - 4, 1, '#2a3a24');
        }
        g.globalAlpha = 1;
        frameOf(p, picked === p.id ? 2 : lit ? 1 : 0);
      });
    }

    function loop(now) {
      if (visible && !document.hidden && now - last > 50) { last = now; draw(now); }
      if (!still) requestAnimationFrame(loop);
    }
    draw(performance.now());
    if (!still) requestAnimationFrame(loop);
    if ('IntersectionObserver' in window) new IntersectionObserver((es) => { visible = es[0].isIntersecting; }).observe(canvas);

    const partAt = (e) => {
      const r = canvas.getBoundingClientRect(), x = ((e.clientX - r.left) / r.width) * S, y = ((e.clientY - r.top) / r.height) * S;
      const p = PARTS.find((q) => x >= q.r[0] - 1 && x <= q.r[0] + q.r[2] + 1 && y >= q.r[1] - 1 && y <= q.r[1] + q.r[3] + 1);
      return p ? p.id : null;
    };
    if (opts.pick) {
      canvas.style.cursor = 'pointer';
      canvas.addEventListener('pointermove', (e) => { const id = partAt(e); if (id !== hover) { hover = id; canvas.style.cursor = id ? 'pointer' : 'default'; if (opts.onHover) opts.onHover(id); if (still) draw(0); } });
      canvas.addEventListener('pointerleave', () => { hover = null; if (opts.onHover) opts.onHover(null); if (still) draw(0); });
      canvas.addEventListener('click', (e) => { const id = partAt(e); if (id && opts.onPick) opts.onPick(id); });
    }
    return {
      select(id) { picked = id; draw(performance.now()); },
      get selected() { return picked; },
    };
  }

  window.HyperionChip = { create, PARTS, grads, precision, COLORS: C };
})();
