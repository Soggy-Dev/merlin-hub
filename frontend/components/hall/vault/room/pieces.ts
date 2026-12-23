import { dayName, GONE, money, monthName, percent, price, type Holding, type Money, type Performance, type Stocks, type Trend } from "../api";
import { waitsFor } from "../Money";
import { ticks } from "../Plot";

/** What hangs on the wall, where, and every word and figure on it. Nothing here draws in 3D or asks for anything, so a test can read the wall and compare it with the flat page. */
export interface Wall { money: Money | null; stocks: Stocks | null; line: Performance | null; trends: Record<string, Trend | null>; covered: boolean; why?: { money: string; stocks: string } }
/** `s` runs along the wall from its middle to the right, `y` up from the floor: the lower left corner, in metres. */
export interface Piece { id: string; kind: Kind; name: string; s: number; y: number; w: number; h: number; symbol?: string; more?: number }
export type Kind = "portfolio" | "plaque" | "movers" | "worth" | "flow" | "balances" | "bills" | "subs" | "holdings" | "gains" | "alerts";

export const INK = { text: "#f6e7c4", soft: "#c9bb98", gold: "#ffd27a", up: "#3cc495", down: "#f0785f", in: "#3f8fe0", out: "#d08a1e", silver: "#c3ccd8" };
const MOST = 10, HALF = 2.6, SIDE = 2.98, WIDE = 2.24, TOP = 4.9, GAP = 0.08;

export const dealt = (d: Wall) => (d.stocks?.rows ?? []).filter((r, i, all) => ["stock", "fund"].includes(r.kind) && r.symbol && all.findIndex((x) => x.symbol === r.symbol) === i);
export function layout(d: Wall): Piece[] {
  const out: Piece[] = [], column = (s: number, its: [Kind, string, number][]) => { const room = TOP - 0.75 - GAP * (its.length - 1), all = its.reduce((n, [, , h]) => n + h, 0); let y = TOP; for (const [kind, name, part] of its) { const h = (part / all) * room; y -= h; out.push({ id: kind, kind, name, s, y, w: WIDE, h }); y -= GAP; } };
  const held = dealt(d), shown = held.slice(0, held.length > MOST ? MOST - 1 : MOST), n = shown.length + (held.length > MOST ? 1 : 0);
  out.push({ id: "movers", kind: "movers", name: "Today’s movers", s: -HALF, y: 5.28, w: HALF * 2, h: 0.34 });
  out.push({ id: "portfolio", kind: "portfolio", name: "Portfolio", s: -HALF, y: n ? 2.95 : 1.5, w: HALF * 2, h: n ? 2.2 : 3.65 });
  if (n) {
    const rows = n > 5 ? 2 : 1, each = Math.ceil(n / rows), high = (1.37 - GAP * (rows - 1)) / rows;
    for (let i = 0; i < n; i++) { const row = Math.floor(i / each), here = row === rows - 1 ? n - each * (rows - 1) : each, w = Math.min(1.7, (HALF * 2 - GAP * (each - 1)) / each), all = here * w + GAP * (here - 1), r = shown[i]; out.push({ id: r ? `stock:${r.symbol}` : "more", kind: "plaque", name: r ? r.symbol : `${held.length - shown.length} more`, symbol: r?.symbol, more: r ? undefined : held.length - shown.length, s: -all / 2 + (i - row * each) * (w + GAP), y: 2.87 - (row + 1) * high - row * GAP, w, h: high }); }
  }
  column(-SIDE - WIDE, [["worth", "Net worth", 0.86], ["flow", "Money in and spending", 1.15], ["balances", "Balances", 0.9], ["bills", "Bills in the next 30 days", 0.66], ["subs", "Subscriptions", 0.36]]);
  column(SIDE, [["holdings", "What you hold", 2.2], ["gains", "Gains and losses", 0.84], ["alerts", "Alerts", 0.78]]);
  return out;
}

/* ---------- charts: one place decides where a value stands, for the marks and for the words beside them ---------- */
export interface Plot { left: number; right: number; top: number; foot: number; lo: number; hi: number; ticks: number[]; X: (i: number) => number; Y: (v: number) => number }
const plot = (n: number, t: number[], left: number, right: number, top: number, foot: number): Plot => { const lo = t[0], hi = t[t.length - 1]; return { left, right, top, foot, lo, hi, ticks: t, X: (i) => left + (n > 1 ? (i / (n - 1)) * (right - left) : 0), Y: (v) => foot - ((v - lo) / (hi - lo || 1)) * (foot - top) }; };
const known = (y: (number | null)[]) => y.filter((v): v is number => v != null && Number.isFinite(v));
export function linePlot(p: Piece, d: Wall): Plot | null {
  const l = d.line; if (!l || l.missing || known(l.line).length < 2) return null;
  const all = [...known(l.line), ...known(l.index ?? [])]; return plot(l.days.length, ticks(Math.min(0, ...all), Math.max(0, ...all), 4), 0.52, p.w - 0.16, 0.93, p.h - 0.28);
}
export function worthPlot(p: Piece, d: Wall): Plot | null { const y = d.money?.by_day.map((x) => x.net) ?? []; return y.length < 2 ? null : plot(y.length, [Math.min(...y), Math.max(...y) + (Math.min(...y) === Math.max(...y) ? 1 : 0)], 0.12, p.w - 0.12, 0.42, p.h - 0.17); }
export const monthsOf = (d: Wall) => (d.money?.months ?? []).slice(-13);
export function flowPlot(p: Piece, d: Wall): (Plot & { wide: number }) | null {
  const m = monthsOf(d); if (!m.length) return null;
  const t = ticks(0, Math.max(1, ...m.flatMap((x) => [x.money_in, x.net_spent])), 3), left = 0.42, right = p.w - 0.1, wide = (right - left) / m.length;
  return { ...plot(m.length, t, left, right, 0.47, p.h - 0.17), X: (i) => left + wide * (i + 0.5), wide };
}
export function trendPlot(p: Piece, d: Wall): Plot | null { const t = p.symbol ? d.trends[p.symbol] : null; if (!t || t.missing || known(t.price).length < 2) return null; const y = known(t.price), low = p.h > 1; return plot(t.price.length, [Math.min(...y), Math.max(...y) * (Math.min(...y) === Math.max(...y) ? 1.01 : 1)], 0.09, p.w - 0.09, low ? 0.56 : 0.36, p.h - (low ? 0.24 : 0.175)); }

/** Panes whose areas are the shares: rows of glass, each as near to square as it can be. */
export function squarify(areas: number[], x: number, y: number, w: number, h: number) {
  const out: { x: number; y: number; w: number; h: number }[] = [], sum = areas.reduce((a, b) => a + b, 0) || 1, a = areas.map((v) => (v / sum) * w * h); let i = 0;
  const worst = (row: number[], side: number) => { const s = row.reduce((p, q) => p + q, 0), t = s / side; return Math.max(...row.map((v) => Math.max((v / t) / t, t / (v / t)))); };
  while (i < a.length) {
    const side = Math.min(w, h); let n = 1; while (i + n < a.length && worst(a.slice(i, i + n + 1), side) <= worst(a.slice(i, i + n), side)) n++;
    const row = a.slice(i, i + n), thick = row.reduce((p, q) => p + q, 0) / side; let at = 0;
    for (const v of row) { const long = v / thick; out.push(w >= h ? { x, y: y + at, w: thick, h: long } : { x: x + at, y, w: long, h: thick }); at += long; }
    if (w >= h) { x += thick; w -= thick; } else { y += thick; h -= thick; } i += n;
  }
  return out;
}
export interface Pane { x: number; y: number; w: number; h: number; name: string; share: number | null; /** Since it was bought, in percent; null when what it cost is not provided. */ gain: number | null; cash: boolean; of: Holding[] }
export const GLASS = { x: 0.1, y: 0.3, foot: 0.34 }, FULL = 50; // the colours are full at a gain or loss of this many percent, whatever is held
export function panes(p: Piece, d: Wall): Pane[] {
  const all = (d.stocks?.rows ?? []).filter((r) => (r.value ?? 0) > 0).sort((a, b) => b.value! - a.value!), w = p.w - 2 * GLASS.x, h = p.h - GLASS.y - GLASS.foot;
  for (let single = all.length; single >= 1; single--) {
    const rest = all.slice(single), group = [...all.slice(0, single).map((r) => [r]), ...(rest.length ? [rest] : [])], worth = (g: Holding[]) => g.reduce((n, r) => n + r.value!, 0);
    const order = group.map((g, i) => ({ g, i })).sort((a, b) => worth(b.g) - worth(a.g)), at = squarify(order.map((o) => worth(o.g)), GLASS.x, GLASS.y, w, h);
    if (single > 1 && order.some((o, i) => o.g.length === 1 && (at[i].w < 0.52 || at[i].h < 0.3))) continue; // too small to be read: it goes into the others
    if (single > 1 && rest.length && order.some((o, i) => o.g === rest && (at[i].w < 0.52 || at[i].h < 0.3)) && worth([all[single - 1]]) < 0.08 * worth(all)) continue; // and the others need room for their own words
    return order.map(({ g }, i) => { const lone = g.length === 1 ? g[0] : null, sure = g.filter((r) => r.cost != null && r.gain != null), cost = sure.reduce((n, r) => n + r.cost!, 0), shares = g.every((r) => r.share != null) ? g.reduce((n, r) => n + r.share!, 0) : null; return { ...at[i], of: g, name: lone ? lone.symbol && lone.kind !== "cash" ? lone.symbol : lone.name : `${g.length} others`, share: shares, cash: g.every((r) => r.kind === "cash"), gain: lone ? lone.gain_percent : cost ? (sure.reduce((n, r) => n + r.gain!, 0) / cost) * 100 : null }; });
  }
  return [];
}
const mix = (a: number[], b: number[], k: number) => a.map((v, i) => Math.round(v + (b[i] - v) * k));
/** Grey in the middle, green upwards and red downwards; the same percentage always has the same colour. */
export const tint = (gain: number | null) => (gain == null ? [86, 92, 102] : mix([92, 94, 96], gain < 0 ? [213, 83, 60] : [31, 157, 116], Math.min(1, Math.abs(gain) / FULL) ** 0.6));
/** The largest moves first. While the banner runs, `was` keeps every stock where it already is, so a new price never makes it jump. Without a price for today: the last ones known. */
export function movers(d: Wall, was: string[] = []) {
  const all = dealt(d), now = all.filter((r) => r.today_percent != null), its = (now.length ? now : all.filter((r) => r.price != null)).sort((a, b) => Math.abs(b.today_percent ?? 0) - Math.abs(a.today_percent ?? 0)), at = (r: Holding) => { const i = was.indexOf(r.symbol); return i < 0 ? was.length : i; };
  return its.sort((a, b) => at(a) - at(b));
}
/** Where the banner stands: one loop of it is `long` metres, `at` is what its left edge shows. `goal` is where the keyboard wants it. */
export interface Belt { long: number; at: number; goal: number | null; spots: { symbol: string; from: number; to: number }[] }
export const BELT: Belt = { long: 1, at: 0, goal: null, spots: [] };
const round = (v: number, n: number) => ((v % n) + n) % n;

/* ---------- lettering ---------- */
type G = Pick<CanvasRenderingContext2D, "fillText" | "measureText" | "beginPath" | "moveTo" | "lineTo" | "closePath" | "fill" | "stroke" | "fillRect"> & { font: string; fillStyle: string | CanvasGradient | CanvasPattern; strokeStyle: string | CanvasGradient | CanvasPattern; lineWidth: number; textAlign: CanvasTextAlign };
export interface Fonts { title: string; text: string }
/** Letters cut into the slab: a dark edge under them, then the gold. Measured in metres. The canvas works in hundredths, because letters of less than a unit come out wrong. */
export class Pen {
  constructor(public g: G, public f: Fonts) {}
  font(size: number, title = false, bold = false) { this.g.font = `${title ? 700 : bold ? 600 : 500} ${(size * 100).toFixed(2)}px ${title ? this.f.title : this.f.text}`; }
  wide(t: string, size: number, title = false, bold = false) { this.font(size, title, bold); return this.g.measureText(t).width / 100; }
  put(t: string, x: number, y: number, size: number, how: { color?: string; right?: boolean; mid?: boolean; title?: boolean; bold?: boolean; most?: number } = {}) {
    const { g } = this; let w = this.wide(t, size, how.title, how.bold);
    if (how.most && w > how.most) { size = Math.max(size * 0.84, (size * how.most) / w - 0.0005); w = this.wide(t, size, how.title, how.bold); } // a little smaller, before anything is cut
    if (how.most && w > how.most + 0.002) { while (t.length > 2 && this.wide(`${t}…`, size, how.title, how.bold) > how.most) t = t.slice(0, -1).trimEnd(); t += "…"; w = this.wide(t, size, how.title, how.bold); }
    g.textAlign = how.right ? "right" : how.mid ? "center" : "left"; g.fillStyle = "rgba(0,0,0,0.85)"; g.fillText(t, x * 100 + 0.5, y * 100 + 0.7); g.fillStyle = how.color ?? INK.text; g.fillText(t, x * 100, y * 100); return w;
  }
  rule(x: number, y: number, w: number, color = "rgba(214,190,130,0.22)", thick = 0.006) { this.g.fillStyle = color; this.g.fillRect(x * 100, y * 100, w * 100, thick * 100); }
  /** The longest of these wordings that has room, or nothing: a figure is never cut in the middle. */
  fits(wordings: string[], room: number, size: number, bold = false) { return wordings.find((t) => this.wide(t, size, false, bold) * 0.84 <= room) ?? ""; }
  /** Up or down, never by colour alone. Returns the room it took. */
  arrow(v: number, x: number, y: number, size: number) { if (!v) return 0; const { g } = this, w = size * 0.62, up = v > 0; g.fillStyle = up ? INK.up : INK.down; g.beginPath(); const a = y - (up ? 0.02 : size * 0.6), b = y - (up ? size * 0.6 : 0.02); g.moveTo(x * 100, a * 100); g.lineTo((x + w) * 100, a * 100); g.lineTo((x + w / 2) * 100, b * 100); g.closePath(); g.fill(); return w + 0.03; }
}
const short = (cents: number) => { const v = Math.abs(cents) / 100, s = cents < 0 ? "−" : ""; return v >= 1e6 ? `${s}$${+(v / 1e6).toFixed(2)}M` : v >= 1000 ? `${s}$${+(v / 1000).toFixed(2)}k` : `${s}$${Math.round(v)}`; };
export const SPAN = "3 months";
const COMING = "Reading…";
/** The usual short forms, for names that would not fit. The pointer still reads the full name. */
export const brief = (t: string) => t.replace(/\bFederal Credit Union\b/gi, "FCU").replace(/\bCredit Union\b/gi, "CU").replace(/\bNational Association\b/gi, "N.A.").replace(/\bChecking\b/g, "Chk.").replace(/\bSavings\b/g, "Sav.");
export interface Line { name: string; value: string; note?: string }
/** The rows of a list on the wall, as they are read in full. */
export function linesOf(p: Piece, d: Wall): Line[] {
  const say = (v: number | null | undefined, how?: Parameters<typeof money>[2]) => money(v, d.covered, how), m = d.money, k = d.stocks;
  if (p.kind === "balances") return (m?.accounts ?? []).filter((a) => !a.gone).map((a) => ({ name: a.called ?? `${a.bank} ${a.name}`, value: say(a.current, { currency: a.currency }), note: ["credit", "loan"].includes(a.type) ? "owed" : undefined }));
  if (p.kind === "bills") return (m?.bills ?? []).map((b) => ({ name: b.name, value: say(b.amount), note: b.overdue ? "overdue" : `${b.sure ? "" : "around "}${b.day ? dayName(b.day) : "day not known"}` }));
  if (p.kind === "alerts") return [...(k?.alerts ?? []).map((a) => a.text), ...(m?.connections ?? []).filter((b) => b.repair).map((b) => `${b.bank} needs you to sign in again.`), ...(m?.bills ?? []).filter((b) => b.overdue).map((b) => `${b.name} is overdue.`), ...(m?.unclear ? [waitsFor(m.unclear).split(" counted")[0].replace(/ aren’t$/, " need your word.").replace(/ isn’t$/, " needs your word.")] : [])].map((name) => ({ name, value: "" }));
  return [];
}
/** How the rows of a list stand: the first at `from`, `step` apart, and how many have room (the last one then says how many more there are). */
export const rowsIn = (p: Piece) => { const step = p.kind === "alerts" ? 0.14 : 0.128; return { step, from: p.kind === "alerts" ? 0.345 : 0.32, most: Math.floor((p.h - 0.2) / step) }; };

/** Every word on a piece, in metres from its upper left corner. */
export function write(p: Piece, d: Wall, pen: Pen) {
  const c = d.covered, say = (v: number | null | undefined, how?: Parameters<typeof money>[2]) => money(v, c, how), m = d.money, k = d.stocks, x = 0.1, end = p.w - 0.1, side = 0.108, wait = (what: unknown, why?: string) => { if (what) return false; pen.put(why ? "Couldn’t be read. Open it to try again." : COMING, x, Math.min(0.44, p.h - 0.05), side, { color: INK.soft, most: p.w - 0.2 }); return true; };
  const title = (t = p.name, size = 0.108) => pen.put(t, x, 0.185, size, { title: true, color: INK.gold, most: p.w - 0.2 });
  const row = (y: number, name: string, value: string, note?: string, move?: number, all = side) => { const w = pen.put(value, end, y, side, { right: true }), a = move ? pen.arrow(move, end - w - 0.11, y, side) : 0, room = p.w - 0.3 - w - a, of = (t: string) => (note ? `${t}, ${note}` : t); pen.put(pen.fits([of(name), of(brief(name))], room, all / 0.84) || of(brief(name)), x, y, all, { color: INK.soft, most: room }); };
  /** The names of a list are all of one size: as large as the longest of them allows. */
  const same = (its: Line[]) => { let size = side; for (const l of its) { const room = p.w - 0.3 - pen.wide(l.value, side), of = [l.name, brief(l.name)].map((t) => (l.note ? `${t}, ${l.note}` : t)), wide = pen.wide(pen.fits(of, room, side) || of[1], side); if (wide > room) size = Math.min(size, Math.max(side * 0.84, (side * room) / wide - 0.0005)); } return size; };
  if (p.kind === "portfolio") {
    pen.put(k?.parts && k.parts.length > 1 ? k.parts.find((q) => q.id === (k.part ?? "regular"))?.name ?? "Portfolio" : "Portfolio", 0.16, 0.24, 0.15, { title: true, color: INK.gold });
    if (wait(k, d.why?.stocks)) return;
    if (!k!.rows.length) { pen.put("No broker is connected yet.", 0.16, 0.6, 0.15, { color: INK.soft }); return; }
    pen.put(say(k!.total), 0.16, 0.57, 0.35, { bold: true }); pen.put("value of what you hold", 0.16, 0.735, 0.135, { color: INK.soft });
    const l = d.line, r = p.w - 0.16; if (!l) return;
    if (l.missing) { pen.put(l.missing, 0.16, 1.2, 0.14, { color: INK.soft, most: p.w - 0.32 }); return; }
    const w = pen.put(percent(l.change), r, 0.36, 0.23, { right: true, bold: true }); pen.arrow(l.change, r - w - 0.17, 0.36, 0.2);
    pen.put(`in ${SPAN}, deposits not counted`, r, 0.545, 0.135, { right: true, color: INK.soft });
    const spy = `S&P 500 ${percent(l.index_change)}`, ww = pen.put(spy, r, 0.725, 0.135, { right: true, color: INK.silver }); if (l.index) pen.rule(r - ww - 0.3, 0.68, 0.24, INK.silver, 0.016);
    const q = linePlot(p, d); if (!q) { pen.put("One day so far. The line starts with the second.", 0.16, 1.2, 0.14, { color: INK.soft }); return; }
    for (const v of q.ticks) { pen.rule(q.left, q.Y(v), q.right - q.left, v ? "rgba(214,190,130,0.16)" : "rgba(214,190,130,0.5)"); pen.put(`${v < 0 ? "−" : v > 0 ? "+" : ""}${+Math.abs(v).toFixed(2)}%`, q.left - 0.06, q.Y(v) + 0.045, 0.135, { right: true, color: INK.soft }); }
    const n = l.days.length; [0, 0.5, 1].forEach((f) => { const i = Math.round(f * (n - 1)); pen.put(dayName(l.days[i]), f === 0 ? q.left : q.X(i), p.h - 0.1, 0.135, { color: INK.soft, right: f === 1, mid: f === 0.5 }); });
  } else if (p.kind === "plaque") {
    if (p.more) { pen.put(`${p.more} more`, p.w / 2, p.h / 2, 0.15, { mid: true }); pen.put("Open them all", p.w / 2, p.h / 2 + 0.18, 0.13, { mid: true, color: INK.soft }); return; }
    const r = k!.rows.find((q) => q.symbol === p.symbol)!, t = d.trends[p.symbol!], tall = p.h > 1, a = tall ? 0.17 : 0.13, w = pen.put(r.price == null ? GONE : price(r.price), p.w - 0.08, a + 0.035, a, { right: true }); pen.put(r.symbol, 0.08, a + 0.035, a, { bold: true, color: INK.gold, most: p.w - 0.2 - w });
    const y = tall ? 0.44 : 0.315; if (r.today_percent == null) pen.put("no price for today", 0.08, y, 0.128, { color: INK.soft, most: p.w - 0.16 }); else { const b = pen.arrow(r.today_percent, 0.08, y, 0.12); pen.put(`${percent(r.today_percent)} today`, 0.08 + b, y, 0.132); }
    pen.put(trendPlot(p, d) ? `${percent(t!.change)}, ${t!.full ? SPAN : `${t!.days.length} days`}` : t === undefined ? COMING : "one day so far", 0.08, p.h - 0.055, 0.128, { color: INK.soft, most: p.w - 0.16 });
  } else if (p.kind === "worth") {
    title(); if (wait(m, d.why?.money)) return;
    pen.put(say(m!.worth.net), end, 0.215, 0.18, { right: true, bold: true }); pen.put(`Have ${say(m!.worth.have)}`, x, 0.345, side, { color: INK.soft }); pen.put(`Owe ${say(m!.worth.owe)}`, end, 0.345, side, { right: true, color: INK.soft });
    const days = m!.by_day; if (!worthPlot(p, d)) { pen.put(days.length ? "One day so far. The line starts with the second." : "No day yet.", x, 0.56, side, { color: INK.soft, most: p.w - 0.2 }); return; }
    pen.put(dayName(days[0].day), x, p.h - 0.05, side, { color: INK.soft }); pen.put(dayName(days[days.length - 1].day), end, p.h - 0.05, side, { right: true, color: INK.soft });
  } else if (p.kind === "flow") {
    title(); if (wait(m, d.why?.money)) return;
    const q = flowPlot(p, d), all = monthsOf(d); if (!q) { pen.put("No transactions yet.", x, 0.44, side, { color: INK.soft }); return; }
    const l = all[all.length - 1], half = p.w / 2; pen.rule(x, 0.25, 0.07, INK.in, 0.07); pen.put(`In ${say(l.money_in)}`, x + 0.1, 0.325, side); pen.rule(half + 0.04, 0.25, 0.07, INK.out, 0.07); pen.put(`Spent ${say(l.net_spent)}`, half + 0.14, 0.325, side);
    for (const v of q.ticks) { pen.rule(q.left, q.Y(v), q.right - q.left, v ? "rgba(214,190,130,0.14)" : "rgba(214,190,130,0.5)"); pen.put(c ? "•••" : short(v), q.left - 0.04, q.Y(v) + 0.036, side, { right: true, color: INK.soft }); }
    const last = `${monthName(l.month)}${l.partial ? " so far" : ""}`, from = q.right - pen.wide(last, side) - 0.08; pen.put(last, q.right, p.h - 0.045, side, { right: true, color: INK.soft });
    all.forEach((a, i) => { if (i % 3 === 0 && i < all.length - 1 && q.X(i) + 0.12 < from) pen.put(monthName(a.month), q.X(i), p.h - 0.045, side, { mid: true, color: INK.soft }); });
  } else if (p.kind === "balances") {
    title(); if (wait(m, d.why?.money)) return;
    const its = linesOf(p, d), n = rowsIn(p).most, over = its.length > n; if (!its.length) pen.put("No accounts yet.", x, 0.36, side, { color: INK.soft });
    const seen = its.slice(0, over ? n - 1 : n), size = same(seen); seen.forEach((a, i) => row(0.32 + i * 0.128, a.name, a.value, a.note, 0, size)); if (over) pen.put(`and ${its.length - n + 1} more`, x, 0.32 + (n - 1) * 0.128, side, { color: INK.soft });
  } else if (p.kind === "bills") {
    title("Bills, next 30 days"); if (wait(m, d.why?.money)) return;
    const n = rowsIn(p).most, its = linesOf(p, d), over = its.length > n; if (!its.length) pen.put("None found.", x, 0.335, side, { color: INK.soft });
    const seen = its.slice(0, over ? n - 1 : n), size = same(seen); seen.forEach((b, i) => row(0.32 + i * 0.128, b.name, b.value, b.note, 0, size)); if (over) pen.put(`and ${its.length - n + 1} more`, x, 0.32 + (n - 1) * 0.128, side, { color: INK.soft });
  } else if (p.kind === "subs") {
    title(); if (wait(m, d.why?.money)) return;
    const its = m!.subscriptions.filter((s) => !s.ended && s.state !== "possible"); pen.put(its.length ? `${its.length} that repeat${its.length === 1 ? "s" : ""}, a month` : "None found yet.", x, 0.31, side, { color: INK.soft }); if (its.length) pen.put(say(m!.subscriptions_monthly), end, 0.31, side, { right: true });
  } else if (p.kind === "holdings") {
    title(); if (wait(k, d.why?.stocks)) return; const all = panes(p, d); if (!all.length) { pen.put("Nothing is held yet.", x, 0.44, side, { color: INK.soft }); return; }
    for (const q of all) {
      if (q.w < 0.24 || q.h < 0.17) continue; // the pointer reads it
      const big = Math.min(0.2, q.w / 5, q.h / 2.6), size = Math.max(0.108, big), mx = q.x + 0.05, room = q.w - 0.09; let y = q.y + size + 0.02;
      pen.put(pen.fits(q.of.length > 1 ? [q.name, `${q.of.length} more`, `+${q.of.length}`] : [q.name], room, size, true) || q.name, mx, y, size, { bold: true, color: "#ffffff", most: room }); y += 0.125;
      const least = (v: number, sign?: boolean) => [percent(v, sign), percent(v, sign).replace(/\.\d%/, "%")], a = q.gain && !q.cash ? 0.092 : 0, g = q.cash ? "" : q.gain == null ? pen.fits(["Not provided", "no cost"], room, 0.108) : pen.fits(least(q.gain), room - a, 0.108), share = q.share == null ? "" : pen.fits([`${percent(q.share, false)} of all`, ...least(q.share, false)], room, 0.108); // what has no room is left to the pointer, never cut
      if (y < q.y + q.h - 0.02 && g) { if (a) pen.arrow(q.gain!, mx, y, 0.1); pen.put(g, mx + a, y, 0.108, { color: "#ffffff", most: room - a }); y += 0.125; }
      if (y < q.y + q.h - 0.02 && share) pen.put(share, mx, y, 0.108, { color: "#ffffff", most: room });
    }
    const y = p.h - 0.2, a = x + 0.47, b = end - 0.47; for (let i = 0; i < 40; i++) pen.rule(a + ((b - a) * i) / 40, y, (b - a) / 40 + 0.001, `rgb(${tint(((i + 0.5) / 20 - 1) * FULL).join(",")})`, 0.08);
    pen.put(`−${FULL}%`, x, y + 0.075, side, { color: INK.soft }); pen.put(`+${FULL}%`, end, y + 0.075, side, { right: true, color: INK.soft }); pen.put("since you bought it; grey is not provided", p.w / 2, p.h - 0.02, 0.1, { mid: true, color: INK.soft });
  } else if (p.kind === "gains") {
    title(); if (wait(k, d.why?.stocks)) return;
    row(0.345, "Since you bought", say(k!.gain, { sign: true }), k!.cost && k!.gain != null ? percent((k!.gain / k!.cost) * 100) : undefined, k!.gain ?? 0); row(0.485, "Today", say(k!.today, { sign: true }), k!.today == null ? undefined : percent(k!.today_percent), k!.today ?? 0); row(0.625, "On sales", say(k!.realized.gain, { sign: true }), k!.realized.unknown ? "as far as known" : undefined, k!.realized.gain ?? 0); if (p.h > 0.78) row(0.765, "Dividends, one year", say(k!.dividends.year));
  } else if (p.kind === "alerts") {
    title(); const says = linesOf(p, d).map((l) => l.name);
    if (!says.length) { if (!wait(k ?? m, d.why?.stocks)) pen.put("Nothing crossed your lines today.", x, 0.345, side, { color: INK.soft }); return; }
    const n = rowsIn(p).most, over = says.length > n; says.slice(0, over ? n - 1 : n).forEach((t, i) => { pen.put("◆", x, 0.345 + i * 0.14, 0.07, { color: INK.gold }); pen.put(t, x + 0.12, 0.345 + i * 0.14, side, { most: p.w - 0.32 }); }); if (over) pen.put(`and ${says.length - n + 1} more`, x + 0.12, 0.345 + (n - 1) * 0.14, side, { color: INK.soft });
  }
}
/** The brass banner: one round of it, as an endless loop. Every stock has the same space before and after it, over the end as well. Returns how long the round is and where each stock stands in it. */
export function strip(d: Wall, pen: Pen, h: number, draw: boolean, was: string[] = []): Pick<Belt, "long" | "spots"> {
  const its = movers(d, was), y = h * 0.69, SPACE = 0.44, spots: Belt["spots"] = []; let x = 0; const put = (t: string, bold?: boolean, color?: string) => { x += draw ? pen.put(t, x, y, 0.17, { bold, color }) : pen.wide(t, 0.17, false, bold); };
  if (!its.length) { x = 0.12; put(d.stocks ? (dealt(d).length ? "No price came through for any stock." : "No stocks yet.") : COMING, false, INK.soft); return { long: x + 0.1, spots }; } // words stand still
  for (const r of its) {
    const from = x; x += SPACE / 2; put(r.symbol, true, INK.gold); x += 0.08;
    if (r.today_percent == null) put(price(r.price), false, INK.soft); else { x += draw ? pen.arrow(r.today_percent, x, y, 0.15) : r.today_percent ? 0.15 * 0.62 + 0.03 : 0; put(percent(r.today_percent)); }
    x += SPACE / 2; if (draw) pen.put("◆", x, y - 0.035, 0.06, { mid: true, color: "#a9812f" }); spots.push({ symbol: r.symbol, from, to: x }); // the mark of the last one lies half over the end
  }
  if (draw) pen.put("◆", 0, y - 0.035, 0.06, { mid: true, color: "#a9812f" }); return { long: x, spots };
}

/* ---------- what the pointer reads ---------- */
export interface Tip { x: number; y: number; title: string; lines: { name: string; value: string; color?: string }[]; i: number }
/** What stands under a point of a piece (metres from its upper left corner), or at mark `step` for the arrow keys. */
export function probe(p: Piece, d: Wall, x: number, y: number, step?: number): Tip | null {
  const say = (v: number | null | undefined, how?: Parameters<typeof money>[2]) => money(v, d.covered, how), near = (q: Plot, n: number) => Math.max(0, Math.min(n - 1, step ?? Math.round(((x - q.left) / (q.right - q.left)) * (n - 1)))), inside = (q: Plot) => step != null || (y > q.top - 0.12 && y < q.foot + 0.12 && x > q.left - 0.08 && x < q.right + 0.08);
  if (p.kind === "portfolio") { const q = linePlot(p, d), l = d.line!; if (!q || !inside(q)) return null; const i = near(q, l.days.length); return { i, x: q.X(i), y: q.Y(l.line[i]), title: dayName(l.days[i]), lines: [{ name: "Yours", value: percent(l.line[i]), color: INK.gold }, ...(l.index ? [{ name: "S&P 500", value: percent(l.index[i]), color: INK.silver }] : []), { name: "Value", value: say(l.value[i]) }] }; }
  if (p.kind === "worth") { const q = worthPlot(p, d); if (!q || !inside(q)) return null; const b = d.money!.by_day, i = near(q, b.length); return { i, x: q.X(i), y: q.Y(b[i].net), title: dayName(b[i].day), lines: [{ name: "Net worth", value: say(b[i].net), color: INK.gold }] }; }
  if (p.kind === "flow") { const q = flowPlot(p, d); if (!q || !inside(q)) return null; const b = monthsOf(d), i = step != null ? Math.max(0, Math.min(b.length - 1, step)) : Math.max(0, Math.min(b.length - 1, Math.floor((x - q.left) / q.wide))), a = b[i]; return { i, x: q.X(i), y: q.Y(Math.max(0, a.money_in, a.net_spent)), title: `${monthName(a.month, true)}${a.partial ? ", so far" : ""}`, lines: [{ name: "In", value: say(a.money_in), color: INK.in }, { name: "Spent", value: say(a.net_spent), color: INK.out }, { name: "Kept", value: say(a.kept) }] }; }
  if (p.kind === "plaque" && p.symbol) { const q = trendPlot(p, d); if (!q || !inside(q)) return null; const t = d.trends[p.symbol]!, i = near(q, t.price.length); return { i, x: q.X(i), y: q.Y(t.price[i]), title: dayName(t.days[i]), lines: [{ name: p.symbol, value: price(t.price[i]), color: INK.gold }] }; }
  if (p.kind === "movers") {
    const all = BELT.spots; if (!all.length) return null; const pos = round(BELT.at + x, BELT.long), i = step != null ? Math.max(0, Math.min(all.length - 1, step)) : Math.max(0, all.findIndex((s) => pos >= s.from && pos < s.to)), s = all[i], mid = (s.from + s.to) / 2, own = (d.stocks?.rows ?? []).filter((r) => r.symbol === s.symbol), r = own[0]; if (!r) return null;
    if (step != null) BELT.goal = round(mid - p.w / 2, BELT.long); const sum = (of: (r: Holding) => number | null) => (own.every((q) => of(q) != null) ? own.reduce((n, q) => n + of(q)!, 0) : null), cost = sum((q) => q.cost), gain = sum((q) => q.gain), share = sum((q) => q.share);
    return { i, x: step != null ? p.w / 2 : Math.max(0.1, Math.min(p.w - 0.1, x + mid - pos)), y: 0.75, title: r.name, lines: [{ name: r.live ? "Price" : "Last price", value: r.price == null ? GONE : price(r.price), color: INK.gold }, { name: "Today", value: r.today_percent == null ? "no price for today" : percent(r.today_percent), color: r.today_percent ? (r.today_percent > 0 ? INK.up : INK.down) : undefined }, { name: "Yours are worth", value: say(sum((q) => q.value)) }, { name: "Share of all", value: share == null ? GONE : percent(share, false) }, { name: "Since bought", value: cost && gain != null ? percent((gain / cost) * 100) : "Not provided" }] };
  }
  if (["balances", "bills", "alerts"].includes(p.kind)) { // the row in full, whatever the wall had room for
    const all = linesOf(p, d), { from, step: by, most } = rowsIn(p), over = all.length > most, shown = over ? most - 1 : all.length, i = step != null ? Math.max(0, Math.min(all.length - 1, step)) : Math.floor((y - from + by * 0.75) / by); if (i < 0 || !all.length || (step == null && i > shown - (over ? 0 : 1))) return null;
    const more = i >= shown && over, its = more ? all.slice(shown) : [all[i]], at = { i, x: Math.min(p.w - 0.1, step != null ? p.w / 2 : Math.max(0.1, x)), y: from + Math.min(i, shown) * by };
    return p.kind === "alerts" ? { ...at, title: its[0].name, lines: its.slice(1, 9).map((l) => ({ name: l.name, value: "" })) } : { ...at, title: more ? `${its.length} more` : its[0].name, lines: its.slice(0, 9).map((l) => ({ name: more ? l.name : l.note ?? (p.kind === "balances" ? "balance" : ""), value: l.value })) };
  }
  if (p.kind === "holdings") { const all = panes(p, d), i = step != null ? Math.max(0, Math.min(all.length - 1, step)) : all.findIndex((q) => x >= q.x && x < q.x + q.w && y >= q.y && y < q.y + q.h), q = all[i]; if (!q) return null; const one = q.of.length === 1 ? q.of[0] : null; return { i, x: q.x + q.w / 2, y: q.y + 0.04, title: one ? one.name : q.name, lines: [{ name: "Value", value: say(q.of.reduce((n, r) => n + r.value!, 0)) }, { name: "Share", value: q.share == null ? GONE : percent(q.share, false) }, ...(q.cash ? [] : [{ name: one || q.of.every((r) => r.gain != null) ? "Since bought" : `Since bought, for the ${q.of.filter((r) => r.gain != null).length} of ${q.of.length} whose cost is known`, value: q.gain == null ? "Not provided" : percent(q.gain) }]), ...(one?.today_percent != null ? [{ name: "Today", value: percent(one.today_percent) }] : []), ...(one ? [] : q.of.slice(0, 8).map((r) => ({ name: r.symbol && r.kind !== "cash" ? `${r.symbol}, ${r.name}` : r.name, value: r.share == null ? GONE : percent(r.share, false) }))), ...(q.of.length > 8 ? [{ name: `and ${q.of.length - 8} more`, value: "" }] : [])] }; }
  return null;
}
