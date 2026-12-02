// The computers DiceOS runs on, in real 3D, drawn into their box on the page's canvas: a Raspberry Pi 4,
// and a gaming PC (a GeForce RTX 5080, a Ryzen 7 9850X3D, 32 GB of Corsair RGB DDR5 on an ASUS board, in a
// glass case). Turn them with the pointer; switch between them and the one there sinks away and the other
// builds up from the bottom. What's busy lights up in the colour of what's happening.
//
//   const rig = DiceRig.create(stage);       // null with no WebGL
//   rig.show('pc');                          // switch (it builds up)
//   rig.set({ lit, tr, col, explode, mode, rgb });
//   rig.project([x, y, z])                   // a point on it, on the screen (CSS pixels in its box)
//   rig.frame(now, box)
(function (root) {
  'use strict';
  const S = root.DiceStage;

  const PI_FRAG = `precision highp float;
uniform vec2 uRes; uniform vec3 uRo; uniform vec3 uF; uniform vec3 uR; uniform vec3 uU; uniform float uFov; uniform float uT;
uniform float uLit; uniform float uTr; uniform vec3 uCol;
uniform vec2 uOff; uniform float uLevel; uniform vec3 uScan; uniform float uFlash;
float sdBox(vec3 p, vec3 b){ vec3 q = abs(p) - b; return length(max(q, 0.)) + min(max(q.x, max(q.y, q.z)), 0.); }
float sdRB(vec3 p, vec3 b, float r){ vec3 q = abs(p) - b + r; return length(max(q, 0.)) + min(max(q.x, max(q.y, q.z)), 0.) - r; }
float box2(vec2 p, vec2 b){ vec2 d = abs(p) - b; return length(max(d, 0.)) + min(max(d.x, d.y), 0.); }
float sdCap(vec3 p, vec3 a, vec3 b, float r){ vec3 pa = p - a, ba = b - a; float h = clamp(dot(pa, ba) / dot(ba, ba), 0., 1.); return length(pa - ba * h) - r; }
float bit(float m, float k){ return mod(floor(m / exp2(k) + .001), 2.); }
float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
vec2 U(vec2 a, vec2 b){ return a.x < b.x ? a : b; }
// a USB-A pair: a metal shell, two openings facing right, a tongue in each
vec2 usb(vec3 p, float shellId, float tongueId){
  float sh = sdBox(p, vec3(.875, .8, .665));
  if (sh > .3) return vec2(sh, 0.);
  vec3 q = p; q.y = abs(q.y) - .4;
  float hole = sdBox(q - vec3(.12, 0., 0.), vec3(.86, .27, .6));
  vec2 r = vec2(max(sh, -hole), shellId);
  r = U(r, vec2(sdBox(q - vec3(.06, -.09, 0.), vec3(.72, .045, .5)), tongueId));
  // little spring tabs on top
  vec3 t = p - vec3(.55, .8, 0.); t.z = abs(t.z) - .3;
  r = U(r, vec2(sdBox(t, vec3(.12, .02, .06)), shellId));
  return r;
}
vec2 ethernet(vec3 p){
  float sh = sdBox(p, vec3(.9, .68, .8));
  if (sh > .3) return vec2(sh, 0.);
  float hole = min(sdBox(p - vec3(.2, -.06, 0.), vec3(.8, .32, .58)), sdBox(p - vec3(.2, -.42, 0.), vec3(.8, .1, .2)));
  vec2 r = vec2(max(sh, -hole), 19.);
  vec3 c = p - vec3(.25, .2, 0.); c.z = mod(c.z + .07, .14) - .07;
  r = U(r, vec2(max(sdBox(c, vec3(.5, .012, .025)), abs(p.z) - .5), 22.));
  vec3 l = p - vec3(.9, .5, 0.); l.z = abs(l.z) - .62;
  r = U(r, vec2(sdBox(l, vec3(.02, .07, .1)), p.z > 0. ? 20. : 21.));
  return r;
}
// a little socket facing the front: micro HDMI, USB-C
vec2 socket(vec3 p, vec3 hs, float rad, vec3 hole, float id){
  float sh = sdRB(p, hs, rad);
  if (sh > .25) return vec2(sh, 0.);
  float h = sdRB(p - vec3(0., 0., .1), hole, rad * .7);
  vec2 r = vec2(max(sh, -h), id);
  return U(r, vec2(sdBox(p - vec3(0., 0., .05), vec3(hole.x * .75, .02, hole.z * .8)), 27.));
}
vec2 pins(vec3 p, float n, float id){  // n pairs of pins, 2.54 mm apart, with a black base under them
  vec3 b = p; float half_ = n * .127;
  vec2 r = vec2(sdBox(b - vec3(0., .125, 0.), vec3(half_, .125, .254)), 31.);
  vec3 q = p - vec3(0., .42, 0.);
  q.x = clamp(q.x, -half_ + .127, half_ - .127); q.x = mod(p.x + half_, .254) - .127;
  q.z = abs(q.z) - .127;
  float pin = max(sdBox(q, vec3(.032, .42, .032)), abs(p.x) - half_);
  return U(r, vec2(pin, id));
}
vec2 cable(vec3 p, vec3 a, vec3 dir, vec3 plugH, float plugId){
  vec2 r = vec2(sdRB(p - a, plugH, .05), plugId);
  return U(r, vec2(sdCap(p, a + dir * .3, a + dir * 2.5, .11), plugId + 1.));
}
vec2 map0(vec3 p){
  // the board: 1.4 mm thick, rounded corners, four holes
  vec2 hq = vec2(abs(p.x + 1.) - 2.9, abs(p.z) - 2.45);
  float board = max(box2(p.xz, vec2(3.95, 2.5)) - .3, abs(p.y + .07) - .07);
  board = max(board, -(length(hq) - .137));
  vec2 r = vec2(board, 10.);
  if (p.y > 2.) return vec2(min(r.x, p.y - 1.75), r.y);
  // the processor: a metal lid on a green base; the memory beside it
  r = U(r, vec2(sdBox(p - vec3(-1.2, .03, -.1), vec3(.85, .03, .85)), 12.));
  r = U(r, vec2(sdRB(p - vec3(-1.2, .1, -.1), vec3(.72, .05, .72), .04), 11.));
  r = U(r, vec2(sdRB(p - vec3(.55, .05, -.1), vec3(.7, .05, .5), .015), 13.));
  // Wi-Fi and Bluetooth, under a tin can; its antenna at the edge
  r = U(r, vec2(sdRB(p - vec3(-3.1, .065, -1.25), vec3(.55, .065, .62), .02), 14.));
  r = U(r, vec2(sdRB(p - vec3(-3.92, .04, -.75), vec3(.12, .04, .4), .01), 36.));
  // the ports on the right: USB 2, USB 3 (blue), Ethernet
  r = U(r, usb(p - vec3(3.6, .8, -1.75), 15., 16.));
  r = U(r, usb(p - vec3(3.6, .8, .02), 17., 18.));
  r = U(r, ethernet(p - vec3(3.55, .68, 1.82)));
  // along the front: power (USB-C), two micro HDMI, the camera's ribbon socket, sound
  r = U(r, socket(p - vec3(-3.13, .16, 2.45), vec3(.45, .16, .4), .12, vec3(.37, .085, .4), 23.));
  r = U(r, socket(p - vec3(-1.65, .15, 2.45), vec3(.33, .15, .4), .05, vec3(.26, .07, .4), 25.));
  r = U(r, socket(p - vec3(-.3, .15, 2.45), vec3(.33, .15, .4), .05, vec3(.26, .07, .4), 26.));
  vec3 a = p - vec3(1.15, .3, 2.25);
  float jack = min(sdRB(a, vec3(.3, .3, .55), .04), max(length(a.xy) - .3, abs(a.z - .62) - .1));
  jack = max(jack, -max(length(a.xy) - .13, -a.z + .2));
  r = U(r, vec2(jack, 28.));
  r = U(r, vec2(sdBox(p - vec3(.3, .12, 1.0), vec3(.75, .12, .22)), 38.));
  r = U(r, vec2(sdBox(p - vec3(.3, .27, 1.16), vec3(.72, .035, .07)), 39.));
  r = U(r, vec2(sdBox(p - vec3(-3.6, .12, .55), vec3(.25, .12, .85)), 38.));
  r = U(r, vec2(sdBox(p - vec3(-3.42, .27, .55), vec3(.07, .035, .82)), 39.));
  // the 40 pins along the back, and the four for power over Ethernet
  r = U(r, pins(p - vec3(-1., 0., -2.45), 20., 32.));
  r = U(r, pins(p - vec3(2.35, 0., -1.95), 2., 42.));
  // the microSD card, in its slot under the board, sticking out on the left
  r = U(r, vec2(sdBox(p - vec3(-3.7, -.19, 0.), vec3(.6, .05, .62)), 30.));
  r = U(r, vec2(sdRB(p - vec3(-3.95, -.2, 0.), vec3(.7, .035, .55), .02), 29.));
  // the lights: power (red) and activity (green)
  r = U(r, vec2(sdRB(p - vec3(-3.95, .03, 1.62), vec3(.06, .03, .1), .01), 33.));
  r = U(r, vec2(sdRB(p - vec3(-3.95, .03, 1.9), vec3(.06, .03, .1), .01), 34.));
  // the other chips: power, USB, Ethernet, memory for settings; a crystal; coils
  r = U(r, vec2(sdRB(p - vec3(-2.2, .04, 1.3), vec3(.18, .04, .18), .01), 35.));
  r = U(r, vec2(sdRB(p - vec3(1.95, .05, -.85), vec3(.32, .05, .32), .01), 35.));
  r = U(r, vec2(sdRB(p - vec3(1.95, .05, 1.15), vec3(.28, .05, .28), .01), 35.));
  r = U(r, vec2(sdRB(p - vec3(.6, .04, -1.55), vec3(.15, .04, .08), .01), 35.));
  r = U(r, vec2(sdRB(p - vec3(-2.45, .05, .55), vec3(.17, .05, .1), .05), 36.));
  vec3 ind = p - vec3(-2.6, .08, 1.72); ind.x = abs(ind.x) - .22;
  r = U(r, vec2(sdRB(ind, vec3(.14, .08, .14), .03), 37.));
  // and the tiny ones everywhere: resistors and capacitors, a grid of them where a board has them
  bool area = (p.x > -2.7 && p.x < -.1 && p.z > 1.3 && p.z < 1.9) || (p.x > 1.3 && p.x < 2.6 && p.z > -.4 && p.z < .7) || (p.x > -2.8 && p.x < -2. && p.z > -.9 && p.z < .3) || (p.x > -.1 && p.x < 1.4 && p.z > -1.4 && p.z < -.7);
  if (p.y < .12 && area) {
    float h = hash(floor(p.xz / .2));
    if (h > .3) {
      vec3 c = vec3(mod(p.x, .2) - .1, p.y - .02, mod(p.z, .2) - .1);
      if (h > .65) c.xz = c.zx;
      r = U(r, vec2(sdRB(c, vec3(.05, .02, .025), .006), h > .62 ? 40. : 41.));
    }
    r.x = min(r.x, max(p.y - .045, .02));   // (small steps among them: they're a grid, not one shape)
  }
  // the cables plugged in: power, HDMI to the TV, and a keyboard's USB
  r = U(r, cable(p, vec3(-3.13, .16, 3.15), vec3(0., 0., 1.), vec3(.42, .15, .3), 50.));
  r = U(r, cable(p, vec3(-1.65, .15, 3.15), vec3(0., 0., 1.), vec3(.3, .13, .3), 52.));
  r = U(r, cable(p, vec3(4.9, 1.2, -1.75), vec3(1., 0., 0.), vec3(.4, .2, .5), 54.));
  return r;
}
// drawn up to a level (it builds up from the bottom when it first shows, with a line of light where it's up to)
vec2 map(vec3 p){ vec2 r = map0(p); r.x = max(r.x, p.y - uLevel); return r; }
vec3 normalAt(vec3 p){
  const vec2 k = vec2(1., -1.); float e = .002;
  return normalize(k.xyy * map(p + k.xyy * e).x + k.yyx * map(p + k.yyx * e).x + k.yxy * map(p + k.yxy * e).x + k.xxx * map(p + k.xxx * e).x);
}
float shadow(vec3 ro, vec3 rd){
  float res = 1., t = .02;
  for (int i = 0; i < 26; i++) { float h = map(ro + rd * t).x; res = min(res, 10. * h / t); t += clamp(h, .02, .35); if (res < .02 || t > 6.) break; }
  return clamp(res, 0., 1.);
}
vec3 env(vec3 r){ vec3 c = mix(vec3(.45, .44, .42), vec3(.98, .975, .96), smoothstep(-.5, .7, r.y)); return c + vec3(1.) * smoothstep(.5, .9, r.y) * smoothstep(1., .3, abs(r.x + .2)) * .8; }
// a copper trace, and how far along it this point is
void seg(vec2 q, vec2 a, vec2 b, float id, float t0, inout vec3 best){
  vec2 pa = q - a, ba = b - a; float h = clamp(dot(pa, ba) / dot(ba, ba), 0., 1.);
  float d = length(pa - ba * h);
  if (d < best.x) best = vec3(d, id, t0 + h * length(ba));
}
vec3 traces(vec2 q){
  vec3 b = vec3(1e5, -1., 0.);
  seg(q, vec2(-3.13, 2.05), vec2(-3.13, 1.25), 0., 0., b); seg(q, vec2(-3.13, 1.25), vec2(-1.2, 1.25), 0., .8, b); seg(q, vec2(-1.2, 1.25), vec2(-1.2, .78), 0., 2.73, b);
  seg(q, vec2(-3.2, 0.), vec2(-2.06, 0.), 1., 0., b);
  for (int i = 0; i < 4; i++) seg(q, vec2(-.35, -.4 + float(i) * .18), vec2(-.15, -.4 + float(i) * .18), 2., 0., b);
  seg(q, vec2(-2.55, -1.25), vec2(-2.0, -1.25), 3., 0., b); seg(q, vec2(-2.0, -1.25), vec2(-2.0, -.97), 3., .55, b);
  seg(q, vec2(-.6, -.97), vec2(-.6, -1.15), 4., 0., b); seg(q, vec2(-.6, -1.15), vec2(1.63, -1.15), 4., .18, b); seg(q, vec2(2.27, -.85), vec2(2.72, -1.75), 4., 2.4, b);
  seg(q, vec2(2.27, -.6), vec2(2.72, .02), 5., 0., b);
  seg(q, vec2(-.6, .78), vec2(-.6, 1.12), 6., 0., b); seg(q, vec2(-.6, 1.12), vec2(1.67, 1.12), 6., .34, b); seg(q, vec2(2.23, 1.12), vec2(2.65, 1.5), 6., 2.6, b);
  seg(q, vec2(-1.65, .78), vec2(-1.65, 2.05), 7., 0., b);
  seg(q, vec2(-.9, .78), vec2(-.9, 1.4), 8., 0., b); seg(q, vec2(-.9, 1.4), vec2(.85, 1.4), 8., .62, b);
  seg(q, vec2(-1.0, -.97), vec2(-1.0, -2.2), 9., 0., b);
  return b;
}
float rectLine(vec2 q, vec2 c, vec2 h){ return abs(box2(q - c, h)); }
float litOf(float id){
  if (id > 10.5 && id < 12.5) return bit(uLit, 0.);
  if (id > 12.5 && id < 13.5) return bit(uLit, 1.);
  if (id > 13.5 && id < 14.5) return bit(uLit, 2.);
  if ((id > 14.5 && id < 16.5) || id > 53.5) return bit(uLit, 3.);
  if (id > 16.5 && id < 18.5) return bit(uLit, 4.);
  if (id > 18.5 && id < 22.5) return bit(uLit, 5.);
  if ((id > 22.5 && id < 24.5) || (id > 49.5 && id < 51.5)) return bit(uLit, 6.);
  if ((id > 24.5 && id < 25.5) || (id > 51.5 && id < 53.5)) return bit(uLit, 7.);
  if (id > 27.5 && id < 28.5) return bit(uLit, 8.);
  if (id > 28.5 && id < 30.5) return bit(uLit, 9.);
  if (id > 30.5 && id < 32.5) return bit(uLit, 10.);
  return 0.;
}
void main(){
  vec2 uv = (gl_FragCoord.xy - uOff - .5 * uRes) / uRes.y * 2.;
  vec3 rd = normalize(uF + uv.x * uFov * uR + uv.y * uFov * uU), ro = uRo;
  // only rays that come near the board
  vec3 bc = vec3(.6, .6, .6); float bR = 7.6;
  vec3 oc = ro - bc; float bb = dot(oc, rd), cc = dot(oc, oc) - bR * bR, hh = bb * bb - cc;
  if (hh < 0.) { gl_FragColor = vec4(0.); return; }
  float t = max(0., -bb - sqrt(hh)), tEnd = -bb + sqrt(hh);
  vec3 p; vec2 hit; bool found = false;
  float pix = uFov * 2. / uRes.y, edge = 1e5;
  for (int i = 0; i < 160; i++) {
    p = ro + rd * t;
    hit = map(p);
    edge = min(edge, hit.x / (t * pix));
    if (hit.x < .0007 * t) { found = true; break; }
    t += hit.x * .9;
    if (t > tEnd) break;
  }
  if (!found) {
    // the board's shadow on the paper underneath
    float tp = (-.3 - ro.y) / rd.y;
    if (tp > 0. && rd.y < 0.) {
      vec3 g = ro + rd * tp;
      float sh = 1. - shadow(g, normalize(vec3(-.35, 1., .3)));
      float a = sh * .32 * smoothstep(7., 3., length(g.xz - vec2(.4, .3)));
      gl_FragColor = vec4(vec3(.07) * a, a);
    } else gl_FragColor = vec4(0.);
    return;
  }
  vec3 n = normalAt(p), v = -rd;
  vec3 L = normalize(vec3(-.35, 1., .3)), H = normalize(L + v);
  float dif = max(dot(n, L), 0.), ndv = max(dot(n, v), 0.), sp = pow(max(dot(n, H), 0.), 90.);
  float F = .04 + .96 * pow(1. - ndv, 5.);
  vec3 E = env(reflect(rd, n));
  float id = hit.y;
  vec3 col;
  vec3 metal = vec3(.78, .79, .81) * (.25 + .4 * dif) + vec3(.75) * E * .45 + sp * .9;
  vec3 black = vec3(.03) * (.4 + .6 * dif) + F * E * .4 + sp * .35;
  vec3 gold = vec3(.86, .64, .26) * (.2 + .3 * dif) + vec3(.86, .64, .26) * E * .65 + sp * .9;
  if (id < 10.5) {
    // the board: green solder mask, copper traces under it, white printing, gold round the holes
    vec2 q = p.xz;
    vec3 g = vec3(.05, .29, .16);
    if (n.y > .5) {
      vec3 tr = traces(q);
      float line = smoothstep(.03, .018, tr.x);
      vec3 tc = vec3(.12, .42, .23);
      float on = tr.y >= 0. ? bit(uTr, tr.y) : 0.;
      float pulse = smoothstep(.22, 0., abs(mod(tr.z - uT * 2.2, 1.1) - .55));
      g = mix(g, mix(tc, uCol * (1.1 + 1.4 * pulse), on), line);
      // fine copper all over, the way a real board is covered in it
      float fine = smoothstep(.012, .004, abs(fract(q.x * 6. + floor(q.y * 3.) * .37) - .5) / 6.) * step(.5, hash(floor(q * 3.)));
      g = mix(g, tc, fine * .5 * (1. - line));
      float silk = min(min(rectLine(q, vec2(-1.2, -.1), vec2(.95)), rectLine(q, vec2(.55, -.1), vec2(.8, .6))), min(rectLine(q, vec2(-3.1, -1.25), vec2(.65, .72)), rectLine(q, vec2(-1., -2.45), vec2(2.62, .33))));
      silk = min(silk, min(rectLine(q, vec2(1.95, -.85), vec2(.42)), rectLine(q, vec2(1.95, 1.15), vec2(.38))));
      vec2 tq = q - vec2(-2.9, -2.05); float text = step(abs(tq.y), .05) * step(abs(tq.x), .5) * step(.35, fract(tq.x * 9.));
      tq = q - vec2(1.3, 2.45); text = max(text, step(abs(tq.y), .05) * step(abs(tq.x), .4) * step(.35, fract(tq.x * 9.)));
      g = mix(g, vec3(.93), max(smoothstep(.016, .006, silk), text));
      float pad = length(vec2(abs(q.x + 1.) - 2.9, abs(q.y) - 2.45));
      g = mix(g, vec3(.86, .64, .26), step(pad, .3));
      col = g * (.35 + .65 * dif) + F * E * .3 + sp * .45;
    } else col = vec3(.24, .2, .12) * (.4 + .6 * dif);        // the edge of the board
  } else if (id < 11.5) col = vec3(.82, .83, .85) * (.3 + .35 * dif) + vec3(.8) * E * .35 + sp;   // the processor's lid
  else if (id < 12.5) col = vec3(.07, .2, .13) * (.4 + .6 * dif) + sp * .3;
  else if (id < 13.5 || (id > 34.5 && id < 35.5) || (id > 37.5 && id < 38.5) || id > 30.5 && id < 31.5) col = black;
  else if (id < 14.5 || (id > 35.5 && id < 36.5) || (id > 29.5 && id < 30.5)) col = metal * .95;
  else if (id < 15.5 || (id > 16.5 && id < 17.5) || (id > 18.5 && id < 19.5) || (id > 22.5 && id < 23.5) || (id > 24.5 && id < 26.5)) col = metal;
  else if (id < 16.5 || (id > 26.5 && id < 27.5)) col = black;
  else if (id < 18.5) col = vec3(.12, .35, .85) * (.35 + .65 * dif) + F * E * .3 + sp * .5;   // USB 3: blue
  else if (id < 20.5) col = vec3(.2, 1., .35) * (.6 + .4 * sin(uT * 7.));               // Ethernet's lights
  else if (id < 21.5) col = vec3(1., .65, .1) * (.6 + .4 * step(.5, fract(uT * 1.3)));
  else if (id < 22.5 || (id > 31.5 && id < 32.5) || (id > 41.5 && id < 42.5)) col = gold;
  else if (id < 24.5) col = black;
  else if (id < 28.5) col = black * 1.4;
  else if (id < 29.5) {                                    // the microSD card: a printed label
    col = mix(vec3(.08, .2, .55), vec3(.95), step(-3.9, p.x) * step(abs(p.z), .38) * .0 + step(p.x, -4.35) * .4) * (.4 + .6 * dif) + sp * .3;
  }
  else if (id < 33.5) col = vec3(1., .12, .1) * (.5 + .9);
  else if (id < 34.5) col = vec3(.2, 1., .35) * (bit(uLit, 11.) > .5 ? (step(.5, fract(uT * 9.)) * 1.2 + .2) : .25);
  else if (id < 37.5) col = vec3(.16) * (.4 + .6 * dif) + F * E * .3 + sp * .3;
  else if (id < 39.5) col = vec3(.93, .9, .84) * (.4 + .6 * dif) + sp * .3;    // the ribbon sockets' latches
  else if (id < 40.5) col = vec3(.72, .58, .42) * (.4 + .6 * dif) + sp * .2; // capacitors
  else if (id < 41.5) col = mix(vec3(.04), vec3(.75), step(.035, abs(mod(p.x, .2) - .1))) * (.4 + .6 * dif) + sp * .2;   // resistors, silver at each end
  else if (id < 49.5) col = gold;
  else {
    // the cables: matte black, a grey plug; light runs along them while they're busy
    bool plug = mod(id, 2.) < .5;
    col = plug ? vec3(.2) * (.4 + .6 * dif) + F * E * .3 + sp * .3 : vec3(.025) * (.4 + .6 * dif) + F * E * .15;
    float along = id > 53.5 ? p.x : p.z;
    col += uCol * litOf(id) * (plug ? .15 : smoothstep(.75, 1., fract(along * .9 - uT * 1.6)) * 1.2);
  }
  // what's busy glows in the colour of what's happening
  float lit = litOf(id);
  col = mix(col, col * .7 + uCol * .45, lit * (.55 + .45 * sin(uT * 5.)));
  col *= .45 + .55 * shadow(p + n * .01, L);
  float ao = 0.;
  for (int i = 1; i <= 4; i++) { float s = .05 * float(i); ao += (s - map(p + n * s).x) / float(i); }
  col *= clamp(1. - ao * 2., .3, 1.);
  // building up: the cut where it's up to glows, with a line of light just under it
  float cutK = smoothstep(.02, .0, abs(p.y - uLevel));
  col = mix(col, uScan * 1.6 + .2, cutK) + uScan * smoothstep(.12, 0., uLevel - p.y) * .9 * step(uLevel, 2.3);
  // the die, landing in the processor: light spreads out from it
  col += vec3(1., .86, .62) * uFlash * smoothstep(2.6, 0., length(p.xz - vec2(-1.2, -.1))) * 1.2;
  col = pow(col, vec3(1. / 2.2));
  gl_FragColor = vec4(col, 1.);
}`;


  // ---- the PC: in tenths of a metre. x: front (-) to back (+), y: up from the desk, z: towards the glass side.
  // A mid tower 45 deep, 48 high, 23 wide. Glass on the side and the front (drawn on its own, over what's
  // behind it), three fans in the front, three under a 360 mm radiator on top, one at the back. ----
  const PC_FRAG = `precision highp float;
uniform vec2 uRes; uniform vec2 uOff; uniform vec3 uRo; uniform vec3 uF; uniform vec3 uR; uniform vec3 uU; uniform float uFov; uniform float uT;
uniform float uLit; uniform float uTr; uniform vec3 uCol; uniform float uLevel; uniform vec3 uScan; uniform float uFlash;
uniform float uX; uniform float uMode; uniform vec3 uRgbC; uniform float uOn; uniform float uSpin;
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
float bit(float m, float k){ return mod(floor(m / exp2(k) + .001), 2.); }
vec2 U(vec2 a, vec2 b){ return a.x < b.x ? a : b; }
vec3 hue(float h){ return clamp(abs(mod(h * 6. + vec3(0., 4., 2.), 6.) - 3.) - 1., 0., 1.); }
// the lights' colour where ph is (a position along them): a rainbow going round, a wave running along, one colour breathing, or off
vec3 rgbAt(float ph){
  vec3 c;
  if (uMode < .5) c = hue(fract(ph * .07 + uT * .1));
  else if (uMode < 1.5) c = hue(fract(ph * .32 - uT * .55));
  else if (uMode < 2.5) c = uRgbC * (.72 + .28 * sin(uT * 2.2));
  else c = vec3(0.);
  return c * uOn;
}
const float ZB = -.76;   // the motherboard's front
// where the moving parts are (taken apart, they come out towards you)
vec3 offRam(){ return vec3(0., 0., 1.05) * uX; }
vec3 offPump(){ return vec3(0., 0., 1.35) * uX; }
vec3 offGpu(){ return vec3(0., -.05, 1.65) * uX; }
vec3 offRad(){ return vec3(0., .2, 2.1) * uX; }
vec3 offFront(){ return vec3(-1.05, 0., 0.) * uX; }
vec3 offShroud(){ return vec3(0., -.02, 1.45) * uX; }
vec3 radC(){ return vec3(-.025, 4.66, .25) + offRad(); }
// a 120 mm fan, facing along its own y: a frame with a round hole, a hub on four struts, nine blades, a ring of light
vec2 fan(vec3 p, float spin, float frameId){
  float bx = sdBox(p, vec3(.62, .14, .62));
  if (bx > .3) return vec2(bx, 0.);
  float rr = length(p.xz);
  vec2 r = vec2(max(sdRB(p, vec3(.6, .125, .6), .05), .565 - rr), frameId);
  r = U(r, vec2(length(vec2(rr - .572, p.y)) - .02, 81.));
  r = U(r, vec2(sdCyl(p, .18, .11), 82.));
  if (rr < .6 && abs(p.y) < .14) {
    float a = atan(p.z, p.x) - spin + rr * 1.1, sec = .6981;
    float aq = mod(a, sec) - sec * .5;
    float blade = max(max(abs(aq * rr + p.y * .85) * .7 - .01, abs(p.y) - .085), max(.17 - rr, rr - .555));
    r = U(r, vec2(blade, 83.));
  }
  vec3 s = p - vec3(0., -.105, 0.);
  r = U(r, vec2(max(min(abs(s.x), abs(s.z)) - .016, max(abs(s.y) - .018, rr - .57)), frameId));
  return r;
}
// the motherboard, and what's on it
vec2 board(vec3 p){
  vec2 r = vec2(sdBox(p - vec3(.945, 3.275, ZB - .008), vec3(1.195, 1.525, .008)), 100.);
  float lim = ZB + .62 + uX * 1.45;
  if (p.z > lim) return vec2(min(r.x, p.z - lim + .02), r.y);
  // the memory slots: four, black, with a latch at each end
  float kx = clamp(floor((p.x - .6) / .08) + .5, -1.5, 1.5);
  vec3 d = p - vec3(.6 + kx * .08, 3.935, ZB + .05);
  r = U(r, vec2(sdBox(d, vec3(.026, .72, .05)), 101.));
  r = U(r, vec2(sdBox(vec3(d.x, abs(d.y) - .755, d.z - .015), vec3(.03, .035, .065)), 102.));
  // the memory: two sticks (in the second and fourth slots), lights along the top
  vec3 m = p - vec3(p.x < .56 ? .48 : .64, 3.935, ZB + .22) - offRam();
  r = U(r, vec2(sdRB(m, vec3(.034, .665, .22), .012), 110.));
  r = U(r, vec2(sdRB(m - vec3(0., 0., .248), vec3(.028, .64, .03), .014), 111.));
  // the processor's socket, and the pump on it (a cooler full of liquid): a light round it, a mirror on top
  vec3 c = p - vec3(1.15, 3.95, 0.);
  r = U(r, vec2(sdBox(c - vec3(0., 0., ZB + .025), vec3(.36, .44, .025)), 103.));
  vec3 pp = c - vec3(0., 0., ZB + .25) - offPump();
  r = U(r, vec2(sdRCyl(pp.xzy, .34, .2, .06), 112.));
  r = U(r, vec2(sdTorus(pp.xzy - vec3(0., .19, 0.), .315, .018), 113.));
  r = U(r, vec2(sdCyl(pp.xzy - vec3(0., .195, 0.), .27, .012), 114.));
  // the power stages over the top of the socket: chokes in a row, under a heatsink with fins
  vec3 v = p - vec3(1.35, 4.54, ZB + .13);
  float vrm = sdRB(v, vec3(.5, .12, .13), .02);
  vrm = max(vrm, -max(abs(mod(v.x, .07) - .035) - .012, -(v.z - .02)));
  r = U(r, vec2(vrm, 104.));
  vec3 ch = p - vec3(0., 4.3, ZB + .045); ch.x = mod(p.x - .9, .1) - .05;
  r = U(r, vec2(max(sdRB(ch, vec3(.038, .038, .045), .01), max(.88 - p.x, p.x - 1.83)), 105.));
  // over the ports at the back: a shroud, cut at an angle, with a strip of light
  vec3 io = p - vec3(1.87, 3.88, ZB + .2);
  float shroud = sdRB(io, vec3(.27, .78, .2), .03);
  shroud = max(shroud, dot(io - vec3(-.1, .3, .2), normalize(vec3(-.55, .3, 1.))));
  r = U(r, vec2(shroud, 106.));
  // the M.2 drive (the NVMe one DiceOS is on), under a heatsink; the graphics card's slot; the chipset's heatsink
  r = U(r, vec2(sdRB(p - vec3(1.42, 3.18, ZB + .035), vec3(.52, .12, .035), .015), 107.));
  r = U(r, vec2(sdBox(p - vec3(1.5, 2.9, ZB + .05), vec3(.45, .045, .05)), 103.));
  r = U(r, vec2(sdBox(p - vec3(1.5, 1.98, ZB + .05), vec3(.45, .04, .05)), 101.));
  vec3 cs = p - vec3(.45, 2.05, ZB + .05);
  r = U(r, vec2(max(sdRB(cs, vec3(.4, .2, .05), .02), dot(cs, normalize(vec3(.2, .3, 1.))) - .03), 109.));
  // power in: the 24-pin plug and its cable, round the edge and through the back; the 8-pin over the top
  r = U(r, vec2(sdBox(p - vec3(-.16, 3.85, ZB + .07), vec3(.07, .3, .07)), 108.));
  float cab = smin(sdRB(p - vec3(-.36, 3.85, ZB + .2), vec3(.18, .28, .055), .05), sdRB(p - vec3(-.55, 3.85, -.62), vec3(.055, .28, .2), .05), .1);
  r = U(r, vec2(cab, 116.));
  r = U(r, vec2(sdBox(p - vec3(.45, 4.68, ZB + .07), vec3(.1, .05, .07)), 108.));
  r = U(r, vec2(sdCap(p, vec3(.45, 4.72, ZB + .14), vec3(.45, 4.84, -.92), .05), 116.));
  return r;
}
// the graphics card: an RTX 5080, two slots thick. You see its backplate (cut open at the front end,
// where a fan pulls air through) and its edge, with a strip of light
vec2 gpu(vec3 p){
  vec3 g = p - vec3(.6, 2.58, -.04) - offGpu();
  float bb = sdBox(g, vec3(1.58, .3, .72));
  if (bb > .3) return vec2(bb, 0.);
  float body = sdRB(g, vec3(1.52, .25, .66), .045);
  float cut = sdRB(g - vec3(-1.0, .2, .02), vec3(.47, .2, .5), .1);
  vec2 r = vec2(max(body, -cut), 120.);
  vec3 fp = g - vec3(-1.0, .0, .02);
  float rr = length(fp.xz);
  if (rr < .5 && abs(fp.y) < .2) {
    float a = atan(fp.z, fp.x) - uSpin * 1.3 + rr * 1.2, sec = .6981, aq = mod(a, sec) - sec * .5;
    r = U(r, vec2(max(max(abs(aq * rr + fp.y * .8) * .7 - .01, abs(fp.y) - .1), max(.14 - rr, rr - .44)), 121.));
    r = U(r, vec2(sdCyl(fp, .14, .12), 82.));
  }
  // the bracket at the back, with its ports
  r = U(r, vec2(sdBox(g - vec3(1.56, 0., 0.), vec3(.018, .28, .62)), 103.));
  // the power socket on the edge
  r = U(r, vec2(sdBox(g - vec3(.2, .08, .68), vec3(.1, .06, .04)), 108.));
  return r;
}
vec2 map0(vec3 p){
  // the case: black steel, its glass sides (the side towards you and the front) open here
  vec3 c = p - vec3(0., 2.5, 0.);
  float shell = max(sdRB(c, vec3(2.25, 2.4, 1.15), .06), -sdBox(c, vec3(2.19, 2.34, 1.09)));
  shell = max(shell, -min(sdBox(c - vec3(0., 0., 1.15), vec3(2.17, 2.32, .2)), sdBox(c - vec3(-2.25, 0., 0.), vec3(.2, 2.32, 1.07))));
  vec2 r = vec2(shell, 150.);
  vec3 ft = vec3(abs(p.x) - 1.85, p.y - .05, abs(p.z) - .8);
  r = U(r, vec2(sdRB(ft, vec3(.22, .05, .12), .04), 151.));
  if (p.y > 5.) return r;
  // the plate the motherboard is screwed to
  r = U(r, vec2(sdBox(p - vec3(.1, 3.0, -.89), vec3(2.05, 1.84, .02)), 150.));
  // the cover over the power supply (an 850 W one, inside it), along the bottom
  r = U(r, vec2(sdRB(p - vec3(.2, .66, .12) - offShroud(), vec3(2., .5, .97), .03), 140.));
  // the motherboard and everything on it
  float bb = sdBox(p - vec3(.9, 3.27, -.3 + .7 * uX), vec3(1.42, 1.62, .58 + .75 * uX));
  if (bb < .3) r = U(r, board(p)); else r.x = min(r.x, bb);
  // the radiator's tubes, from the pump up to it
  vec3 A = vec3(1.42, 4.08, ZB + .32) + offPump(), B = radC() + vec3(1.7, -.18, -.28), M = vec3(1.78, 4.3, -.25) + vec3(0., .1, 1.7) * uX;
  float tube = min(sdCap(p, A, M, .045), sdCap(p, M, B, .045));
  vec3 o2 = vec3(.06, -.16, .1);
  tube = min(tube, min(sdCap(p, A + o2, M + o2, .045), sdCap(p, M + o2, B + vec3(0., 0., .22), .045)));
  r = U(r, vec2(tube, 115.));
  // the graphics card, and its power cable down into the cover
  r = U(r, gpu(p));
  // (three strands side by side)
  vec3 ga = vec3(.8, 2.72, .7) + offGpu(), gb = vec3(.8, 2.42, .84) + offGpu(), gd = vec3(.8, 1.16, .84) + offShroud();
  float sx = clamp(floor((p.x - .8) / .075 + .5), -1., 1.);
  vec3 ps = p - vec3(sx * .075, 0., 0.);
  r = U(r, vec2(min(sdCap(ps, ga, gb, .034), sdCap(ps, gb, gd, .034)), 117.));
  // the radiator, and three fans under it, blowing up and out through the top
  vec3 q = p - radC();
  float rb = sdBox(q - vec3(0., -.17, 0.), vec3(1.98, .32, .66));
  if (rb < .3) {
    r = U(r, vec2(sdRB(q, vec3(1.78, .13, .6), .02), 130.));
    vec3 et = vec3(abs(q.x) - 1.86, q.y, q.z);
    r = U(r, vec2(sdRB(et, vec3(.08, .15, .62), .03), 131.));
    vec3 f = q - vec3(0., -.27, 0.);
    float fx = clamp(floor(f.x / 1.2 + .5), -1., 1.);
    f.x -= fx * 1.2;
    r = U(r, fan(f, uSpin + fx * 1.7, 80.));
  } else r.x = min(r.x, rb);
  // three fans in the front, pulling air in; one at the back, pushing it out
  vec3 fq = p - vec3(-1.99, 2.86, 0.) - offFront();
  float fb = sdBox(fq, vec3(.16, 1.9, .65));
  if (fb < .3) {
    vec3 ff = vec3(fq.y, fq.x, fq.z);
    float fy = clamp(floor(ff.x / 1.25 + .5), -1., 1.);
    ff.x -= fy * 1.25;
    r = U(r, fan(ff, uSpin * .9 + fy * 2.1, 80.));
  } else r.x = min(r.x, fb);
  vec3 bq = p - vec3(2.06, 4.0, .3);
  r = U(r, fan(vec3(bq.y, bq.x, bq.z), -uSpin, 80.));
  return r;
}
vec2 map(vec3 p){ vec2 r = map0(p); r.x = max(r.x, p.y - uLevel); return r; }
vec3 normalAt(vec3 p){
  const vec2 k = vec2(1., -1.); float e = .003;
  return normalize(k.xyy * map(p + k.xyy * e).x + k.yyx * map(p + k.yyx * e).x + k.yxy * map(p + k.yxy * e).x + k.xxx * map(p + k.xxx * e).x);
}
float shadow(vec3 ro, vec3 rd){
  float res = 1., t = .03 + .05 * hash(gl_FragCoord.xy);
  for (int i = 0; i < 22; i++) { float h = map(ro + rd * t).x; res = min(res, 8. * h / t); t += clamp(h, .03, .5); if (res < .03 || t > 9.) break; }
  return clamp(res, 0., 1.);
}
vec3 env(vec3 r){ vec3 c = mix(vec3(.45, .44, .42), vec3(.98, .975, .96), smoothstep(-.5, .7, r.y)); return c + vec3(1.) * smoothstep(.5, .9, r.y) * smoothstep(1., .3, abs(r.x + .2)) * .8; }
// copper on the board, and how far along it this point is
void seg(vec2 q, vec2 a, vec2 b, float id, float t0, inout vec3 best){
  vec2 pa = q - a, ba = b - a; float h = clamp(dot(pa, ba) / dot(ba, ba), 0., 1.);
  float d = length(pa - ba * h);
  if (d < best.x) best = vec3(d, id, t0 + h * length(ba));
}
vec3 traces(vec2 q){
  vec3 b = vec3(1e5, -1., 0.);
  seg(q, vec2(-.09, 3.85), vec2(.3, 3.85), 0., 0., b); seg(q, vec2(.3, 3.85), vec2(.3, 4.3), 0., .39, b); seg(q, vec2(.3, 4.3), vec2(.85, 4.3), 0., .84, b);
  for (int i = 0; i < 4; i++) { float y = 3.62 + float(i) * .2; seg(q, vec2(.79, y), vec2(.42, y), 1., 0., b); }
  for (int i = 0; i < 3; i++) { float x = 1.0 + float(i) * .15; seg(q, vec2(x, 3.5), vec2(x, 2.95), 2., 0., b); }
  seg(q, vec2(1.62, 3.52), vec2(1.62, 3.3), 3., 0., b);
  seg(q, vec2(.86, 3.56), vec2(.86, 2.4), 4., 0., b); seg(q, vec2(.86, 2.4), vec2(.7, 2.26), 4., 1.16, b);
  seg(q, vec2(1.62, 3.62), vec2(1.52, 3.62), 5., 0., b); seg(q, vec2(2.05, 3.05), vec2(1.62, 3.05), 5., 0., b); seg(q, vec2(1.62, 3.05), vec2(1.62, 3.4), 5., .43, b);
  seg(q, vec2(2.05, 2.9), vec2(.92, 2.3), 6., 0., b);
  return b;
}
float litOf(float id){
  if ((id > 102.5 && id < 103.5) || (id > 111.5 && id < 114.5)) return bit(uLit, 0.);
  if (id > 109.5 && id < 111.5) return bit(uLit, 1.);
  if (id > 119.5 && id < 121.5) return bit(uLit, 2.);
  if (id > 106.5 && id < 107.5) return bit(uLit, 3.);
  if ((id > 139.5 && id < 140.5) || (id > 115.5 && id < 117.5)) return bit(uLit, 4.);
  if (id > 108.5 && id < 109.5) return bit(uLit, 5.);
  if (id > 105.5 && id < 106.5) return bit(uLit, 6.);
  if (id > 79.5 && id < 83.5) return bit(uLit, 8.);
  if (id > 129.5 && id < 131.5 || (id > 114.5 && id < 115.5)) return bit(uLit, 10.);
  return 0.;
}
// glass in front of what the ray found: tinted a little, and the studio reflected in it
vec4 glass(vec3 ro, vec3 rd, float tHit){
  vec4 g = vec4(0.);
  float zs = 1.15 + 1.9 * uX;
  float t = (zs - ro.z) / rd.z;
  if (t > 0. && t < tHit) { vec3 h = ro + rd * t; if (abs(h.x) < 2.2 && h.y > .16 && h.y < 4.84 && h.y < uLevel) { float F = .05 + .9 * pow(1. - abs(rd.z), 5.); g = vec4(env(reflect(rd, vec3(0., 0., 1.))) * F, .035 + F); } }
  float xs = -2.25 - 1.3 * uX;
  t = (xs - ro.x) / rd.x;
  if (t > 0. && t < tHit) { vec3 h = ro + rd * t; if (abs(h.z) < 1.1 && h.y > .16 && h.y < 4.84 && h.y < uLevel) { float F = .05 + .9 * pow(1. - abs(rd.x), 5.); vec4 f = vec4(env(reflect(rd, vec3(-1., 0., 0.))) * F, .035 + F); g = f + g * (1. - f.a); } }
  return g;
}
void main(){
  vec2 uv = (gl_FragCoord.xy - uOff - .5 * uRes) / uRes.y * 2.;
  vec3 rd = normalize(uF + uv.x * uFov * uR + uv.y * uFov * uU), ro = uRo;
  vec3 bc = vec3(0., 2.5, .4 + .9 * uX); float bR = 4.4 + 1.4 * uX;
  vec3 oc = ro - bc; float bb = dot(oc, rd), cc = dot(oc, oc) - bR * bR, hh = bb * bb - cc;
  // (the shadow on the desk reaches further than the case)
  float tp = (0. - ro.y) / rd.y;
  if (hh < 0. && !(rd.y < 0. && length((ro + rd * tp).xz - vec2(-.6, -.4)) < 6.5)) { gl_FragColor = vec4(0.); return; }
  float t = hh > 0. ? max(0., -bb - sqrt(hh)) : 1e5, tEnd = hh > 0. ? -bb + sqrt(hh) : 0.;
  vec3 p; vec2 hit; bool found = false;
  float pix = uFov * 2. / uRes.y, edge = 1e5;
  for (int i = 0; i < 180; i++) {
    if (t > tEnd) break;
    p = ro + rd * t;
    hit = map(p);
    edge = min(edge, hit.x / (t * pix));
    if (hit.x < .0007 * t) { found = true; break; }
    t += hit.x * .9;
  }
  vec3 L = normalize(vec3(-.4, .85, .7));
  if (!found) {
    vec4 o = vec4(0.);
    if (tp > 0. && rd.y < 0.) {
      vec3 g = ro + rd * tp;
      float sh = 1. - shadow(g + vec3(0., .01, 0.), L);
      float a = sh * .34 * smoothstep(7., 3., length(g.xz - vec2(-.3, -.2)));
      o = vec4(vec3(.07) * a, a);
    }
    vec4 gl = glass(ro, rd, 1e5);
    gl_FragColor = gl + o * (1. - gl.a);
    return;
  }
  vec3 n = normalAt(p), v = -rd;
  vec3 H = normalize(L + v);
  float dif = max(dot(n, L), 0.), ndv = max(dot(n, v), 0.), sp = pow(max(dot(n, H), 0.), 90.);
  float F = .04 + .96 * pow(1. - ndv, 5.);
  vec3 E = env(reflect(rd, n));
  float id = hit.y;
  vec3 col, em = vec3(0.);
  vec3 black = vec3(.035) * (.35 + .65 * dif) + F * E * .35 + sp * .3;
  vec3 gun = vec3(.13, .135, .15) * (.3 + .6 * dif) + vec3(.4) * E * .35 + sp * .6;
  vec3 metal = vec3(.78, .79, .81) * (.25 + .4 * dif) + vec3(.75) * E * .45 + sp * .9;
  if (id < 80.5) col = black * .8;                                                   // a fan's frame
  else if (id < 81.5) { em = rgbAt(atan(p.z - 2.5, p.x) * 3. + p.y * 2. + p.x); col = black * .5 + em * .3; }
  else if (id < 82.5) col = vec3(.05) * (.4 + .6 * dif) + F * E * .5 + sp * .6;     // a hub
  else if (id < 83.5) { col = vec3(.11, .11, .12) * (.4 + .6 * dif) + F * E * .2; em = rgbAt(p.x + p.y * 2.) * .22; }   // blades, lit by the ring
  else if (id < 100.5) {
    // the motherboard: matte black, grey printing, copper under it that lights up as things go along it
    vec2 q = p.xy;
    vec3 g = vec3(.03, .032, .036);
    if (n.z > .5) {
      vec3 tr = traces(q);
      float line = smoothstep(.022, .012, tr.x);
      float on = tr.y >= 0. ? bit(uTr, tr.y) : 0.;
      float pulse = smoothstep(.2, 0., abs(mod(tr.z - uT * 2., 1.) - .5));
      g = mix(g, mix(vec3(.08, .085, .09), uCol * (1. + 1.6 * pulse), on), line);
      float fine = smoothstep(.01, .004, abs(fract(q.y * 7. + floor(q.x * 4.) * .37) - .5) / 7.) * step(.55, hash(floor(q * 4.)));
      g = mix(g, vec3(.09, .095, .1), fine * .6 * (1. - line));
      vec2 hq = vec2(abs(q.x - .95) - 1.05, abs(q.y - 3.27) - 1.35);
      g = mix(g, vec3(.75, .76, .78), smoothstep(.05, .035, length(hq)) * smoothstep(.02, .03, length(hq)));
      float silk = abs(box2(q - vec2(.6, 3.935), vec2(.17, .78)));
      g = mix(g, vec3(.32), smoothstep(.008, .003, silk));
      col = g * (.45 + .55 * dif) + F * E * .25 + sp * .3;
    } else col = vec3(.05) * (.4 + .6 * dif);
  }
  else if (id < 101.5) col = black * .9;
  else if (id < 102.5) col = vec3(.55, .56, .6) * (.4 + .6 * dif) + sp * .3;
  else if (id < 103.5) col = metal;
  else if (id < 104.5) col = gun * (.8 + .2 * step(.5, fract(p.x * 14.)));         // the power stages' heatsink
  else if (id < 105.5) col = vec3(.2) * (.4 + .6 * dif) + sp * .3;
  else if (id < 106.5) {                                                            // the shroud over the ports, with its strip of light
    col = gun;
    float strip = smoothstep(.022, .008, abs(p.y - 3.88 - (p.x - 1.87) * 1.6 + .1));
    em = rgbAt(p.y * 3.) * strip * 1.6;
  }
  else if (id < 107.5 || (id > 108.5 && id < 109.5)) col = gun * (.85 + .15 * step(.5, fract(p.x * 22.)));   // heatsinks, ridged
  else if (id < 108.5) col = black;
  else if (id < 110.5) {                                                            // the memory's heat spreader: dark, with a facet
    col = gun * .8;
    col = mix(col, metal * .7, step(.18, abs(p.y - 3.935 - (p.z - ZB) * .6 + .1)) * step(abs(p.y - 3.935 - (p.z - ZB) * .6 + .1), .2));
  }
  else if (id < 111.5) {                                                            // its light bar: ten lights under a frosted cover
    float seg = fract((p.y - 3.3) * 7.5);
    em = rgbAt(p.y * 4. + p.x * 8.) * (.75 + .5 * smoothstep(.5, .1, abs(seg - .5))) * 1.5;
    col = vec3(.9) * .25 + em * .3;
  }
  else if (id < 112.5) col = vec3(.02) * (.4 + .6 * dif) + F * E * .7 + sp;          // the pump: glossy black
  else if (id < 113.5) { em = rgbAt(atan(p.y - 3.95, p.x - 1.15) * 2.) * 1.6; col = em * .3; }
  else if (id < 114.5) {                                                            // its top: an infinity mirror
    float rr = length(p.xy - vec2(1.15, 3.95));
    float rings = smoothstep(.35, .5, abs(fract(rr * 18. - uT * .6) - .5) * 2.);
    em = rgbAt(rr * 20. + atan(p.y - 3.95, p.x - 1.15)) * rings * (1. - rr / .3) * 1.3;
    col = vec3(.02) + F * E * .6 + em * .4;
  }
  else if (id < 115.5) col = vec3(.04) * (.4 + .6 * dif) * (.8 + .2 * step(.5, fract((p.x + p.y) * 30.))) + F * E * .15;   // braided tubes
  else if (id < 117.5) {                                                            // sleeved cables: black, a fine weave
    col = vec3(.03) * (.4 + .6 * dif) * (.75 + .25 * step(.5, fract((p.x + p.y + p.z) * 26.))) + F * E * .12;
    col += uCol * litOf(id) * smoothstep(.75, 1., fract(-p.y * .9 - uT * 1.6)) * 1.2;
  }
  else if (id < 120.5) {                                                            // the card: a black backplate with vents, a silver band and a strip of light on its edge
    vec3 g = p - offGpu();
    col = vec3(.05) * (.35 + .65 * dif) + F * E * .4 + sp * .4;
    if (n.y > .7) col *= .85 + .15 * step(.5, fract(g.x * 16.)) * step(g.x, .4);
    if (n.z > .7) {
      col = mix(col, metal * .9, step(abs(g.y - 2.58), .1));
      float strip = smoothstep(.02, .008, abs(g.y - 2.58)) * step(abs(g.x - .6), 1.35);
      em = rgbAt(g.x * 2.) * strip * 1.8;
    }
  }
  else if (id < 121.5) { col = vec3(.08) * (.4 + .6 * dif) + F * E * .2; em = rgbAt(p.x) * .12; }
  else if (id < 130.5) col = black * (.8 + .2 * step(.5, fract(p.x * 30.)));      // the radiator's fins
  else if (id < 131.5) col = black;
  else if (id < 140.5) {                                                            // the cover: vents on top
    col = vec3(.045) * (.4 + .6 * dif) + F * E * .3 + sp * .2;
    vec3 s = p - offShroud();
    if (n.y > .7) col *= 1. - .6 * step(.5, fract(s.x * 9.)) * step(abs(s.z - .3), .45) * step(abs(s.x - .9), .9);
  }
  else if (id < 150.5) {                                                            // the case: black steel, a mesh on top
    col = vec3(.04) * (.35 + .65 * dif) + F * E * .3 + sp * .25;
    if (n.y > .7 && p.y > 4.8) { vec2 hq = fract(p.xz * 7.) - .5; col *= .4 + .6 * smoothstep(.22, .3, length(hq)); }
  }
  else col = vec3(.03) * (.4 + .6 * dif);
  // the lights inside throw their colour round the case
  vec3 fl = vec3(-1.75, 2.86, 0.) + offFront(), tl = radC() + vec3(0., -.4, 0.), ml = vec3(.56, 3.9, -.2) + offRam(), gl = vec3(.6, 2.58, .8) + offGpu();
  vec3 glow = rgbAt(-1.) * 1.1 / (1. + dot(p - fl, p - fl) * 2.6) * max(dot(n, normalize(fl - p)), 0.)
    + rgbAt(3.) * .8 / (1. + dot(p - tl, p - tl) * 2.) * max(dot(n, normalize(tl - p)), 0.)
    + rgbAt(6.) * .6 / (1. + dot(p - ml, p - ml) * 4.) * max(dot(n, normalize(ml - p)), 0.)
    + rgbAt(1.) * .5 / (1. + dot(p - gl, p - gl) * 3.) * max(dot(n, normalize(gl - p)), 0.);
  col += glow * .3;
  float lit = litOf(id);
  col = mix(col, col * .7 + uCol * .45, lit * (.55 + .45 * sin(uT * 5.)));
  col *= .5 + .5 * shadow(p + n * .02, L);
  float ao = 0.;
  for (int i = 1; i <= 3; i++) { float s = .07 * float(i); ao += (s - map(p + n * s).x) / float(i); }
  col *= clamp(1. - ao * 1.6, .35, 1.);
  col += em;
  float cutK = smoothstep(.03, .0, abs(p.y - uLevel));
  col = mix(col, uScan * 1.6 + .2, cutK) + uScan * smoothstep(.25, 0., uLevel - p.y) * .9 * step(uLevel, 5.);
  col += vec3(1., .86, .62) * uFlash * smoothstep(2.5, 0., length(p - vec3(1.15, 3.95, -.4)));
  col = pow(col, vec3(1. / 2.2));
  vec4 gg = glass(ro, rd, t);
  gl_FragColor = gg + vec4(col, 1.) * (1. - gg.a);
}`;

  const NAMES = ['uRo', 'uF', 'uR', 'uU', 'uFov', 'uT', 'uLit', 'uTr', 'uCol', 'uLevel', 'uScan', 'uFlash', 'uX', 'uMode', 'uRgbC', 'uOn', 'uSpin'];
  // each computer: where the camera looks, from how far, how high it's built (its level), and its heart (the die lands there)
  const KINDS = {
    pi: { frag: PI_FRAG, yaw: 0.8, pitch: 0.62, dist: 12, target: [0.5, 0.35, 0.3], lo: -0.5, hi: 2.4, heart: [-1.2, 0.18, -0.1], heartR: 0.8 },
    pc: { frag: PC_FRAG, yaw: -0.5, pitch: 0.32, dist: 8.3, target: [0.25, 2.5, 0], lo: -0.2, hi: 5.2, heart: [1.15, 3.95, -0.3], heartR: 0.35 },
  };
  const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

  function create(stage, opts) {
    opts = opts || {};
    const gl = stage.gl;
    const progs = { pi: stage.program(PI_FRAG, NAMES, opts.onError), pc: stage.program(PC_FRAG, NAMES, opts.onError) };
    if (!progs.pi.build()) return null;
    const rig = {
      kind: 'pi', want: 'pi', build: 1, yaw: KINDS.pi.yaw, pitch: KINDS.pi.pitch, dist: KINDS.pi.dist, target: KINDS.pi.target.slice(), fov: 0.42,
      lit: 0, tr: 0, col: [1, 0.5, 0.2], flash: 0, explode: 0, explodeTo: 0, mode: 0, rgb: [0.2, 0.6, 1], on: 1, scan: [0.2, 0.75, 1],
      spin: 0, spinP: 0, drag: false, still: !!opts.still, time: 0, fanA: 0, fanSpeed: 1, onKind: null,
    };
    rig.KINDS = KINDS;
    // the PC's drawing is big: get it ready once the page is quiet, so switching to it doesn't stall
    rig.prepare = () => progs.pc.build();
    rig.show = function (kind) {
      if (!KINDS[kind] || kind === rig.want) return;
      rig.want = kind;
      if (kind === 'pc') progs.pc.build();
    };
    rig.set = (o) => Object.assign(rig, o);
    rig.drag2 = (dx, dy) => { rig.yaw -= dx * 0.006; rig.pitch = Math.max(0.08, Math.min(1.35, rig.pitch + dy * 0.005)); rig.spin = -dx * 0.006; rig.spinP = dy * 0.005; };
    const norm = (v) => { const l = Math.hypot(v[0], v[1], v[2]) || 1; return v.map((x) => x / l); };
    const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
    let box = { left: 0, top: 0, width: 1, height: 1 }, cam = null;
    function camera() {
      const cp = Math.cos(rig.pitch), t = rig.target, d = rig.dist * (1 + 0.32 * rig.explode);
      const ro = [t[0] + d * cp * Math.sin(rig.yaw), t[1] + d * Math.sin(rig.pitch), t[2] + d * cp * Math.cos(rig.yaw)];
      const f = norm([t[0] - ro[0], t[1] - ro[1], t[2] - ro[2]]), r = norm(cross(f, [0, 1, 0])), u = cross(r, f);
      return { ro, f, r, u };
    }
    // on a narrow screen it steps back, so the whole thing fits across
    const fovAt = (w, h) => rig.fov * Math.max(1, 1.3 * h / Math.max(1, w));
    rig.project = function (pt) {
      const c = cam || camera(), w = box.width, h = box.height;
      const rel = [pt[0] - c.ro[0], pt[1] - c.ro[1], pt[2] - c.ro[2]];
      const z = rel[0] * c.f[0] + rel[1] * c.f[1] + rel[2] * c.f[2];
      const x = rel[0] * c.r[0] + rel[1] * c.r[1] + rel[2] * c.r[2], y = rel[0] * c.u[0] + rel[1] * c.u[1] + rel[2] * c.u[2];
      const fv = fovAt(w, h);
      return [w / 2 + (x / z) / fv * h / 2, h / 2 - (y / z) / fv * h / 2];
    };
    // (where its box is, for working out where things are before it's drawn there)
    rig.setBox = (b) => { box = b; cam = camera(); };
    // the heart of the one that's showing (where the die lands), and how big it looks, in CSS pixels in the box
    rig.heart = function () {
      const K = KINDS[rig.kind], a = rig.project(K.heart), c = cam || camera();
      const b = rig.project([K.heart[0] + c.r[0] * K.heartR, K.heart[1] + c.r[1] * K.heartR, K.heart[2] + c.r[2] * K.heartR]);
      return { x: a[0], y: a[1], r: Math.hypot(b[0] - a[0], b[1] - a[1]) };
    };
    let last = 0;
    rig.frame = function (now, drawBox) {
      const dt = Math.min(0.05, last ? (now - last) / 1000 : 0.016);
      last = now;
      box = drawBox;
      rig.time += rig.still ? dt * 0.25 : dt;
      // switching: the one there sinks away, the other builds up from the bottom (and the camera moves over)
      if (rig.want !== rig.kind) {
        rig.build = Math.max(0, rig.build - dt * 2.2);
        if (rig.build <= 0) {
          rig.kind = rig.want;
          const K = KINDS[rig.kind];
          rig.yaw = K.yaw; rig.pitch = K.pitch; rig.dist = K.dist; rig.target = K.target.slice();
          if (rig.onKind) rig.onKind(rig.kind);
        }
      } else rig.build = Math.min(1, rig.build + dt * (rig.kind === 'pc' ? 0.75 : 1.1));
      rig.explode += (rig.explodeTo - rig.explode) * Math.min(1, dt * 3.2);
      rig.flash *= Math.pow(0.12, dt);
      // the fans: spin up when it's on, slow to a stop when it's off
      rig.fanSpeed += ((rig.on ? 1 : 0) - rig.fanSpeed) * Math.min(1, dt * 1.5);
      rig.fanA += dt * 11 * rig.fanSpeed * (rig.still ? 0.2 : 1);
      if (!rig.drag) {
        if (Math.abs(rig.spin) > 0.0002 || Math.abs(rig.spinP) > 0.0002) { rig.yaw += rig.spin; rig.pitch = Math.max(0.08, Math.min(1.35, rig.pitch + rig.spinP)); const f = Math.pow(0.05, dt); rig.spin *= f; rig.spinP *= f; }
        else if (!rig.still) rig.yaw += Math.sin(now / 5200) * dt * 0.05;
      }
      cam = camera();
      const K = KINDS[rig.kind], p = progs[rig.kind];
      const level = K.lo + (K.hi - K.lo) * ease(Math.max(0, Math.min(1, rig.build)));
      stage.draw(p, drawBox, (U, k) => {
        gl.uniform3fv(U.uRo, cam.ro); gl.uniform3fv(U.uF, cam.f); gl.uniform3fv(U.uR, cam.r); gl.uniform3fv(U.uU, cam.u);
        gl.uniform1f(U.uFov, fovAt(drawBox.width, drawBox.height)); gl.uniform1f(U.uT, rig.time);
        gl.uniform1f(U.uLit, rig.lit); gl.uniform1f(U.uTr, rig.tr); gl.uniform3fv(U.uCol, rig.col);
        gl.uniform1f(U.uLevel, rig.build >= 1 ? 99 : level); gl.uniform3fv(U.uScan, rig.scan); gl.uniform1f(U.uFlash, rig.flash);
        if (U.uX) gl.uniform1f(U.uX, rig.explode);
        if (U.uMode) gl.uniform1f(U.uMode, rig.mode);
        if (U.uRgbC) gl.uniform3fv(U.uRgbC, rig.rgb);
        if (U.uOn) gl.uniform1f(U.uOn, 0.25 + 0.75 * rig.fanSpeed);
        if (U.uSpin) gl.uniform1f(U.uSpin, rig.fanA);
      });
    };
    return rig;
  }

  root.DiceRig = { create, KINDS };
})(typeof window !== 'undefined' ? window : globalThis);
