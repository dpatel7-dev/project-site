/* Hyperion's model pages: small drawing helpers shared by the sim and the model pages (/hyperion/draw.js).
   Everything is built from text and numbers with createElement: nothing the server sends is ever read as HTML. */
(function () {
  'use strict';
  var MODEL = '#6a7cf0', USUAL = '#cf8c42', FAINT = '#6c7494', INK = '#eef1ff', LINE = 'rgba(186,198,255,.14)';
  var NS = 'http://www.w3.org/2000/svg';

  function h(tag, attrs) {
    var el = document.createElement(tag);
    for (var k in (attrs || {})) {
      if (k === 'text') el.textContent = attrs[k];
      else if (k === 'style') el.style.cssText = attrs[k];
      else el.setAttribute(k, attrs[k]);
    }
    for (var i = 2; i < arguments.length; i++) if (arguments[i] != null) el.appendChild(typeof arguments[i] === 'string' ? document.createTextNode(arguments[i]) : arguments[i]);
    return el;
  }
  function s(tag, attrs) {
    var el = document.createElementNS(NS, tag);
    for (var k in (attrs || {})) el.setAttribute(k, attrs[k]);
    return el;
  }
  function fmt(x, d) { return (x == null || isNaN(x)) ? '–' : Number(x).toFixed(d == null ? 1 : d); }
  function pct(x) { var v = Math.round(x * 1000) / 10; return (v > 0 ? '+' : '') + v.toFixed(1) + '%'; }
  function clock(hr) { var m = Math.round(hr * 60) % 1440; if (m < 0) m += 1440; return Math.floor(m / 60) + ':' + ('0' + (m % 60)).slice(-2); }

  // a line chart: one y axis, a crosshair and a tooltip, names at the line ends
  function lineChart(spec) {
    var W = 860, H = spec.height || 280, L = 50, R = 96, T = 14, B = 28;
    var xs = spec.x, n = xs.length;
    var lo = Infinity, hi = -Infinity;
    spec.series.forEach(function (sr) { sr.values.forEach(function (v) { if (v != null) { lo = Math.min(lo, v); hi = Math.max(hi, v); } }); });
    (spec.hbands || []).forEach(function (b) { lo = Math.min(lo, b.lo); hi = Math.max(hi, b.hi); });
    if (spec.y) { lo = spec.y[0]; hi = spec.y[1]; } else { var pad = (hi - lo) * 0.06 || 1; lo -= pad; hi += pad; }
    function X(i) { return L + (xs[i] - xs[0]) / ((xs[n - 1] - xs[0]) || 1) * (W - L - R); }
    function Xv(v) { return L + (v - xs[0]) / ((xs[n - 1] - xs[0]) || 1) * (W - L - R); }
    function Y(v) { return T + (hi - v) / ((hi - lo) || 1) * (H - T - B); }
    var svg = s('svg', { viewBox: '0 0 ' + W + ' ' + H, role: 'img', 'aria-label': spec.label || 'a chart' });
    (spec.bands || []).forEach(function (b) {
      svg.appendChild(s('rect', { x: Xv(b.from), y: T, width: Math.max(1, Xv(b.to) - Xv(b.from)), height: H - T - B, fill: b.fill || 'rgba(255,255,255,.045)' }));
    });
    (spec.hbands || []).forEach(function (b) {
      svg.appendChild(s('rect', { x: L, y: Y(b.hi), width: W - L - R, height: Math.max(0, Y(b.lo) - Y(b.hi)), fill: 'rgba(95,227,192,.07)' }));
    });
    for (var k = 0; k <= 4; k++) {
      var v = lo + (hi - lo) * k / 4, y = Y(v);
      svg.appendChild(s('line', { x1: L, x2: W - R, y1: y, y2: y, stroke: LINE, 'stroke-width': 1 }));
      var t = s('text', { x: L - 8, y: y + 4, 'text-anchor': 'end', fill: FAINT, 'font-size': 11, 'font-family': 'var(--mono)' }); t.textContent = (spec.yfmt || fmt)(v); svg.appendChild(t);
    }
    (spec.xticks || []).forEach(function (xv) {
      var t = s('text', { x: Xv(xv), y: H - 8, 'text-anchor': 'middle', fill: FAINT, 'font-size': 11, 'font-family': 'var(--mono)' });
      t.textContent = (spec.xfmt || String)(xv); svg.appendChild(t);
    });
    var ends = [];
    spec.series.forEach(function (sr) {
      var d = '';
      sr.values.forEach(function (v, i) { if (v != null) d += (d ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(v).toFixed(1); });
      svg.appendChild(s('path', { d: d, fill: 'none', stroke: sr.color, 'stroke-width': sr.dash ? 1.5 : 2, 'stroke-dasharray': sr.dash ? '4 3' : 'none', 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }));
      var last = sr.values[n - 1];
      if (last != null) ends.push({ y: Y(last), name: sr.name, color: sr.dash ? FAINT : INK, mark: sr.color });
    });
    ends.sort(function (a, b) { return a.y - b.y; });
    for (var e = 1; e < ends.length; e++) if (ends[e].y - ends[e - 1].y < 14) ends[e].y = ends[e - 1].y + 14;
    ends.forEach(function (en) {
      svg.appendChild(s('rect', { x: W - R + 8, y: en.y - 1.5, width: 10, height: 3, rx: 1.5, fill: en.mark }));
      var t = s('text', { x: W - R + 22, y: en.y + 4, fill: en.color, 'font-size': 12, 'font-weight': 700, 'font-family': 'var(--read)' }); t.textContent = en.name; svg.appendChild(t);
    });
    var cross = s('line', { y1: T, y2: H - B, stroke: 'rgba(238,241,255,.35)', 'stroke-width': 1, visibility: 'hidden' });
    svg.appendChild(cross);
    var dots = spec.series.map(function (sr) { var c = s('circle', { r: 4, fill: sr.color, stroke: '#10152a', 'stroke-width': 2, visibility: 'hidden' }); svg.appendChild(c); return c; });
    var hit = s('rect', { x: L, y: T, width: W - L - R, height: H - T - B, fill: 'transparent' });
    svg.appendChild(hit);
    var box = h('div', { class: 'chart' }), tip = h('div', { class: 'tt', role: 'status' });
    box.appendChild(svg); box.appendChild(tip);
    function show(evt) {
      var r = svg.getBoundingClientRect(), px = (evt.clientX - r.left) / r.width * W;
      var i = 0, best = Infinity;
      for (var j = 0; j < n; j++) { var dd = Math.abs(X(j) - px); if (dd < best) { best = dd; i = j; } }
      cross.setAttribute('x1', X(i)); cross.setAttribute('x2', X(i)); cross.setAttribute('visibility', 'visible');
      tip.textContent = '';
      tip.appendChild(h('div', { style: 'color:var(--muted)', text: (spec.xfmt || String)(xs[i], i) }));
      spec.series.forEach(function (sr, k) {
        var v = sr.values[i];
        if (v == null) { dots[k].setAttribute('visibility', 'hidden'); return; }
        dots[k].setAttribute('cx', X(i)); dots[k].setAttribute('cy', Y(v)); dots[k].setAttribute('visibility', sr.dash ? 'hidden' : 'visible');
        var row = h('div'), sw = h('i'); sw.style.background = sr.color; row.appendChild(sw); row.appendChild(document.createTextNode(sr.name + ': ' + (sr.fmt || spec.yfmt || fmt)(v))); tip.appendChild(row);
      });
      (spec.extra ? spec.extra(i) : []).forEach(function (kv) { tip.appendChild(h('div', { style: 'color:var(--muted)', text: kv })); });
      tip.classList.add('on');
      var bw = box.getBoundingClientRect(), left = evt.clientX - bw.left + 14;
      if (left + tip.offsetWidth > bw.width) left = evt.clientX - bw.left - tip.offsetWidth - 14;
      tip.style.left = Math.max(0, left) + 'px'; tip.style.top = Math.max(0, evt.clientY - bw.top - 20) + 'px';
    }
    function hide() { tip.classList.remove('on'); cross.setAttribute('visibility', 'hidden'); dots.forEach(function (d) { d.setAttribute('visibility', 'hidden'); }); }
    hit.addEventListener('pointermove', show); hit.addEventListener('pointerdown', show); hit.addEventListener('pointerleave', hide);
    return box;
  }

  function legend(items) {
    var k = h('div', { class: 'key' });
    items.forEach(function (it) { var i = h('i', { class: it.kind || '' }); i.style.background = it.color; k.appendChild(h('span', null, i, it.name)); });
    return k;
  }

  // the scoreboard: the model against the ordinary rule, a tick on whichever did better
  // rows: [{what, model text, rule text, won: true | false | null}]
  function scoreboard(rows, names) {
    var t = h('table', { class: 'vs' }), th = h('thead'), tr = h('tr');
    ['', names[0], names[1]].forEach(function (x) { tr.appendChild(h('th', { text: x })); }); th.appendChild(tr); t.appendChild(th);
    var tb = h('tbody');
    rows.forEach(function (r) {
      var row = h('tr');
      row.appendChild(h('td', { text: r.what }));
      row.appendChild(h('td', { class: r.won === true ? 'win' : '', text: r.model }));
      row.appendChild(h('td', { class: r.won === false ? 'win' : '', text: r.rule }));
      tb.appendChild(row);
    });
    t.appendChild(tb); return t;
  }

  // a day of jobs: one lane a person, a bar a job (brighter: more important)
  function gantt(people, colour) {
    var lo = 24, hi = 0;
    people.forEach(function (p) { lo = Math.min(lo, p.start); hi = Math.max(hi, p.end); });
    lo = Math.floor(lo); hi = Math.ceil(Math.max(hi, lo + 1));
    function at(t) { return ((t - lo) / (hi - lo) * 100) + '%'; }
    var g = h('div', { class: 'gantt' }), axis = h('div', { class: 'axis' });
    var step = hi - lo > 10 ? 2 : 1;
    for (var t = lo; t <= hi; t += step) { var sp = h('span', { text: t + ':00' }); sp.style.left = at(t); axis.appendChild(sp); }
    g.appendChild(axis);
    people.forEach(function (p) {
      var lane = h('div', { class: 'lane' }), sh = h('div', { class: 'shift' });
      sh.style.left = at(p.start); sh.style.width = 'calc(' + at(p.end) + ' - ' + at(p.start) + ')'; lane.appendChild(sh);
      p.jobs.forEach(function (j) {
        var b = h('div', { class: 'job', title: j.job + '\n' + j.from + '-' + j.to + (j.skill ? ' · ' + j.skill : '') + ' · priority ' + j.priority + (j.travel ? ' · ' + j.travel + ' min to get there' : ''), text: j.job });
        b.style.left = at(j.start); b.style.width = 'calc(' + at(j.end) + ' - ' + at(j.start) + ')';
        b.style.opacity = (0.45 + 0.55 * (j.priority - 1) / 4).toFixed(2);
        if (colour) b.style.background = colour;
        lane.appendChild(b);
      });
      g.appendChild(h('div', { class: 'who' }, h('div', { class: 'name' }, p.name, h('small', { text: (p.skills.join(', ') || 'anything') + ' · ' + clock(p.start) + '-' + clock(p.end) })), lane));
    });
    return g;
  }

  function stretches(flags, xs, want) {
    var out = [], start = null;
    for (var i = 0; i < flags.length; i++) {
      if ((!!flags[i]) === want && start === null) start = xs[i];
      if ((!!flags[i]) !== want && start !== null) { out.push({ from: start, to: xs[i] }); start = null; }
    }
    if (start !== null) out.push({ from: start, to: xs[xs.length - 1] });
    return out;
  }

  window.HDRAW = { MODEL: MODEL, USUAL: USUAL, FAINT: FAINT, INK: INK, h: h, s: s, fmt: fmt, pct: pct, clock: clock,
                   lineChart: lineChart, legend: legend, scoreboard: scoreboard, gantt: gantt, stretches: stretches };
})();
