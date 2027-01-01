// One picture, drawn once, that moves. Every dot is a row of the data. When a
// check runs, each dot travels to where that check puts it.
"use strict";
const INK = "#17202b", GRAPHITE = "#5d6975", RULE = "#dbe2e7";
const HUES = ["#0f7f6c", "#b06a00", "#7b46c4", "#0b7fa5", "#a13a78", "#5a7d1a", "#8a4b2a", "#47566a"];
const CALM = matchMedia("(prefers-reduced-motion: reduce)").matches;
const words = s => String(s || "").replace(/_/g, " ");

class Plot {
  constructor(canvas) {
    this.c = canvas; this.g = canvas.getContext("2d"); this.token = 0;
    new ResizeObserver(() => this.draw()).observe(canvas);
  }

  load(p) {
    this.token++; this.p = p; this.diff = p.kind !== "association";
    this.dom = this.domain(p.points);
    this.wobble = p.points.map((_, i) => Math.sin(i * 12.9898) * 43758.5453 % 1 * 0.34);
    this.shake = p.points.map((_, i) => Math.sin(i * 78.233) * 12543.123 % 1 * 0.1);
    this.home = this.place(p.points, p.line, this.dom);
    this.now = this.copy(this.home); this.stand = 0.8; this.axis = this.dom; this.labels = null; this.draw();
  }

  // nothing to show yet: the line stays, so the heron has somewhere to stand
  blank() { if (!this.p) return; this.token++; this.p = { ...this.p, xlabel: "", ylabel: "", groups: this.p.groups && ["", ""] }; this.now.dots = []; this.axis = null; this.draw(); }

  domain(pts) {
    if (this.p.binary) return { y: [-0.16, 1.16], x: this.diff ? [-0.5, 1.5] : this.span(pts, 0) };
    const ys = pts.filter(Boolean).map(q => q[1]), xs = pts.filter(Boolean).map(q => q[0]);
    const pad = (a, b) => { const d = (b - a || 1) * 0.07; return [a - d, b + d]; };
    return { y: pad(Math.min(...ys), Math.max(...ys)), x: this.diff ? [-0.5, 1.5] : pad(Math.min(...xs), Math.max(...xs)) };
  }

  span(pts, k) { const v = pts.filter(Boolean).map(q => q[k]), a = Math.min(...v), b = Math.max(...v), d = (b - a || 1) * 0.07; return [a - d, b + d]; }

  // data -> 0..1 on both axes
  place(pts, line, dom, merged) {
    const nx = v => (v - dom.x[0]) / (dom.x[1] - dom.x[0]), ny = v => (v - dom.y[0]) / (dom.y[1] - dom.y[0]);
    const first = new Map(), count = new Map();
    if (merged) pts.forEach((q, i) => { if (!q) return; const k = q.join(); if (!first.has(k)) first.set(k, i); count.set(k, (count.get(k) || 0) + 1); });
    const dots = pts.map((q, i) => {
      if (!q) return null;
      const j = merged ? first.get(q.join()) : i, n = merged ? count.get(q.join()) : 1;
      return { x: nx(q[0] + (this.diff ? this.wobble[j] : 0)), y: ny(q[1] + (this.p.binary && (q[1] === 0 || q[1] === 1) ? this.shake[j] : 0)), a: 1, r: n > 1 ? 3.6 + 1.5 * Math.sqrt(n) : 3.6, hue: null };
    });
    let bars = null;
    if (line && line[0] !== null) bars = this.diff
      ? [[nx(-0.27), ny(line[0]), nx(0.27), ny(line[0])], line[1] === null ? null : [nx(0.73), ny(line[1]), nx(1.27), ny(line[1])]]
      : [[0, ny(line[1] + line[0] * dom.x[0]), 1, ny(line[1] + line[0] * dom.x[1])]];
    return { dots, bars };
  }

  copy(s) { return { dots: s.dots.map(d => d && { ...d }), bars: s.bars && s.bars.map(b => b && b.slice()) }; }

  fit(keep) {   // the trend or the two averages, using only some dots
    const P = this.p.points.filter((q, i) => keep(i));
    if (this.diff) return [0, 1].map(k => { const v = P.filter(q => q[0] === k); return v.length ? v.reduce((s, q) => s + q[1], 0) / v.length : null; });
    const n = P.length, mx = P.reduce((s, q) => s + q[0], 0) / n, my = P.reduce((s, q) => s + q[1], 0) / n;
    const b = P.reduce((s, q) => s + (q[0] - mx) * (q[1] - my), 0) / (P.reduce((s, q) => s + (q[0] - mx) ** 2, 0) || 1);
    return [b, my - b * mx];
  }

  go(target, ms, even) {
    const from = this.copy(this.now), me = this.token;
    if (CALM) ms = 0;
    if (target.bars && from.bars) {        // one line can become two, and two can become one again
      from.bars = target.bars.map((_, i) => from.bars[i] || from.bars[from.bars.length - 1]);
    }
    return new Promise(done => {
      const t0 = performance.now();
      const step = t => {
        if (me !== this.token) return done(false);
        const k = ms ? Math.max(0, Math.min(1, (t - t0) / ms)) : 1,   // a frame can be stamped earlier than t0
          e = even ? k : k < .5 ? 4 * k ** 3 : 1 - (-2 * k + 2) ** 3 / 2;
        const mix = (a, b) => a + (b - a) * e;
        this.now.dots = from.dots.map((a, i) => {
          const b = target.dots[i] || { ...a, a: 0.06 };
          return { x: mix(a.x, b.x), y: mix(a.y, b.y), a: mix(a.a, b.a), r: mix(a.r, b.r), hue: b.hue ?? a.hue };
        });
        if (target.bars && from.bars) this.now.bars = from.bars.map((a, i) => {
          const b = target.bars[i]; return a && b ? a.map((v, j) => mix(v, b[j])) : k < 1 ? a : b;
        });
        this.draw();
        k < 1 ? requestAnimationFrame(step) : done(true);
      };
      requestAnimationFrame(step);
    });
  }

  // Where the line is right now, in pixels: the spot the heron stands on.
  perch() {
    const b = (this.now.bars || []).filter(Boolean); if (!b.length || !this.box) return null;
    const { X, Y } = this.box, one = this.diff ? b[b.length - 1] : b.find(q => q[2] >= this.stand) || b[0];
    let k = this.diff ? 0.8 : Math.max(0, Math.min(1, (this.stand - one[0]) / ((one[2] - one[0]) || 1)));
    const rise = one[3] - one[1];          // a line that runs off the chart: stand where it is still on it
    for (const edge of [0.78, 0.04]) if (!this.diff && rise && (edge > .5 ? one[1] + rise * k > edge : one[1] + rise * k < edge)) k = Math.max(0.06, Math.min(0.94, (edge - one[1]) / rise));
    const y = Math.max(0, Math.min(1, one[1] + rise * k));
    return { x: X(one[0] + (one[2] - one[0]) * k), y: Y(y), angle: Math.atan2(Y(one[3]) - Y(one[1]), X(one[2]) - X(one[0])) * 180 / Math.PI };
  }
  floor() { return this.box ? this.box.Y(0) : 0; }

  // The load-bearing rows leave, most helpful first, and the line follows.
  async topple(d, step) {
    const gone = new Set(), ms = Math.max(70, 3600 / d.frames.length); this.labels = null;
    for (const f of d.frames) {
      f.dots.forEach(i => gone.add(i));
      const t = this.place(this.p.points, f.line, this.dom);
      t.dots.forEach((q, i) => { if (q && gone.has(i)) { q.a = 0; q.y += 0.14; } });
      step(f);
      if (!await this.go(t, ms, true)) return false;
    }
    return true;
  }

  async reset(ms = 450) {
    this.token++; this.labels = null; this.axis = this.dom;
    this.now.dots.forEach(d => { d.hue = null; });
    return this.go(this.home, ms);
  }

  tint(tags) { if (tags) this.now.dots.forEach((d, i) => { d.hue = tags[i] == null ? null : HUES[tags[i] % HUES.length]; }); this.draw(); }

  async play(f, say) {
    const fr = f.frame; if (!fr) return true;
    const wait = ms => new Promise(r => setTimeout(r, CALM ? 0 : ms)), me = this.token;
    if (fr.tags && fr.names) { this.labels = fr.names; this.tint(fr.tags); await wait(700); }
    if (me !== this.token) return false;
    if (f.verdict === "cannot_tell") { await wait(900); return me === this.token; }
    if (f.sweep && fr.tags && f.sweep.length <= 12) {
      const only = f.sweep_kind === "inside_each";
      const rows = [...f.sweep].sort((a, b) => b.holds - a.holds || a.p - b.p);
      for (const s of rows) {
        const k = fr.names.indexOf(s.level), t = this.place(this.p.points, this.fit(i => (fr.tags[i] === k) === only), this.dom);
        t.dots.forEach((d, i) => { d.hue = HUES[fr.tags[i] % HUES.length]; if ((fr.tags[i] === k) !== only) d.a = 0.06; });
        say(only ? `Only ${s.level}: ${s.holds ? "no clear difference" : "a real difference"}` : `Without ${s.level}: ${s.holds ? "it still holds" : "it is gone"}`);
        if (!await this.go(t, 420)) return false;
        await wait(s.holds ? 260 : 700);
        if (me !== this.token) return false;
      }
      return true;
    }
    if (fr.rescaled) this.axis = null;
    const t = this.place(fr.points, fr.line, fr.rescaled ? this.domain(fr.points) : this.dom, fr.merged);
    t.dots.forEach((d, i) => { if (d && fr.tags && fr.tags[i] != null) d.hue = HUES[fr.tags[i] % HUES.length]; });
    if (fr.pieces) {
      const nx = v => (v - this.dom.x[0]) / (this.dom.x[1] - this.dom.x[0]), ny = v => (v - this.dom.y[0]) / (this.dom.y[1] - this.dom.y[0]);
      t.bars = [...fr.pieces].sort((a, b) => a[0] - b[0]).map(q => [nx(q[0]), ny(q[1]), nx(q[2]), ny(q[3])]);
    }
    return this.go(t, 1500);
  }

  draw() {
    if (!this.p) return;
    const c = this.c, g = this.g, W = c.clientWidth, H = c.clientHeight, dpr = devicePixelRatio || 1;
    if (!W) return;
    if (c.width !== Math.round(W * dpr)) { c.width = Math.round(W * dpr); c.height = Math.round(H * dpr); }
    g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H);
    const L = 58, B = 52, T = 34, R = 10, w = W - L - R, h = H - T - B;
    const X = v => L + v * w, Y = v => T + (1 - v) * h;
    this.box = { X, Y };
    g.font = "15px Atkinson, Verdana, sans-serif"; g.lineWidth = 1;
    const ticks = ([a, b], n) => { const s = (b - a) / n, m = 10 ** Math.floor(Math.log10(s)), q = [1, 2, 5, 10].find(k => k * m >= s) * m, o = []; for (let v = Math.ceil(a / q) * q; v <= b; v += q) o.push(+v.toPrecision(10)); return o; };
    const short = v => v.toLocaleString("en-GB", { notation: "compact", maximumSignificantDigits: 3 });
    const plain = v => Math.abs(v) >= 100000 ? short(v) : v.toLocaleString("en-GB", { useGrouping: Math.abs(v) >= 10000 || !Number.isInteger(v) });
    const tall = v => this.p.binary ? Math.round(v * 100) + "%" : Math.abs(v) >= 100000 ? short(v) : v.toLocaleString("en-GB");
    if (this.axis) {
      g.textAlign = "right"; g.textBaseline = "middle";
      for (const v of ticks(this.axis.y, 5)) { if (this.p.binary && (v < 0 || v > 1)) continue; const y = Y((v - this.axis.y[0]) / (this.axis.y[1] - this.axis.y[0])); g.strokeStyle = RULE; g.beginPath(); g.moveTo(L, y); g.lineTo(W - R, y); g.stroke(); g.fillStyle = GRAPHITE; g.fillText(tall(v), L - 9, y); }
      if (!this.diff) { g.textAlign = "center"; g.textBaseline = "top"; for (const v of ticks(this.axis.x, 7)) { g.fillStyle = GRAPHITE; g.fillText(plain(v), X((v - this.axis.x[0]) / (this.axis.x[1] - this.axis.x[0])), H - B + 9); } }
    }
    g.fillStyle = GRAPHITE; g.textAlign = "left"; g.textBaseline = "top"; g.fillText(words(this.p.ylabel), 0, 0);
    g.textAlign = this.diff ? "center" : "right";
    if (this.diff) { g.fillStyle = INK; this.p.groups.forEach((s, k) => g.fillText(words(s), X((k + 0.5) / 2), H - B + 12)); }
    else g.fillText(words(this.p.xlabel), W - R, H - 18);
    g.save(); g.beginPath(); g.rect(L - 6, T - 8, w + 14, h + 16); g.clip();
    for (const d of this.now.dots) { if (!d) continue; g.globalAlpha = d.a * (d.hue ? 0.72 : 0.5); g.fillStyle = d.hue || INK; g.beginPath(); g.arc(X(d.x), Y(d.y), d.r, 0, 7); g.fill(); }
    g.globalAlpha = 1; g.strokeStyle = INK; g.lineWidth = 4; g.lineCap = "round";
    for (const b of this.now.bars || []) { if (!b) continue; g.beginPath(); g.moveTo(X(b[0]), Y(b[1])); g.lineTo(X(b[2]), Y(b[3])); g.stroke(); }
    g.restore();
    if (this.onDraw) this.onDraw(this.perch());
  }
}
