import type { Series, WorkedOut } from "./entry";
import { pretty, type Panel } from "./figure";

/** Drawing by hand: lines that waver a little, put down one after another, so a chart can be watched while it is drawn. */
export interface Ink { line: string; text: string; faint: string; series: string[]; paper?: string }
interface Op { cost: number; draw: (g: CanvasRenderingContext2D, k: number) => { x: number; y: number } }
type P = [number, number];
/** Chalk on slate. */
export const CHALK: Ink = { line: "#cfc3a8", text: "#fff2d6", faint: "#cfc3a82e", series: ["#cf8a26", "#4a8fe0", "#b0508a", "#3aa873", "#9a86f0"] };

const noise = (n: number) => { const s = Math.sin(n * 127.1 + 3.7) * 43758.5453; return s - Math.floor(s) - 0.5; };

export class Pen {
  private ops: Op[] = [];
  private seed = 1;
  constructor(private g: CanvasRenderingContext2D, public font: string, private shake = 1) {}
  /** A stroke through these points. gap: how much quicker (below 1) or slower it is drawn than its length asks for. */
  stroke(pts: P[], color: string, width: number, pace = 1) {
    const out: P[] = [], s = (this.seed += 17);
    for (let i = 0; i < pts.length - 1; i++) {
      const [ax, ay] = pts[i], [bx, by] = pts[i + 1], len = Math.hypot(bx - ax, by - ay), n = Math.max(1, Math.round(len / 26)), nx = -(by - ay) / (len || 1), ny = (bx - ax) / (len || 1);
      for (let k = i ? 1 : 0; k <= n; k++) { const w = noise(s + i * 31 + k) * 2.1 * this.shake * (k === 0 || k === n ? 0.5 : 1); out.push([ax + ((bx - ax) * k) / n + nx * w, ay + ((by - ay) * k) / n + ny * w]); }
    }
    const at = [0]; for (let i = 1; i < out.length; i++) at.push(at[i - 1] + Math.hypot(out[i][0] - out[i - 1][0], out[i][1] - out[i - 1][1]));
    const total = at[at.length - 1];
    this.ops.push({ cost: total * pace + 14, draw: (g, k) => {
      g.strokeStyle = color; g.lineWidth = width; g.lineCap = g.lineJoin = "round"; g.beginPath(); g.moveTo(out[0][0], out[0][1]);
      let [x, y] = out[0]; const to = total * k;
      for (let i = 1; i < out.length; i++) {
        if (at[i] <= to) [x, y] = out[i]; else { const f = (to - at[i - 1]) / (at[i] - at[i - 1] || 1); x = out[i - 1][0] + (out[i][0] - out[i - 1][0]) * f; y = out[i - 1][1] + (out[i][1] - out[i - 1][1]) * f; }
        g.lineTo(x, y); if (at[i] > to) break;
      }
      g.stroke(); return { x, y };
    } });
  }
  ring(x: number, y: number, r: number, color: string, width: number, fill?: string) {
    this.ops.push({ cost: r * 5, draw: (g, k) => { g.beginPath(); g.arc(x, y, r, -1.4, -1.4 + 6.5 * k); if (fill && k === 1) { g.fillStyle = fill; g.fill(); } g.strokeStyle = color; g.lineWidth = width; g.stroke(); return { x: x + r, y }; } });
  }
  width(s: string, size: number, weight = 500) { this.g.font = `${weight} ${size}px ${this.font}`; return this.g.measureText(s).width; }
  text(s: string, x: number, y: number, size: number, color: string, align: "left" | "center" | "right" = "left", weight = 500) {
    const w = this.width(s, size, weight), left = align === "left" ? x : align === "center" ? x - w / 2 : x - w;
    this.ops.push({ cost: w * 0.7 + 10, draw: (g, k) => {
      g.save(); if (k < 1) { g.beginPath(); g.rect(left - 4, y - size * 1.2, w * k + 4, size * 1.7); g.clip(); }
      g.font = `${weight} ${size}px ${this.font}`; g.textAlign = "left"; g.textBaseline = "alphabetic"; g.fillStyle = color; g.fillText(s, left, y); g.restore();
      return { x: left + w * k, y: y - size * 0.3 + Math.sin(k * w * 0.4) * size * 0.2 };
    } });
  }
  /** Breaks text over lines that fit; the last one is cut short if there is more. */
  wrap(s: string, size: number, wide: number, most: number, weight = 500): string[] {
    const out: string[] = [];
    for (const part of s.split("\n")) { let line = ""; for (const w of part.split(/\s+/)) { const next = line ? `${line} ${w}` : w; if (line && this.width(next, size, weight) > wide) { out.push(line); line = w; } else line = next; } if (line) out.push(line); }
    const cut = (l: string, more: boolean) => { let t = l; while (t.length > 1 && this.width(more ? `${t}…` : t, size, weight) > wide) { t = t.slice(0, -1).trimEnd(); more = true; } return more ? `${t}…` : t; };
    return out.slice(0, most).map((l, i) => cut(l, i === most - 1 && out.length > most));
  }
  get length() { return this.ops.reduce((a, o) => a + o.cost, 0); }
  /** Draws the first part of it, 0 to 1, and says where the tip of the pen is. */
  draw(g: CanvasRenderingContext2D, t: number) {
    let left = this.length * t, tip = { x: 0, y: 0 };
    for (const o of this.ops) { if (left <= 0) break; tip = o.draw(g, Math.min(1, left / o.cost)); left -= o.cost; }
    return tip;
  }
}

const step = (span: number, n: number) => { const raw = span / n, p = 10 ** Math.floor(Math.log10(raw)), m = raw / p; return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 2.5 ? 2.5 : m <= 5 ? 5 : 10) * p; };

/** One panel: axes first, then the names under it, then the marks with their values. Bars start at zero unless they were stored with their own base. */
export function sketchPanel(pen: Pen, p: Panel, box: { x: number; y: number; w: number; h: number }, ink: Ink, size: number, thick = 1) {
  const bars = p.traces.filter((t) => t.type === "bar"), cats = [...new Set(p.traces.flatMap((t) => t.x))], based = p.traces.some((t) => t.base), several = p.traces.length > 1;
  const ys = p.traces.flatMap((t) => t.y.flatMap((v, i) => (Number.isFinite(v) ? (t.base ? [t.base[i], t.base[i] + v] : [v]) : [])));
  let lo = Math.min(...ys), hi = Math.max(...ys);
  if (based && p.range) [lo, hi] = p.range; else if (bars.length && !based) { lo = Math.min(0, lo); hi = Math.max(0, hi); }
  if (hi === lo) { hi += Math.abs(hi) * 0.1 || 1; if (!bars.length) lo -= Math.abs(lo) * 0.1 || 1; }
  const tick = step(hi - lo, 4); lo = Math.floor(lo / tick + 1e-9) * tick; hi = Math.ceil(hi / tick - 1e-9) * tick;
  const ticks: number[] = []; for (let v = lo; v <= hi + tick * 0.01; v += tick) ticks.push(Math.abs(v) < tick * 1e-6 ? 0 : v);

  let top = box.y;
  if (p.caption) for (const l of pen.wrap(p.caption, size * 1.05, box.w, 2)) { pen.text(l, box.x, top + size, size * 1.05, ink.text); top += size * 1.2; }
  if (several) { let x = box.x; for (const [i, t] of p.traces.entries()) { const c = ink.series[i % ink.series.length], w = pen.width(t.name, size * 0.95); if (x + w + size * 2 > box.x + box.w) { x = box.x; top += size * 1.2; } pen.stroke([[x, top + size * 0.65], [x + size, top + size * 0.65]], c, 5 * thick); pen.text(t.name, x + size * 1.35, top + size, size * 0.95, ink.text); x += w + size * 2.6; } top += size * 1.3; }
  const left = box.x + Math.max(...ticks.map((v) => pen.width(pretty(v), size * 0.88))) + size * 0.7, right = box.x + box.w, wide = (right - left) / cats.length;
  const names = cats.map((c) => pen.wrap(c, size * 0.92, wide * 0.94, 3)), rows = Math.max(...names.map((n) => n.length));
  const foot = box.y + box.h - rows * size * 1.05 - size * 0.4, head = top + size * 1.7, at = (v: number) => foot - ((v - lo) / (hi - lo)) * (foot - head);

  pen.stroke([[left, head - size * 0.4], [left, foot], [right, foot]], ink.line, 3 * thick, 0.7);
  for (const v of ticks) { if (v !== lo) pen.stroke([[left + 4, at(v)], [right, at(v)]], ink.faint, 1.4 * thick, 0.14); pen.text(pretty(v), left - size * 0.45, at(v) + size * 0.3, size * 0.88, ink.text, "right"); }
  names.forEach((n, i) => n.forEach((l, k) => pen.text(l, left + wide * (i + 0.5), foot + size * (1.1 + k * 1.05), size * 0.92, ink.text, "center")));

  const slot = Math.min(wide * 0.74, size * 7 * Math.max(1, bars.length)) / Math.max(1, bars.length);
  let b = 0;
  p.traces.forEach((t, n) => {
    const color = ink.series[n % ink.series.length], label = (i: number) => t.text?.[i] || pretty(t.y[i]);
    if (t.type === "bar") {
      const nth = b++;
      t.x.forEach((c, i) => {
        if (!Number.isFinite(t.y[i])) return;
        const w = slot * 0.84, x = left + wide * (cats.indexOf(c) + 0.5) + (nth - bars.length / 2 + 0.5) * slot - w / 2, from = at(t.base ? t.base[i] : Math.max(lo, Math.min(0, hi))), to = at(t.base ? t.base[i] + t.y[i] : t.y[i]), y0 = Math.min(from, to), h = Math.abs(to - from);
        pen.stroke([[x, from], [x, to], [x + w, to], [x + w, from]], color, 4 * thick);
        const lines: P[] = []; for (let d = size * 0.55, k = 0; d < w + h; d += size * 0.55, k++) { const a: P = [x + Math.max(0, d - h), y0 + Math.min(h, d)], z: P = [x + Math.min(w, d), y0 + Math.max(0, d - w)]; lines.push(...(k % 2 ? [z, a] : [a, z])); } // shaded in one go, back and forth
        if (lines.length > 1) pen.stroke(lines, color, 2.4 * thick, 0.16);
        const below = to > from && !t.base, said = pen.wrap(label(i), size, Math.max(slot, wide / Math.max(1, bars.length)) * 0.98, 2, 600);
        said.forEach((l, k) => pen.text(l, x + w / 2, below ? to + size * (1.05 + k) : y0 - size * (0.4 + (said.length - 1 - k)), size, ink.text, "center", 600));
      });
    } else {
      const pts = t.x.map((c, i): [P, number] => [[left + wide * (cats.indexOf(c) + 0.5), at(t.y[i])], i]).filter(([q]) => Number.isFinite(q[1]));
      if (t.mode.includes("lines") && pts.length > 1) pen.stroke(pts.map(([q]) => q), color, 4 * thick);
      for (const [q, i] of pts) { pen.ring(q[0], q[1], size * 0.3, color, 3 * thick, color); if (t.mode.includes("text") || !several) pen.text(label(i), q[0], q[1] - size * 0.7, size, ink.text, "center", 600); }
    }
  });
}

/** Side by side when there is room, or else one under the other; more categories get more of the width. */
export function sketchFigure(pen: Pen, panels: Panel[], box: { x: number; y: number; w: number; h: number }, ink: Ink, size: number, thick = 1) {
  const gap = size * 2.4, column = box.w < size * 26 && panels.length > 1, share = panels.map((p) => Math.max(2, new Set(p.traces.flatMap((t) => t.x)).size)), all = share.reduce((a, b) => a + b, 0);
  let at = 0;
  panels.forEach((p, i) => {
    if (column) { const h = (box.h - gap * (panels.length - 1)) / panels.length; sketchPanel(pen, p, { x: box.x, y: box.y + i * (h + gap), w: box.w, h }, ink, size, thick); return; }
    const w = ((box.w - gap * (panels.length - 1)) * share[i]) / all; sketchPanel(pen, p, { x: box.x + at, y: box.y, w, h: box.h }, ink, size, thick); at += w + gap;
  });
}

const named = (label?: string, unit?: string) => [label, unit && `(${unit})`].filter(Boolean).join(" ");
/** Data over a measured axis: filled dots are measured, rings are computed, a broken line is only projected. The thin line is the best straight fit. */
export function sketchSeries(pen: Pen, all: { s: Series; fit: NonNullable<WorkedOut["fits"]>[number] }[], box: { x: number; y: number; w: number; h: number }, ink: Ink, size: number) {
  const xs = all.flatMap((a) => a.s.x), ys = all.flatMap((a) => a.s.y), span = (v: number[], n: number) => { let lo = Math.min(...v), hi = Math.max(...v); if (hi === lo) { lo -= Math.abs(lo) * 0.1 || 1; hi += Math.abs(hi) * 0.1 || 1; } if (lo > 0 && lo < hi * 0.35) lo = 0; const t = step(hi - lo, n); return { lo: Math.floor(lo / t + 1e-9) * t, hi: Math.ceil(hi / t - 1e-9) * t, t }; };
  const X = span(xs, 5), Y = span(ys, 4), marks = (a: { lo: number; hi: number; t: number }) => { const o: number[] = []; for (let v = a.lo; v <= a.hi + a.t * 0.01; v += a.t) o.push(Math.abs(v) < a.t * 1e-6 ? 0 : Number(v.toPrecision(12))); return o; };
  let top = box.y; const first = all[0].s, up = named(first.y_label || (all.length === 1 ? first.name : ""), first.y_unit);
  if (up) for (const l of pen.wrap(up, size, box.w, 2)) { pen.text(l, box.x, top + size, size, ink.text); top += size * 1.15; }
  if (all.length > 1) { let x = box.x; all.forEach(({ s }, i) => { const w = pen.width(s.name, size * 0.95); if (x > box.x && x + w + size * 2 > box.x + box.w) { x = box.x; top += size * 1.2; } pen.stroke([[x, top + size * 0.7], [x + size, top + size * 0.7]], ink.series[i % ink.series.length], 5); pen.text(s.name, x + size * 1.35, top + size, size * 0.95, ink.text); x += w + size * 2.6; }); top += size * 1.3; }
  const left = box.x + Math.max(...marks(Y).map((v) => pen.width(pretty(v), size * 0.88))) + size * 0.7, right = box.x + box.w - size, under = named(first.x_label, first.x_unit), foot = box.y + box.h - size * (under ? 2.7 : 1.5), head = top + size * 0.9;
  const px = (v: number) => left + ((v - X.lo) / (X.hi - X.lo)) * (right - left), py = (v: number) => foot - ((v - Y.lo) / (Y.hi - Y.lo)) * (foot - head);
  pen.stroke([[left, head - size * 0.4], [left, foot], [right, foot]], ink.line, 3, 0.7);
  for (const v of marks(Y)) { if (v !== Y.lo) pen.stroke([[left + 4, py(v)], [right, py(v)]], ink.faint, 1.4, 0.14); pen.text(pretty(v), left - size * 0.45, py(v) + size * 0.3, size * 0.88, ink.text, "right"); }
  for (const v of marks(X)) { pen.stroke([[px(v), foot], [px(v), foot + size * 0.25]], ink.line, 2); pen.text(pretty(v), px(v), foot + size * 1.15, size * 0.88, ink.text, "center"); }
  if (under) pen.text(under, (left + right) / 2, foot + size * 2.3, size, ink.text, "center");
  all.forEach(({ s, fit }, i) => {
    const color = ink.series[i % ink.series.length], pts = s.x.map((x, k): P => [px(x), py(s.y[k])]).sort((a, b) => a[0] - b[0]);
    if (fit) { const lo = Math.min(...s.x), hi = Math.max(...s.x), y = (x: number) => fit.start + fit.slope * x; pen.stroke([[px(lo), py(y(lo))], [px(hi), py(y(hi))]], `${color}99`, 2); }
    if (s.kind === "projected") for (let k = 1; k < pts.length; k++) { const [a, b] = [pts[k - 1], pts[k]], n = Math.max(1, Math.round(Math.hypot(b[0] - a[0], b[1] - a[1]) / 22)); for (let d = 0; d < n; d++) pen.stroke([d / n, (d + 0.55) / n].map((q): P => [a[0] + (b[0] - a[0]) * q, a[1] + (b[1] - a[1]) * q]), color, 3); }
    else if (!fit && pts.length > 1) pen.stroke(pts, color, 3.4);
    for (const q of pts) pen.ring(q[0], q[1], size * 0.26, color, 3, s.kind === "computed" || s.kind === "projected" ? undefined : color);
  });
}
