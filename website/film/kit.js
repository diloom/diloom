// What the films share: the time, the drawing helpers and the end, with the logo. Each film gives its times and seek(t) to run().
const Q = new URLSearchParams(location.search), W = +(Q.get('w') || 1920), H = +(Q.get('h') || 1080);
const wide = W > H, film = document.getElementById('film');
film.style.width = W + 'px'; film.style.height = H + 'px';
const NS = 'http://www.w3.org/2000/svg';
const el = (parent, tag = 'div', css = {}, html = '') => { const e = document.createElement(tag); Object.assign(e.style, css); e.innerHTML = html; parent.append(e); return e; };
const sv = (parent, tag, attrs) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); parent.append(e); return e; };
const px = (n) => n + 'px';
// ---- time
const clamp = (x) => Math.max(0, Math.min(1, x));
const lin = (t, a, b) => clamp((t - a) / (b - a));
const ease = (x) => 1 - (1 - x) ** 4;
const both = (x) => x < .5 ? 8 * x ** 4 : 1 - 8 * (1 - x) ** 4;
const pop = (x) => x <= 0 ? 0 : x >= 1 ? 1 : 1 + 2.4 * (x - 1) ** 3 + 1.4 * (x - 1) ** 2;
const spring = (s) => s <= 0 ? 0 : 1 - Math.exp(-6 * s) * Math.cos(15 * s);
const mix = (a, b, x) => a + (b - a) * x;
const at = (p) => p[0].toFixed(1) + ' ' + p[1].toFixed(1);
const mp = (a, b, x) => [mix(a[0], b[0], x), mix(a[1], b[1], x)];
const show = (e, o) => { e.style.opacity = o; e.style.visibility = o > .001 ? 'visible' : 'hidden'; };
const tall = H / W > 1.5;
const M = wide ? 120 : 76;                       // the margin

// ---- the end, over what is already there: the braces close, the graph is drawn, the check proves it
function ending(words) {
  const end = el(film, 'div', { inset: 0 });
  const LS = wide ? 430 : 500, LX = wide ? 170 : (W - LS) / 2, LY = wide ? (H - LS) / 2 : (tall ? 330 : 120);
  const logo = sv(end, 'svg', { viewBox: '0 0 128 128', width: LS, height: LS, class: 'logo', style: `position:absolute;left:${LX}px;top:${LY}px;overflow:visible` });
  const brand = { fill: 'none', stroke: '#0a0a0a', 'stroke-linecap': 'round', 'stroke-linejoin': 'round', pathLength: 1 };
  const bl = sv(logo, 'path', { ...brand, 'stroke-width': 9.5, d: 'M 40 14 C 30 14 35 33 24 36 C 35 39 30 58 40 58' });
  const br = sv(logo, 'path', { ...brand, 'stroke-width': 9.5, d: 'M 88 14 C 98 14 93 33 104 36 C 93 39 98 58 88 58' });
  const links = [[64, 36, 40, 93], [40, 93, 89, 93], [64, 36, 89, 93]].map(([x1, y1, x2, y2]) => sv(logo, 'path', { ...brand, 'stroke-width': 6, d: `M${x1} ${y1}L${x2} ${y2}` }));
  const nodes = [[64, 36], [40, 93]].map(([cx, cy]) => sv(logo, 'circle', { cx, cy, r: 10, fill: '#0a0a0a' }));
  const badge = sv(logo, 'circle', { cx: 89, cy: 93, r: 25, fill: '#0a0a0a', stroke: '#ff5a1f', 'stroke-width': 5 });
  const check = sv(logo, 'path', { ...brand, stroke: '#fff', 'stroke-width': 9, d: 'M77.2 93 l8.3 9.7 l16.7 -18.1' });
  const ink = { position: 'absolute', color: '#0a0a0a' };
  const TX = wide ? 700 : M, TY = wide ? 262 : LY + LS + 50, tw = wide ? W - 700 - 110 : W - 2 * M;
  const word = el(end, 'div', { ...ink, left: px(TX), top: px(TY), width: px(tw), font: `800 ${wide ? 190 : 200}px/1 Grotesk`, letterSpacing: '-.05em', textAlign: wide ? 'left' : 'center' }, 'diloom');
  const line = el(end, 'div', { ...ink, left: px(TX), top: px(TY + (wide ? 222 : 236)), width: px(tw), font: `650 ${wide ? 52 : 54}px/1.14 Grotesk`, letterSpacing: '-.025em', textAlign: wide ? 'left' : 'center', textWrap: 'balance' }, words);
  const site = el(end, 'div', { ...ink, left: px(TX), top: px(TY + (wide ? 432 : 470)), width: px(tw), font: `600 ${wide ? 32 : 36}px/1.5 Mono`, textAlign: wide ? 'left' : 'center' }, wide ? 'diloom.dev  ·  open source, MIT' : 'diloom.dev<br>open source, MIT');
  site.style.whiteSpace = 'pre-wrap';
  return { x: LX + LS * .7, y: LY + LS * .72, seek(t, start) {
    show(end, lin(t, start, start + .1));
    const u = t - start, b = pop(lin(u, .15, .8));
    bl.setAttribute('transform', `translate(${mix(-70, 0, b)} 0)`); br.setAttribute('transform', `translate(${mix(70, 0, b)} 0)`);
    bl.style.opacity = br.style.opacity = lin(u, .15, .3);
    nodes.forEach((n, i) => { n.style.transform = `scale(${pop(lin(u, .75 + i * .3, 1.15 + i * .3))})`; });
    links.forEach((l, i) => { const x = both(lin(u, .95 + i * .3, 1.4 + i * .3)); l.style.strokeDasharray = `${x} 2`; l.style.opacity = x > 0 ? 1 : 0; });
    badge.style.transform = `scale(${pop(lin(u, 1.75, 2.15))})`;
    const ck = ease(lin(u, 2.1, 2.45)); check.style.strokeDasharray = `${ck} 2`; check.style.opacity = ck > 0 ? 1 : 0;
    logo.style.transform = `scale(${1 + .05 * Math.exp(-Math.max(0, u - 2.15) * 8) * (u > 2.15 ? 1 : 0)})`;
    [[word, 1.5], [line, 2.4], [site, 3.1]].forEach(([e, a]) => { const x = ease(lin(u, a, a + .7)); show(e, x); e.style.transform = `translateY(${(1 - x) * 40}px)`; });
  } };
}

// ---- every frame is asked by render.mjs; ?play watches the film, ?t= one moment of it
function run(T, seek) {
  window.T = T; window.seek = seek; window.length = T.end;
  seek(0);
  if (Q.has('play')) { const s = performance.now(); (function f(n) { seek(((n - s) / 1000) % T.end); requestAnimationFrame(f); })(s); }
  if (Q.has('t')) document.fonts.ready.then(() => seek(+Q.get('t')));
}
