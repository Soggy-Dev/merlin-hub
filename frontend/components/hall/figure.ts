import type { Entry } from "./entry";

/** Reads a stored Plotly figure so that sketch.ts can draw it by hand. Only finite numbers that are in the record are drawn; anything else is left out. */
export interface Trace { type: string; name: string; x: string[]; y: number[]; base: number[] | null; text: string[] | null; mode: string; xa: string; ya: string }
export interface Panel { traces: Trace[]; caption: string; range: [number, number] | null }
export interface Figure { title: string; panels: Panel[]; drawn: number[]; describe: string }

type Obj = Record<string, unknown>;
const obj = (v: unknown): Obj => (v && typeof v === "object" && !Array.isArray(v) ? (v as Obj) : {});
const plain = (v: unknown) => String(v ?? "").replace(/<br\s*\/?>/gi, "\n").replace(/<[^>]+>/g, "").trim();
const titleOf = (v: unknown) => plain(typeof v === "string" ? v : obj(v).text);
const num = (v: unknown) => (typeof v === "number" ? v : typeof v === "string" && v.trim() !== "" ? Number(v) : NaN);
const rangeOf = (axis: unknown): [number, number] | null => { const r = obj(axis).range, v = Array.isArray(r) ? r.map(num) : []; return v.length === 2 && v.every(Number.isFinite) ? [Math.min(...v), Math.max(...v)] : null; };
const key = (a: string) => `${a[0]}axis${a.slice(1)}`;
export const pretty = (v: number) => (Math.abs(v) >= 10000 ? Math.round(v).toLocaleString("en-US") : v.toLocaleString("en-US", { maximumFractionDigits: Math.abs(v) < 1 ? 5 : 3 }));

export function readFigure(raw: unknown): Figure | null {
  const data = obj(raw).data, layout = obj(obj(raw).layout);
  if (!Array.isArray(data)) return null;
  const traces: Trace[] = [];
  for (const d of data.map(obj)) {
    const type = plain(d.type || "scatter");
    if (!["bar", "scatter", "scattergl"].includes(type) || !Array.isArray(d.x) || !Array.isArray(d.y) || d.orientation === "h") continue;
    const y = d.y.map(num), x = d.x.map(plain);
    if (!y.some(Number.isFinite) || x.length !== y.length) continue;
    const base = Array.isArray(d.base) ? d.base.map(num) : null;
    traces.push({ type: type === "bar" ? "bar" : "scatter", name: plain(d.name), x, y, base: base?.length === y.length && base.every(Number.isFinite) ? base : null, text: Array.isArray(d.text) && d.text.length === y.length ? d.text.map(plain) : null, mode: plain(d.mode) || "lines+markers", xa: plain(d.xaxis) || "x", ya: plain(d.yaxis) || "y" });
  }
  if (!traces.length) return null;
  // One panel per x axis; a second y axis laid over the first is kept apart.
  const panels: { traces: Trace[]; right: Trace[]; ya: string; ra?: string }[] = [];
  for (const xa of [...new Set(traces.map((t) => t.xa))]) {
    const mine = traces.filter((t) => t.xa === xa), over = (a: string) => !!obj(layout[key(a)]).overlaying;
    const ya = mine.map((t) => t.ya).find((a) => !over(a)) ?? mine[0].ya, ra = mine.map((t) => t.ya).find((a) => a !== ya);
    panels.push({ ya, ra, traces: mine.filter((t) => t.ya === ya), right: mine.filter((t) => t.ya !== ya) });
  }
  // A second scale gets a panel of its own: two scales over one drawing invite the wrong comparison.
  const sheets: Panel[] = panels.flatMap((p) => [
    { traces: p.traces, caption: titleOf(obj(layout[key(p.ya)]).title), range: rangeOf(layout[key(p.ya)]) },
    ...(p.right.length ? [{ traces: p.right, caption: titleOf(obj(layout[key(p.ra!)]).title), range: rangeOf(layout[key(p.ra!)]) }] : []),
  ]).slice(0, 3);
  const shown = sheets.flatMap((p) => p.traces);
  const drawn = shown.flatMap((t) => t.y.map((v, i) => (t.base ? t.base[i] + v : v))).filter(Number.isFinite);
  return {
    title: titleOf(layout.title), panels: sheets, drawn,
    describe: shown.map((t) => `${t.name || "Series"}: ${t.x.map((x, i) => `${x.replace(/\n/g, " ")} ${Number.isFinite(t.y[i]) ? t.text?.[i] || pretty(t.y[i]) : "no value"}`).join(", ")}`).join(". "),
  };
}

/** The entry's chart, without what would not help to judge anything: a single mark, or bars side by side that are measured in different units. */
export function chartOf(e: Pick<Entry, "plotly_chart" | "metrics">): Figure | null {
  const f = readFigure(e.plotly_chart);
  if (!f) return null;
  const unit = (v: number) => e.metrics.find((m) => typeof m.value === "number" && Math.abs(m.value - v) < 1e-9)?.unit?.trim();
  const panels = f.panels.filter((p) => {
    const ys = p.traces.flatMap((t) => t.y).filter(Number.isFinite), units = new Set(ys.map(unit).filter((u) => u !== undefined));
    return ys.length > 1 && !(p.traces.some((t) => t.type === "bar") && units.size > 1);
  });
  return panels.length ? { ...f, panels } : null;
}
