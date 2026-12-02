// The Dice die, solid, drawn by the graphics chip: glossy black, rounded, with white dots. Scrolling, one
// piece of it at a time (a slice, a corner, a column) slides out, turns to face you, and the part of
// DiceOS it holds rises out of it, in its own colours: Linux and diced (an engine), the desktop, SereneTab,
// Shield, Deuce, DiceLink, the Store and Dice Cloud. Then it sinks back, the piece slides home, and the
// next one comes out. At the end it bursts into its 27 little cubes and snaps back together.
//
//   const cube = DiceCube.create(stage);
//   cube.feature(i, t)   // piece i (0-7) on its way: t 0 in place, .3 out and facing you, .7 still out, 1 home
//   cube.set({ zoom, shift, burst, place: [x, y, z], size })
//   cube.project([x, y, z]) / cube.point(i, [x, y, z])   // where a point is on the screen (the second: on piece i's thing)
//   cube.frame(now, box)
(function (root) {
  'use strict';
  const S = root.DiceStage, Q = S.Q, V = S.V, M3 = S.M3;

  // the pieces: where each is in the die (a box, in the die's units, the die being 2 across), which way it
  // slides out, the face the thing stands on (pointing out of the piece), and how big it is when it shows it
  const R = 1.4;
  const PIECES = [
    { c: [0, -0.87, 0], b: [R, 0.53, R], exit: [0.7071, 0, -0.7071], dist: 1.0, n: [0, 1, 0], f: [0.7071, 0, -0.7071], s: 1.15, os: 1.22 },   // the bottom slice
    { c: [0, 0, -0.87], b: [R, R, 0.53], exit: [0, 0, -1], dist: 0.9, n: [0, 0, 1], f: [1, 0, 0], s: 1.15, os: 1.22 },                        // the right slice
    { c: [0.87, 0, 0], b: [0.53, R, R], exit: [1, 0, 0], dist: 0.9, n: [-1, 0, 0], f: [0, 0, -1], s: 1.15, os: 1.22 },                         // the left slice
    { c: [0, 0.87, 0], b: [R, 0.53, R], exit: [0, 1, 0], dist: 1.0, n: [0, -1, 0], f: [0.7071, 0, -0.7071], s: 1.15, os: 1.22 },              // the top slice, turned over
    { c: [0.7, 0.7, -0.7], b: [0.7, 0.7, 0.7], exit: [0.5774, 0.5774, -0.5774], dist: 0.9, n: [0, -1, 0], f: [0.7071, 0, -0.7071], s: 1.75, os: 0.7 },  // the front top corner
    { c: [0, 0, 0], b: [0.33, R, R], exit: [0, 0, -1], dist: 2.2, n: [1, 0, 0], f: [0, 0, -1], s: 1.15, os: 1.22 },                              // a slice from the middle
    { c: [-0.87, 0, 0], b: [0.53, R, R], exit: [0, 1, 0], dist: 2.25, n: [1, 0, 0], f: [0, 0, -1], s: 1.15, os: 1.22 },                          // the back slice, up and out
    { c: [0, 0.5, 0], b: [0.33, 0.9, 0.33], exit: [0, 1, 0], dist: 1.55, n: [0, 1, 0], f: [0.7071, 0, -0.7071], s: 1.5, os: 0.84 },              // the column from the middle of the top
  ];
  // the colours of each (main, second, third), and of each little cube when it bursts
  const COLS = [
    [[1, 0.43, 0.15], [0.32, 0.34, 0.4], [0.85, 0.63, 0.27]],
    [[0.25, 0.6, 1], [1, 0.42, 0.48], [0.15, 0.8, 0.68]],
    [[0.06, 0.66, 0.58], [0.93, 0.8, 0.55], [0.04, 0.25, 0.22]],
    [[0.16, 0.38, 1], [0.62, 0.86, 1], [0.82, 0.84, 0.88]],
    [[0.47, 0.33, 1], [1, 0.3, 0.78], [0.12, 0.1, 0.3]],
    [[0.62, 0.38, 1], [1, 0.66, 0.2], [0.25, 0.14, 0.35]],
    [[1, 0.5, 0.2], [0.2, 0.55, 1], [0.2, 0.8, 0.5]],
    [[0.33, 0.7, 1], [1, 0.52, 0.64], [0.85, 0.92, 1]],
  ];

  const FRAG = `precision highp float;
uniform vec2 uRes; uniform vec2 uOff; uniform vec2 uShift;
uniform float uFov; uniform float uDist; uniform float uPitch; uniform float uT;
uniform mat3 uM; uniform vec3 uDieP; uniform float uDieS;
uniform float uOn; uniform float uOut; uniform vec3 uCC; uniform vec3 uCB; uniform vec3 uK;
uniform mat3 uCRi; uniform vec3 uCT; uniform float uCS; uniform vec3 uCW; uniform float uCWr;
uniform float uF; uniform float uRise; uniform mat3 uOBi; uniform vec3 uOO; uniform float uOS; uniform vec3 uPN;
uniform vec3 uCa; uniform vec3 uCb; uniform vec3 uCc;
uniform float uBurst; uniform float uFloor;

float sdBox(vec3 p, vec3 b){ vec3 q = abs(p) - b; return length(max(q, 0.)) + min(max(q.x, max(q.y, q.z)), 0.); }
float sdRB(vec3 p, vec3 b, float r){ vec3 q = abs(p) - b + r; return length(max(q, 0.)) + min(max(q.x, max(q.y, q.z)), 0.) - r; }
float sdCyl(vec3 p, float r, float h){ vec2 d = abs(vec2(length(p.xz), p.y)) - vec2(r, h); return min(max(d.x, d.y), 0.) + length(max(d, 0.)); }
float sdRCyl(vec3 p, float r, float h, float e){ vec2 d = vec2(length(p.xz) - r + e, abs(p.y) - h + e); return min(max(d.x, d.y), 0.) + length(max(d, 0.)) - e; }
float sdCap(vec3 p, vec3 a, vec3 b, float r){ vec3 pa = p - a, ba = b - a; float h = clamp(dot(pa, ba) / dot(ba, ba), 0., 1.); return length(pa - ba * h) - r; }
float sdTorus(vec3 p, float R, float r){ return length(vec2(length(p.xz) - R, p.y)) - r; }
float box2(vec2 p, vec2 b){ vec2 d = abs(p) - b; return length(max(d, 0.)) + min(max(d.x, d.y), 0.); }
float smin(float a, float b, float k){ float h = clamp(.5 + .5 * (b - a) / k, 0., 1.); return mix(b, a, h) - k * h * (1. - h); }
vec2 r2(vec2 v, float a){ float c = cos(a), s = sin(a); return vec2(c * v.x - s * v.y, s * v.x + c * v.y); }
float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
vec2 U(vec2 a, vec2 b){ return a.x < b.x ? a : b; }
float die(vec3 p){ return sdRB(p, vec3(1.), .3); }

// ---------------- the things that come out, each in its own space: y up from the face it stands on,
// z towards you, about 1.6 across and 1 high ----------------

// Linux and diced: an engine. A core that glows, in a cage, with cooling fins round it; a cap bolted on,
// pipes down to the base, and diced on top (a little die).
vec2 fEngine(vec3 o){
  vec2 r = vec2(sdRB(o - vec3(0., .04, 0.), vec3(.6, .04, .6), .03), 12.);
  vec3 b = vec3(abs(o.x) - .5, o.y - .09, abs(o.z) - .5);
  r = U(r, vec2(sdCyl(b, .045, .02), 19.));
  if (length(o - vec3(0., .5, 0.)) > 1.4) return vec2(min(r.x, length(o - vec3(0., .5, 0.)) - 1.), r.y);
  float rr = length(o.xz), a = atan(o.z, o.x), sec = 1.0472;
  r = U(r, vec2(sdCyl(o - vec3(0., .45, 0.), .17, .36), 14.));
  float aq = mod(a + sec * .5, sec) - sec * .5, aq2 = mod(a, sec) - sec * .5;
  vec2 pq = vec2(cos(aq), sin(aq)) * rr, pq2 = vec2(cos(aq2), sin(aq2)) * rr;
  r = U(r, vec2(max(length(pq - vec2(.33, 0.)) - .028, abs(o.y - .45) - .36), 13.));
  float fy = o.y - .17, k = clamp(floor(fy / .065 + .5), 0., 8.);
  float fin = max(max(rr - .56, .23 - rr), abs(fy - k * .065) - .011);
  fin = max(fin, .036 - abs(pq2.y));
  r = U(r, vec2(fin - .002, 11.));
  r = U(r, vec2(sdRCyl(o - vec3(0., .79, 0.), .5, .04, .015), 12.));
  vec3 hb = vec3(pq.x - .38, o.y - .845, pq.y);
  vec2 hq = abs(hb.xz); float hex = max(hq.x * .866 + hq.y * .5, hq.y) - .035;
  r = U(r, vec2(max(hex, abs(hb.y) - .02), 19.));
  vec3 pz = vec3(o.x, o.y, abs(o.z) - .2);
  float pipe = min(min(sdCap(pz, vec3(.47, .76, 0.), vec3(.63, .7, 0.), .03), sdCap(pz, vec3(.63, .7, 0.), vec3(.63, .16, 0.), .03)), sdCap(pz, vec3(.63, .16, 0.), vec3(.5, .09, 0.), .03));
  r = U(r, vec2(pipe, 19.));
  r = U(r, vec2(sdRB(o - vec3(0., .93, 0.), vec3(.1), .03), 20.));
  r = U(r, vec2(sdTorus(o - vec3(0., .835, 0.), .17, .012), 14.));
  return r;
}

// DiceWeb: a screen with the desktop on it, its windows floating out in front as glass, and the dock
vec2 fDesk(vec3 o){
  vec2 r = vec2(sdRB(o - vec3(0., .015, -.08), vec3(.28, .015, .18), .015), 13.);
  r = U(r, vec2(sdRB(o - vec3(0., .2, -.2), vec3(.05, .2, .018), .015), 13.));
  vec3 s = o - vec3(0., .63, -.15);
  float scr = sdRB(s, vec3(.76, .44, .022), .02);
  r = U(r, vec2(scr, (s.z > .012 && abs(s.x) < .735 && abs(s.y) < .415) ? 18. : 21.));
  vec3 w = o - vec3(-.42, .86 + .025 * sin(uT * 1.3), .16);
  r = U(r, vec2(sdRB(w, vec3(.23, .15, .012), .03), 40.));
  w = o - vec3(.38, .55 + .025 * sin(uT * 1.1 + 2.), .26);
  r = U(r, vec2(sdRB(w, vec3(.25, .17, .012), .03), 41.));
  w = o - vec3(-.1, .38 + .02 * sin(uT * 1.5 + 4.), .38);
  r = U(r, vec2(sdRB(w, vec3(.2, .13, .012), .03), 42.));
  vec3 d = o - vec3(0., .13, .5);
  r = U(r, vec2(sdRB(d, vec3(.32, .038, .04), .035), 17.));
  float cx = clamp(floor((o.x + .25) / .1 + .5), 0., 5.);
  r = U(r, vec2(sdRB(o - vec3(-.25 + cx * .1, .195 + .015 * sin(uT * 3. - cx), .5), vec3(.032), .012), 43.));
  return r;
}

// SereneTab: a browser as a slab of glass on a stand, its tabs down the side, new tabs flying in
vec2 fTab(vec3 o){
  vec2 r = vec2(sdRB(o - vec3(0., .02, 0.), vec3(.32, .02, .16), .02), 12.);
  r = U(r, vec2(sdRB(o - vec3(0., .1, 0.), vec3(.07, .09, .025), .02), 12.));
  vec3 s = o - vec3(0., .58, 0.); s.yz = r2(s.yz, .16);
  r = U(r, vec2(sdRB(s, vec3(.7, .46, .03), .045), 17.));
  vec3 t = s - vec3(-.48, .22, .036);
  float ky = clamp(floor(-t.y / .115 + .5), 0., 4.); t.y += ky * .115;
  r = U(r, vec2(sdRB(t, vec3(.15, .04, .014), .032), abs(ky - 1.) < .5 ? 14. : 16.));
  r = U(r, vec2(sdRB(s - vec3(.12, .36, .036), vec3(.46, .036, .012), .03), 16.));
  r = U(r, vec2(sdRB(s - vec3(.12, .1, .036), vec3(.44, .17, .01), .025), 11.));
  vec3 l = s - vec3(.06, -.19, .036);
  float kl = clamp(floor(-l.y / .075 + .5), 0., 2.); l.y += kl * .075; l.x -= kl * .03;
  r = U(r, vec2(sdRB(l, vec3(.38 - kl * .07, .016, .006), .012), 16.));
  vec3 f = o - vec3(.9 - .06 * sin(uT * .9), .95 + .05 * sin(uT * 1.3), .3);
  r = U(r, vec2(sdRB(f, vec3(.15, .04, .014), .032), 14.));
  f = o - vec3(1.08 - .05 * sin(uT * .7 + 1.), .76 + .04 * sin(uT * 1.1 + 2.), .12);
  r = U(r, vec2(sdRB(f, vec3(.15, .04, .014), .032), 16.));
  return r;
}

// Shield: a shield (a silver rim, blue enamel, a tick), under a dome that turns away what's not wanted
float heater(vec2 q){ return max(q.y - .5, length(vec2(abs(q.x) + .55, q.y - .25)) - 1.05); }
vec2 fShield(vec3 o){
  vec3 c = o - vec3(0., .6, 0.);
  float d2 = heater(c.xy / .6) * .6;
  float rim = max(max(d2, -(d2 + .045)), abs(c.z) - .075) - .008;
  float face = max(d2 + .02, abs(c.z) - .05) - .006;
  vec2 r = vec2(rim, 13.);
  r = U(r, vec2(face, 10.));
  vec3 t = c - vec3(-.03, -.02, .055);
  float tick = min(sdCap(t, vec3(-.15, .02, 0.), vec3(-.05, -.09, 0.), .035), sdCap(t, vec3(-.05, -.09, 0.), vec3(.16, .14, 0.), .035));
  r = U(r, vec2(tick, 16.));
  vec3 rv = vec3(c.x, c.y - .46, c.z - .07); rv.x = mod(rv.x + .1, .2) - .1;
  r = U(r, vec2(max(length(rv) - .022, abs(c.x) - .4), 19.));
  float rr = length(o);
  if (abs(rr - .86) < .35) {
    float dome = 1e5;
    for (int i = 0; i < 3; i++) { float y = .26 + float(i) * .22; dome = min(dome, sdTorus(o - vec3(0., y, 0.), sqrt(.7396 - y * y), .007)); }
    float a = atan(o.z, o.x), sec = .6283, aq = mod(a + sec * .5, sec) - sec * .5;
    float lr = length(o.xz);
    vec2 mp = vec2(cos(aq) * lr, o.y); float mz = sin(aq) * lr;
    dome = min(dome, max(length(vec2(length(mp) - .86, mz)) - .007, -o.y));
    r = U(r, vec2(dome, 15.));
  } else r.x = min(r.x, abs(rr - .86) - .02);
  for (int i = 0; i < 5; i++) {
    float fi = float(i), an = fi * 1.2566 + uT * .25;
    float rad = 1.02 + .05 * sin(uT * 3. + fi * 2.), y = .2 + .14 * fi;
    vec3 bp = o - vec3(cos(an) * rad, y, sin(an) * rad);
    bp.xz = r2(bp.xz, uT + fi); bp.xy = r2(bp.xy, uT * .7);
    r = U(r, vec2(sdRB(bp, vec3(.05), .015), 22.));
  }
  return r;
}

// Deuce: an orb, lit from inside, in three turning rings, on a stand
vec2 fDeuce(vec3 o){
  vec2 r = vec2(sdRCyl(o - vec3(0., .05, 0.), .34, .05, .02), 12.);
  r = U(r, vec2(sdTorus(o - vec3(0., .1, 0.), .3, .012), 14.));
  r = U(r, vec2(sdCyl(o - vec3(0., .2, 0.), .05, .1), 13.));
  vec3 c = o - vec3(0., .6, 0.);
  if (length(c) > 1.) return vec2(min(r.x, length(c) - .6), r.y);
  r = U(r, vec2(length(c) - .25, 30.));
  vec3 g = c; g.xy = r2(g.xy, .5); g.xz = r2(g.xz, uT * .7);
  r = U(r, vec2(sdTorus(g, .37, .016), 31.));
  r = U(r, vec2(length(g - vec3(.37, 0., 0.)) - .034, 15.));
  vec3 h = c; h.yz = r2(h.yz, 1.1 + .2 * sin(uT * .5)); h.xz = r2(h.xz, -uT * .5);
  r = U(r, vec2(sdTorus(h, .45, .013), 31.));
  r = U(r, vec2(length(h - vec3(0., 0., .45)) - .028, 15.));
  vec3 j = c; j.xy = r2(j.xy, -.9); j.yz = r2(j.yz, uT * .9);
  r = U(r, vec2(sdTorus(j, .53, .009), 31.));
  return r;
}

// DiceLink: a laptop showing your Dice PC, a doorbell, and the link between them
vec3 bez(vec3 a, vec3 b, vec3 c, float t){ return mix(mix(a, b, t), mix(b, c, t), t); }
vec2 fLink(vec3 o){
  vec3 b = o - vec3(-.2, .025, .06);
  vec2 r = vec2(sdRB(b, vec3(.44, .022, .3), .02), 32.);
  vec3 l = o - vec3(-.2, .045, -.23); l.yz = r2(l.yz, .3);
  float lid = sdRB(l - vec3(0., .3, 0.), vec3(.44, .29, .012), .018);
  r = U(r, vec2(lid, (l.z > .006 && abs(l.x) < .41 && abs(l.y - .31) < .26) ? 33. : 32.));
  vec3 d = o - vec3(.58, 0., .26);
  r = U(r, vec2(sdRCyl(d - vec3(0., .05, 0.), .13, .05, .02), 16.));
  r = U(r, vec2(sdRCyl(d - vec3(0., .11, 0.), .075, .02, .012), 15.));
  r = U(r, vec2(sdTorus(d - vec3(0., .1, 0.), .1, .01), 14.));
  for (int i = 0; i < 3; i++) {
    float f = fract(uT * .5 + float(i) / 3.);
    r = U(r, vec2(sdTorus(d - vec3(0., .1, 0.), .14 + f * .32, .009 * (1. - f) + .001), 14.));
  }
  vec3 A = vec3(-.2, .72, -.1), B = vec3(.3, 1.05, .2), C = vec3(.58, .16, .26);
  for (int i = 0; i < 5; i++) {
    float t = fract(uT * .35 + float(i) * .2);
    r = U(r, vec2(length(o - bez(A, B, C, t)) - .022, 15.));
  }
  return r;
}

// The Store: app tiles on a plate, rising and falling; the one being installed floats up, turning, with a ring
vec2 fStore(vec3 o){
  vec2 r = vec2(sdRB(o - vec3(0., .04, 0.), vec3(.64, .04, .64), .04), 12.);
  vec2 cell = clamp(floor(o.xz / .41 + .5), -1., 1.);
  vec2 lc = o.xz - cell * .41;
  float idx = cell.x + 1. + (cell.y + 1.) * 3.;
  float mid = 1. - step(.5, abs(idx - 4.));
  float wave = max(0., sin(uT * 2. - (cell.x + cell.y) * .9));
  float lift = mix(.03 + .09 * wave, .34 + .03 * sin(uT * 2.), mid);
  if (mid > .5) lc = r2(lc, uT * .8);
  vec3 tp = vec3(lc.x, o.y - .135 - lift, lc.y);
  float tile = sdRB(tp, vec3(.165, .055, .165), .05);
  float g2 = mod(idx, 3.) < .5 ? length(tp.xz) - .07 : mod(idx, 3.) < 1.5 ? box2(r2(tp.xz, .785), vec2(.055)) - .01 : min(box2(tp.xz, vec2(.08, .022)), box2(tp.xz, vec2(.022, .08)));
  float glyph = max(g2, abs(tp.y - .058) - .012);
  r = U(r, vec2(tile, 44. + idx));
  r = U(r, vec2(glyph, 16.));
  // (inside the grid, not past the edge of this tile's square: the next tile may be nearer)
  if (max(abs(o.x), abs(o.z)) < .615 && o.y < .75) r.x = min(r.x, max(.205 - max(abs(o.x - cell.x * .41), abs(o.z - cell.y * .41)), 0.) + .03);
  vec3 m = o - vec3(0., .51 + .03 * sin(uT * 2.), 0.);
  r = U(r, vec2(sdTorus(m, .27, .012), 23.));
  vec3 ar = o - vec3(0., .78 + .04 * sin(uT * 3.), 0.);
  float arrow = min(sdCap(ar, vec3(0., .12, 0.), vec3(0., 0., 0.), .026), max(sdCyl(ar + vec3(0., .02, 0.), .07 + ar.y * .9, .045), ar.y - .02));
  r = U(r, vec2(arrow, 16.));
  return r;
}

// Dice Cloud: a cloud over a strongbox with a dial, a phone and a tablet, and what goes between them
vec2 fCloud(vec3 o){
  vec3 v = o - vec3(0., .2, 0.);
  vec2 r = vec2(sdRB(v, vec3(.25, .2, .22), .045), 13.);
  vec3 dl = v - vec3(0., .02, .225);
  r = U(r, vec2(sdCyl(dl.xzy, .085, .025), 19.));
  r = U(r, vec2(sdTorus(dl.xzy - vec3(0., -.005, 0.), .12, .012), 15.));
  vec3 cl = o - vec3(0., .84, 0.);
  if (length(cl) < 1.) {
    float c = length(cl - vec3(0., .02, 0.)) - .22;
    c = smin(c, length(cl - vec3(-.25, -.04, .04)) - .17, .08);
    c = smin(c, length(cl - vec3(.26, -.05, -.02)) - .18, .08);
    c = smin(c, length(cl - vec3(-.1, .12, -.05)) - .16, .08);
    c = smin(c, length(cl - vec3(.12, .13, .06)) - .15, .08);
    c = smin(c, length(cl - vec3(0., -.08, .12)) - .15, .08);
    r = U(r, vec2(max(c, -.15 - cl.y), 34.));
  } else r.x = min(r.x, length(cl) - .62);
  for (int i = 0; i < 3; i++) {
    float x = -.12 + float(i) * .12;
    r = U(r, vec2(sdCap(o, vec3(x, .43, 0.), vec3(x, .7, 0.), .007), 14.));
    r = U(r, vec2(length(o - vec3(x, .43 + .27 * fract(uT * .8 + float(i) * .37), 0.)) - .02, 15.));
  }
  vec3 ph = o - vec3(-.66, .2, .22); ph.xy = r2(ph.xy, .12);
  r = U(r, vec2(sdRB(ph, vec3(.085, .17, .012), .03), abs(ph.x) < .07 && abs(ph.y) < .15 && ph.z > .006 ? 35. : 21.));
  vec3 tb = o - vec3(.68, .16, .2); tb.xy = r2(tb.xy, -.1);
  r = U(r, vec2(sdRB(tb, vec3(.17, .12, .012), .03), abs(tb.x) < .155 && abs(tb.y) < .105 && tb.z > .006 ? 35. : 21.));
  for (int i = 0; i < 4; i++) {
    float t = fract(uT * .3 + float(i) * .25);
    r = U(r, vec2(length(o - bez(vec3(-.64, .4, .22), vec3(-.55, .85, .1), vec3(-.22, .82, 0.), t)) - .018, 15.));
    r = U(r, vec2(length(o - bez(vec3(.24, .82, 0.), vec3(.6, .85, .1), vec3(.67, .32, .2), t)) - .018, 15.));
  }
  return r;
}

vec2 feature(vec3 o){
  if (uF < .5) return fEngine(o);
  if (uF < 1.5) return fDesk(o);
  if (uF < 2.5) return fTab(o);
  if (uF < 3.5) return fShield(o);
  if (uF < 4.5) return fDeuce(o);
  if (uF < 5.5) return fLink(o);
  if (uF < 6.5) return fStore(o);
  return fCloud(o);
}

// ---------------- the die ----------------
vec3 inChunk(vec3 p){ return uCRi * (p - uCT) / uCS + uK; }
vec3 inObj(vec3 q){ return uOBi * (q - uOO) / uOS; }
// all 27 little cubes, flying apart: where p is in its little cube's own spot in the die, and which one it's in
vec3 cellOf(vec3 p){ float sp = .6667 * (1. + .75 * uBurst); return clamp(floor(p / sp + .5), -1., 1.); }
vec3 inCell(vec3 p, vec3 c){
  float sp = .6667 * (1. + .75 * uBurst);
  vec3 l = p - c * sp;
  float tw = uBurst * uBurst * (.3 + .5 * hash(c.xy + c.z * 3.1));
  l.xz = r2(l.xz, tw * (c.y + .6)); l.xy = r2(l.xy, tw * (c.z - .3) * .8);
  return l + c * .6667;
}
vec2 burst(vec3 p){
  vec3 c = cellOf(p), pr = inCell(p, c);
  float d = max(die(pr), sdBox(pr - c * .6667, vec3(.3333 - .004)));
  float sp = .6667 * (1. + .75 * uBurst);
  vec3 off = p - c * sp, nb = c + sign(off);
  vec3 e = sp * .5 - abs(off);
  e = mix(e, vec3(1e5), step(1.5, abs(nb)));
  float lim = max(min(min(e.x, e.y), e.z), 0.) + .02 + .1 * uBurst;
  return vec2(min(d, lim), d < lim ? 4. : 0.);
}
vec2 map(vec3 p){
  if (uBurst > .001) return burst(p);
  float body = die(p);
  vec2 res = vec2(body, 1.);
  if (uOn < .5) return res;
  res.x = max(body, -sdBox(p - uCC, uCB + .006));
  vec3 q = inChunk(p);
  vec2 ch = vec2(max(die(q), sdBox(q - uCC, uCB)) * uCS, 2.);
  res = U(res, ch);
  if (uRise > .001) {
    vec3 o0 = inObj(q);
    float sc = uOS * uCS;
    float bs = (length(o0 - vec3(0., .55, 0.)) - 1.25) * sc;
    if (bs > .45) res.x = min(res.x, bs);
    else {
      vec2 ob = feature(o0 + vec3(0., (1. - uRise) * 1.08, 0.));
      ob.x = max(ob.x, -o0.y) * sc;
      res = U(res, ob);
    }
  }
  return res;
}
vec3 normalAt(vec3 p){
  const vec2 k = vec2(1., -1.); float e = .0011;
  return normalize(k.xyy * map(p + k.xyy * e).x + k.yyx * map(p + k.yyx * e).x + k.yxy * map(p + k.yxy * e).x + k.xxx * map(p + k.xxx * e).x);
}
// the dots: which side (opposite sides add up to 7), and where on it
float pipAt(vec2 uv, int n){
  float r = .2, m = 1e5;
  vec2 a = vec2(-.54, -.54), b = vec2(.54, .54), c = vec2(-.54, .54), d = vec2(.54, -.54), o = vec2(0.), l = vec2(-.54, 0.), rr = vec2(.54, 0.);
  if (n == 1 || n == 5) m = min(m, length(uv - o));
  if (n == 2 || n == 4 || n == 5 || n == 6) { m = min(m, length(uv - a)); m = min(m, length(uv - b)); }
  if (n == 4 || n == 5 || n == 6) { m = min(m, length(uv - c)); m = min(m, length(uv - d)); }
  if (n == 6) { m = min(m, length(uv - l)); m = min(m, length(uv - rr)); }
  if (n == 3) m = min(min(length(uv - c), length(uv - d)), length(uv - o));
  return 1. - smoothstep(r - .01, r + .004, m);
}
float pips(vec3 q){
  vec3 a = abs(q);
  int face; vec2 uv; float out_;
  if (a.x >= a.y && a.x >= a.z) { face = q.x > 0. ? 1 : 6; uv = q.yz; out_ = a.x; }
  else if (a.y >= a.z) { face = q.y > 0. ? 2 : 5; uv = q.xz; out_ = a.y; }
  else { face = q.z > 0. ? 4 : 3; uv = q.xy; out_ = a.z; }
  if (out_ < .985 || max(abs(uv.x), abs(uv.y)) > .78) return 0.;
  return pipAt(uv, face);
}
// inside, the die is solid, and wired: fine lines engraved in it, with light running along them
vec3 circuit(vec2 uv){
  vec2 g = uv * 7.; vec2 c = floor(g), f = fract(g) - .5;
  float h = hash(c);
  float d = h < .5 ? abs(f.y) : abs(f.x);
  if (h > .84) d = min(abs(f.x), abs(f.y));
  float line = smoothstep(.075, .035, d) * step(.2, hash(c + 7.1));
  float via = smoothstep(.17, .12, length(f)) * step(.84, hash(c + 3.3));
  float run = h < .5 ? g.x : g.y;
  float pulse = smoothstep(.82, 1., fract(run * .21 - uT * .7 + h * 3.));
  return vec3(line, pulse, via);
}
vec2 faceUV(vec3 p, vec3 n){ vec3 a = abs(n); return a.x > a.y && a.x > a.z ? p.yz : a.y > a.z ? p.xz : p.xy; }
// a bright studio: paper all round, a big soft light above, a strip on the right
vec3 env(vec3 r){
  vec3 c = mix(vec3(.42, .41, .39), vec3(.98, .975, .96), smoothstep(-.6, .7, r.y));
  float box = smoothstep(.45, .85, r.y) * smoothstep(1.05, .3, abs(r.x + .2));
  float side = smoothstep(.55, .95, r.x) * smoothstep(-.35, .45, r.y);
  return c + vec3(1.) * (box * .9 + side * .5);
}
float shadow(vec3 ro, vec3 rd){
  float res = 1., t = .02 + .04 * hash(gl_FragCoord.xy);
  for (int i = 0; i < 28; i++) {
    float h = map(ro + rd * t).x;
    res = min(res, 9. * h / t);
    t += clamp(h, .012, .2);
    if (res < .02 || t > 4.5) break;
  }
  return clamp(res, 0., 1.);
}
vec3 hue(float h){ return clamp(abs(mod(h * 6. + vec3(0., 4., 2.), 6.) - 3.) - 1., 0., 1.); }
// a material: its colour, how much metal, how rough, and any light of its own
void material(float id, vec3 o, out vec3 c, out float met, out float rough, out vec3 em){
  c = vec3(.5); met = 0.; rough = .5; em = vec3(0.);
  if (id < 10.5) { c = uCa * .9; met = .15; rough = .18; }                      // enamel, in its colour
  else if (id < 11.5) { c = uCb; met = .85; rough = .3; }                        // anodised, its second colour
  else if (id < 12.5) { c = vec3(.1, .105, .115); met = .7; rough = .35; }       // gunmetal
  else if (id < 13.5) { c = vec3(.86, .87, .9); met = 1.; rough = .16; }         // polished aluminium
  else if (id < 14.5) { c = uCa; em = uCa * (1.3 + .5 * sin(o.y * 30. - uT * 6.)); rough = .3; }
  else if (id < 15.5) { c = uCb; em = uCb * 1.6; rough = .3; }
  else if (id < 16.5) { c = vec3(.95, .95, .96); rough = .3; }                   // white
  else if (id < 17.5) { c = mix(vec3(.9, .93, .96), uCc, .25); met = .1; rough = .08; em = uCc * .08; }   // frosted glass
  else if (id < 18.5) {                                                          // the desktop, on the screen
    vec2 u = (o.xy - vec2(0., .63)) / vec2(.735, .415);
    vec3 d = mix(vec3(.45, .66, 1.), vec3(.82, .9, 1.), (1. - u.y) * .5);
    d = mix(d, vec3(.35, .68, .33), step(u.y, -.3 + .08 * sin(u.x * 4.)));
    d = mix(d, vec3(1.), step(.88, u.y) * .75);
    float dock = step(abs(u.y + .82), .07) * step(abs(u.x), .4);
    d = mix(d, hue(floor((u.x + .4) / .8 * 6.) / 6.) * .9 + .1, dock * step(.25, abs(fract((u.x + .4) / .1333) - .5) * -2. + 1.));
    d = mix(d, vec3(.97), step(abs(u.x + .35), .3) * step(abs(u.y - .25), .3));
    d = mix(d, uCb, step(abs(u.x + .35), .3) * step(abs(u.y - .5), .05));
    d = mix(d, vec3(.97), step(abs(u.x - .38), .26) * step(abs(u.y + .05), .24));
    d = mix(d, uCc, step(abs(u.x - .38), .26) * step(abs(u.y - .14), .05));
    c = d * .3; em = d * .85; rough = .12;
  }
  else if (id < 19.5) { c = vec3(.86, .66, .3); met = 1.; rough = .22; }         // brass
  else if (id < 20.5) { c = vec3(.01); rough = .06; }                            // black, glossy
  else if (id < 21.5) { c = vec3(.025); rough = .2; }                            // black, satin
  else if (id < 22.5) { c = vec3(1., .22, .2); em = vec3(1., .2, .15) * .5; rough = .3; }   // turned away
  else if (id < 23.5) {                                                          // the install ring: filling up
    float a = atan(o.z, o.x) / 6.2832 + .5, fill = fract(uT * .15);
    c = vec3(.2); em = mix(vec3(.12), uCc * 2., step(a, fill)); rough = .3;
  }
  else if (id < 30.5) {                                                          // Deuce's orb: glass, a swirl lit inside
    vec3 cc = o - vec3(0., .6, 0.);
    float sw = .5 + .5 * sin(atan(cc.z, cc.x) * 3. + cc.y * 14. - uT * 2.5);
    c = mix(uCc, uCa, .5); em = mix(uCa, uCb, sw) * (1. + .6 * sw); rough = .05; met = .0;
  }
  else if (id < 31.5) { c = vec3(.88); met = 1.; rough = .12; em = uCb * .25; }
  else if (id < 32.5) {                                                          // the laptop: aluminium; keys on top
    c = vec3(.78, .79, .82); met = 1.; rough = .3;
    vec2 k = (o.xz - vec2(-.2, .0)) / vec2(.085, .085);
    float keys = step(o.y, .05) * step(.045, o.y) * step(abs(o.x + .2), .38) * step(abs(o.z + .02), .17);
    vec2 kf = abs(fract(k) - .5);
    c = mix(c, vec3(.06), keys * step(max(kf.x, kf.y), .38));
    float pad = step(o.y, .05) * step(.045, o.y) * step(abs(o.x + .2), .14) * step(abs(o.z - .24), .05);
    c = mix(c, vec3(.7, .71, .74), pad);
  }
  else if (id < 33.5) {                                                          // its screen: your Dice PC, far away
    vec3 l = o - vec3(-.2, .045, -.23); l.yz = r2(l.yz, .3);
    vec2 u = vec2(l.x / .41, (l.y - .31) / .26);
    vec3 d = mix(vec3(.45, .66, 1.), vec3(.82, .9, 1.), (1. - u.y) * .5);
    d = mix(d, vec3(.35, .68, .33), step(u.y, -.35 + .07 * sin(u.x * 5.)));
    d = mix(d, uCa, step(abs(u.x), .55) * step(abs(u.y - .05), .5) * .85);
    d = mix(d, vec3(1.), step(abs(u.x), .55) * step(abs(u.y - .5), .05));
    c = d * .25; em = d * .9; rough = .1;
  }
  else if (id < 34.5) { c = mix(vec3(1.), uCa, .14 * smoothstep(.1, -.15, o.y - .84)); rough = .7; em = vec3(.05); }   // the cloud
  else if (id < 35.5) { c = uCa * .3; em = mix(uCa, vec3(1.), .3) * .9; rough = .1; }                                 // a screen, on
  else if (id < 42.5) {                                                          // DiceWeb's windows: glass, a coloured bar on top
    float wi = id - 40.;
    vec3 wc = wi < .5 ? uCb : wi < 1.5 ? uCa : uCc;
    vec3 cen = wi < .5 ? vec3(-.42, .86 + .025 * sin(uT * 1.3), .16) : wi < 1.5 ? vec3(.38, .55 + .025 * sin(uT * 1.1 + 2.), .26) : vec3(-.1, .38 + .02 * sin(uT * 1.5 + 4.), .38);
    float hy = wi < .5 ? .15 : wi < 1.5 ? .17 : .13;
    c = vec3(.93, .95, .98); rough = .06; em = vec3(.12);
    float bar = step(hy - .055, o.y - cen.y);
    c = mix(c, wc, bar); em = mix(em, wc * .35, bar);
    float lines = step(abs(fract((o.y - cen.y) * 22.) - .5), .18) * step(o.y - cen.y, hy - .08) * step(abs(o.x - cen.x + .03), hy) * step(cen.y - hy + .04, o.y);
    c = mix(c, vec3(.7, .72, .78), lines * .6);
  }
  else if (id < 43.5) { float cx = floor((o.x + .25) / .1 + .5); c = hue(cx / 6. + .02) * .9 + .05; rough = .2; em = c * .2; }
  else {                                                                         // a Store tile
    float k = id - 44.;
    c = hue(fract(k * .13 + .02)) * .85 + .1; rough = .25; met = .05;
    if (abs(k - 4.) < .5) { c = uCa; em = uCa * .25; }
  }
}
vec3 shade(vec3 c, float met, float rough, vec3 em, vec3 n, vec3 v, vec3 L, float sh){
  vec3 H = normalize(L + v), r = reflect(-v, n);
  float dif = max(dot(n, L), 0.), ndv = max(dot(n, v), 0.);
  float sp = pow(max(dot(n, H), 0.), mix(600., 18., rough)) * (1. - rough * .7);
  vec3 F0 = mix(vec3(.04), c, met);
  vec3 F = F0 + (1. - F0) * pow(1. - ndv, 5.) * (1. - rough * .8);
  vec3 E = mix(env(r), env(n) * .7 + .2, rough * rough);
  return c * (1. - met) * (.26 + .74 * dif * sh) + F * E + sp * sh * mix(vec3(1.), c, met) + em;
}
void main(){
  vec2 frag = gl_FragCoord.xy - uOff - uShift;
  vec2 uv = (frag - .5 * uRes) / uRes.y * 2.;
  vec3 ro = vec3(0., sin(uPitch), cos(uPitch)) * uDist;
  vec3 fw = -normalize(ro), rt = normalize(cross(fw, vec3(0., 1., 0.))), up = cross(rt, fw);
  vec3 rd = normalize(fw + (uv.x * rt + uv.y * up) * uFov);
  // only rays that come near the die, or the piece that's out
  float t0 = 1e5, t1 = -1.;
  vec3 oc = ro - uDieP; float bR = 1.78 * uDieS * (1. + .95 * uBurst);
  float bb = dot(oc, rd), hh = bb * bb - dot(oc, oc) + bR * bR;
  if (hh > 0.) { t0 = min(t0, -bb - sqrt(hh)); t1 = max(t1, -bb + sqrt(hh)); }
  if (uOn > .5) {
    oc = ro - uCW; bb = dot(oc, rd); hh = bb * bb - dot(oc, oc) + uCWr * uCWr;
    if (hh > 0.) { t0 = min(t0, -bb - sqrt(hh)); t1 = max(t1, -bb + sqrt(hh)); }
  }
  vec3 L = normalize(vec3(-.5, 1., .42));
  vec3 Ld = uM * L;
  vec3 p; vec2 hit = vec2(1e5, 0.); bool found = false;
  float pix = uFov * 2. / uRes.y, edge = 1e5, t = max(t0, 0.);
  if (t1 > 0.) {
    for (int i = 0; i < 170; i++) {
      vec3 pw = ro + rd * t;
      p = uM * (pw - uDieP) / uDieS;
      hit = map(p); hit.x *= uDieS;
      edge = min(edge, hit.x / (t * pix));
      if (hit.x < .0005 * t) { found = true; break; }
      t += hit.x * .9;
      if (t > t1) break;
    }
  }
  if (!found) {
    // its shadow on the paper underneath, and a dark hairline at its edges
    float a = clamp(1. - edge, 0., 1.) * .85;
    vec4 o = vec4(vec3(.05) * a, a);
    float tp = (uFloor - ro.y) / rd.y;
    if (rd.y < 0. && tp > 0.) {
      vec3 g = ro + rd * tp;
      float near = max(smoothstep(4.2 * uDieS, 1.4 * uDieS, length(g.xz - uDieP.xz)), uOn * smoothstep(uCWr * 2.2, uCWr * .5, length(g.xz - uCW.xz)));
      if (near > .01) {
        float sh = 1. - shadow(uM * (g - uDieP) / uDieS, Ld);
        float s = sh * .3 * near;
        o = vec4(vec3(.06) * s, s) * (1. - o.a) + o;
      }
    }
    gl_FragColor = o;
    return;
  }
  vec3 nl = normalAt(p);
  vec3 n = nl * uM, v = -rd;
  float id = hit.y;
  float sh = shadow(p + nl * .012, Ld);
  float ao = 0.;
  for (int i = 1; i <= 4; i++) { float s = .03 * float(i); ao += (s - map(p + nl * s).x) / float(i); }
  ao = clamp(1. - ao * 2., .3, 1.);
  vec3 col;
  if (id < 2.5 || (id > 3.5 && id < 4.5)) {
    // the die: a piece of it, or one of its little cubes
    vec3 q = p; vec3 qn = nl; vec3 glow = uCa; float out_ = uOut;
    if (id > 3.5) { vec3 c = cellOf(p); q = inCell(p, c); glow = hue(fract((c.x * 3. + c.y * 9. + c.z + 13.) * .127)); out_ = uBurst; }
    else if (id > 1.5) { q = inChunk(p); qn = uCRi * nl; }
    bool outside = abs(die(q)) < .006;
    if (outside) {
      float ndv = max(dot(n, v), 0.);
      float Fb = .012 + .988 * pow(1. - ndv, 5.);
      vec3 H = normalize(L + v);
      float dif = max(dot(n, L), 0.), sp = pow(max(dot(n, H), 0.), 120.);
      col = vec3(.004, .004, .005) * (.3 + .7 * dif) + Fb * env(reflect(rd, n)) * .9 + vec3(1.) * sp * .9 * sh;
      col = mix(col, vec3(.92, .92, .93) * (.6 + .4 * dif * sh) + env(reflect(rd, n)) * .06 + sp * .3 * sh, pips(q));
    } else if (id > 1.5 && id < 2.5 && dot(qn, uPN) > .9) {
      // the face the thing stands on: anodised, in its colour, turned on a lathe
      vec2 fc = faceUV(q - uOO, uPN);
      float groove = .5 + .5 * sin(length(fc) * 260.);
      col = shade(uCa * (.42 + .1 * groove), .85, .25 + .12 * groove, vec3(0.), n, v, L, sh);
      col += uCa * .25 * smoothstep(.02, .0, abs(box2(fc, vec2(.86, .86)) + .02)) * uRise;
    } else {
      // a cut face: graphite, wired, the wires lit in its colour
      vec2 fc = faceUV(q, qn);
      vec3 cir = circuit(fc);
      vec3 base = mix(vec3(.05, .052, .058), vec3(.19, .14, .09), cir.x * .8);
      base = mix(base, vec3(.85, .65, .3), cir.z);
      col = shade(base, mix(.3, .9, max(cir.x, cir.z)), mix(.45, .25, cir.x), vec3(0.), n, v, L, sh);
      col += glow * (cir.x * (.18 + 1.6 * cir.y) + cir.z * .5) * (.25 + .75 * out_);
      col += glow * .05 * out_;
    }
  } else {
    // the thing that came out, in its own colours
    vec3 o = inObj(inChunk(p)) + vec3(0., (1. - uRise) * 1.08, 0.);
    vec3 c, em; float met, rough;
    material(id, o, c, met, rough, em);
    col = shade(c, met, rough, em, n, v, L, .25 + .75 * sh);
  }
  col *= ao;
  col = pow(col, vec3(1. / 2.2));
  gl_FragColor = vec4(col, 1.);
}`;

  const NAMES = ['uShift', 'uFov', 'uDist', 'uPitch', 'uT', 'uM', 'uDieP', 'uDieS', 'uOn', 'uOut', 'uCC', 'uCB', 'uK', 'uCRi', 'uCT', 'uCS', 'uCW', 'uCWr',
    'uF', 'uRise', 'uOBi', 'uOO', 'uOS', 'uPN', 'uCa', 'uCb', 'uCc', 'uBurst', 'uFloor'];
  // the resting pose: a corner at you, 1 on the left, 2 on top, 3 on the right (seen from above, the camera's job)
  const REST = Q.axis([0, 1, 0], -3 * Math.PI / 4);
  const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
  const seg = (x, a, b) => Math.max(0, Math.min(1, (x - a) / (b - a)));

  // where a piece is, and how it sits, for how far along it is (0 home, 1 out and facing you)
  function pieceInfo(P) {
    const lo = P.c.map((c, i) => Math.max(c - P.b[i], -1)), hi = P.c.map((c, i) => Math.min(c + P.b[i], 1));
    const K = lo.map((l, i) => (l + hi[i]) / 2), H = lo.map((l, i) => (hi[i] - l) / 2);
    const n = P.n, f = V.norm(P.f), x = V.cross(n, f);
    const OO = V.add(K, V.mul(n, Math.abs(n[0]) * H[0] + Math.abs(n[1]) * H[1] + Math.abs(n[2]) * H[2]));
    return { K, H, OO, B: [x, n, f] };   // the thing's frame: x, up (the face), z (its front)
  }
  PIECES.forEach((P) => { Object.assign(P, pieceInfo(P)); });

  function create(stage, opts) {
    opts = opts || {};
    const prog = stage.program(FRAG, NAMES, opts.onError);
    if (!prog.build()) return null;
    const gl = stage.gl;
    const cube = {
      q: REST.slice(), spin: [0, 0], dragging: false, still: !!opts.still, idle: true,
      dist: 7.5, fov: 0.42, zoom: 1, pitch: 0.5, shift: [0, 0], place: [0, 0, 0], size: 1, floor: -1.62,
      burst: 0, piece: -1, t: 0, hero: [1.6, 0.15, 0.4], heroSway: 0, time: 0, visible: true,
      st: null,
    };
    cube.REST = REST;
    cube.PIECES = PIECES;
    cube.COLS = COLS;
    cube.set = (o) => Object.assign(cube, o);
    // turning it by hand: across turns it round, up and down tips it towards you
    cube.drag = function (dx, dy) {
      const a = Math.hypot(dx, dy);
      if (!a) return;
      const k = 0.0105;
      const turn = Q.mul(Q.axis([0, 1, 0], dx * k), Q.axis([1, 0, 0], dy * k));
      cube.q = Q.norm(Q.mul(turn, cube.q));
      cube.spin = [dx * k, dy * k];
      cube.dragging = true;
    };
    cube.release = () => { cube.dragging = false; };
    const cam = () => {
      const ro = [0, Math.sin(cube.pitch) * cube.dist, Math.cos(cube.pitch) * cube.dist];
      const f = V.norm(V.mul(ro, -1)), r = V.norm(V.cross(f, [0, 1, 0])), u = V.cross(r, f);
      return { ro, f, r, u };
    };
    // a point in the world, on the screen (CSS pixels from the top left of the box last drawn into)
    let box = { left: 0, top: 0, width: 1, height: 1 };
    cube.project = function (P, inBox) {
      const c = cam(), rel = V.sub(P, c.ro);
      const z = V.dot(rel, c.f), x = V.dot(rel, c.r), y = V.dot(rel, c.u);
      const fov = cube.fov / cube.zoom, h = box.height;
      const sx = box.width / 2 + (x / z) / fov * h / 2 + cube.shift[0], sy = h / 2 - (y / z) / fov * h / 2 + cube.shift[1];
      return inBox ? [sx, sy] : [sx + box.left, sy + box.top];
    };
    // how many CSS pixels one unit of the die is, at its middle
    cube.unit = () => (box.height / 2) / (V.len(V.sub(cube.place, cam().ro)) * cube.fov / cube.zoom) * cube.size;
    // the piece that's out (or none): its pose in the world, worked out once a frame
    let pose = null;
    function poseOf(i, t, Rdie) {
      const P = PIECES[i];
      // out: slides out (0 to .12), goes to face you (.08 to .3); back: from .7 to 1, the other way round
      const going = t < 0.5;
      const slide = going ? ease(seg(t, 0, 0.13)) : ease(1 - seg(t, 0.86, 1));
      const turn = going ? ease(seg(t, 0.09, 0.3)) : ease(1 - seg(t, 0.7, 0.9));
      const rise = going ? ease(seg(t, 0.24, 0.38)) : ease(1 - seg(t, 0.6, 0.72));
      const dieQ = Q.fromCols(Rdie);
      // slid out, still the die's way round
      const W1 = V.add(cube.place, V.mul(M3.mulV(Rdie, V.add(P.K, V.mul(P.exit, P.dist * slide))), cube.size));
      // facing you: the face it stands on turned up (a little towards you), its front towards you, swaying
      const c = cam();
      const H = cube.hero;
      let F = V.norm([c.ro[0] - H[0], 0, c.ro[2] - H[2]]);
      const yaw = -0.38 + 0.22 * Math.sin(cube.time * 0.45) * (cube.still ? 0 : 1);
      F = [F[0] * Math.cos(yaw) + F[2] * Math.sin(yaw), 0, -F[0] * Math.sin(yaw) + F[2] * Math.cos(yaw)];
      let N = V.norm(V.add([0, 1, 0], V.mul(F, 0.22)));
      F = V.norm(V.sub(F, V.mul(N, V.dot(F, N))));
      const Bw = [V.cross(N, F), N, F];
      const Bc = [P.B[0], P.B[1], P.B[2]];
      const Rw = M3.mul(Bw, M3.T(Bc));
      const qw = Q.slerp(dieQ, Q.fromCols(Rw), turn);
      const Rc = Q.toCols(qw);
      // the way there: up and over, not through the die
      const W2 = H;
      const mid = V.add(V.lerp(W1, W2, 0.5), [0, 0.7, 0]);
      const Wc = V.lerp(V.lerp(W1, mid, turn), V.lerp(mid, W2, turn), turn);
      const scale = cube.size * (1 + (P.s - 1) * turn);
      return { i, P, slide, turn, rise, Rc, Wc, scale, out: Math.max(slide, turn) };
    }
    // where a point on piece i's thing (in its own space: y up from the face, about 1 high) is on the screen
    cube.point = function (o) {
      if (!pose) return null;
      const P = pose.P;
      const oo = [o[0], o[1] - (1 - pose.rise) * 1.08, o[2]];
      const q = V.add(P.OO, V.mul(M3.mulV(P.B, oo), P.os));
      const w = V.add(pose.Wc, V.mul(M3.mulV(pose.Rc, V.sub(q, P.K)), pose.scale));
      return cube.project(w);
    };
    cube.pose = () => pose;
    cube.feature = function (i, t) { cube.piece = i; cube.t = t; };
    let last = 0;
    cube.frame = function (now, drawBox) {
      const dt = Math.min(0.05, last ? (now - last) / 1000 : 0.016);
      last = now;
      cube.time += cube.still ? 0 : dt;
      box = drawBox;
      if (!cube.dragging) {
        const sp = Math.hypot(cube.spin[0], cube.spin[1]);
        if (sp > 0.0004) {
          cube.q = Q.norm(Q.mul(Q.mul(Q.axis([0, 1, 0], cube.spin[0]), Q.axis([1, 0, 0], cube.spin[1])), cube.q));
          const f = Math.pow(0.06, dt);
          cube.spin = [cube.spin[0] * f, cube.spin[1] * f];
        } else if (cube.idle && !cube.still) cube.q = Q.norm(Q.mul(Q.axis([0, 1, 0], dt * 0.3), cube.q));
      }
      const Rdie = Q.toCols(cube.q);
      const RdT = M3.T(Rdie);
      pose = cube.piece >= 0 && cube.t > 0 && cube.t < 1 && cube.burst < 0.001 ? poseOf(cube.piece, cube.t, Rdie) : null;
      if (!cube.visible) return;
      // only the part of the screen it can be in
      const u = cube.unit(), cc = cube.project(cube.place, true);
      const g = 1 + cube.burst;
      let x0 = cc[0] - u * 2.6 * g, x1 = cc[0] + u * 2.6 * g, y0 = cc[1] - u * 2.6 * g, y1 = cc[1] + u * 3.4 * g;
      if (pose) {
        const hc = cube.project(pose.Wc, true), r = u * pose.scale / cube.size * 2.6;
        x0 = Math.min(x0, hc[0] - r); x1 = Math.max(x1, hc[0] + r); y0 = Math.min(y0, hc[1] - r * 1.4); y1 = Math.max(y1, hc[1] + r);
      }
      const clip = { left: drawBox.left + x0, top: drawBox.top + y0, width: x1 - x0, height: y1 - y0 };
      stage.draw(prog, Object.assign({ clip }, drawBox), (U, k) => {
        gl.uniform2f(U.uShift, cube.shift[0] * k, -cube.shift[1] * k);
        gl.uniform1f(U.uFov, cube.fov / cube.zoom); gl.uniform1f(U.uDist, cube.dist); gl.uniform1f(U.uPitch, cube.pitch); gl.uniform1f(U.uT, cube.time);
        gl.uniformMatrix3fv(U.uM, false, M3.flat(RdT));
        gl.uniform3fv(U.uDieP, cube.place); gl.uniform1f(U.uDieS, cube.size);
        gl.uniform1f(U.uBurst, Math.max(0, Math.min(1, cube.burst)));
        gl.uniform1f(U.uFloor, cube.floor);
        if (pose) {
          const P = pose.P, s = pose.scale / cube.size;
          // the piece's pose, in the die's own space (that's where the shader works)
          const Rd = M3.mul(RdT, pose.Rc);
          const T = V.mul(M3.mulV(RdT, V.sub(pose.Wc, cube.place)), 1 / cube.size);
          gl.uniform1f(U.uOn, 1); gl.uniform1f(U.uOut, pose.out);
          gl.uniform3fv(U.uCC, P.c); gl.uniform3fv(U.uCB, P.b); gl.uniform3fv(U.uK, P.K);
          gl.uniformMatrix3fv(U.uCRi, false, M3.flat(M3.T(Rd)));
          gl.uniform3fv(U.uCT, T); gl.uniform1f(U.uCS, s);
          // (a ball round the piece and its thing, for the rays to aim at)
          const top = V.add(P.OO, V.mul(P.B[1], P.os * 1.1));
          const mid = V.lerp(P.K, top, 0.5);
          const wm = V.add(pose.Wc, V.mul(M3.mulV(pose.Rc, V.sub(mid, P.K)), pose.scale));
          gl.uniform3fv(U.uCW, wm); gl.uniform1f(U.uCWr, pose.scale * (1.25 + P.os * 1.1));
          gl.uniform1f(U.uF, pose.i); gl.uniform1f(U.uRise, pose.rise);
          gl.uniformMatrix3fv(U.uOBi, false, M3.flat(M3.T(P.B)));
          gl.uniform3fv(U.uOO, P.OO); gl.uniform1f(U.uOS, P.os); gl.uniform3fv(U.uPN, P.n);
          const C = COLS[pose.i];
          gl.uniform3fv(U.uCa, C[0]); gl.uniform3fv(U.uCb, C[1]); gl.uniform3fv(U.uCc, C[2]);
        } else {
          gl.uniform1f(U.uOn, 0); gl.uniform1f(U.uRise, 0); gl.uniform1f(U.uOut, 0);
          gl.uniform3fv(U.uCa, [1, 0.6, 0.3]); gl.uniform3fv(U.uCb, [0.3, 0.6, 1]); gl.uniform3fv(U.uCc, [1, 1, 1]);
          gl.uniform3fv(U.uCW, [0, 0, 0]); gl.uniform1f(U.uCWr, 0);
        }
      });
    };
    return cube;
  }

  root.DiceCube = { create, PIECES, COLS, REST };
})(typeof window !== 'undefined' ? window : globalThis);
