// One canvas for all the 3D on the DiceOS page. It stays put over the whole window (under the words), and
// each thing drawn on it (the die, the Raspberry Pi or the PC) is drawn into its own box on the screen,
// so the die can fly out of the story and down into the Pi's processor without a seam.
//
//   const st = DiceStage.create(canvas);          // null with no WebGL
//   const prog = st.program(FRAG, ['uFoo', ...]);   // a ray marcher (a fragment shader over its box)
//   st.begin(now);                                 // once a frame: sizes the canvas, clears it
//   st.draw(prog, { left, top, width, height }, (U, k) => { gl.uniform...(U.uFoo, ...) });
// Each shader gets uRes (its box, in device pixels) and uOff (its box's bottom left corner, in device pixels).
(function (root) {
  'use strict';

  // ---- turns, as quaternions [x, y, z, w] ----
  const Q = {
    mul: (a, b) => [a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1], a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0],
      a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3], a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2]],
    axis: (ax, angle) => { const l = Math.hypot(ax[0], ax[1], ax[2]) || 1, s = Math.sin(angle / 2); return [ax[0] / l * s, ax[1] / l * s, ax[2] / l * s, Math.cos(angle / 2)]; },
    norm: (q) => { const l = Math.hypot(q[0], q[1], q[2], q[3]) || 1; return q.map((v) => v / l); },
    slerp(a, b, t) {
      let d = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3];
      if (d < 0) { b = b.map((v) => -v); d = -d; }
      if (d > 0.9995) return Q.norm(a.map((v, i) => v + (b[i] - v) * t));
      const th = Math.acos(d), s = Math.sin(th);
      return a.map((v, i) => (v * Math.sin((1 - t) * th) + b[i] * Math.sin(t * th)) / s);
    },
    // columns: where x, y and z end up
    toCols(q) {
      const [x, y, z, w] = q;
      return [[1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w)],
        [2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w)],
        [2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y)]];
    },
    fromCols(c) {
      const m00 = c[0][0], m11 = c[1][1], m22 = c[2][2], tr = m00 + m11 + m22;
      let q;
      if (tr > 0) { const s = Math.sqrt(tr + 1) * 2; q = [(c[1][2] - c[2][1]) / s, (c[2][0] - c[0][2]) / s, (c[0][1] - c[1][0]) / s, 0.25 * s]; }
      else if (m00 > m11 && m00 > m22) { const s = Math.sqrt(1 + m00 - m11 - m22) * 2; q = [0.25 * s, (c[1][0] + c[0][1]) / s, (c[2][0] + c[0][2]) / s, (c[1][2] - c[2][1]) / s]; }
      else if (m11 > m22) { const s = Math.sqrt(1 + m11 - m00 - m22) * 2; q = [(c[1][0] + c[0][1]) / s, 0.25 * s, (c[2][1] + c[1][2]) / s, (c[2][0] - c[0][2]) / s]; }
      else { const s = Math.sqrt(1 + m22 - m00 - m11) * 2; q = [(c[2][0] + c[0][2]) / s, (c[2][1] + c[1][2]) / s, 0.25 * s, (c[0][1] - c[1][0]) / s]; }
      return Q.norm(q);
    },
  };
  // ---- vectors, and 3 by 3 matrices as three columns ----
  const V = {
    add: (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]], sub: (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]],
    mul: (a, s) => [a[0] * s, a[1] * s, a[2] * s], dot: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2],
    cross: (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]],
    len: (a) => Math.hypot(a[0], a[1], a[2]), norm: (a) => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; },
    lerp: (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t],
  };
  const M3 = {
    I: () => [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
    mulV: (m, v) => [m[0][0] * v[0] + m[1][0] * v[1] + m[2][0] * v[2], m[0][1] * v[0] + m[1][1] * v[1] + m[2][1] * v[2], m[0][2] * v[0] + m[1][2] * v[1] + m[2][2] * v[2]],
    T: (m) => [[m[0][0], m[1][0], m[2][0]], [m[0][1], m[1][1], m[2][1]], [m[0][2], m[1][2], m[2][2]]],
    mul: (a, b) => [M3.mulV(a, b[0]), M3.mulV(a, b[1]), M3.mulV(a, b[2])],
    // for uniformMatrix3fv: column by column
    flat: (m) => new Float32Array([m[0][0], m[0][1], m[0][2], m[1][0], m[1][1], m[1][2], m[2][0], m[2][1], m[2][2]]),
  };
  const hexRGB = (c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16) / 255);

  const VERT = 'attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}';
  function create(canvas, opts) {
    opts = opts || {};
    let gl = null;
    try { gl = canvas.getContext('webgl', { alpha: true, premultipliedAlpha: true, antialias: false, powerPreference: 'high-performance' }); } catch (e) { gl = null; }
    if (!gl) return null;
    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const vs = gl.createShader(gl.VERTEX_SHADER);
    gl.shaderSource(vs, VERT); gl.compileShader(vs);
    const st = { gl, canvas, k: 1, W: 0, H: 0, lost: false,
      // sharp: as many dots as the screen has (up to 2 for each CSS pixel), unless it can't keep up
      quality: Math.min(opts.maxDpr || 2, window.devicePixelRatio || 1), floor: opts.minDpr || 0.75 };
    canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); st.lost = true; });
    // a ray marcher: compiled now, or (pass lazy) the first time it's drawn
    st.program = function (frag, names, onError) {
      const p = { prog: null, U: {}, loc: -1, frag, names, failed: false };
      p.build = function () {
        if (p.prog || p.failed) return !!p.prog;
        const fs = gl.createShader(gl.FRAGMENT_SHADER);
        gl.shaderSource(fs, frag); gl.compileShader(fs);
        if (!gl.getShaderParameter(fs, gl.COMPILE_STATUS)) { p.failed = true; if (onError) onError(gl.getShaderInfoLog(fs)); return false; }
        const pr = gl.createProgram();
        gl.attachShader(pr, vs); gl.attachShader(pr, fs); gl.linkProgram(pr);
        if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) { p.failed = true; if (onError) onError(gl.getProgramInfoLog(pr)); return false; }
        p.prog = pr;
        p.loc = gl.getAttribLocation(pr, 'a');
        ['uRes', 'uOff'].concat(names).forEach((n) => { p.U[n] = gl.getUniformLocation(pr, n); });
        return true;
      };
      return p;
    };
    let last = 0, frames = [];
    st.begin = function (now) {
      if (st.lost) return false;
      const dt = Math.min(0.1, last ? (now - last) / 1000 : 0.016);
      last = now;
      frames.push(dt); if (frames.length > 40) frames.shift();
      if (frames.length === 40) {
        const avg = frames.reduce((a, b) => a + b, 0) / 40;
        if (avg > 0.034 && st.quality > st.floor) { st.quality = Math.max(st.floor, st.quality * 0.85); frames = []; }
      }
      const w = canvas.clientWidth, h = canvas.clientHeight;
      // (never more than about 4 million dots: a big screen at 2x would be slow for nothing)
      const k = Math.min(st.quality, Math.sqrt(4.2e6 / Math.max(1, w * h)));
      const W = Math.max(1, Math.round(w * k)), H = Math.max(1, Math.round(h * k));
      if (canvas.width !== W || canvas.height !== H) { canvas.width = W; canvas.height = H; }
      st.k = W / Math.max(1, w); st.W = W; st.H = H;
      gl.viewport(0, 0, W, H);
      gl.disable(gl.SCISSOR_TEST);
      gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
      gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      return true;
    };
    // draw one thing into its box (CSS pixels, from the canvas's top left); the box may be partly off screen
    st.draw = function (p, box, set) {
      if (st.lost || !p.build()) return false;
      const k = st.k, W = st.W, H = st.H;
      const x0 = Math.max(0, Math.floor(box.left * k)), x1 = Math.min(W, Math.ceil((box.left + box.width) * k));
      const y0 = Math.max(0, Math.floor(box.top * k)), y1 = Math.min(H, Math.ceil((box.top + box.height) * k));
      if (x1 <= x0 || y1 <= y0) return false;
      // (only the part of it that's needed: clip may be smaller than the box, e.g. just round the die)
      let cx0 = x0, cx1 = x1, cy0 = y0, cy1 = y1;
      if (box.clip) {
        cx0 = Math.max(x0, Math.floor(box.clip.left * k)); cx1 = Math.min(x1, Math.ceil((box.clip.left + box.clip.width) * k));
        cy0 = Math.max(y0, Math.floor(box.clip.top * k)); cy1 = Math.min(y1, Math.ceil((box.clip.top + box.clip.height) * k));
        if (cx1 <= cx0 || cy1 <= cy0) return false;
      }
      gl.enable(gl.SCISSOR_TEST);
      gl.scissor(cx0, H - cy1, cx1 - cx0, cy1 - cy0);
      gl.useProgram(p.prog);
      gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      gl.enableVertexAttribArray(p.loc);
      gl.vertexAttribPointer(p.loc, 2, gl.FLOAT, false, 0, 0);
      gl.uniform2f(p.U.uRes, box.width * k, box.height * k);
      gl.uniform2f(p.U.uOff, box.left * k, H - (box.top + box.height) * k);
      set(p.U, k);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      return true;
    };
    return st;
  }

  root.DiceStage = { create, Q, V, M3, hexRGB };
})(typeof window !== 'undefined' ? window : globalThis);
