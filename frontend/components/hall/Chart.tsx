"use client";

import { useEffect, useRef } from "react";
import { CHALK, Pen, type Ink } from "./sketch";

type Draw = (pen: Pen, box: { x: number; y: number; w: number; h: number }, ink: Ink, size: number) => void;
/** A chart, drawn on the slate by hand with chalk. */
export default function Chart({ draw, label, still, className }: { draw: Draw; label: string; still: boolean; className?: string }) {
  const plot = useRef(draw); plot.current = draw;
  const canvas = useRef<HTMLCanvasElement>(null), marker = useRef<SVGSVGElement>(null);
  useEffect(() => {
    const c = canvas.current!, box = c.parentElement!, g = c.getContext("2d")!;
    let raf = 0, gone = false, pen: Pen, done = still, w = 0, h = 0;
    const plan = () => {
      const k = Math.min(2, devicePixelRatio || 1); w = box.clientWidth; h = box.clientHeight;
      c.width = Math.round(w * k); c.height = Math.round(h * k); g.setTransform(k, 0, 0, k, 0, 0);
      pen = new Pen(g, getComputedStyle(box).fontFamily);
      plot.current(pen, { x: 2, y: 2, w: w - 8, h: h - 6 }, CHALK, Math.max(17, Math.min(27, w / 34)));
    };
    const show = (t: number) => { g.clearRect(0, 0, w, h); return pen.draw(g, t); };
    void document.fonts.ready.then(() => {
      if (gone) return;
      plan();
      if (done) { show(1); return; }
      const start = performance.now() + 500, long = Math.min(3400, Math.max(1700, pen.length * 0.42)), m = marker.current!;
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
  }, [label, still]);
  return (
    <div className={className} role="img" aria-label={label}>
      <canvas ref={canvas} />
<svg ref={marker} viewBox="0 0 16 60" width="16" height="60" aria-hidden><rect x="-4" y="-52" width="8" height="52" rx="3" fill="#f4efe4" transform="rotate(32 0 0)" /></svg>
    </div>
  );
}
