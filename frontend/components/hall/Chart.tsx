"use client";

import { BarChart, LineChart, ScatterChart } from "echarts/charts";
import { GridComponent, LegendComponent, TitleComponent, TooltipComponent } from "echarts/components";
import { init, use, type ECharts } from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import { useEffect, useRef } from "react";
import type { Figure } from "./figure";

use([BarChart, LineChart, ScatterChart, GridComponent, LegendComponent, TitleComponent, TooltipComponent, SVGRenderer]);

/** One drawing on the parchment. It draws itself once the sheet is open, and glides to new values when the entry changes. */
export default function Chart({ figure, still, className }: { figure: Figure; still: boolean; className?: string }) {
  const box = useRef<HTMLDivElement>(null), chart = useRef<ECharts | null>(null);
  useEffect(() => {
    const el = box.current!;
    const draw = (animate: boolean) => chart.current!.setOption(figure.option({ still: still || !animate, font: getComputedStyle(el).fontFamily, width: el.clientWidth }), { replaceMerge: ["series", "grid", "xAxis", "yAxis", "title"] });
    const first = !chart.current;
    chart.current ??= init(el, undefined, { renderer: "svg" });
    if (first && !still) { const t = setTimeout(() => draw(true), 620); const r = watch(false); return () => { clearTimeout(t); r(); }; }
    draw(true);
    return watch(true);
    function watch(ready: boolean) {
      let w = el.clientWidth, h = el.clientHeight, live = ready;
      const late = setTimeout(() => { live = true; }, 2600);
      let frame = 0;
      const o = new ResizeObserver(() => { // redrawn on the next frame: resizing inside the observer would set it off again
        cancelAnimationFrame(frame);
        frame = requestAnimationFrame(() => { if (!live || !chart.current || (el.clientWidth === w && el.clientHeight === h)) return; w = el.clientWidth; h = el.clientHeight; chart.current.resize(); draw(false); });
      });
      o.observe(el);
      return () => { clearTimeout(late); cancelAnimationFrame(frame); o.disconnect(); };
    }
  }, [figure, still]);
  useEffect(() => () => { chart.current?.dispose(); chart.current = null; }, []);
  return <div ref={box} className={className} role="img" aria-label={`${figure.title || "Chart"}. ${figure.describe}`} />;
}
