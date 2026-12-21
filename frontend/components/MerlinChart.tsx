"use client";

import { useEffect, useRef } from "react";

interface MerlinChartProps {
  spec: {
    data: any[];
    layout?: Record<string, any>;
  };
}

export default function MerlinChart({ spec }: MerlinChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function renderPlot() {
      if (!containerRef.current || !spec?.data) return;
      const Plotly = (await import("plotly.js-dist-min")).default;
      if (cancelled || !containerRef.current) return;

      const mergedLayout = {
        paper_bgcolor: "#0b0907",
        plot_bgcolor: "#0b0907",
        font: { color: "#cbd5e1" },
        margin: { t: 40, r: 20, b: 45, l: 55 },
        autosize: true,
        ...(spec.layout || {}),
      };

      Plotly.newPlot(containerRef.current, spec.data, mergedLayout, {
        responsive: true,
        displayModeBar: true,
      });
    }
    renderPlot();
    return () => {
      cancelled = true;
    };
  }, [spec]);

  return (
    <div className="w-full rounded-xl border border-slate-800 bg-[#0b0907] p-3">
      <div ref={containerRef} className="w-full h-[350px]" />
    </div>
  );
}
