import type { EChartsCoreOption } from "echarts/core";

/** Redraws a stored Plotly figure with ECharts, in ink, gold and one blue. Only finite numbers that are in the record are drawn; anything else is left out. */
const INK = "#33200f", FAINT = "#33200f26", GOLD = "#a96f12", BLUE = "#1d5596", SERIES = [GOLD, BLUE, "#6b5540", "#c9a14e", "#7c1f1a"];

interface Trace { type: string; name: string; x: string[]; y: number[]; base: number[] | null; text: string[] | null; mode: string; xa: string; ya: string }
interface Panel { traces: Trace[]; right: Trace[]; xa: string; ya: string; ra?: string }
export interface Figure { title: string; panels: number; drawn: number[]; describe: string; option: (o: { still: boolean; font: string; width: number }) => EChartsCoreOption }

type Obj = Record<string, unknown>;
const obj = (v: unknown): Obj => (v && typeof v === "object" && !Array.isArray(v) ? (v as Obj) : {});
const plain = (v: unknown) => String(v ?? "").replace(/<br\s*\/?>/gi, "\n").replace(/<[^>]+>/g, "").trim();
const titleOf = (v: unknown) => plain(typeof v === "string" ? v : obj(v).text);
const num = (v: unknown) => (typeof v === "number" ? v : typeof v === "string" && v.trim() !== "" ? Number(v) : NaN);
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
  // One panel per x axis; a second y axis laid over the first becomes the right-hand scale.
  const panels: Panel[] = [];
  for (const xa of [...new Set(traces.map((t) => t.xa))]) {
    const mine = traces.filter((t) => t.xa === xa), over = (a: string) => !!obj(layout[key(a)]).overlaying;
    const ya = mine.map((t) => t.ya).find((a) => !over(a)) ?? mine[0].ya, ra = mine.map((t) => t.ya).find((a) => a !== ya);
    panels.push({ xa, ya, ra, traces: mine.filter((t) => t.ya === ya), right: mine.filter((t) => t.ya !== ya) });
  }
  panels.splice(3);
  const shown = panels.flatMap((p) => [...p.traces, ...p.right]);
  const drawn = shown.flatMap((t) => t.y.map((v, i) => (t.base ? t.base[i] + v : v))).filter(Number.isFinite);
  const title = titleOf(layout.title);
  return {
    title, panels: panels.length, drawn,
    describe: shown.map((t) => `${t.name || "Series"}: ${t.x.map((x, i) => `${x.replace(/\n/g, " ")} ${Number.isFinite(t.y[i]) ? t.text?.[i] || pretty(t.y[i]) : "no value"}`).join(", ")}`).join(". "),
    option: ({ still, font, width }) => {
      const grid: Obj[] = [], xAxis: Obj[] = [], yAxis: Obj[] = [], series: Obj[] = [], titles: Obj[] = [];
      // a panel with more categories gets more room, so names are not broken up
      const gap = 6, room = panels.map((p) => Math.max(2, new Set([...p.traces, ...p.right].flatMap((t) => t.x)).size)), all = room.reduce((a, b) => a + b, 0), legend = panels.length === 1 && shown.length > 1;
      let tone = 0;
      panels.forEach((p, g) => {
        const wide = 100 - gap * (panels.length - 1), share = (wide * room[g]) / all, left = (wide * room.slice(0, g).reduce((a, b) => a + b, 0)) / all + g * gap, mine = [...p.traces, ...p.right], cats = [...new Set(mine.flatMap((t) => t.x))];
        const caption = titleOf(obj(layout[key(p.ya)]).title), paired = mine.filter((t) => t.type === "bar").length;
        grid.push({ left: `${left}%`, width: `${share}%`, top: legend ? 74 : 56, bottom: 8, containLabel: true });
        titles.push({ text: panels.length > 1 ? caption || p.traces[0]?.name : caption, left: `${left}%`, top: legend ? 34 : 6, textStyle: { color: INK, fontFamily: font, fontSize: 18, fontWeight: "normal", width: ((width * share) / 100) * (p.ra ? 0.55 : 1), overflow: "break" } });
        if (p.ra) titles.push({ text: titleOf(obj(layout[key(p.ra)]).title), right: `${100 - left - share}%`, top: legend ? 34 : 6, textStyle: { color: INK, fontFamily: font, fontSize: 18, fontWeight: "normal" } });
        xAxis.push({ gridIndex: g, type: "category", data: cats, axisTick: { show: false }, axisLine: { onZero: false, lineStyle: { color: INK, width: 1.5 } }, axisLabel: { color: INK, fontFamily: font, fontSize: 17, lineHeight: 20, interval: 0, width: Math.max(60, ((width * share) / 100 - 60) / cats.length - 12), overflow: "break" } });
        for (const [list, a] of [[p.traces, p.ya], [p.right, p.ra]] as const) {
          if (!a) continue;
          // Bars start at zero, so their lengths stay honest; only bars stored with their own base keep the stored range.
          const based = list.some((t) => t.base), range = obj(layout[key(a)]).range, r = Array.isArray(range) ? range.map(num) : [];
          yAxis.push({ gridIndex: g, type: "value", scale: based || !list.some((t) => t.type === "bar"), ...(r.length === 2 && r.every(Number.isFinite) && based ? { min: Math.min(...r), max: Math.max(...r) } : {}), splitNumber: 4, position: a === p.ra ? "right" : "left", splitLine: { show: a !== p.ra, lineStyle: { color: FAINT } }, axisLabel: { color: INK, fontFamily: font, fontSize: 16, ...(based ? { showMinLabel: false, showMaxLabel: false } : {}), formatter: (v: number) => pretty(v) } });
          const yi = yAxis.length - 1;
          for (const t of list) {
            const color = SERIES[(panels.length > 1 ? 0 : tone) % SERIES.length]; tone++;
            const at = (c: string) => t.x.indexOf(c), val = (c: string) => { const i = at(c); return i >= 0 && Number.isFinite(t.y[i]) ? t.y[i] : null; };
            const label = (c: string) => { const i = at(c); return i < 0 ? "" : t.text?.[i] || (Number.isFinite(t.y[i]) ? pretty(t.y[i]) : ""); };
            const nth = series.length, common = { name: t.name || `Series ${nth + 1}`, xAxisIndex: g, yAxisIndex: yi, id: `${p.xa}${a}${t.name}${nth}`, animationDelay: (i: number) => (still ? 0 : g * 260 + nth * 140 + i * 90) };
            const text = { show: true, color: INK, fontFamily: font, fontSize: 17, lineHeight: 19, textBorderColor: "#e6d4a9", textBorderWidth: 4, formatter: (d: { name: string }) => label(d.name) };
            if (t.type === "bar") {
              const under = !!t.base && t.y.some((v) => v < 0);
              if (t.base) series.push({ ...common, id: `${common.id}base`, name: `${common.name} `, type: "bar", stack: common.id, silent: true, itemStyle: { color: "transparent" }, data: cats.map((c) => (at(c) < 0 ? null : t.base![at(c)])), barMaxWidth: 92, tooltip: { show: false } });
              // two bars side by side are a comparison: the second one takes the blue
              const two = paired === 1 && cats.length === 2;
              series.push({ ...common, type: "bar", stack: t.base ? common.id : undefined, barMaxWidth: 92, barGap: "12%", itemStyle: { color, borderRadius: under ? [0, 0, 3, 3] : [3, 3, 0, 0] }, label: { ...text, position: under ? "bottom" : "top", width: Math.max(70, ((width * share) / 100 - 70) / cats.length / Math.max(1, paired) - 6), overflow: "break" }, data: cats.map((c, i) => ({ value: val(c), ...(two && i === 1 ? { itemStyle: { color: BLUE } } : {}) })) });
            } else {
              const line = t.mode.includes("lines");
              series.push({ ...common, type: line ? "line" : "scatter", symbol: line ? "circle" : "diamond", symbolSize: line ? 10 : 16, lineStyle: { color, width: 3 }, itemStyle: { color }, label: { ...text, position: "top", show: t.mode.includes("text") || shown.length === 1 }, data: cats.map(val), z: 5 });
            }
          }
        }
      });
      const names = series.map((s) => String(s.name)).filter((n) => !n.endsWith(" "));
      return {
        textStyle: { fontFamily: font, color: INK }, animation: !still, animationDuration: 900, animationEasing: "cubicOut", animationDurationUpdate: 900, animationEasingUpdate: "cubicOut",
        title: titles, grid, xAxis, yAxis, series,
        legend: legend ? { data: names, top: 0, left: 0, itemWidth: 18, itemHeight: 12, itemGap: 26, textStyle: { color: INK, fontFamily: font, fontSize: 17 } } : undefined,
        tooltip: { trigger: "item", backgroundColor: "#2b190b", borderWidth: 0, textStyle: { color: "#f3e2bd", fontFamily: font, fontSize: 17 }, formatter: (d: { seriesName: string; name: string; value: number }) => { const e = document.createElement("span"); e.textContent = `${d.name.replace(/\n/g, " ")}, ${d.seriesName}: ${pretty(Number(d.value))}`; return e; } },
      } as EChartsCoreOption;
    },
  };
}
