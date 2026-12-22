"use client";

import { useEffect, useRef } from "react";
import type { Figure } from "./figure";
import { Pen, sketchFigure, type Ink } from "./sketch";

const INK: Ink = { line: "#27303a", text: "#1e252d", faint: "#27303a30", series: ["#b4540a", "#1d5fae", "#6b4aa0", "#2f7a48", "#8a1f3c"] };

/** The figure, drawn on the board by hand with a marker. */
export default function Chart({ figure, still, className }: { figure: Figure; still: boolean; className?: string }) {
  const canvas = useRef<HTMLCanvasElement>(null), marker = useRef<SVGSVGElement>(null);
  useEffect(() => {
    const c = canvas.current!, box = c.parentElement!, g = c.getContext("2d")!;
    let raf = 0, gone = false, pen: Pen, done = still, w = 0, h = 0;
    const plan = () => {
      const k = Math.min(2, devicePixelRatio || 1); w = box.clientWidth; h = box.clientHeight;
      c.width = Math.round(w * k); c.height = Math.round(h * k); g.setTransform(k, 0, 0, k, 0, 0);
      pen = new Pen(g, getComputedStyle(box).fontFamily);
      sketchFigure(pen, figure.panels, { x: 2, y: 2, w: w - 8, h: h - 6 }, INK, Math.max(17, Math.min(27, w / 34)));
    };
    const show = (t: number) => { g.clearRect(0, 0, w, h); return pen.draw(g, t); };
    void document.fonts.ready.then(() => {
      if (gone) return;
      plan();
      if (done) { show(1); return; }
      const start = performance.now() + 620, long = Math.min(3400, Math.max(1700, pen.length * 0.42)), m = marker.current!;
      const step = (now: number) => {
        const t = Math.max(0, Math.min(1, (now - start) / long)), tip = show(t * (2 - t) * 0.35 + t * 0.65);
        m.style.opacity = t > 0 && t < 1 ? "1" : "0"; m.style.transform = `translate(${tip.x}px, ${tip.y}px)`;
        if (t < 1) raf = requestAnimationFrame(step); else done = true;
      };
      raf = requestAnimationFrame(step);
    });
    const o = new ResizeObserver(() => { if (done && (box.clientWidth !== w || box.clientHeight !== h)) { plan(); show(1); } });
    o.observe(box);
    return () => { gone = true; cancelAnimationFrame(raf); o.disconnect(); };
  }, [figure, still]);
  return (
    <div className={className} role="img" aria-label={`${figure.title || "Chart"}. ${figure.describe}`}>
      <canvas ref={canvas} />
      <svg ref={marker} viewBox="0 0 60 90" width="60" height="90" aria-hidden><g transform="rotate(32 0 0)"><path d="M-2.5 0 L2.5 0 L4 -9 L-4 -9Z" fill="#b4540a" /><rect x="-7" y="-20" width="14" height="12" rx="2" fill="#2a2320" /><rect x="-8.5" y="-88" width="17" height="70" rx="4" fill="#f4efe4" stroke="#0003" /><rect x="-8.5" y="-88" width="17" height="16" rx="4" fill="#b4540a" /></g></svg>
    </div>
  );
}
