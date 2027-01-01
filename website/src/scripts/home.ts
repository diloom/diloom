// The home page works without this file: the logo is whole and every text is there. It adds the threads, the film
// button, the logo drawn part by part and the terminals written line by line.
const all = <T extends Element>(sel: string, root: ParentNode = document) => [...root.querySelectorAll<T>(sel)];
const calm = matchMedia('(prefers-reduced-motion: reduce)');
const NS = 'http://www.w3.org/2000/svg';
type Point = [number, number];
const mix = (a: Point, b: Point, t: number): Point => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
const at = (p: Point) => p.map((n) => n.toFixed(1)).join(' ');

// ---- the loom: a thread from each check to its rule; removing the check cuts the thread
const loom = document.getElementById('loom')!, svg = loom.querySelector<SVGSVGElement>('.threads')!;
const guards = all<HTMLButtonElement>('.guard', loom).sort((a, b) => +a.dataset.rule! - +b.dataset.rule!);
const cards = all<HTMLElement>('.rule', loom), pane = loom.querySelector('.pane')!;
const result = document.getElementById('result')!, bar = document.getElementById('bar')!;
const toggle = document.getElementById('toggle')!, icon = document.getElementById('favicon') as HTMLLinkElement;
const make = (tag: string, name = '') => { const e = document.createElementNS(NS, tag); if (name) e.setAttribute('class', name); return svg.appendChild(e); };
const threads = guards.map((guard, i) => ({
  guard, card: cards[i], cut: false, x: 0, v: 0,
  left: make('path'), right: make('path'), pulse: make('path', `pulse p${i}`), a: make('circle'), b: make('circle'),
}));
threads.forEach((t) => { t.pulse.setAttribute('pathLength', '1'); t.a.setAttribute('r', '9'); t.b.setAttribute('r', '9'); });

function draw() {
  const box = loom.getBoundingClientRect(), edge = pane.getBoundingClientRect(), wide = innerWidth > 820;
  threads.forEach((t, i) => {
    const g = t.guard.getBoundingClientRect(), c = t.card.getBoundingClientRect();
    const y1 = g.top + g.height / 2 - box.top, y2 = c.top + c.height / 2 - box.top;
    let halves: [string, string], whole: string, A: Point, B: Point;
    if (wide) {
      A = [edge.right - box.left, y1]; B = [c.left - box.left, y2];
      const bend = (B[0] - A[0]) * .55, C: Point = [A[0] + bend, y1], E: Point = [B[0] - bend, y2];
      const p = mix(A, C, .5), q = mix(C, E, .5), r = mix(E, B, .5), s = mix(p, q, .5), u = mix(q, r, .5), M = mix(s, u, .5);
      // cut: each half falls back to its own end
      const lead: Point = [A[0] + bend * .35, A[1] + 52], tail: Point = [B[0] - bend * .35, B[1] + 52];
      halves = [`M${at(A)}C${at(mix(p, [A[0] + bend * .5, A[1]], t.x))} ${at(mix(s, [A[0] + bend * .5, A[1] + 26], t.x))} ${at(mix(M, lead, t.x))}`,
        `M${at(B)}C${at(mix(r, [B[0] - bend * .5, B[1]], t.x))} ${at(mix(u, [B[0] - bend * .5, B[1] + 26], t.x))} ${at(mix(M, tail, t.x))}`];
      whole = `M${at(A)}C${at(C)} ${at(E)} ${at(B)}`;
    } else {
      // one column: the threads go down the margin, side by side
      A = [edge.left - box.left, y1]; B = [c.left - box.left, y2];
      const x = A[0] - 11 - (2 - i) * 9, mid = (y1 + y2) / 2, gap = (y2 - y1) * .32 * t.x, turn = 8;
      halves = [`M${at(A)}H${x + turn}Q${x} ${y1} ${x} ${y1 + turn}V${mid - gap}`, `M${at(B)}H${x + turn}Q${x} ${y2} ${x} ${y2 - turn}V${mid + gap}`];
      whole = `${halves[0]}V${y2 - turn}Q${x} ${y2} ${x + turn} ${y2}H${B[0]}`;
    }
    t.left.setAttribute('d', halves[0]); t.right.setAttribute('d', halves[1]);
    t.pulse.setAttribute('d', whole); (t.pulse as SVGElement).style.display = t.cut || t.x > .05 ? 'none' : '';
    [[t.a, A], [t.b, B]].forEach(([dot, p]) => { (dot as Element).setAttribute('cx', `${(p as Point)[0]}`); (dot as Element).setAttribute('cy', `${(p as Point)[1]}`); });
  });
}
let last = 0, until = 0;
function tick(now: number) {
  const dt = Math.min((now - last) / 1000, .032); last = now;
  let moving = now < until;
  for (const t of threads) {
    const goal = t.cut ? 1 : 0;
    if (calm.matches) { t.x = goal; t.v = 0; continue; }
    t.v += ((goal - t.x) * 190 - t.v * 11) * dt; t.x += t.v * dt;
    if (Math.abs(t.v) > .01 || Math.abs(goal - t.x) > .002) moving = true; else t.x = goal;
  }
  draw();
  if (moving) requestAnimationFrame(tick); else last = 0;
}
const move = () => { until = performance.now() + 700; if (!last) { last = performance.now(); requestAnimationFrame(tick); } };

const broken = 'data:image/svg+xml,' + encodeURIComponent(`<svg xmlns="${NS}" viewBox="0 0 128 128"><circle cx="64" cy="64" r="60" fill="#0a0a0a"/><path d="M42 42l44 44M86 42l-44 44" stroke="#ff5a1f" stroke-width="18" stroke-linecap="round"/></svg>`);
const calmIcon = icon.href;
// the bar and the tab follow the loom while it is on the screen, and calm down after it
let near = true;
function dress() {
  const ko = near && threads.some((t) => t.cut);
  bar.dataset.state = ko ? 'ko' : 'ok'; icon.href = ko ? broken : calmIcon;
}
new IntersectionObserver(([e]) => { near = e.isIntersecting; dress(); }).observe(loom);
function set(i: number, cut: boolean) {
  const t = threads[i];
  t.cut = cut; t.guard.setAttribute('aria-pressed', `${cut}`); t.card.dataset.state = cut ? 'ko' : 'ok';
  const n = threads.filter((x) => x.cut).length, state = n ? 'ko' : 'ok';
  result.dataset.state = state; dress();
  result.querySelector('span')!.textContent = n
    ? `${n} ${n > 1 ? 'rules' : 'rule'} broken. You know which, and why, before the commit.` : 'The code does what the three rules say.';
  toggle.textContent = n ? 'Put everything back' : 'Remove a check';
  move();
}
guards.forEach((g, i) => { g.title = 'Remove this check, or put it back'; g.addEventListener('click', () => set(i, !threads[i].cut)); });
toggle.addEventListener('click', () => { const back = threads.some((t) => t.cut); if (back) threads.forEach((_, i) => threads[i].cut && set(i, false)); else set(2, true); });
new ResizeObserver(draw).observe(loom);
document.fonts?.ready.then(draw);
draw();

// ---- spot the bug: a thread follows the line you look at, and holds the one that breaks the rule
const game = document.getElementById('bugs')!, board = game.querySelector<HTMLElement>('.board')!, turn = game.querySelector<HTMLElement>('.turn')!;
const cases = all<HTMLElement>('.case', game), scores = all<HTMLButtonElement>('.score button', game), flood = game.querySelector<HTMLElement>('.flood')!;
const answer = document.getElementById('answer')!, verdict = document.getElementById('verdict')!;
const [line, from, to] = all<SVGElement>('.seek > *', game), found = new Set<number>();
let now = 0, goal: HTMLElement, y = NaN, speed = 0, ran = 0;
function hold() {
  const box = board.getBoundingClientRect(), side = cases[now].querySelector('.pane')!.getBoundingClientRect(), rule = cases[now].querySelector('h3')!.getBoundingClientRect();
  const g = goal.getBoundingClientRect(), aim = g.top + g.height / 2 - box.top, b = side.left - box.left;
  if (Number.isNaN(y) || calm.matches) { y = aim; speed = 0; }
  const wide = innerWidth > 820, ax = wide ? b - 90 : 14, ay = wide ? rule.top + rule.height / 2 - box.top : rule.top + 16 - box.top;
  line.setAttribute('d', wide ? `M${ax} ${ay}C${ax + 55} ${ay} ${b - 55} ${y} ${b} ${y}` : `M${ax} ${ay}H9Q1 ${ay} 1 ${ay + 8}V${y - 8}Q1 ${y} 9 ${y}H${b}`);
  ([[from, ax, ay], [to, b, y]] as [SVGElement, number, number][]).forEach(([dot, cx, cy]) => { dot.setAttribute('cx', `${cx}`); dot.setAttribute('cy', `${cy}`); });
  return aim;
}
function pull(time: number) {
  const dt = Math.min((time - ran) / 1000, .032), aim = hold(); ran = time;
  speed += ((aim - y) * 260 - speed * 20) * dt; y += speed * dt;
  if (Math.abs(aim - y) > .3 || Math.abs(speed) > 2) requestAnimationFrame(pull); else { y = aim; ran = 0; hold(); }
}
const look = (at: HTMLElement) => { goal = at; if (!ran) { ran = performance.now(); requestAnimationFrame(pull); } };
const wrong = (n: number) => cases[n].querySelector<HTMLElement>('[data-bug]')!;
function state() {
  const ko = found.has(now), next = cases.findIndex((_, n) => !found.has(n));
  game.dataset.found = `${ko}`; cases[now].classList.toggle('found', ko);
  scores.forEach((b, n) => { b.dataset.found = `${found.has(n)}`; b.setAttribute('aria-current', `${n === now}`); });
  answer.textContent = !ko ? 'Show me' : next < 0 ? 'Start again' : 'Next bug';
}
function open(n: number) {
  now = n; cases.forEach((c, i) => c.classList.toggle('on', i === n));
  verdict.textContent = found.has(n) ? '' : 'Which line breaks the rule? Click it.';
  y = NaN; look(found.has(n) ? wrong(n) : cases[n].querySelector<HTMLElement>('button.line')!); hold(); state();
}
function reveal(by: string) {
  const g = wrong(now).getBoundingClientRect(), box = game.getBoundingClientRect();
  flood.style.setProperty('--x', `${cases[now].querySelector('.pane')!.getBoundingClientRect().left - box.left}px`); flood.style.setProperty('--y', `${g.top + g.height / 2 - box.top}px`);
  found.add(now); look(wrong(now)); verdict.textContent = `${by} ${found.size} of ${cases.length}.`; state();
}
cases.forEach((c) => all<HTMLButtonElement>('button.line', c).forEach((b) => {
  ['pointerenter', 'focus'].forEach((e) => b.addEventListener(e, () => { if (!found.has(now)) look(b); }));
  b.addEventListener('click', () => {
    if (found.has(now)) return;
    if ('bug' in b.dataset) return reveal('Found.');
    verdict.textContent = 'Not this one.'; if (!calm.matches) b.animate({ translate: ['0', '-7px', '6px', '-3px', '0'] }, 260);
  });
}));
answer.addEventListener('click', () => {
  if (!found.has(now)) return reveal('There it is.');
  const next = cases.findIndex((_, n) => !found.has(n));
  if (next < 0) { found.clear(); cases.forEach((c) => c.classList.remove('found')); }
  open(Math.max(0, next));
});
scores.forEach((b, n) => b.addEventListener('click', () => open(n)));
turn.hidden = false; open(0);
new ResizeObserver(() => { if (!ran) { y = NaN; hold(); } }).observe(board);

// ---- the command to copy
all<HTMLButtonElement>('.copy').forEach((b) => b.addEventListener('click', async () => {
  const said = b.querySelector('.copied')!;
  try { await navigator.clipboard.writeText(b.dataset.copy!); said.textContent = 'Copied'; } catch { said.textContent = 'Select it to copy'; }
  setTimeout(() => { said.textContent = ''; }, 1800);
}));

// ---- the film
const video = document.querySelector('video')!, play = document.querySelector<HTMLButtonElement>('.play')!;
play.hidden = false; video.controls = false;
play.addEventListener('click', () => { video.controls = true; video.play(); video.focus(); });
video.addEventListener('play', () => { play.hidden = true; video.controls = true; });
video.addEventListener('ended', () => { play.hidden = false; video.controls = false; video.load(); });

// ---- the logo, drawn as its three texts go by
const stage = document.querySelector<HTMLElement>('.stage')!, parts = all<HTMLElement>('.anatomy li');
stage.dataset.part = '0';
const follow = () => {
  const line = innerHeight * (innerWidth > 820 ? .62 : .8);
  const n = parts.filter((p) => { const b = p.getBoundingClientRect(); return b.top + (innerWidth > 820 ? b.height / 2 - 60 : 40) < line; }).length;
  stage.dataset.part = `${n}`;
  parts.forEach((p, i) => p.classList.toggle('on', i === Math.max(0, n - 1)));
};
addEventListener('scroll', follow, { passive: true }); addEventListener('resize', follow); follow();

// ---- the terminals
if (!calm.matches && 'IntersectionObserver' in window) {
  const seen = new IntersectionObserver((list) => list.forEach((e) => {
    if (!e.isIntersecting) return;
    e.target.classList.replace('wait', 'go'); seen.unobserve(e.target);
  }), { threshold: .45 });
  all('.term').forEach((t) => { if (t.getBoundingClientRect().top > innerHeight) { t.classList.add('wait'); seen.observe(t); } });
}
