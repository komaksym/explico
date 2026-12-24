(() => {
  const W = 1920, H = 1080;
  const KEY = window.XPLICO_KEY;
  if (!Array.isArray(KEY) || !KEY.length) throw new Error('engine.js needs window.XPLICO_KEY from xplico.tones.key_script()');
  // One meaning per color, in key order: red problem, gold change, blue part, green proof,
  // grey context. The colors come from xplico/tones.py through window.XPLICO_KEY; paper, ink and
  // muted ink come from the look's CSS variables (xplico/explainer/themes.py).
  const [red, gold, blue, green, grey] = KEY.map(k => k[1]);
  const look = getComputedStyle(document.documentElement);
  const v = (name, dflt) => look.getPropertyValue(name).trim() || dflt;
  const isSorting = v('--xplico-look', '') === 'sorting';
  const C = { blue, green, red, gold, grey, text: v('--xplico-text', '#0a2540'), dim: v('--xplico-dim', '#596980'), bg: v('--xplico-bg', '#ffffff') };
  const sans = v('--sans', '"Plus Jakarta Sans", sans-serif');
  const mono = v('--mono', '"JetBrains Mono", monospace');
  const STATUS = { modified: C.gold, added: C.green, context: C.grey, removed: C.red, kept: C.grey };
  const TONE = {
    problem: C.red, change: C.gold, part: C.blue, proof: C.green, context: C.grey,
    bad: C.red, good: C.green, info: C.gold, blue: C.blue, grey: C.grey,
  };
  const clamp = x => Math.max(0, Math.min(1, x));
  const smooth = x => { x = clamp(x); return x * x * x * (x * (x * 6 - 15) + 10); };
  const prog = (t, a, d = 0.6) => smooth((t - a) / d);
  const easeOut = x => 1 - Math.pow(1 - clamp(x), 3);
  // Flashes attack instantly and decay convexly, so the eye reads them as an impact, not a fade.
  const decay = (t, a, d) => { const q = (t - a) / d; return q >= 0 && q <= 1 ? (1 - q) * (1 - q) : 0; };
  const lerp = (a, b, k) => a + (b - a) * k;
  const rgba = (hex, a) => `rgba(${parseInt(hex.slice(1, 3), 16)},${parseInt(hex.slice(3, 5), 16)},${parseInt(hex.slice(5, 7), 16)},${a.toFixed(3)})`;
  const measure = (() => { const cx = document.createElement('canvas').getContext('2d'); return (text, font) => { cx.font = font; return cx.measureText(text || '').width; }; })();
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const link = (text, url) => url ? `<a href="${esc(url)}" target="_blank" rel="noopener">${esc(text)}</a>` : esc(text);
  const fmt = s => esc(s).replace(/`([^`]+)`/g, '<code>$1</code>');
  const URL_RE = /https?:\/\/[^\s'"<>`]+[^\s'"<>`.,;:)\]}]/g;
  const NS = 'http://www.w3.org/2000/svg';
  const S = (tag, attrs, parent) => { const e = document.createElementNS(NS, tag); for (const k in attrs || {}) e.setAttribute(k, attrs[k]); if (parent) parent.appendChild(e); return e; };
  const D = (cls, html, parent) => { const d = document.createElement('div'); if (cls) d.className = cls; if (html != null) d.innerHTML = html; if (parent) parent.appendChild(d); return d; };
  const cueT = (s, pred) => { const c = (s.cues || []).find(pred); return c ? c.t : Infinity; };

  const SORT_GATE_RE = /\b(check|checks|filter|gate|guard|policy|verify|verifier|auth|router|sorter|branch|decision|dispatch|validator|validate|validation|parser|parse|handler|match|matcher|resolve|resolver|normaliz\w*)\b/i;
  const SORT_BIN_RE = /\b(error|errors|fault|faults|store|storage|db|database|cache|queue|bin|sink|output|bucket|log|logs|table|state|archive|target|targets|schema|config|result|results|response|payload|collection|registry|issues)\b/i;
  const SORT_SHAPES = new Set(['node', 'diamond', 'bin']);
  const sortTopology = s => {
    const owner = {};
    const inDeg = {}, outDeg = {};
    let maxCol = 0;
    (s.groups || []).forEach(g => {
      owner[g.id] = g.id;
      inDeg[g.id] = 0;
      outDeg[g.id] = 0;
      if (typeof g.col === 'number' && g.col > maxCol) maxCol = g.col;
      (g.items || []).forEach(it => { owner[it.id] = g.id; });
    });
    (s.cues || []).forEach(c => {
      if (c.do !== 'arrow' && c.do !== 'fly') return;
      const a = owner[c.from], b = owner[c.to];
      if (a && b && a !== b) { outDeg[a]++; inDeg[b]++; }
    });
    return { inDeg, outDeg, maxCol };
  };
  const sortShapeOf = (g, topo) => {
    if (g && typeof g === 'object' && typeof g.shape === 'string' && SORT_SHAPES.has(g.shape)) return g.shape;
    const raw = typeof g === 'string' ? g : (g && g.title) || '';
    const text = String(raw).replace(/([a-z0-9])([A-Z])/g, '$1 $2').replace(/_/g, ' ');
    if (SORT_GATE_RE.test(text)) return 'diamond';
    if (SORT_BIN_RE.test(text)) return 'bin';
    if (!g || typeof g !== 'object' || !topo) return 'node';
    const hasSlot = (g.items || []).some(it => it.kind === 'slot');
    const col = typeof g.col === 'number' ? g.col : 0;
    const inD = topo.inDeg[g.id] || 0, outD = topo.outDeg[g.id] || 0;
    if (hasSlot || (topo.maxCol > 0 && col === topo.maxCol && inD > 0 && outD === 0)) return 'bin';
    if ((col > 0 && col < topo.maxCol) || (inD > 0 && outD > 0)) return 'diamond';
    return 'node';
  };
  const strokeLen = el => { try { return typeof el.getTotalLength === 'function' ? el.getTotalLength() : 0; } catch { return 0; } };
  const ensureSortGlow = (svg, id) => {
    const defs = S('defs', {}, svg);
    defs.innerHTML = `<filter id="${id}" x="-40%" y="-40%" width="180%" height="180%"><feGaussianBlur stdDeviation="6" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>`;
    return id;
  };
  const buildSortGroup = (svg, x, y, w, h, headH, shape, color, glowId) => {
    const g = S('g', { class: 'sort-node', 'data-sorting-shape': shape, 'data-sorting-active': '0', opacity: 0 }, svg);
    const strokes = [];
    let halo = null;
    let emblem = null;
    let emblemCenter = null;
    const haloAttrs = { class: 'sort-halo', fill: 'none', stroke: color, 'stroke-width': 10, opacity: 0 };
    if (glowId) haloAttrs.filter = `url(#${glowId})`;
    if (shape === 'diamond') {
      const prow = Math.min(20, w * 0.08);
      const pts = [
        [x + prow, y], [x + w - prow, y], [x + w + 8, y + h / 2],
        [x + w - prow, y + h], [x + prow, y + h], [x - 8, y + h / 2],
      ].map(p => p.map(q => q.toFixed(1)).join(',')).join(' ');
      halo = S('polygon', { ...haloAttrs, points: pts, 'stroke-linejoin': 'round' }, g);
      const poly = S('polygon', { class: 'sort-diamond', points: pts, fill: '#000000', stroke: color, 'stroke-width': 2.6, 'stroke-linejoin': 'round' }, g);
      strokes.push({ el: poly, len: strokeLen(poly), isPort: false });
      S('line', { x1: x + prow + 6, x2: x + w - prow - 6, y1: y + headH - 12, y2: y + headH - 12, stroke: '#2A2A2A', 'stroke-width': 1.2 }, g);
      const cx = x + w - 34, cy = y + 32, r = 12;
      emblem = S('polygon', { class: 'sort-emblem', points: `${cx},${cy - r} ${cx + r},${cy} ${cx},${cy + r} ${cx - r},${cy}`, fill: rgba(color, 0.28), stroke: color, 'stroke-width': 2.2, 'stroke-linejoin': 'round' }, g);
      emblemCenter = [cx, cy];
    } else if (shape === 'bin') {
      const ry = 10, rx = w / 2, cx = x + rx, topY = y + ry, botY = y + h - ry;
      const bodyD = `M${x},${topY} L${x},${botY} A${rx},${ry} 0 0 0 ${x + w},${botY} L${x + w},${topY}`;
      halo = S('path', { ...haloAttrs, d: bodyD, 'stroke-linejoin': 'round' }, g);
      const body = S('path', { class: 'sort-bin-body', d: bodyD, fill: '#000000', stroke: color, 'stroke-width': 2.6, 'stroke-linejoin': 'round' }, g);
      const rim = S('ellipse', { class: 'sort-bin-rim', cx, cy: topY, rx, ry, fill: '#000000', stroke: color, 'stroke-width': 2.2 }, g);
      strokes.push({ el: body, len: strokeLen(body), isPort: false }, { el: rim, len: strokeLen(rim), isPort: false });
    } else {
      halo = S('rect', { ...haloAttrs, x, y, width: w, height: h, rx: 10 }, g);
      const rect = S('rect', { class: 'sort-rect', x, y, width: w, height: h, rx: 10, fill: '#000000', stroke: color, 'stroke-width': 2.5 }, g);
      strokes.push({ el: rect, len: strokeLen(rect), isPort: false });
      S('line', { x1: x + 16, x2: x + w - 16, y1: y + headH - 12, y2: y + headH - 12, stroke: '#2A2A2A', 'stroke-width': 1.2 }, g);
      const pL = S('circle', { cx: x, cy: y + h / 2, r: 4.5, fill: '#000000', stroke: color, 'stroke-width': 2 }, g);
      const pR = S('circle', { cx: x + w, cy: y + h / 2, r: 4.5, fill: '#000000', stroke: color, 'stroke-width': 2 }, g);
      strokes.push({ el: pL, len: 0, isPort: true }, { el: pR, len: 0, isPort: true });
    }
    return { g, halo, strokes, emblem, emblemCenter, shape, baseColor: color, cx: x + w / 2, cy: y + h / 2 };
  };
  const makeSortToken = (svg, color, isBad, glowId) => {
    const g = S('g', { class: 'sort-token', 'data-sorting-token': '1', opacity: 0 }, svg);
    const haloAttrs = { r: 13, fill: color, 'fill-opacity': 0.24 };
    if (glowId) haloAttrs.filter = `url(#${glowId})`;
    S('circle', haloAttrs, g);
    S('circle', { r: 10, fill: 'none', stroke: color, 'stroke-width': 1.4, opacity: 0.55 }, g);
    if (isBad) {
      S('polygon', { points: '0,-8 7,0 0,8 -7,0', fill: color, 'fill-opacity': 0.65, stroke: color, 'stroke-width': 2.2, 'stroke-linejoin': 'round' }, g);
    } else {
      S('circle', { r: 6.2, fill: color, 'fill-opacity': 0.65, stroke: color, 'stroke-width': 2.2 }, g);
    }
    S('circle', { r: 2.3, fill: '#ECECEC', opacity: 0.9 }, g);
    return g;
  };
  const makeSortPortRing = (svg, x, y, color) => S('circle', {
    class: 'sort-port-ring', 'data-sorting-port-ring': '1', cx: x.toFixed(1), cy: y.toFixed(1), r: 7, fill: 'none', stroke: color, 'stroke-width': 2.4, opacity: 0,
  }, svg);

  const MAKERS = {};

  MAKERS.title = (s, root) => {
    const wrap = D('title-wrap', null, root);
    const kicker = D('kicker', esc(s.kicker), wrap);
    const tl = D('ptitle', null, wrap);
    const chars = [];
    const segs = s.segments || [{ text: s.title }];
    segs.forEach(seg => {
      const span = document.createElement('span');
      if (seg.claim) span.className = 'claim';
      for (const ch of seg.text) { const c = document.createElement('span'); c.textContent = ch; span.appendChild(c); chars.push(c); }
      if (seg.claim) {
        seg.badge = document.createElement('span'); seg.badge.className = 'badge'; seg.badge.textContent = seg.claim; span.appendChild(seg.badge);
        seg.at = cueT(s, c => c.claim === seg.claim);
      }
      seg.span = span; tl.appendChild(span);
    });
    const meta = D('meta', s.meta, wrap);
    const key = D('ckey', KEY.map(([l, c]) => `<span><i style="background:${c}"></i>${l}</span>`).join(''), wrap);
    const t0 = s.start + 0.5, typing = 1.5;
    return t => {
      kicker.style.opacity = prog(t, s.start + 0.15, 0.5);
      chars.forEach((c, i) => { c.style.opacity = prog(t, t0 + i * typing / chars.length, 0.2); });
      meta.style.opacity = prog(t, t0 + typing, 0.5);
      key.style.opacity = prog(t, t0 + typing + 0.3, 0.5);
      segs.forEach(seg => {
        if (!seg.claim) return;
        const k = prog(t, seg.at, 0.6);
        seg.span.style.backgroundSize = `${k * 100}% 0.1em`;
        seg.badge.style.opacity = k;
        seg.badge.style.transform = `translateX(-50%) scale(${lerp(1.6, 1, k)})`;
      });
    };
  };

  MAKERS.graph = (s, root) => {
    D('legend', ['new', 'changed', 'existing'].map((l, i) => { const c = [C.green, C.gold, C.grey][i]; return `<span><i style="border-color:${c};background:${c}33"></i>${l}</span>`; }).join(''), root);
    const svg = S('svg', { viewBox: `0 0 ${W} ${H}`, width: W, height: H, style: 'position:absolute;inset:0' }, root);
    S('defs', {}, svg).innerHTML = `<filter id="glow${s.i}" x="-100%" y="-100%" width="300%" height="300%"><feGaussianBlur stdDeviation="7" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>`;
    const cam = S('g', {}, svg);
    const gE = S('g', {}, cam), gN = S('g', {}, cam), gT = S('g', {}, cam), gX = S('g', {}, cam);
    const byId = {};

    s.nodes.forEach(n => {
      const color = STATUS[n.status];
      const g = S('g', {}, gN);
      const sortStrokes = [];
      if (isSorting) {
        const shape = sortShapeOf({ title: `${n.label || ''} ${n.sub || ''}`, shape: n.shape });
        g.dataset.sortingShape = shape;
        if (shape === 'diamond') {
          const prow = 14;
          const pts = [[prow, 0], [n.w - prow, 0], [n.w + 6, n.h / 2], [n.w - prow, n.h], [prow, n.h], [-6, n.h / 2]].map(p => p.join(',')).join(' ');
          const el = S('polygon', { points: pts, fill: '#000000', stroke: color, 'stroke-width': 2.6, 'stroke-linejoin': 'round' }, g);
          sortStrokes.push({ el, len: strokeLen(el) });
        } else if (shape === 'bin') {
          const ry = 8, rx = n.w / 2;
          const bEl = S('path', { d: `M0,${ry} L0,${n.h - ry} A${rx},${ry} 0 0 0 ${n.w},${n.h - ry} L${n.w},${ry}`, fill: '#000000', stroke: color, 'stroke-width': 2.6 }, g);
          const rEl = S('ellipse', { cx: rx, cy: ry, rx, ry, fill: '#000000', stroke: color, 'stroke-width': 2.2 }, g);
          sortStrokes.push({ el: bEl, len: strokeLen(bEl) }, { el: rEl, len: strokeLen(rEl) });
        } else {
          const el = S('rect', { width: n.w, height: n.h, rx: 10, fill: '#000000', stroke: color, 'stroke-width': 2.5 }, g);
          sortStrokes.push({ el, len: strokeLen(el) });
        }
      } else {
        S('rect', { width: n.w, height: n.h, rx: 18, fill: color + '22', stroke: color, 'stroke-width': 3 }, g);
      }
      S('text', { x: n.w / 2, y: 45, 'text-anchor': 'middle', class: 'nlabel' }, g).textContent = n.label;
      S('text', { x: n.w / 2, y: 74, 'text-anchor': 'middle', class: 'nsub' }, g).textContent = n.sub;
      const ring = S('rect', { width: n.w, height: n.h, rx: isSorting ? 10 : 18, fill: 'none', stroke: color, 'stroke-width': 4, opacity: 0 }, g);
      const mark = S('g', { opacity: 0 }, g);
      const mc = S('circle', { r: 23, fill: C.bg, stroke: C.red, 'stroke-width': 3 }, mark);
      const mt = S('text', { y: 11, 'text-anchor': 'middle', class: 'mark', fill: C.red }, mark);
      byId[n.id] = { n, g, ring, mark, mc, mt, show: Infinity, pulses: [], markAt: Infinity, sortStrokes };
    });

    const edges = {};
    s.edges.forEach((e, idx) => {
      const a = byId[e.s].n, b = byId[e.t].n;
      const x1 = a.x + a.w, y1 = a.y + a.h / 2, x2 = b.x - 16, y2 = b.y + b.h / 2;
      const dx = Math.max(50, (x2 - x1) * 0.5);
      const color = STATUS[e.status];
      const dStr = `M${x1},${y1} C${x1 + dx},${y1} ${x2 - dx},${y2} ${x2},${y2}`;
      const p = S('path', { d: dStr, fill: 'none', stroke: color, 'stroke-width': isSorting ? 2.8 : (e.status === 'added' ? 4.5 : 3.5), 'stroke-linecap': 'round' }, gE);
      const L = p.getTotalLength();
      p.style.strokeDasharray = `${L} ${L}`;
      p.style.strokeDashoffset = L;
      const sortFlow = isSorting ? S('path', { class: 'sort-flow', d: dStr, fill: 'none', stroke: color, 'stroke-width': 2.6, 'stroke-dasharray': '6 14', 'stroke-linecap': 'round', opacity: 0 }, gE) : null;
      const end = p.getPointAtLength(L), pre = p.getPointAtLength(Math.max(0, L - 3));
      const ang = Math.atan2(end.y - pre.y, end.x - pre.x) * 180 / Math.PI;
      const head = S('path', { d: 'M-2,-10 L16,0 L-2,10 Z', fill: color, opacity: 0, transform: `translate(${end.x},${end.y}) rotate(${ang})` }, gE);
      const sortTokens = isSorting
        ? [0, 1 / 3, 2 / 3].map(offset => ({ g: makeSortToken(gT, color, e.status === 'removed', `glow${s.i}`), offset: (offset + idx * 0.17) % 1 }))
        : [];
      const sortPortRing = isSorting ? makeSortPortRing(gT, end.x, end.y, color) : null;
      edges[e.s + '>' + e.t] = { e, p, L, head, at: Infinity, sortFlow, sortTokens, sortPortRing };
    });

    const AREA = { x: 80, y: 120, w: 1760, h: 700 };
    const fit = ids => {
      const ns = ids.map(id => byId[id].n);
      const x0 = Math.min(...ns.map(n => n.x)) - 40, x1 = Math.max(...ns.map(n => n.x + n.w)) + 40;
      const y0 = Math.min(...ns.map(n => n.y)) - 70, y1 = Math.max(...ns.map(n => n.y + n.h)) + 100;
      return { k: Math.min(1.25, AREA.w / (x1 - x0), AREA.h / (y1 - y0)), cx: (x0 + x1) / 2, cy: (y0 + y1) / 2 };
    };

    const walks = [], flashes = [], notes = [], cams = [{ t: -1e9, v: fit(s.nodes.map(n => n.id)) }];
    const shown = new Set();

    (s.cues || []).forEach(c => {
      if (c.do === 'show') c.ids.forEach((id, i) => { byId[id].show = Math.min(byId[id].show, c.t + i * 0.18); shown.add(id); });
      else if (c.do === 'draw') c.edges.forEach((k, i) => { edges[k[0] + '>' + k[1]].at = c.t + i * 0.2; });
      else if (c.do === 'pulse') byId[c.id].pulses.push(c.t);
      else if (c.do === 'focus') cams.push({ t: c.t, v: fit(c.ids) });
      else if (c.do === 'walk') {
        const per = c.per || 0.9;
        const segs = c.path.slice(1).map((id, i) => edges[c.path[i] + '>' + id]);
        c.path.slice(1).forEach((id, i) => byId[id].pulses.push(c.t + (i + 1) * per));
        const g = S('g', { opacity: 0 }, gT);
        S('circle', { r: 15, fill: C.gold, filter: `url(#glow${s.i})` }, g);
        let card = null;
        if (c.card) {
          const src = byId[c.path[0]].n;
          card = S('g', { opacity: 0, transform: `translate(${src.x + src.w / 2},${src.y - 30})` }, gT);
          const txt = S('text', { 'text-anchor': 'middle', class: 'cardt' }, card);
          txt.textContent = c.card;
          const bb = txt.getBBox();
          card.insertBefore(S('rect', { x: bb.x - 16, y: bb.y - 9, width: bb.width + 32, height: bb.height + 18, rx: 10, fill: C.gold }), txt);
        }
        walks.push({ c, segs, g, per, card });
      } else if (c.do === 'flash') {
        c.edges.forEach((k, i) => {
          const E = edges[k[0] + '>' + k[1]];
          const dot = S('circle', { r: 11, fill: C.gold, filter: `url(#glow${s.i})`, opacity: 0 }, gT);
          const at = c.t + i * 0.15;
          flashes.push({ E, dot, at });
          const target = byId[k[1]];
          target.markAt = at + 0.6; target.mt.textContent = c.mark || '✗';
          const tone = TONE[c.tone || 'bad'];
          target.mc.setAttribute('stroke', tone); target.mt.setAttribute('fill', tone);
        });
      } else if (c.do === 'note') {
        const n = byId[c.id].n, color = TONE[c.tone || 'info'];
        const g = S('g', { opacity: 0 }, gX);
        const txt = S('text', { class: 'note-t', fill: color, 'text-anchor': 'middle' }, g);
        txt.textContent = c.text;
        const bb = txt.getBBox();
        g.insertBefore(S('rect', { x: bb.x - 20, y: bb.y - 12, width: bb.width + 40, height: bb.height + 24, rx: 12, fill: C.bg, stroke: color, 'stroke-width': 2.5 }), txt);
        let x = n.x + n.w / 2, y = n.y + n.h + 62;
        if (c.side === 'above') y = n.y - 34;
        if (c.side === 'right') { x = n.x + n.w + 44 + bb.width / 2; y = n.y + n.h / 2 + 9; }
        g.setAttribute('transform', `translate(${x},${y})`);
        notes.push({ g, at: c.t, until: c.until != null ? c.until : Infinity });
      }
    });

    Object.entries(byId).forEach(([id, N]) => { if (!shown.has(id)) N.show = s.start + 0.2; });
    Object.values(edges).forEach(E => { if (E.at === Infinity) E.at = Math.max(byId[E.e.s].show, byId[E.e.t].show) + 0.3; });

    return t => {
      let i = 0;
      cams.forEach((c, j) => { if (t >= c.t) i = j; });
      let v = cams[i].v;
      if (i > 0) { const a = cams[i - 1].v, k = prog(t, cams[i].t, 1.0); v = { k: lerp(a.k, v.k, k), cx: lerp(a.cx, v.cx, k), cy: lerp(a.cy, v.cy, k) }; }
      cam.setAttribute('transform', `translate(${AREA.x + AREA.w / 2},${AREA.y + AREA.h / 2}) scale(${v.k}) translate(${-v.cx},${-v.cy})`);

      Object.values(byId).forEach(N => {
        const o = prog(t, N.show, 0.5), sc = lerp(0.8, 1, o), n = N.n;
        N.g.setAttribute('opacity', o);
        N.g.setAttribute('transform', `translate(${n.x + n.w / 2},${n.y + n.h / 2}) scale(${sc}) translate(${-n.w / 2},${-n.h / 2})`);
        if (N.sortStrokes && N.sortStrokes.length) {
          const drawK = prog(t, N.show, 0.6);
          N.sortStrokes.forEach(st => {
            const L = st.len || (st.len = strokeLen(st.el));
            if (L > 0 && drawK < 0.999) {
              st.el.setAttribute('stroke-dasharray', `${L.toFixed(1)} ${L.toFixed(1)}`);
              st.el.setAttribute('stroke-dashoffset', (L * (1 - drawK)).toFixed(2));
            } else {
              st.el.setAttribute('stroke-dasharray', 'none');
              st.el.setAttribute('stroke-dashoffset', '0');
            }
          });
        }
        let ro = 0, rs = 1;
        N.pulses.forEach(pt => { const q = (t - pt) / 0.9; if (q >= 0 && q <= 1) { ro = 1 - q; rs = 1 + 0.2 * smooth(q); } });
        N.ring.setAttribute('opacity', ro);
        N.ring.setAttribute('transform', `translate(${n.w / 2},${n.h / 2}) scale(${rs}) translate(${-n.w / 2},${-n.h / 2})`);
        N.mark.setAttribute('opacity', t >= N.markAt ? 1 : 0);
        N.mark.setAttribute('transform', `translate(${n.w - 4},4) scale(${lerp(1.7, 1, easeOut((t - N.markAt) / 0.3))})`);
      });

      Object.values(edges).forEach(E => {
        const k = prog(t, E.at, 0.8);
        E.p.style.strokeDashoffset = E.L * (1 - k);
        E.head.setAttribute('opacity', clamp((k - 0.8) / 0.2));
        if (E.sortFlow) {
          E.sortFlow.setAttribute('opacity', k >= 0.95 ? '0.6' : '0');
          E.sortFlow.style.strokeDashoffset = (-((t * 48) % 20)).toFixed(2);
        }
        if (E.sortTokens && E.sortTokens.length) {
          if (k < 0.95) {
            E.sortTokens.forEach(tok => tok.g.setAttribute('opacity', 0));
            if (E.sortPortRing) {
              E.sortPortRing.setAttribute('opacity', '0');
              E.sortPortRing.setAttribute('r', '7');
            }
          } else {
            const speed = 0.5;
            E.sortTokens.forEach(tok => {
              const u = (((t - E.at) * speed + tok.offset) % 1 + 1) % 1;
              const pt = E.p.getPointAtLength(E.L * smooth(u));
              const alpha = Math.min(clamp(u / 0.12), clamp((1 - u) / 0.12));
              tok.g.setAttribute('transform', `translate(${pt.x.toFixed(1)},${pt.y.toFixed(1)})`);
              tok.g.setAttribute('opacity', alpha.toFixed(3));
            });
            if (E.sortPortRing) {
              const phase = (((t - E.at) * speed * 3) % 1 + 1) % 1;
              E.sortPortRing.setAttribute('r', lerp(6, 22, easeOut(phase)).toFixed(2));
              E.sortPortRing.setAttribute('opacity', ((1 - phase) * (1 - phase) * 0.85).toFixed(3));
            }
          }
        }
      });

      walks.forEach(w => {
        const total = w.segs.length * w.per, u = (t - w.c.t) / total;
        if (w.card) w.card.setAttribute('opacity', Math.min(prog(t, w.c.t - 0.3, 0.3), 1 - prog(t, w.c.t + total + 0.6, 0.5)));
        if (u < 0 || t > w.c.t + total + 1.2) { w.g.setAttribute('opacity', 0); return; }
        const q = Math.min(clamp(u) * w.segs.length, w.segs.length - 1e-6), j = Math.floor(q), f = u >= 1 ? 1 : smooth(q - j);
        const E = w.segs[j], pt = E.p.getPointAtLength(E.L * f);
        w.g.setAttribute('transform', `translate(${pt.x},${pt.y})`);
        w.g.setAttribute('opacity', Math.min(prog(t, w.c.t, 0.25), 1 - prog(t, w.c.t + total + 0.6, 0.5)));
      });

      flashes.forEach(F => {
        const q = (t - F.at) / 0.6;
        if (q < 0 || q > 1.3) { F.dot.setAttribute('opacity', 0); return; }
        const pt = F.E.p.getPointAtLength(F.E.L * smooth(q));
        F.dot.setAttribute('cx', pt.x); F.dot.setAttribute('cy', pt.y);
        F.dot.setAttribute('opacity', 1 - clamp((q - 1) / 0.3));
      });

      notes.forEach(N => N.g.setAttribute('opacity', Math.min(prog(t, N.at, 0.4), 1 - prog(t, N.until, 0.35))));
    };
  };

  MAKERS.calc = (s, root) => {
    const wrap = D('calc', null, root);
    const h = D('calc-h', esc(s.heading), wrap);
    const row = D('chips', null, wrap);
    const items = s.chips.map((c, i) => {
      const arrow = i > 0 ? D('arrow', '→', row) : null;
      const chip = D('chip' + (c.tone ? ' ' + c.tone : ''), `<div class="v">${esc(c.text)}</div><div class="n">${esc(c.note || '')}</div>`, row);
      return { chip, arrow, at: cueT(s, q => q.do === 'chip' && q.i === i) };
    });
    return t => {
      h.style.opacity = prog(t, s.start + 0.2, 0.5);
      items.forEach(it => {
        const k = prog(t, it.at, 0.5);
        it.chip.style.opacity = k;
        it.chip.style.transform = `translateY(${lerp(26, 0, k)}px)`;
        if (it.arrow) it.arrow.style.opacity = k;
      });
    };
  };

  MAKERS.timeline = (s, root) => {
    const svg = S('svg', { viewBox: `0 0 ${W} ${H}`, width: W, height: H, style: 'position:absolute;inset:0' }, root);
    const toMin = hhmm => { const [a, b] = hhmm.split(':').map(Number); return a * 60 + b; };
    const [r0, r1] = s.range.map(toMin);
    const X0 = 330, X1 = 1590;
    const X = hhmm => X0 + (toMin(hhmm) - r0) / (r1 - r0) * (X1 - X0);
    const axisY = 590;
    const axis = S('g', {}, svg);
    S('line', { x1: X0, x2: X1, y1: axisY, y2: axisY, stroke: C.dim, 'stroke-width': 2 }, axis);
    for (let m = r0; m <= r1; m += 60) {
      const hh = String(m / 60).padStart(2, '0') + ':00', x = X(hh);
      S('line', { x1: x, x2: x, y1: axisY - 8, y2: axisY + 8, stroke: C.dim, 'stroke-width': 2 }, axis);
      S('text', { x, y: axisY + 42, 'text-anchor': 'middle', class: 'tick' }, axis).textContent = hh;
    }
    S('text', { x: X0, y: 200, class: 'tl-room' }, axis).textContent = s.room;
    const [o0, o1] = s.overlap;
    const ov = S('rect', { x: X(o0), y: 244, width: X(o1) - X(o0), height: 272, rx: 12, fill: C.red + '30', stroke: C.red, 'stroke-width': 3, opacity: 0 }, svg);
    const ovT = S('text', { x: (X(o0) + X(o1)) / 2, y: 232, 'text-anchor': 'middle', class: 'tl-ov', opacity: 0 }, svg);
    ovT.textContent = 'overlap';
    const rows = s.rows.map((r, i) => {
      const y = 260 + i * 140, x = X(r.from), w = X(r.to) - X(r.from);
      const color = r.status === 'confirmed' ? C.blue : C.grey;
      const g = S('g', { opacity: 0 }, svg);
      const rect = S('rect', { x, y, width: w, height: 100, rx: 16, fill: color + (r.status === 'confirmed' ? '33' : '14'), stroke: color, 'stroke-width': 3, 'stroke-dasharray': r.status === 'confirmed' ? 'none' : '12 9' }, g);
      S('text', { x: x + 24, y: y + 44, class: 'tl-l' }, g).textContent = r.label;
      S('text', { x: x + 24, y: y + 78, class: 'tl-s' }, g).textContent = `${r.from}–${r.to} · ${r.status}`;
      return { g, rect, w, at: cueT(s, q => q.do === 'bar' && q.id === r.id) };
    });
    const ask = S('text', { x: X(s.rows[0].from) - 26, y: 320, 'text-anchor': 'end', class: 'tl-ask', opacity: 0 }, svg);
    ask.textContent = s.ask + ' →';
    const stamp = S('text', { 'text-anchor': 'middle', class: 'tl-stamp', opacity: 0 }, svg);
    stamp.textContent = s.stamp;
    const sx = X(s.rows[1].to) + 150, sy = 420;
    const msg = D('tl-msg', `<span class="k">admin queue</span><span class="t">${esc(s.message)}</span>`, root);
    const at = name => cueT(s, q => q.do === name);
    return t => {
      rows.forEach(r => { const k = prog(t, r.at, 0.7); r.g.setAttribute('opacity', Math.min(1, k * 2)); r.rect.setAttribute('width', Math.max(1, r.w * k)); });
      ask.setAttribute('opacity', prog(t, at('ask'), 0.4));
      const o = prog(t, at('overlap'), 0.5), beat = 0.75 + 0.25 * Math.cos(Math.max(0, t - at('overlap')) * 5);
      ov.setAttribute('opacity', o * beat); ovT.setAttribute('opacity', o);
      const k = prog(t, at('stamp'), 0.35);
      stamp.setAttribute('opacity', k);
      stamp.setAttribute('transform', `translate(${sx},${sy}) rotate(-10) scale(${lerp(2.2, 1, k)})`);
      msg.style.opacity = prog(t, at('message'), 0.45);
    };
  };

  const PAD = 24, IH = 90, GAP = 18;
  // Group title and subtitle fonts come from the look's CSS, so a look may size them freely.
  // A hidden probe reads the computed font, spacing, side room and block height once per page.
  let HF = null;
  const headFonts = root => {
    if (HF) return HF;
    const p = D('grp', '<div class="gt">Xg</div><div class="gs">Xg</div><div class="plabel">Xg</div>', root);
    p.style.visibility = 'hidden';
    const read = el => {
      const c = getComputedStyle(el), n = v => parseFloat(v) || 0;
      return { font: [c.fontStyle, c.fontWeight, c.fontSize, c.fontFamily].join(' '), ls: n(c.letterSpacing), upper: c.textTransform === 'uppercase',
        side: n(c.marginLeft) + n(c.marginRight) + n(c.paddingLeft) + n(c.paddingRight),
        h: el.offsetHeight + n(c.marginTop) + n(c.marginBottom) };
    };
    HF = { gt: read(p.children[0]), gs: read(p.children[1]), pl: read(p.children[2]) };
    p.remove();
    return HF;
  };
  const textW = (f, text) => measure(f.upper ? String(text || '').toUpperCase() : text, f.font) + String(text || '').length * f.ls + f.side + 6;
  // The baseline heads (124 with a subtitle, 82 without) stay the floor, so the dark look keeps its layout.
  const groupHead = (s, g) => s.head || Math.max(g.sub ? 124 : 82, HF ? Math.ceil(HF.gt.h + (g.sub ? HF.gs.h + 28 : 31)) : 0);
  const groupH = (s, g) => { const n = Math.max(1, g.items.filter(it => !it.outside).length); return g.row ? groupHead(s, g) + IH + PAD : groupHead(s, g) + n * (IH + GAP) - GAP + PAD; };

  // Groups without x/y are placed by column (`col`, default 0), stacked and centred, so a board never authors pixels.
  // Arrow labels reserve room in the gap between adjacent columns before the columns are placed.
  const autoLayout = (s, labelW) => {
    const cols = [];
    s.groups.forEach(g => {
      const inside = Math.max(1, g.items.filter(it => !it.outside).length), out = g.items.length - g.items.filter(it => !it.outside).length;
      const iw = Math.max(g.row ? 150 : 220, ...g.items.map(it => Math.max(measure(it.text, `500 40px ${mono}`) + (g.row ? 40 : 54),
        it.label ? measure(HF.pl.upper ? it.label.toUpperCase() : it.label, HF.pl.font) + it.label.length * HF.pl.ls + 40 : 0)));
      g.w = g.w || Math.ceil(Math.max(g.row ? 2 * PAD + inside * iw + (inside - 1) * GAP : 2 * PAD + iw,
        textW(HF.gt, g.title), g.sub ? textW(HF.gs, g.sub) : 0));
      const iwF = g.row ? (g.w - 2 * PAD - (inside - 1) * GAP) / inside : g.w - 2 * PAD;
      g.fw = g.w + (g.row && out ? 18 + out * (iwF + GAP) - GAP : 0);
      g.fh = groupH(s, g) + (!g.row && out ? 18 + out * (IH + GAP) - GAP : 0);
      (cols[g.col || 0] = cols[g.col || 0] || []).push(g);
    });
    const list = cols.filter(Boolean), colW = list.map(c => Math.max(...c.map(g => g.fw)));
    const sumW = colW.reduce((a, b) => a + b, 0);
    const baseGap = list.length > 1 ? Math.max(90, Math.min(300, (1720 - sumW) / (list.length - 1))) : 0;
    const need = list.slice(1).map(() => 0);
    if (labelW && list.length > 1) {
      const colOf = new Map();
      list.forEach((c, j) => c.forEach(g => colOf.set(g, j)));
      const owner = {};
      s.groups.forEach(g => { owner[g.id] = g; g.items.forEach(it => { owner[it.id] = g; }); });
      (s.cues || []).forEach(c => {
        if (c.do !== 'arrow' || !c.label) return;
        const a = owner[c.from], b = owner[c.to];
        if (!a || !b) return;
        const ia = colOf.get(a), ib = colOf.get(b);
        if (ia == null || ib == null || Math.abs(ia - ib) !== 1) return;
        need[Math.min(ia, ib)] = Math.max(need[Math.min(ia, ib)], labelW(fmt(c.label)) + 20);
      });
    }
    let gaps = need.map(() => baseGap);
    if (list.length > 1) {
      const minGaps = need.map(n => Math.max(90, n));
      const minTotal = sumW + minGaps.reduce((a, b) => a + b, 0);
      if (minTotal <= 1860) {
        gaps = minGaps.slice();
        if (minTotal < 1720) {
          const add = (1720 - minTotal) / gaps.length;
          gaps = gaps.map(g => g < 300 ? Math.min(300, g + add) : g);
        }
      } else {
        let total = sumW + gaps.reduce((a, b) => a + b, 0);
        const order = need.map((n, j) => ({ j, extra: Math.max(0, n - gaps[j]) }))
          .filter(x => x.extra > 0).sort((a, b) => a.extra - b.extra);
        for (const x of order) {
          if (total + x.extra > 1860) continue;
          gaps[x.j] += x.extra; total += x.extra;
        }
      }
    }
    const totalW = sumW + gaps.reduce((a, b) => a + b, 0);
    let x = (W - totalW) / 2;
    // Align all columns to the tallest column's top so group titles, subtitles
    // and first pills share one baseline row across the stage. Centering each
    // column independently staggers the headers and lets short cards drift down.
    const colHs = list.map(c => c.reduce((a, g) => a + g.fh, 0) + 56 * (c.length - 1));
    const topY = list.length ? Math.max(130, 480 - Math.max(...colHs) / 2) : 130;
    list.forEach((c, j) => {
      let y = topY;
      c.forEach(g => { g.x = Math.round(c.length > 1 ? x : x + (colW[j] - g.fw) / 2); g.y = Math.round(y); y += g.fh + 56; });
      x += colW[j] + (gaps[j] || 0);
    });
  };

  // A compact system drawing needs a directed path and room for each operation.
  function shortScene(s) {
    if (s.type !== 'groups' || !(s.cues || []).some(c => c.do === 'arrow')) return false;
    const columns = [0, 1, 2].map(col => s.groups.filter(g => g.col === col));
    const owners = new Map(s.groups.map(g => [g.id, g.col]));
    return columns.every(col => col.length && col.length <= 2)
      && s.groups.every(g => g.col >= 0 && g.col <= 2 && g.items.length <= 3 && g.title.length <= 24)
      && s.cues.every(c => ['tone', 'mark'].includes(c.do)
        || (c.do === 'arrow' && c.label && owners.get(c.to) === owners.get(c.from) + 1));
  }

  function operation(layer, title, color, at, jobs) {
    const path = d => S('path', {d}, layer);
    const rect = (x, y, width, height, opacity = .12) =>
      S('rect', {x, y, width, height, rx: 6, fill: color, 'fill-opacity': opacity}, layer);
    const move = (el, dx, dy, delay) => jobs.push(t => {
      const k = prog(t, at + delay, 1.15);
      el.setAttribute('transform', 'translate(' + dx*k + ' ' + dy*k + ')');
    });
    if (/checkpoint|pool|database|storage/i.test(title)) {
      for (let y = -60; y <= 20; y += 40) {
        path('M-108 ' + y + 'v40a108 24 0 0 0 216 0v-40');
        path('M-78 ' + (y + 28) + 'h18');
      }
      S('ellipse', {cy:-60, rx:108, ry:24}, layer);
    } else if (/targets|aliases/i.test(title)) {
      for (let i=0; i<3; i++) {
        const row = rect(-99,-80+i*55,198,41);
        path('M-74 '+(-60+i*55)+'h'+[100,139,82][i]);
        jobs.push(t => row.setAttribute('fill-opacity', .12+.32*prog(t,at+.45*i)));
      }
    } else if (/parser|filter|router/i.test(title)) {
      path('M-112 -75H112L29 14V67L-29 92V14Z').setAttribute('fill', rgba(color,.13));
      for (let i=0; i<3; i++) move(rect(-64+i*52,-54,22,22,.55), 52-i*52, 94, .3*i);
    } else if (/renderer|message|chat/i.test(title)) {
      rect(-113,-68,226,108);
      path('M-78 40v33l42 -33');
      for (let i=0; i<3; i++) move(rect(-80+i*62,-32,34,34,.5), 10, 0, .35*i);
    } else if (/cache|sparse|index|block|draft/i.test(title)) {
      const packed = /cache/i.test(title);
      for (let i=0; i<16; i++) {
        const col=i%4, row=Math.floor(i/4);
        const tile = rect(-112+col*58, -75+row*40, 42, 28, .16);
        if (packed) move(tile,-16*col,0,row*.19);
        else if ([0,2,5,7,10,13].includes(i)) {
          jobs.push(t => tile.setAttribute('fill-opacity', .16+.7*prog(t,at+row*.27)));
        }
      }
      if (packed) {
        const scale=rect(72,-75,32,148,.65);
        jobs.push(t => scale.setAttribute('opacity',prog(t,at+1.4)));
      }
    } else if (/stream|connection/i.test(title)) {
      for (let i=0; i<4; i++) {
        const y = -82 + 55*i;
        const lane = path('M-114 0C-66 0 -81 '+y+' -40 '+y+'H40C81 '+y+' 66 0 114 0');
        const token = makeSortToken(layer, [C.gold,C.blue,C.green,C.text][i], false, null);
        jobs.push(t => {
          const p = lane.getPointAtLength(lane.getTotalLength()*prog(t,at+.22*i,3));
          token.setAttribute('transform','translate('+p.x+' '+p.y+')');
        });
      }
    } else if (/score|length|schedul|parallel/i.test(title)) {
      const stagger = /schedul/i.test(title);
      for (let i=0; i<4; i++) {
        const bar = rect(-115+(stagger ? i*35 : 0), i*42-76, 0, 22, .45);
        const width = stagger ? 124 : [208,134,230,165][i];
        jobs.push(t => bar.setAttribute('width', width*prog(t,at+.24*i,1.3)));
      }
    } else if (/target|output|result|tests?|CI\b/i.test(title)) {
      for (let i=0; i<3; i++) {
        const y = -55 + 55*i;
        const tick = path('M-102 '+y+'l14 14 29 -32');
        jobs.push(t => tick.setAttribute('opacity', prog(t, at+.35*i)));
        path('M-27 '+y+'h'+[130,88,111][i]);
      }
    } else {
      rect(-81,-81,162,162);
      rect(-50,-50,100,100,.32);
      for (let i=-60; i<=60; i+=30) for (const sign of [-1,1]) {
        path('M'+i+' '+sign*81+'v'+sign*20+' M'+sign*81+' '+i+'h'+sign*20);
      }
    }
  }

  function diagram(s, root) {
    const svg = S('svg', {width: W, height: H, viewBox: '0 0 1920 1080',
      'stroke-linecap': 'round', 'stroke-linejoin': 'round'}, root);
    const jobs = [];
    const time = at => {
      if (typeof at !== 'string') return s.start + (at ?? 0);
      const cue = s.cues.find(c => c.at === at);
      if (!cue) throw new Error('Missing diagram cue: ' + at);
      return cue.t;
    };
    const label = (layer, x, y, text, fill = C.text, size = 42) => {
      S('text', {x, y, fill, 'font-size': size, 'text-anchor': 'middle'}, layer).textContent = text;
    };
    const reveal = (el, at) => jobs.push(t => el.setAttribute('opacity', prog(t, at, .55)));
    const move = (el, x, y, at, duration) => jobs.push(t => {
      const k = prog(t, at, duration);
      el.setAttribute('transform', 'translate(' + k*x + ' ' + k*y + ')');
    });
    label(svg, 960, 198, s.diagram.heading, C.text, 64);
    for (const part of s.diagram.parts) {
      const {x = 0, y = 0, kind, delay = 0} = part;
      const at = time(part.at) + delay;
      const color = C[part.color] || C.blue;
      const layer = S('g', {transform: 'translate(' + x + ' ' + y + ')'}, svg);
      reveal(layer, at);
      const path = (d, stroke = color, width = 5, fill = 'none') =>
        S('path', {d, stroke, 'stroke-width': width, fill}, layer);
      const box = (x, y, width, height, fill = color, opacity = .08, rx = 9) =>
        S('rect', {x, y, width, height, rx, stroke: fill, 'stroke-width': 4,
          fill, 'fill-opacity': opacity}, layer);
      const flow = (d, start, duration, ink, count, gap) => {
        const track = path(d, C.blue, 4);
        track.setAttribute('opacity', .48);
        const length = track.getTotalLength();
        for (let i = 0; i < count; i++) {
          const token = makeSortToken(layer, ink, false, null);
          jobs.push(t => {
            const u = (t - start - i*gap) / duration;
            const p = track.getPointAtLength(clamp(u)*length);
            token.setAttribute('transform', 'translate(' + p.x + ' ' + p.y + ') scale(1.65)');
            token.setAttribute('opacity', clamp(12*Math.min(u, 1-u)));
          });
        }
      };
      if (part.label) label(layer, part.labelX ?? 0, part.labelY ?? -155, part.label, color);
      switch (kind) {
        case 'label':
          label(layer, 0, 0, part.text, C[part.color], part.size);
          break;
        case 'flow':
          flow(part.path, at + (part.wait ?? 0), part.duration ?? 1.5, color,
            part.count ?? 3, part.gap ?? .43);
          break;
        case 'streams':
          part.colors.forEach((ink, i) => {
            const dy = (i - (part.colors.length-1)/2)*94;
            const d = 'M0 0C90 0 70 ' + dy + ' 200 ' + dy + 'H370C510 ' + dy + ' 495 0 630 0';
            flow(d, at + .5 + i*.16, 3.55, C[ink], 6, .7);
          });
          break;
        case 'selection': {
          const copy = time(part.copy);
          for (let i = 0; i < part.count; i++) {
            const x = i*80;
            box(x, 0, 60, 95, color, .14);
            reveal(box(x, 222, 60, 95, C.green, .05), copy);
            if (!part.selected.includes(i)) continue;
            reveal(box(x, 0, 60, 95, C.gold, .65), at + .47 + i*.22);
            const tile = box(x, 0, 60, 95, C.gold, .65);
            reveal(tile, copy);
            move(tile, 0, 222, copy + .2 + i*.18, 1.38);
          }
          const target = S('g', {}, layer);
          label(target, part.count*40 - 10, 395, part.target, C.green);
          reveal(target, copy);
          break;
        }
        case 'chip':
          box(-95, -95, 190, 190, color, .08, 18);
          box(-59, -59, 118, 118, color, .16);
          for (let i = -60; i <= 60; i += 30) for (const side of [-1, 1]) {
            path('M' + i + ' ' + side*95 + 'v' + side*23 + ' M' + side*95 + ' ' + i + 'h' + side*23, color, 6);
          }
          break;
        case 'storage':
          for (let j = 2; j >= 0; j--) {
            const top = j*53;
            path('M-116 ' + top + 'v52a116 31 0 0 0 232 0v-52', color, 5, C.bg);
            S('ellipse', {cy: top, rx: 116, ry: 31, stroke: color, 'stroke-width': 5, fill: C.bg}, layer);
            path('M-77 ' + (top+48) + 'h25', color, 7);
          }
          break;
        case 'check':
          path('M0 0l22 22 48 -55', C.green, 10);
          break;
        case 'message':
          box(-119, -54, 238, 108, color, .06, 24);
          path('M-80 54v31l45 -31');
          [C.gold, C.blue, C.green].forEach((ink, i) => box(-76+56*i, -18, 36, 36, ink, .58));
          break;
        case 'filter':
          path('M-118 -115H118L27 11V100L-27 127V11Z', color, 6, rgba(color, .09));
          break;
        case 'content':
          box(-131, -56, 262, 112, color, .08, 27);
          [179, 152, 105].forEach((w, i) => path('M-91 ' + (-24+i*24) + 'h' + w));
          break;
        case 'tool':
          path('M-100 44l80 -80a51 51 0 0 1 62 -60l-33 33 33 33 33 -33a51 51 0 0 1 -60 62l-80 80Z',
            color, 6, rgba(color, .16));
          if (part.wrap != null) reveal(path('M-100 -93h-35v186h35 M85 -93h35v186h-35', C.gold, 7), time(part.wrap));
          break;
        case 'text':
        case 'image':
        case 'video':
          box(-73, -48, 146, 96);
          if (kind === 'text') path('M-47 -21h92M-47 0h92M-47 21h52');
          if (kind === 'video') path('M-14 -25l42 25 -42 25Z', color, 4, color);
          if (kind === 'image') {
            path('M-59 30l38 -43 25 25 18 -17 38 35');
            S('circle', {cx: 32, cy: -24, r: 9, fill: color}, layer);
          }
          break;
        case 'pack':
          box(-212, -115, 424, 230, color, .045, 20);
          for (let i = 0; i < 16; i++) {
            const col = i%4, row = Math.floor(i/4);
            const tile = box(-187+104*col, -98+52*row, 60, 30, color, .4, 4);
            move(tile, 15-34*col, 0, time(part.pack) + row*.24, 1.2);
          }
          reveal(box(118, -97, 58, 186, C.gold, .5), time(part.pack) + 1.37);
          break;
        case 'gate':
          move(path('M0 -70V70', color, 10), 0, -91, time(part.open), .85);
          break;
        case 'bars':
          part.widths.forEach((width, i) => {
            const start = part.initial ?? 0;
            const bar = box(i*(part.stagger ?? 0), i*part.step, start, part.height,
              C[part.colors?.[i]] || color, .45, 4);
            jobs.push(t => bar.setAttribute('width', lerp(start, width,
              prog(t, at + (part.wait ?? 0) + i*part.gap, part.duration))));
          });
          break;
        default:
          throw new Error('Unknown diagram part: ' + kind);
      }
    }
    return t => jobs.forEach(job => job(t));
  }

  function operations(s, root) {
    const svg = S('svg', {width:W, height:H, viewBox:'0 0 1920 1080',
      'stroke-linecap':'round', 'stroke-linejoin':'round'}, root);
    const jobs = [], points = new Map();
    const arrows = s.cues.filter(c => c.do === 'arrow');
    for (const g of s.groups) {
      const peers = s.groups.filter(p => p.col === g.col);
      const x = 340 + g.col * 620;
      const y = peers.length === 1 ? 480 : 285 + peers.indexOf(g)*375;
      points.set(g.id, {x,y});
      const incoming = arrows.filter(c => c.to === g.id);
      const at = incoming.length ? Math.min(...incoming.map(c => c.t)) - .4 : s.start;
      const color = [C.blue,C.gold,C.green][g.col];
      const layer = S('g', {transform:'translate('+x+' '+y+')'}, svg);
      const icon = S('g', {fill:'none', stroke:color, 'stroke-width':5}, layer);
      operation(icon, g.title, color, at, jobs);
      for (const cue of s.cues.filter(c => c.id === g.id || g.items.some(i => i.id === c.id))) {
        const tone = TONE[cue.tone] || color;
        if (cue.do === 'mark') {
          const mark = S('text',{x:140, y:72, fill:tone, 'font-size':54, class:'opmark'},layer);
          mark.textContent = cue.text;
          jobs.push(t => mark.setAttribute('opacity',prog(t,cue.t)));
        } else if (cue.do === 'tone') {
          const ring = S('circle',{r:123,stroke:tone,'stroke-width':4,fill:'none'},layer);
          jobs.push(t => ring.setAttribute('opacity',prog(t,cue.t,.25)*(1-prog(t,cue.t+.5,.8))));
        }
      }
      const label = S('text', {y:-128, fill:color, 'font-size':46, 'text-anchor':'middle', class:'oplabel'}, layer);
      label.textContent = g.title;
      const len = label.getComputedTextLength();
      if (len > 560) {
        const fs = parseFloat(getComputedStyle(label).fontSize) || 46;
        label.style.fontSize = (fs * 560 / len) + 'px';
      }
      jobs.push(t => layer.setAttribute('opacity',prog(t,at,.45)));
      const items = g.items.filter(it => it.line);
      if (window.XPLICO && items.length) {
        const row = D('source-chips', '', root);
        row.style.left = x + 'px';
        row.style.top = (y + 112) + 'px';
        jobs.push(t => row.style.opacity = prog(t, at, .45));
        items.forEach((it, i) => {
          const base = String(it.line).split(':')[0].split('/').pop() || ('Source ' + (i + 1));
          const text = String(it.text || '').replace(/:\d+\b/g, '').trim();
          const raw = (text && !/^\d+$/.test(text)) ? text : base;
          const short = raw.length > 24 ? raw.slice(0, 23) + '…' : raw;
          const hit = D('source-dot', esc(short), row);
          hit.title = it.text || raw;
          hit.dataset.id = it.id;
        });
      }
    }
    for (const c of arrows) {
      const a=points.get(c.from), b=points.get(c.to), mid=(a.x+b.x)/2;
      const path=S('path', {d:'M'+(a.x+132)+' '+a.y+'C'+mid+' '+a.y+' '+mid+' '+b.y+' '+(b.x-132)+' '+b.y,
        fill:'none', stroke:C.blue, 'stroke-width':4}, svg);
      const length=path.getTotalLength();
      const label=S('text',{x:mid, y:(a.y+b.y)/2-30, fill:C.text, 'font-size':32, 'text-anchor':'middle', class:'oalabel',
        stroke:C.bg, 'stroke-width':12, 'paint-order':'stroke'},svg);
      label.textContent=c.label;
      const alen = label.getComputedTextLength();
      if (alen > 300) {
        const afs = parseFloat(getComputedStyle(label).fontSize) || 32;
        label.style.fontSize = (afs * 300 / alen) + 'px';
      }
      jobs.push(t => label.setAttribute('opacity',prog(t,c.t-.3)));
      const duration=Math.max(.35,Math.min(1.7,(s.fade[0]-c.t)*.55));
      jobs.push(t => path.setAttribute('opacity',.55*prog(t,c.t-.3)));
      for (let i=0;i<5;i++) {
        const token=makeSortToken(svg, c.tone === 'bad' ? C.red : C.gold, false, null);
        jobs.push(t => {
          const u=(t-c.t)/duration-i*.19, p=path.getPointAtLength(clamp(u)*length);
          token.setAttribute('transform','translate('+p.x+' '+p.y+') scale(1.6)');
          token.setAttribute('opacity',clamp(12*Math.min(u,1-u)));
        });
      }
    }
    return t => jobs.forEach(job => job(t));
  }

  MAKERS.groups = (s, root) => {
    const groups = {}, items = {}, flies = [], arrows = [], marks = [], notes = [];
    const tones = t => TONE[t] || C.blue;
    headFonts(root);
    const probe = D('galabel', '', root);
    Object.assign(probe.style, { visibility: 'hidden', opacity: '0', left: '0px', top: '0px', transform: 'none' });
    const labelW = html => { probe.innerHTML = html; return probe.offsetWidth; };
    if (s.groups.some(g => g.x == null)) autoLayout(s, labelW);
    probe.remove();
    const sortSvg = isSorting ? S('svg', { class: 'sort-layer', viewBox: `0 0 ${W} ${H}`, width: W, height: H }, root) : null;
    const sortGlowId = sortSvg ? ensureSortGlow(sortSvg, `sortGlow${s.i}`) : null;
    const sortTopo = isSorting ? sortTopology(s) : null;

    s.groups.forEach((g, idx) => {
      const HEAD = groupHead(s, g);
      const inside = Math.max(1, g.items.filter(it => !it.outside).length);
      const iw = g.row ? (g.w - 2 * PAD - (inside - 1) * GAP) / inside : g.w - 2 * PAD;
      const h = groupH(s, g);
      const shape = isSorting ? sortShapeOf(g, sortTopo) : null;
      const baseColor = shape === 'bin' ? C.gold : C.blue;
      const sortNode = sortSvg ? buildSortGroup(sortSvg, g.x, g.y, g.w, h, HEAD, shape, baseColor, sortGlowId) : null;
      const el = D('grp', `<div class="gt">${esc(g.title)}</div>${g.sub ? `<div class="gs">${fmt(g.sub)}</div>` : ''}`, root);
      el.dataset.id = g.id;
      if (shape) el.dataset.sortingShape = shape;
      Object.assign(el.style, { left: g.x + 'px', top: g.y + 'px', width: g.w + 'px', height: h + 'px' });
      const G = groups[g.id] = { id: g.id, el, x: g.x, y: g.y, w: g.w, h, show: Infinity, tone: g.tone ? [{ t: -Infinity, v: g.tone }] : [], flash: [], sortNode, sortStagger: idx * 0.14, dimFactor: 1, items: [] };
      let k = 0, o = 0;
      g.items.forEach(it => {
        const n = it.outside ? o++ : k++, w = iw;
        const x = !g.row ? g.x + PAD : it.outside ? g.x + g.w + 18 + n * (iw + GAP) : g.x + PAD + n * (iw + GAP);
        const y = g.row ? g.y + HEAD : it.outside ? g.y + h + 18 + n * (IH + GAP) : g.y + HEAD + n * (IH + GAP);
        const pel = D('pill' + (it.kind === 'slot' ? ' slot' : '') + (g.row ? ' seat' : ''), `<span class="pt">${esc(it.text)}</span>${it.label ? `<span class="plabel">${esc(it.label)}</span>` : ''}`, root);
        Object.assign(pel.style, { left: x + 'px', top: y + 'px', width: w + 'px', height: IH + 'px' });
        pel.dataset.id = it.id;
        const label = pel.querySelector('.plabel');
        if (label) label.style.color = tones(it.labelTone || it.tone || g.tone || 'bad');
        const tone = it.tone || g.tone || null;
        const I = items[it.id] = { it, el: pel, label, x, y, w, h: IH, G, k: k + o, show: Infinity, fill: it.kind === 'slot' ? Infinity : -Infinity, tone: tone ? [{ t: -Infinity, v: tone }] : [], strike: Infinity, flash: [] };
        G.items.push(I);
      });
    });

    const box = id => groups[id] || items[id];
    const groupOf = id => groups[id] ? id : (items[id] ? items[id].G.id : null);
    const rawFocus = [];
    const addFocus = (t, ids) => {
      if (!isSorting) return;
      const gids = ids.map(groupOf).filter(Boolean);
      if (gids.length) rawFocus.push({ t, ids: gids });
    };
    (s.cues || []).forEach(c => {
      if (c.do === 'show') {
        c.ids.forEach((id, i) => { box(id).show = Math.min(box(id).show, c.t + i * (c.step || 0.12)); });
        if (c.t > s.start + 1.0) addFocus(c.t, c.ids);
      } else if (c.do === 'tone') {
        const ids = c.ids || [c.id];
        ids.forEach(id => box(id).tone.push({ t: c.t, v: c.tone }));
        addFocus(c.t, ids);
      } else if (c.do === 'fill') {
        c.ids.forEach((id, i) => { items[id].fill = Math.min(items[id].fill, c.t + i * (c.step || 0.12)); });
        addFocus(c.t, c.ids);
      } else if (c.do === 'strike') {
        items[c.id].strike = c.t;
        addFocus(c.t, [c.id]);
      } else if (c.do === 'fly') {
        const a = items[c.from], b = items[c.to], dur = c.dur || 0.9;
        // A fly copies one value: the checker refuses a fly between two different texts, so the clone never renames.
        // The clone slides its text from where the source shows it to where the target will, so the landing never doubles letters.
        const font = `500 40px ${mono}`;
        const inset = (I, text) => I.el.classList.contains('seat') ? Math.max(0, (I.w - measure(text, font)) / 2 - 3) : 24;
        const el = D('pill fly', `<span class="pt">${esc(a.it.text)}</span>`, root);
        Object.assign(el.style, { height: a.h + 'px', paddingRight: '0px', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' });
        flies.push({ a, b, el, t: c.t, dur, fade: !!c.fade, arc: c.arc || 60, pa: inset(a, a.it.text), pb: inset(b, b.it.text) });
        if (!c.fade) { b.fill = Math.min(b.fill, c.t + dur); b.flash.push({ t: c.t + dur }); if (b.it.kind !== 'slot') b.show = Math.min(b.show, c.t + dur); }
        addFocus(c.t, [c.from, c.to]);
      } else if (c.do === 'arrow') {
        // An arrow relates two boxes: it draws from the source edge to the target edge, and nothing moves or changes text.
        const A = box(c.from), B = box(c.to), color = tones(c.tone || 'info');
        const mid = R => [R.x + R.w / 2, R.y + R.h / 2];
        const edge = (R, from, to) => {
          const dx = to[0] - from[0], dy = to[1] - from[1], len = Math.hypot(dx, dy) || 1;
          const k = Math.min(dx ? R.w / 2 / Math.abs(dx) : Infinity, dy ? R.h / 2 / Math.abs(dy) : Infinity);
          return [from[0] + dx * k + dx / len * 6, from[1] + dy * k + dy / len * 6];
        };
        const [x1, y1] = edge(A, mid(A), mid(B)), [x2, y2] = edge(B, mid(B), mid(A));
        const len = Math.hypot(x2 - x1, y2 - y1) || 1, ux = (x2 - x1) / len, uy = (y2 - y1) / len, HL = 28, HW = 15;
        const bx = x2 - ux * HL, by = y2 - uy * HL;
        const svg = S('svg', { class: 'garrow', viewBox: `0 0 ${W} ${H}`, width: W, height: H }, root);
        Object.assign(svg.dataset, { from: c.from, to: c.to, x1: x1.toFixed(1), y1: y1.toFixed(1), x2: x2.toFixed(1), y2: y2.toFixed(1) });
        const shaft = S('line', { class: 'shaft', x1, y1, x2: x1, y2: y1, stroke: color, 'stroke-width': isSorting ? 3 : 6, 'stroke-linecap': 'round' }, svg);
        const flow = isSorting ? S('line', { class: 'sort-flow', x1, y1, x2: x1, y2: y1, stroke: color, 'stroke-width': 2.6, 'stroke-dasharray': '6 14', 'stroke-linecap': 'round', opacity: 0.6 }, svg) : null;
        const head = S('polygon', { class: 'head', fill: color,
          points: [[x2, y2], [bx - uy * HW, by + ux * HW], [bx + uy * HW, by - ux * HW]].map(p => p.map(v => v.toFixed(1)).join(',')).join(' ') }, svg);
        const tokens = isSorting
          ? [0, 1 / 3, 2 / 3].map(offset => ({ g: makeSortToken(svg, color, c.tone === 'bad', sortGlowId), offset }))
          : [];
        const portRing = isSorting ? makeSortPortRing(svg, x2, y2, color) : null;
        let label = null;
        if (c.label) {
          label = D('galabel', fmt(c.label), root);
          label.style.color = color; label.style.borderColor = color;
        }
        arrows.push({ svg, shaft, flow, head, tokens, portRing, label, x1, y1, x2, y2, bx, by, ux, uy,
          A, B, GA: groups[groupOf(c.from)] || null, GB: groups[groupOf(c.to)] || null,
          t: c.t, until: c.until != null ? c.until : Infinity });
        addFocus(c.t, [c.from, c.to]);
      } else if (c.do === 'mark') {
        const B = box(c.id), tone = tones(c.tone || 'bad');
        const el = D('gmark', `${esc(c.text || '✗')}<i class="ring"></i>`, root);
        Object.assign(el.style, { left: B.x + B.w - 30 + 'px', top: B.y - 20 + 'px', color: tone, borderColor: tone });
        // The mark covers the box's last 30 px; a top-right label ends left of it.
        if (B.label) B.label.style.right = '42px';
        marks.push({ el, ring: el.querySelector('.ring'), t: c.t });
        B.flash.push({ t: c.t, color: tone });
        addFocus(c.t, [c.id]);
      } else if (c.do === 'note') {
        const B = box(c.id), tone = tones(c.tone || 'info');
        const el = D('gnote', fmt(c.text), root);
        el.style.color = tone; el.style.borderColor = tone;
        if (c.side === 'right') Object.assign(el.style, { left: B.x + B.w + 24 + 'px', top: B.y + B.h / 2 + 'px', transform: 'translateY(-50%)' });
        else if (c.side === 'above') Object.assign(el.style, { left: B.x + B.w / 2 + 'px', top: B.y - 20 + 'px', transform: 'translate(-50%,-100%)' });
        else Object.assign(el.style, { left: B.x + B.w / 2 + 'px', top: B.y + B.h + 20 + 'px', transform: 'translateX(-50%)' });
        notes.push({ el, t: c.t, until: c.until != null ? c.until : Infinity });
      }
    });

    const placeArrowLabels = () => {
      const FRAME = { left: 34, top: 100, right: W - 34, bottom: 858 };
      const groupPad = G => {
        if (!isSorting) return 10;
        const shape = G.el.dataset.sortingShape;
        return Math.ceil(Math.max(G.w, G.h) * 0.0125) + 16 + (shape === 'diamond' ? 8 : 0);
      };
      const obstacles = [];
      Object.values(groups).forEach(G => {
        const pad = groupPad(G);
        obstacles.push({ left: G.x - pad, top: G.y - pad, right: G.x + G.w + pad, bottom: G.y + G.h + pad + 22 });
      });
      Object.values(items).forEach(I => {
        obstacles.push({ left: I.x - 2, top: I.y - 2, right: I.x + I.w + 2, bottom: I.y + I.h + 2 });
      });
      const overlaps = (a, b) => a.left < b.right - 0.01 && a.right > b.left + 0.01 && a.top < b.bottom - 0.01 && a.bottom > b.top + 0.01;
      const inside = (r, f) => r.left >= f.left && r.right <= f.right && r.top >= f.top && r.bottom <= f.bottom;
      const clear = (x, y, w, h) => {
        const r = { left: x, top: y, right: x + w, bottom: y + h };
        if (!inside(r, FRAME)) return false;
        return !obstacles.some(o => overlaps(r, o));
      };
      const place = (label, x, y, w, h) => {
        Object.assign(label.style, { left: x.toFixed(2) + 'px', top: y.toFixed(2) + 'px', transform: 'none' });
        obstacles.push({ left: x - 6, top: y - 6, right: x + w + 6, bottom: y + h + 6 });
      };
      const tryAt = (label, x, y, w, h) => {
        if (!clear(x, y, w, h)) return false;
        place(label, x, y, w, h);
        return true;
      };
      arrows.forEach(R => {
        const label = R.label;
        if (!label) return;
        const w = label.offsetWidth, h = label.offsetHeight;
        const ga = R.GA, gb = R.GB;
        const horizontal = Math.abs(R.uy) <= 0.6;
        const mx = (R.x1 + R.x2) / 2, my = (R.y1 + R.y2) / 2;
        const uniq = [ga, gb].filter((g, i, arr) => g && arr.indexOf(g) === i);
        const padMax = uniq.length ? Math.max(...uniq.map(groupPad)) : 10;
        const union = uniq.length ? {
          left: Math.min(...uniq.map(G => G.x)),
          right: Math.max(...uniq.map(G => G.x + G.w)),
          top: Math.min(...uniq.map(G => G.y)),
          bottom: Math.max(...uniq.map(G => G.y + G.h)),
        } : {
          left: Math.min(R.A.x, R.B.x),
          right: Math.max(R.A.x + R.A.w, R.B.x + R.B.w),
          top: Math.min(R.A.y, R.B.y),
          bottom: Math.max(R.A.y + R.A.h, R.B.y + R.B.h),
        };
        const leftG = ga && gb ? (ga.x <= gb.x ? ga : gb) : null;
        const rightG = ga && gb ? (ga.x <= gb.x ? gb : ga) : null;
        const tryCandidate = (x, y) => Number.isFinite(x) && Number.isFinite(y) && tryAt(label, x, y, w, h);
        let placed = false;
        if (horizontal && leftG && rightG && leftG !== rightG && leftG.x < rightG.x) {
          const lo = leftG.x + leftG.w + groupPad(leftG);
          const hi = rightG.x - groupPad(rightG);
          const cx = hi - lo >= w
            ? lo + (hi - lo - w) / 2
            : (leftG.x + leftG.w + rightG.x - w) / 2;
          placed = tryCandidate(cx, my - 14 - h) || tryCandidate(cx, my + 14);
        }
        if (!placed && !horizontal) {
          const upperG = ga && gb ? (ga.y <= gb.y ? ga : gb) : null;
          const lowerG = ga && gb ? (ga.y <= gb.y ? gb : ga) : null;
          const colLeft = uniq.length ? Math.min(...uniq.map(G => G.x)) : union.left;
          const colRight = uniq.length ? Math.max(...uniq.map(G => G.x + G.w)) : union.right;
          const midX = mx - w / 2, midY = my - h / 2;
          if (upperG && lowerG && upperG !== lowerG) {
            const gapTop = upperG.y + upperG.h + groupPad(upperG);
            const gapBot = lowerG.y - groupPad(lowerG);
            if (gapBot - gapTop >= h) placed = tryCandidate(midX, gapTop + (gapBot - gapTop - h) / 2);
          }
          if (!placed) {
            placed = tryCandidate(colRight + padMax + 6, midY)
              || tryCandidate(colLeft - padMax - 6 - w, midY)
              || tryCandidate(midX, my - 14 - h)
              || tryCandidate(midX, my + 14);
          }
        }
        if (!placed && horizontal) {
          const cx = (R.A.x + R.A.w + R.B.x) / 2 - w / 2;
          placed = tryCandidate(cx, my - 14 - h) || tryCandidate(cx, my + 14);
        }
        if (!placed) {
          const gapCenter = leftG && rightG && leftG.x < rightG.x
            ? (leftG.x + leftG.w + rightG.x) / 2
            : union.left + (union.right - union.left) / 2;
          const x0 = Math.max(FRAME.left, Math.min(FRAME.right - w, gapCenter - w / 2));
          const above = union.top - padMax - 12 - h;
          const below = union.bottom + padMax + 22 + 6;
          for (let k = 0; k < 4 && !placed; k++) {
            placed = tryCandidate(x0, above - k * (h + 8))
              || tryCandidate(x0, below + k * (h + 8));
          }
          for (const shift of [-w * 0.8, w * 0.8, -w * 1.6, w * 1.6]) {
            if (placed) break;
            placed = tryCandidate(x0 + shift, above) || tryCandidate(x0 + shift, below);
          }
        }
        if (!placed) {
          const anchorX = mx, anchorY = my - 14;
          let best = null, bestD = Infinity;
          for (let y = FRAME.top; y <= FRAME.bottom - h; y += 8) {
            for (let x = FRAME.left; x <= FRAME.right - w; x += 12) {
              if (!clear(x, y, w, h)) continue;
              const d = Math.hypot(x + w / 2 - anchorX, y + h - anchorY);
              if (d < bestD - 0.001) { bestD = d; best = [x, y]; }
            }
          }
          if (best) place(label, best[0], best[1], w, h);
          else place(label, Math.max(FRAME.left, Math.min(FRAME.right - w, anchorX - w / 2)),
            Math.max(FRAME.top, Math.min(FRAME.bottom - h, anchorY - h)), w, h);
        }
      });
    };
    placeArrowLabels();

    rawFocus.sort((a, b) => a.t - b.t);
    const focusEvents = [];
    rawFocus.forEach(ev => {
      const prev = focusEvents[focusEvents.length - 1];
      if (prev && ev.t - prev.t <= 0.15) {
        ev.ids.forEach(id => prev.ids.add(id));
      } else {
        focusEvents.push({ t: ev.t, ids: new Set(ev.ids) });
      }
    });

    Object.values(groups).forEach(G => { if (G.show === Infinity) G.show = s.start + 0.2; });
    Object.values(items).forEach(I => {
      if (I.show === Infinity && I.fill === -Infinity) I.show = I.G.show + 0.2 + I.k * 0.12;
      if (I.it.kind === 'slot') I.show = Math.min(I.show, I.G.show + 0.2 + I.k * 0.12);
    });

    const toneAt = (list, t) => { let v = null; list.forEach(x => { if (t >= x.t) v = x.v; }); return v; };
    const glow = (el, list, t, color) => {
      let a = 0, c = color;
      list.forEach(f => { const k = decay(t, f.t, 0.7); if (k > a) { a = k; c = f.color || color; } });
      el.style.boxShadow = a > 0 ? `0 0 ${36 * a}px ${10 * a}px ${rgba(c, 0.6 * a)}` : '';
    };
    return t => {
      let curFocus = null;
      if (isSorting) {
        for (let i = 0; i < focusEvents.length; i++) {
          if (t >= focusEvents[i].t) curFocus = focusEvents[i];
          else break;
        }
      }
      const focusBlend = curFocus ? prog(t, curFocus.t, 0.35) : 0;

      Object.values(groups).forEach(G => {
        const showAt = G.show + (G.sortNode ? G.sortStagger : 0);
        const k = prog(t, showAt, 0.5);
        const dy = lerp(20, 0, k);
        const v = toneAt(G.tone, t);
        if (G.sortNode) {
          const sn = G.sortNode;
          const col = v ? tones(v) : sn.baseColor;
          const isActive = !!(curFocus && curFocus.ids.has(G.id));
          const dimFactor = curFocus && !isActive ? lerp(1, 0.54, focusBlend) : 1;
          G.dimFactor = dimFactor;
          const lift = isActive ? lerp(1, 1.025, focusBlend) : 1;
          const drawK = prog(t, showAt, 0.62);
          G.el.style.borderColor = 'transparent';
          G.el.style.opacity = (k * dimFactor).toFixed(4);
          G.el.style.transform = `translateY(${dy.toFixed(2)}px) scale(${lift.toFixed(4)})`;
          sn.g.setAttribute('opacity', (k * dimFactor).toFixed(4));
          sn.g.setAttribute('data-sorting-active', isActive ? '1' : '0');
          sn.g.setAttribute('data-sorting-draw', drawK.toFixed(3));
          sn.g.setAttribute('transform', `translate(${sn.cx.toFixed(1)},${(sn.cy + dy).toFixed(2)}) scale(${lift.toFixed(4)}) translate(${(-sn.cx).toFixed(1)},${(-sn.cy).toFixed(1)})`);
          const emptyBin = sn.shape === 'bin' && G.items.length > 0 && G.items.every(I => I.it.kind === 'slot' && t < I.fill);
          sn.strokes.forEach(st => {
            st.el.setAttribute('stroke', col);
            if (st.isPort) return;
            const L = st.len || (st.len = strokeLen(st.el));
            if (L > 0 && drawK < 0.999) {
              st.el.setAttribute('stroke-dasharray', `${L.toFixed(1)} ${L.toFixed(1)}`);
              st.el.setAttribute('stroke-dashoffset', (L * (1 - drawK)).toFixed(2));
            } else {
              st.el.setAttribute('stroke-dasharray', sn.shape === 'bin' && emptyBin ? '9 7' : 'none');
              st.el.setAttribute('stroke-dashoffset', '0');
            }
          });
          if (sn.halo) {
            sn.halo.setAttribute('stroke', col);
            if (isActive && k > 0.05) {
              const breath = 0.5 + 0.5 * Math.sin((t - curFocus.t) * 3.4);
              sn.halo.setAttribute('opacity', (focusBlend * (0.28 + 0.36 * breath)).toFixed(3));
              sn.halo.setAttribute('stroke-width', (8 + 5 * breath).toFixed(2));
            } else {
              sn.halo.setAttribute('opacity', '0');
              sn.halo.setAttribute('stroke-width', '10');
            }
          }
          if (sn.emblem && sn.emblemCenter) {
            const [ecx, ecy] = sn.emblemCenter;
            const dt = Math.max(0, t - s.start);
            const ang = (dt * (isActive ? 42 : 14)) % 360;
            const emScale = isActive ? 1 + 0.14 * Math.sin(dt * 4.5) : 1;
            const emFill = isActive ? 0.32 + 0.24 * (0.5 + 0.5 * Math.sin(dt * 4.5)) : 0.28;
            sn.emblem.setAttribute('stroke', col);
            sn.emblem.setAttribute('fill', rgba(col, emFill));
            sn.emblem.setAttribute('transform', `translate(${ecx.toFixed(1)},${ecy.toFixed(1)}) rotate(${ang.toFixed(2)}) scale(${emScale.toFixed(3)}) translate(${(-ecx).toFixed(1)},${(-ecy).toFixed(1)})`);
          }
        } else {
          G.el.style.opacity = k;
          G.el.style.transform = `translateY(${dy}px)`;
          G.el.style.borderColor = v ? rgba(tones(v), 0.55) : '';
          glow(G.el, G.flash, t, v ? tones(v) : C.blue);
        }
      });
      Object.values(items).forEach(I => {
        const gShow = I.G.show + (I.G.sortNode ? I.G.sortStagger : 0);
        const k = Math.min(prog(t, I.show, 0.4), prog(t, gShow, 0.5));
        const filled = t >= I.fill;
        const dimFactor = I.G.sortNode ? (I.G.dimFactor || 1) : 1;
        if (I.G.sortNode && I.G.sortNode.shape === 'bin') {
          if (I.it.kind === 'slot' && I.fill < Infinity && filled) {
            const fk = prog(t, I.fill, 0.55);
            I.el.style.transform = `translateY(${lerp(-24, 0, easeOut(fk)).toFixed(2)}px) scale(${lerp(0.94, 1, easeOut(fk)).toFixed(3)})`;
            I.el.style.opacity = (k * lerp(0.45, 1, fk) * dimFactor).toFixed(4);
          } else {
            const sk = prog(t, I.show, 0.55);
            I.el.style.transform = `translateY(${lerp(-24, 0, easeOut(sk)).toFixed(2)}px)`;
            I.el.style.opacity = ((I.it.kind === 'slot' && !filled ? k * 0.9 : k) * dimFactor).toFixed(4);
          }
        } else {
          I.el.style.opacity = (I.it.kind === 'slot' && !filled ? k * 0.9 : k) * dimFactor;
          if (isSorting) I.el.style.transform = '';
        }
        I.el.classList.toggle('slot', I.it.kind === 'slot' && !filled);
        const struck = prog(t, I.strike, 0.35);
        const v = struck > 0 ? 'bad' : toneAt(I.tone, t);
        const col = v ? tones(v) : C.blue;
        if (!I.el.classList.contains('slot')) { I.el.style.borderColor = col; I.el.style.setProperty('--pill-tone', struck > 0 ? col + '14' : col + '1e'); }
        else { I.el.style.borderColor = ''; I.el.style.removeProperty('--pill-tone'); }
        glow(I.el, I.flash, t, col);
        I.el.querySelector('.pt').style.textDecoration = struck > 0.5 ? 'line-through' : 'none';
        I.el.querySelector('.pt').style.opacity = struck > 0 ? lerp(1, 0.6, struck) : 1;
        if (I.label) I.label.style.opacity = I.strike < Infinity ? struck : k;
      });
      flies.forEach(F => {
        const q = (t - F.t) / F.dur;
        // A landed clone lingers while its target fades in underneath, so the handoff never blinks.
        if (q < 0 || q > 1 + (F.fade ? 0.6 : 0.4 / F.dur)) { F.el.style.opacity = 0; return; }
        const e = smooth(Math.min(q, 1));
        F.el.style.left = lerp(F.a.x, F.b.x, e) + 'px';
        F.el.style.top = lerp(F.a.y, F.b.y, e) - Math.sin(Math.PI * Math.min(q, 1)) * F.arc + 'px';
        F.el.style.width = lerp(F.a.w, F.b.w, e) + 'px';
        F.el.style.paddingLeft = lerp(F.pa, F.pb, e) + 'px';
        F.el.style.opacity = q <= 1 || !F.fade ? 1 : 1 - (q - 1) / 0.6;
        F.el.style.transform = q > 1 && F.fade ? `scale(${lerp(1, 0.7, (q - 1) / 0.6)})` : '';
      });
      arrows.forEach(R => {
        const o = Math.min(prog(t, R.t, 0.3), 1 - prog(t, R.until, 0.35)), k = prog(t, R.t, 0.5);
        const ex = lerp(R.x1, R.bx, k), ey = lerp(R.y1, R.by, k);
        R.svg.style.opacity = o;
        R.shaft.setAttribute('x2', ex.toFixed(1));
        R.shaft.setAttribute('y2', ey.toFixed(1));
        if (R.flow) {
          R.flow.setAttribute('x2', ex.toFixed(1));
          R.flow.setAttribute('y2', ey.toFixed(1));
          R.flow.style.strokeDashoffset = (-((t * 48) % 20)).toFixed(2);
        }
        R.head.style.opacity = prog(t, R.t + 0.35, 0.15);
        if (R.tokens && R.tokens.length) {
          const active = t >= R.t + 0.35 && t < R.until && o > 0.01;
          const speed = 0.52;
          R.tokens.forEach(tok => {
            if (!active) {
              tok.g.setAttribute('opacity', 0);
              tok.g.setAttribute('transform', `translate(${R.x1.toFixed(1)},${R.y1.toFixed(1)})`);
              return;
            }
            const u = (((t - R.t) * speed + tok.offset) % 1 + 1) % 1;
            const e = smooth(u);
            const tx = lerp(R.x1, R.bx, e), ty = lerp(R.y1, R.by, e);
            const edgeAlpha = Math.min(clamp(u / 0.12), clamp((1 - u) / 0.12));
            tok.g.setAttribute('transform', `translate(${tx.toFixed(1)},${ty.toFixed(1)})`);
            tok.g.setAttribute('opacity', (o * edgeAlpha).toFixed(3));
          });
          if (R.portRing) {
            if (!active) {
              R.portRing.setAttribute('opacity', '0');
              R.portRing.setAttribute('r', '7');
            } else {
              const phase = (((t - R.t) * speed * 3) % 1 + 1) % 1;
              R.portRing.setAttribute('r', lerp(6, 22, easeOut(phase)).toFixed(2));
              R.portRing.setAttribute('opacity', (o * (1 - phase) * (1 - phase) * 0.9).toFixed(3));
            }
          }
        }
        if (R.label) R.label.style.opacity = Math.min(prog(t, R.t + 0.3, 0.3), 1 - prog(t, R.until, 0.35));
      });
      marks.forEach(M => {
        M.el.style.opacity = t >= M.t ? 1 : 0;
        M.el.style.transform = `scale(${lerp(1.7, 1, easeOut((t - M.t) / 0.3))})`;
        M.ring.style.opacity = decay(t, M.t, 0.6);
        M.ring.style.transform = `scale(${1 + 1.4 * easeOut((t - M.t) / 0.6)})`;
      });
      notes.forEach(N => { N.el.style.opacity = Math.min(prog(t, N.t, 0.4), 1 - prog(t, N.until, 0.35)); });
    };
  };

  MAKERS.bars = (s, root) => {
    const PAL = { blue: C.blue, green: C.green, grey: C.grey, gold: C.gold, red: C.red, good: C.green, bad: C.red, info: C.gold, problem: C.red, change: C.gold, part: C.blue, proof: C.green, context: C.grey };
    const wrap = D('bars', null, root);
    const head = D('head', `<span class="big">${esc(s.big)}</span><span class="lbl">${esc(s.label)}</span>`, wrap);
    const max = Math.max(...s.bars.map(b => b.value));
    const c = (s.cues || []).find(q => q.do === 'bars'), step = (c && c.step) || 0.22;
    const rows = s.bars.map((b, i) => {
      const row = D('brow', `<div class="bl">${esc(b.label)}</div><div class="bt"><div class="bf"></div><div class="bv">+${b.value}</div><div class="bn"></div></div>`, wrap);
      const fill = row.querySelector('.bf'), val = row.querySelector('.bv'), note = row.querySelector('.bn');
      const color = PAL[b.tone || 'grey'];
      fill.style.background = color; val.style.color = color;
      return { b, row, fill, val, note, w: Math.max(6, (b.value / max) * 1040), at: (c ? c.t : s.start + 0.5) + i * step, dim: Infinity, noteAt: Infinity };
    });
    (s.cues || []).forEach(q => {
      if (q.do === 'dim') rows.forEach(r => { if (!q.keep.includes(r.b.id)) r.dim = q.t; });
      if (q.do === 'note') { const r = rows.find(r => r.b.id === q.id); r.note.innerHTML = fmt(q.text); r.note.style.color = TONE[q.tone || 'info']; r.noteAt = q.t; }
    });
    return t => {
      head.style.opacity = prog(t, s.start + 0.15, 0.5);
      rows.forEach(r => {
        const k = prog(t, r.at, 0.7);
        r.row.style.opacity = Math.min(1, k * 3) * lerp(1, 0.32, prog(t, r.dim, 0.5));
        r.fill.style.width = r.w * k + 'px';
        r.val.style.left = r.w * k + 18 + 'px';
        r.note.style.left = r.w + 150 + 'px';
        r.note.style.opacity = prog(t, r.noteAt, 0.4);
      });
    };
  };

  MAKERS.list = (s, root) => {
    const wrap = D('list', null, root);
    const big = s.big != null ? String(s.big) : '';
    const title = s.label || s.heading || '';
    const head = D('head', (big ? `<span class="big" style="color:${TONE[s.tone || 'good'] || C.green}">${esc(big)}</span>` : '')
      + `<span class="lbl">${esc(title)}</span>`, wrap);
    const c = (s.cues || []).find(q => q.do === 'items'), step = c.step || 0.3;
    const items = s.items.map((it, i) => ({ el: D('item', `<span class="ok" style="color:${TONE[it.tone || s.tone || 'good'] || C.green}">${esc(s.mark || '✓')}</span><span>${s.code ? `<code>${esc(it.text || '')}</code>` : esc(it.text || '')}</span><span class="c">${link(String(it.cite || '').split('/').pop(), it.url)}</span>`, wrap), at: c.t + i * step }));
    if (s.more) items.push({ el: D('more', esc(s.more), wrap), at: c.t + items.length * step });
    if (!isSorting && window.matchMedia('(min-width: 901px)').matches) {
      const natural = () => { wrap.style.height = 'auto'; const h = wrap.offsetHeight; wrap.style.height = ''; return h; };
      wrap.classList.add('featured');
      let h = natural();
      if (h > 720) { wrap.classList.add('dense'); h = natural(); }
      if (h > 734) {
        wrap.classList.remove('featured', 'dense');
        if (wrap.offsetHeight + 140 > 858) wrap.classList.add('compact');
      }
    }
    return t => {
      head.style.opacity = prog(t, s.start + 0.15, 0.5);
      items.forEach(it => { const k = prog(t, it.at, 0.45); it.el.style.opacity = k; it.el.style.transform = `translateX(${lerp(-30, 0, k)}px)`; });
    };
  };

  MAKERS.receipt = (s, root) => {
    const rc = D('rc', null, root);
    const claim = D('claim', `<div class="num">${esc(s.n)}</div><div class="q">${fmt(s.claim)}</div>`, rc);
    const box = D('rows', null, rc);
    const c = (s.cues || []).find(q => q.do === 'rows'), step = c.step || 0.8;
    const rows = s.rows.map((r, i) => ({
      el: D('row', `<div class="kind">${esc(r.kind)}</div><div class="line"><div class="txt${r.prose ? ' prose' : ''}">${esc(r.text)}</div><div class="cite">${link(r.line || '', r.url)}</div></div>`, box),
      at: c.t + i * step,
    }));
    const ver = D('verdict', esc(s.verdict[0]), claim);
    ver.style.color = TONE[s.verdict[1]]; ver.style.borderColor = TONE[s.verdict[1]];
    const vat = cueT(s, q => q.do === 'verdict');
    return t => {
      claim.style.opacity = prog(t, s.start + 0.15, 0.5);
      rows.forEach(r => { const k = prog(t, r.at, 0.45); r.el.style.opacity = k; r.el.style.transform = `translateY(${lerp(18, 0, k)}px)`; });
      const k = prog(t, vat, 0.35);
      ver.style.opacity = k;
      ver.style.transform = `rotate(-4deg) scale(${lerp(1.6, 1, k)})`;
    };
  };

  MAKERS.stats = (s, root) => {
    const wrap = D('stats', null, root);
    const cards = s.cards.map((c, i) => ({ el: D('stat', `<div class="v" style="color:${TONE[c.tone || 'good']}">${esc(c.value)}</div><div class="l">${esc(c.label)}</div>`, wrap), at: cueT(s, q => q.do === 'card' && q.i === i) }));
    return t => cards.forEach(c => { const k = prog(t, c.at, 0.5); c.el.style.opacity = k; c.el.style.transform = `translateY(${lerp(34, 0, k)}px)`; });
  };

  MAKERS.screens = (s, root) => {
    const n = (s.images || []).length;
    // One shot sits beside its words at full height; a before/after pair sits side by side.
    const single = n === 1;
    const wrap = D('screens' + (single ? ' side' : ' pair'), null, root);
    const row = D('srow', null, wrap);
    const maxW = single ? 1312 : 870, maxH = single ? 760 : 560;
    // Size the image box to the shot's own aspect, so no bars pad it. Upscale at most 2x.
    const fit = el => {
      const go = () => {
        const nw = el.naturalWidth, nh = el.naturalHeight;
        if (!nw || !nh) return;
        let w = Math.min(maxW, nw * 2), h = w * nh / nw;
        if (h > maxH) { h = maxH; w = h * nw / nh; }
        el.style.width = Math.round(w) + 'px';
        el.style.height = Math.round(h) + 'px';
        el.dataset.fit = '1';
      };
      if (el.complete && el.naturalWidth) go(); else el.addEventListener('load', go);
    };
    const c = (s.cues || []).find(q => q.do === 'show'), step = (c && c.step) || 0.3;
    const base = c ? c.t : s.start + 0.3;
    const figs = (s.images || []).map((img, i) => {
      const fig = D('sfig', null, row);
      if (!single) D('slabel', esc(img.label || ''), fig);
      const frame = D('sframe', null, fig);
      const el = document.createElement('img');
      el.src = img.src || ('evidence/' + img.path);
      el.alt = img.caption || s.caption || '';
      el.loading = 'eager';
      fit(el);
      // The page opens the full-size shot in a new tab; the video ignores the link.
      const full = document.createElement('a');
      full.href = el.getAttribute('src');
      full.target = '_blank';
      full.rel = 'noopener';
      full.appendChild(el);
      frame.appendChild(full);
      return { fig, el, at: base + i * step };
    });
    const side = single ? D('sside', null, row) : wrap;
    if (single) D('slabel', esc(s.images[0].label || ''), side);
    const cap = D('scap', fmt(s.caption || ''), side);
    const src = D('ssrc', null, side);
    // Each shot credits its own origin; an archive copy is never filed under the PR description.
    const origins = [];
    (s.images || []).forEach(img => {
      const o = img.source_label ? [img.source_label, img.source_url] : ['PR description', s.source_url];
      if (!origins.some(x => x[0] === o[0])) origins.push(o);
    });
    origins.sort((a, b) => (a[0] === 'PR description' ? 0 : 1) - (b[0] === 'PR description' ? 0 : 1));
    src.innerHTML = 'Source: ' + origins.map(o => '<a href="' + esc(o[1] || '') + '" target="_blank" rel="noopener">' + esc(o[0]) + '</a>').join(' · ');
    return t => {
      figs.forEach(f => { const k = prog(t, f.at, 0.5); f.fig.style.opacity = k; f.fig.style.transform = 'translateY(' + lerp(20, 0, k) + 'px)'; });
      cap.style.opacity = prog(t, s.start + 0.2, 0.5);
      src.style.opacity = prog(t, s.start + 0.4, 0.5);
    };
  };

  MAKERS.outro = (s, root) => {
    const wrap = D('outro', null, root);
    const l1 = D('l1', fmt(s.l1), wrap);
    const l2 = D('l2 tip', '<span class=\'tlabel\'>Review tip</span><span class=\'tbody\'>' + fmt(s.l2) + '</span>', wrap);
    const cmd = D('cmd', `<b>Review on GitHub</b> ${esc(s.url)}`, wrap);
    const fine = D('fine', esc(s.fine == null ? '' : s.fine), wrap);
    const at = name => cueT(s, q => q.do === name);
    return t => {
      l1.style.opacity = prog(t, at('l1'), 0.5);
      l2.style.opacity = prog(t, at('l2'), 0.5);
      cmd.style.opacity = prog(t, at('cmd'), 0.5);
      fine.style.opacity = prog(t, at('cmd') + 0.5, 0.5);
    };
  };

  MAKERS.diff = (s, root) => {
    const wrap = D('diff', null, root);
    const cut = s.file.lastIndexOf('/') + 1;
    if (s.label) D('dlabel', fmt(s.label), wrap);
    D('dpath', `${esc(s.file.slice(0, cut))}<b>${esc(s.file.slice(cut))}</b>`, wrap);
    const box = D('code', null, wrap);
    const stepAt = {};
    (s.cues || []).forEach(c => { if (c.do === 'step') stepAt[c.n] = c.t; });
    // A step that replaces lines lets the removed rows tint red before the new lines open in their place.
    const GH = 30, TOP = 12;
    const FS = s.layout.font;
    if (FS < 28 && window.lint) window.lint.push(`scene ${s.i}: diff font ${FS} px is small at GitHub width; show fewer or shorter lines`);
    const RH = s.layout.row_height;
    const digits = Math.max(1, ...s.rows.filter(r => r.num != null).map(r => String(r.num).length));
    const rows = s.rows.map((r, k) => {
      if (r.gap) return { r, k, el: D('drow gap', '<span class="sg"></span><span class="tx">⋯</span>', box), h: GH, t0: -Infinity, tin: -Infinity };
      const parts = [], toks = r.tokens || [];
      // A URL in code is a value, not a page to visit, so it opens the line that defines it on GitHub.
      // The highlighter splits a URL into many tokens, so one link spans every token that overlaps it; each token keeps its own .mt span.
      const urls = [...toks.map(t => t.text).join('').matchAll(URL_RE)].map(m => ({ a: m.index, b: m.index + m[0].length, url: m[0] }));
      let pos = 0;
      toks.forEach((tok, idx) => {
        if ((r.breaks || []).includes(idx)) parts.push(`<br><span class="hang" style="display:inline-block;width:${r.hang || 0}ch"></span>`);
        const end = pos + tok.text.length;
        const u = urls.find(u => u.a < Math.max(end, pos + 1) && pos < u.b);
        if (u && !u.open) { parts.push(`<a href="${esc(r.url || u.url)}" target="_blank" rel="noopener">`); u.open = true; }
        parts.push(`<span class="mt ${tok.cls || ''}${tok.chg ? ' chg' : ''}">${esc(tok.text)}</span>`);
        if (u && end >= u.b) parts.push('</a>');
        pos = end;
      });
      const el = D('drow', `<span class="ln" style="width:${digits + 1}ch;line-height:${RH}px">${r.num}</span><span class="sg">${r.op === '+' ? '+' : r.op === '-' ? '−' : ''}</span><span class="tx"><span class="ct">${parts.join('') || esc(r.text)}</span></span>`, box);
      const t0 = r.step ? stepAt[r.step] : -Infinity;
      return { r, k, el, h: RH * (((r.breaks || []).length) + 1), sg: el.querySelector('.sg'), tx: el.querySelector('.tx'), ct: el.querySelector('.ct'),
               t0, tin: r.motion.reveal[0], notes: [] };
    });
    const byRef = {};
    rows.forEach(R => { if (R.r.ref) byRef[R.r.ref] = R; if (R.ct) Object.assign(R.el.style, { fontSize: FS + 'px', lineHeight: RH + 'px' }); });
    wrap.style.top = s.layout.top + 'px';
    rows.forEach(R => { if (R.ct) R.textW = Math.min(R.ct.offsetWidth, R.tx.clientWidth - 24); });
    // A note sits after the last visual line of its row, so it never covers wrapped text.
    const lastLineW = R => {
      const mts = [...R.el.querySelectorAll('.mt')], brs = R.r.breaks || [];
      const last = brs.length ? mts.slice(brs[brs.length - 1]) : mts;
      let w = last.reduce((a, el) => a + el.getBoundingClientRect().width, 0);
      const hangs = R.el.querySelectorAll('.hang');
      if (hangs.length) w += hangs[hangs.length - 1].getBoundingClientRect().width;
      return w;
    };
    const fontOf = FS + 'px ' + mono;
    const rowMaxW = R => {
      const toks = R.r.tokens || [];
      const brs = new Set(R.r.breaks || []);
      let best = 0, cur = 0;
      toks.forEach((tk, idx) => {
        if (brs.has(idx)) best = Math.max(best, cur), cur = (R.r.hang || 0) * FS * 0.6;
        cur += measure(tk.text, fontOf);
      });
      return Math.max(best, cur);
    };
    const notes = (s.cues || []).filter(c => c.do === 'note').map(c => {
      const R = byRef[c.line], tone = TONE[c.tone || 'info'];
      const el = D('dnote', fmt(c.text), box);
      el.style.color = tone; el.style.borderColor = tone;
      const estNote = measure(c.text, `500 26px ${sans}`) + 44;
      const lnEl = R.el.querySelector('.ln');
      const lnW = lnEl ? (lnEl.getBoundingClientRect().width || ((String(R.r.num).length + 1) * FS * 0.6)) : 60;
      const codeEnd = lnW + 56 + rowMaxW(R);
      const marginX = 1700 - estNote - 20;
      const beside = codeEnd + 24 <= marginX - 8;
      const stack = R.drop ? R.drop / 56 : 0;
      let leader = null;
      if (beside) {
        leader = D('dleader', null, box);
        leader.style.background = tone;
      } else {
        R.drop = (R.drop || 0) + 56;
        el.dataset.moved = '1';
      }
      const N = { R, el, leader, codeEnd, x: beside ? marginX : 120, t: c.t, until: c.until != null ? c.until : Infinity, tone, below: !beside, stack };
      R.notes.push(N);
      return N;
    });

    return t => {
      let y = TOP;
      rows.forEach(R => {
        let k = 1;
        if (R.r.op === '+') k = prog(t, ...R.r.motion.reveal);
        const enter = R.r.gap ? 1 : prog(t, ...R.r.motion.enter);
        // An added row opens to its full height in the first half of its reveal, and its text
        // fades in only in the second half, so wrapped lines never squeeze onto each other.
        const open = clamp(k * 2);
        R.y = y; R.hk = open; R.vis = clamp(k * 2 - 1);
        R.el.style.top = y + 'px';
        R.el.style.height = R.h * open + 'px';
        // Removed rows stay on screen: their text dims to 0.85 and the row tints red. No strike, no close.
        R.el.style.opacity = enter * R.vis * (R.r.op === '-' ? lerp(1, 0.85, prog(t, R.t0, 0.3)) : 1);
        y += (R.h + (R.drop || 0)) * open;
        if (!R.ct) return;
        if (!R.chg) R.chg = [...R.el.querySelectorAll('.mt.chg')];
        let bg = 0, color = C.green;
        if (R.r.op === '-') {
          const s0 = prog(t, R.t0, 0.3);
          R.sg.style.opacity = s0;
          R.sg.style.color = C.red;
          bg = 0.14 * s0; color = C.red;
          const mark = 0.40 * prog(t, R.t0 + 0.15, 0.3);
          R.chg.forEach(el => { el.style.background = mark > 0 ? rgba(C.red, mark) : ''; });
        }
        if (R.r.op === '+') {
          R.sg.style.color = C.green;
          R.el.style.transform = `translateX(${lerp(-24, 0, k)}px)`;
          bg = 0.10 + 0.42 * decay(t, R.tin + R.r.motion.reveal[1], 0.8);
          const mark = 0.34 * prog(t, R.tin + 0.3, 0.3);
          R.chg.forEach(el => { el.style.background = mark > 0 ? rgba(C.green, mark) : ''; });
        }
        let bar = 0, barColor = C.gold;
        R.notes.forEach(N => { const o = Math.min(prog(t, N.t, 0.3), 1 - prog(t, N.until, 0.3)); if (o > bar) { bar = o; barColor = N.tone; } });
        R.el.style.background = bg > 0 ? rgba(color, bg) : '';
        R.el.style.boxShadow = bar > 0 ? `inset 6px 0 0 ${rgba(barColor, bar)}` : '';
      });
      box.style.height = y + TOP + 'px';
      notes.forEach(N => {
        const o = Math.min(prog(t, N.t, 0.3), 1 - prog(t, N.until, 0.3)) * N.R.vis;
        N.el.style.left = N.x + 'px';
        // A moved note fits once its row has opened and reserved the full space.
        N.el.style.opacity = N.below && N.R.hk < 1 ? 0 : o;
        if (N.below) {
          N.el.style.transform = 'none';
          N.el.style.top = (N.R.y + N.R.h * N.R.hk + 8 + N.stack * 56) + 'px';
          if (N.leader) N.leader.style.opacity = 0;
        } else {
          const cy = N.R.y + N.R.h * N.R.hk - RH / 2;
          N.el.style.top = cy + 'px';
          if (N.leader) {
            N.leader.style.opacity = o * 0.9;
            N.leader.style.left = N.codeEnd + 8 + 'px';
            N.leader.style.width = Math.max(8, N.x - N.codeEnd - 12) + 'px';
            N.leader.style.top = cy + 'px';
          }
        }
      });
    };
  };

  // One mount draws a 1920x1080 stage inside root. sceneIndex null draws the
  // whole board (the video); a scene number draws one scene, which the doc
  // freezes with seek(scene.end - 0.5). The stage scales to its container
  // with CSS transform: scale(var(--k)).
  function mount(root, board, sceneIndex) {
    const B = board;
    const stage = D('estage', null, root);
    D('eheader', B.header, root);
    const cap = D('ecap', null, root), foot = D('efoot', null, root), bar = D('ebar', null, root);
    if (sceneIndex == null) window.lint = [];
    const system = isSorting && !B.scenes.some(s => s.type === 'diff');
    const authored = s => !window.XPLICO && s.type === 'groups' && s.diagram;
    const shortLabels = system && B.scenes.some(s => authored(s) || shortScene(s));
    const scenes = B.scenes
      .map((s, idx) => ({ s, idx }))
      .filter(x => sceneIndex == null || x.idx === sceneIndex)
      .map(({s, idx}) => {
        const r = D('scene', null, stage);
        if (shortLabels && s.type === 'list' && !s.code) {
          s = {...s, items:s.items.map(it => ({...it, text:it.short || it.text.replace(/^test_/, '').replaceAll('_',' ')}))};
        }
        const compact = system && (authored(s) || shortScene(s));
        const maker = compact ? (authored(s) ? diagram : operations) : MAKERS[s.type];
        return {s, root:r, compact, update:maker(s,r), after:idx ? B.scenes[idx-1].end : -Infinity};
      });
    const sentences = scenes.flatMap(sc => (sc.s.nocap ? [] : sc.s.sentences));
    let lastCap, lastFoot;
    // The footer names receipts; on the clickable page each receipt opens its line on GitHub.
    const footHTML = s => s.footer_parts ? s.footer_parts.map(p => p.url ? `<a href="${esc(p.url)}" target="_blank" rel="noopener">${esc(p.text)}</a>` : esc(p.text)).join('') : esc(s.footer || '');

    const seek = t => {
      scenes.forEach(sc => {
        // Scenes are sequential: a scene enters only after the previous scene's window ends,
        // and leaves at its own end, so the next scene's cards never land on the current
        // scene. render also refuses a board whose windows overlap.
        const from = Math.max(sc.s.start, sc.after);
        const inside = t >= from && t < sc.s.end;
        const o = inside ? Math.min(prog(t, from, 0.45), 1 - prog(t, ...sc.s.fade)) : 0;
        sc.root.style.opacity = o;
        sc.root.style.visibility = o > 0.001 ? 'visible' : 'hidden';
        if (o > 0.001) sc.update(t);
      });
      const cur = sentences.find(x => t >= x.start - 0.15 && t < x.start + x.dur + 0.25);
      if (cur !== lastCap) { cap.innerHTML = cur ? fmt(cur.text).replace(/(\S+-\S+)/g, '<span style="white-space:nowrap">$1</span>') : ''; lastCap = cur; }
      cap.style.opacity = cur ? Math.min(prog(t, cur.start - 0.15, 0.15), 1 - prog(t, cur.start + cur.dur + 0.1, 0.15)) : 0;
      const sc = scenes.find(x => t >= x.s.start && t < x.s.end);
      const f = sc && !sc.compact ? sc.s.footer || '' : '';
      if (f !== lastFoot) { foot.innerHTML = f ? footHTML(sc.s) : ''; lastFoot = f; }
      foot.style.opacity = sc ? Math.min(prog(t, sc.s.start + 0.3, 0.5), 1 - prog(t, ...sc.s.fade)) : 0;
      bar.style.width = `${(t / B.duration) * 100}%`;
    };
    if (sceneIndex == null) {
      // Layout lint: sample each scene after every cue and at its end, and report boxes that leave the safe frame.
      const SAFE = { left: 30, top: 96, right: W - 30, bottom: 862 };
      scenes.forEach(({ s, root, update }) => {
        root.style.visibility = 'visible';
        const times = (s.cues || []).map(c => c.t + 0.8).concat([s.end - 0.4]);
        times.forEach(t => {
          update(t);
          root.querySelectorAll('.grp,.pill:not(.fly),.gnote,.gmark,.code,.dnote,.item,.item .c,.brow,.stat,.rc .rows').forEach(el => {
            if (parseFloat(getComputedStyle(el).opacity) < 0.05) return;
            const r = el.getBoundingClientRect();
            const edge = r.bottom > SAFE.bottom ? `bottom ${Math.round(r.bottom)}px (captions start at ${SAFE.bottom})` : r.right > SAFE.right ? `right edge ${Math.round(r.right)}px` : r.left < SAFE.left ? `left edge ${Math.round(r.left)}px` : r.top < SAFE.top ? `top ${Math.round(r.top)}px` : null;
            const msg = edge && `scene ${s.i}: ${el.className.split(' ')[0]} "${el.textContent.trim().slice(0, 32)}" leaves the frame at the ${edge}`;
            if (msg && !window.lint.includes(msg)) window.lint.push(msg);
          });
        });
        root.querySelectorAll('.dnote[data-moved]').forEach(el => {
          const msg = `scene ${s.i}: note "${el.textContent.trim().slice(0, 32)}" moved below the code to avoid overlap`;
          if (!window.lint.includes(msg)) window.lint.push(msg);
        });
        times.forEach(t => {
          update(t);
          root.querySelectorAll('.dnote,.dleader').forEach(el => {
            if (parseFloat(getComputedStyle(el).opacity) < 0.05) return;
            const r = el.getBoundingClientRect();
            const covers = [...root.querySelectorAll('.drow')].some(row => {
              if (parseFloat(getComputedStyle(row).opacity) < 0.05) return false;
              const ct = row.querySelector('.ct');
              if (!ct) return false;
              // A whole-row rect envelopes every wrapped line, so a note after a
              // short last line still intersects the wide first line. Compare
              // against each laid-out line box instead: getClientRects on the
              // inline code span yields one rect per visual line.
              return [...ct.getClientRects()].some(c => {
                if (c.width < 1 || c.height < 1) return false;
                const w = Math.min(r.right, c.right) - Math.max(r.left, c.left);
                const h = Math.min(r.bottom, c.bottom) - Math.max(r.top, c.top);
                return w > 12 && h > 12;
              });
            });
            if (covers) {
              const msg = `scene ${s.i}: note "${el.textContent.trim().slice(0, 32)}" overlaps code`;
              if (!window.lint.includes(msg)) window.lint.push(msg);
            }
          });
        });
      });
      window.seek = seek;
      window.xplicoTour = { duration: B.duration, seek };
      seek(0);
      window.ready = true;
    }
    return seek;
  }
  window.xplicoMount = mount;
})();
