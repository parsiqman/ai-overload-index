const DATA = JSON.parse(document.getElementById('data').textContent);
const NS = 'http://www.w3.org/2000/svg';
const MON = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const at = d => { const [y, m, day] = d.split('-').map(Number); return y * 12 + m - 1 + (day ? (day - 1) / 31 : 0); };
const label = m => MON[+m.slice(5) - 1] + ' ' + m.slice(0, 4);
const short = v => v >= 1e6 ? +(v / 1e6).toFixed(1) + 'M' : v >= 1e3 ? +(v / 1e3).toFixed(1) + 'k' : String(v);
const CHATGPT = '2022-11-30';

function el(parent, tag, attrs, text) {
  const node = document.createElementNS(NS, tag);
  for (const k in attrs) node.setAttribute(k, attrs[k]);
  if (text != null) node.textContent = text;
  return parent.appendChild(node);
}
function ticks(max) {
  const raw = max / 4, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].find(s => s * mag >= raw) * mag;
  const out = [];
  for (let v = 0; v < max + step * .999; v += step) out.push(v);
  return out;
}
function draw(box) {
  const s = DATA[box.dataset.chart], pts = s.points, pct = s.disclosed;
  const events = box.hasAttribute('data-events') ? s.events : [];
  const W = box.clientWidth, H = box.clientHeight, L = 44, R = 12, T = events.length ? 30 : 10, B = 26;
  box.replaceChildren();
  const svg = el(box, 'svg', {viewBox: `0 0 ${W} ${H}`, 'aria-hidden': 'true'});
  const x0 = at(pts[0].m), x1 = Math.max(at(pts.at(-1).m), ...events.map(e => at(e.date)));
  const ys = ticks(Math.max(...pts.map(p => Math.max(p.v, p.e || 0)))), top = ys.at(-1);
  const X = t => L + (t - x0) / (x1 - x0) * (W - L - R), Y = v => H - B - v / top * (H - T - B);

  for (const v of ys) {
    el(svg, 'line', {x1: L, x2: W - R, y1: Y(v), y2: Y(v), stroke: v ? 'var(--rule)' : 'var(--axis)'});
    el(svg, 'text', {x: L - 8, y: Y(v) + 4, 'text-anchor': 'end'}, pct ? v + '%' : short(v));
  }
  const y0 = Math.ceil(x0 / 12), y1 = Math.floor(x1 / 12), every = Math.ceil((y1 - y0 + 1) * 52 / (W - L - R));
  for (let y = y0; y <= y1; y += every) el(svg, 'text', {x: X(y * 12), y: H - 6, 'text-anchor': 'middle'}, y);

  if (at(CHATGPT) > x0) {
    const x = X(at(CHATGPT));
    el(svg, 'line', {x1: x, x2: x, y1: T, y2: H - B, stroke: 'var(--axis)'});
    el(svg, 'text', {x: x - 6, y: T + 10, 'text-anchor': 'end'}, 'ChatGPT released');
  }
  // Rule changes: numbered to match the list under the chart, nudged apart when close.
  let previous = Infinity;
  events.map((e, i) => ({x: X(at(e.date)), n: i + 1})).reverse().forEach(e => {
    const cx = Math.min(e.x, previous - 20); previous = cx;
    el(svg, 'path', {d: `M${cx},20 L${e.x},${T} V${H - B}`, fill: 'none', stroke: 'var(--soft)', 'stroke-dasharray': '1 3'});
    el(svg, 'circle', {cx, cy: 11, r: 9, fill: 'var(--ink)'});
    el(svg, 'text', {x: cx, y: 15, 'text-anchor': 'middle', class: 'num'}, e.n);
  });

  const line = (key, attrs) => {
    const d = pts.filter(p => p[key] != null).map((p, i) => (i ? 'L' : 'M') + X(at(p.m)).toFixed(1) + ',' + Y(p[key]).toFixed(1)).join('');
    el(svg, 'path', {d, fill: 'none', 'stroke-width': 2, 'stroke-linejoin': 'round', 'stroke-linecap': 'round', ...attrs});
  };
  if (pts[0].e != null) line('e', {stroke: 'var(--soft)', 'stroke-dasharray': '5 5', 'stroke-width': 1.5});
  if (s.labelled) line('a', {stroke: 'var(--s2)'});
  line('v', {stroke: 'var(--s1)'});
  if (pct) for (const p of pts) el(svg, 'circle', {cx: X(at(p.m)), cy: Y(p.v), r: 5, fill: 'var(--s1)', stroke: 'var(--page)', 'stroke-width': 2});

  const cross = el(svg, 'line', {y1: T, y2: H - B, stroke: 'var(--soft)', visibility: 'hidden'});
  const dot = el(svg, 'circle', {r: 5, fill: 'var(--s1)', stroke: 'var(--page)', 'stroke-width': 2, visibility: 'hidden'});
  const tip = box.appendChild(document.createElement('div')); tip.className = 'tip';
  let current = pts.length - 1;
  const show = i => {
    current = Math.max(0, Math.min(pts.length - 1, i));
    const p = pts[current], x = X(at(p.m)), f = v => pct ? v + '%' : v.toLocaleString('en');
    cross.setAttribute('x1', x); cross.setAttribute('x2', x); dot.setAttribute('cx', x); dot.setAttribute('cy', Y(p.v));
    tip.replaceChildren();
    const head = document.createElement('b'); head.textContent = label(p.m); tip.append(head);
    const rows = [[pct ? 'AI share' : 'Actual', p.v], ['From agents', p.a], ['Trend', p.e]].filter(r => r[1] != null);
    for (const [k, v] of rows) { const d = document.createElement('div'); d.textContent = `${k}: ${f(v)}`; tip.append(d); }
    const w = tip.offsetWidth;
    tip.style.transform = `translate(${x + 12 + w > W ? Math.max(0, x - 12 - w) : x + 12}px,${T + 8}px)`;
    for (const n of [cross, dot]) n.setAttribute('visibility', 'visible');
    tip.style.visibility = 'visible';
  };
  const hide = () => { for (const n of [cross, dot]) n.setAttribute('visibility', 'hidden'); tip.style.visibility = 'hidden'; };
  box.onpointermove = box.onpointerdown = ev => {
    const x = ev.clientX - box.getBoundingClientRect().left;
    let best = 0;
    pts.forEach((p, i) => { if (Math.abs(X(at(p.m)) - x) < Math.abs(X(at(pts[best].m)) - x)) best = i; });
    show(best);
  };
  box.onpointerleave = box.onblur = hide;
  box.onkeydown = ev => {
    const step = {ArrowLeft: -1, ArrowRight: 1}[ev.key];
    if (step) { ev.preventDefault(); show(tip.style.visibility === 'visible' ? current + step : current); }
    if (ev.key === 'Escape') hide();
  };
}
for (const box of document.querySelectorAll('[data-legend]')) {
  const s = DATA[box.dataset.legend];
  if (s.disclosed) continue;
  const items = [['Actual', 'var(--s1)'], ...(s.labelled ? [[s.labelled.name, 'var(--s2)']] : []), ...(s.trend === false ? [] : [['2017–2019 trend continued', 'var(--soft)', 'dash']])];
  for (const [name, color, cls] of items) {
    const span = document.createElement('span'), i = document.createElement('i');
    i.style.borderColor = color; if (cls) i.className = cls;
    span.append(i, name); box.append(span);
  }
}
const charts = document.querySelectorAll('[data-chart]');
const watch = new ResizeObserver(entries => entries.forEach(e => draw(e.target)));
charts.forEach(c => watch.observe(c));

for (const button of document.querySelectorAll('[data-copy]')) button.onclick = async () => {
  const link = location.href.split('#')[0];
  try { await navigator.clipboard.writeText(link); button.textContent = 'Link copied'; }
  catch { prompt('Copy this link:', link); }
  setTimeout(() => { button.textContent = 'Copy link'; }, 2000);
};
