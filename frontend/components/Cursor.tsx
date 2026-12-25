"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";

// A ring + dot cursor that eases toward the pointer and snaps onto interactive elements.
// All motion is written straight to element transforms from requestAnimationFrame; no React state per frame.
const HOT = "a, button, select, input, textarea, label, summary, [role='button']";

export default function Cursor() {
  const ring = useRef<HTMLDivElement>(null);
  const dot = useRef<HTMLDivElement>(null);
  const plain = usePathname() === "/hall/light"; // light mode keeps the computer's own pointer, which costs nothing

  useEffect(() => {
    const fine = window.matchMedia("(pointer: fine)").matches;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!fine || reduce || plain) return;

    let tx = -100, ty = -100; // pointer
    let rx = -100, ry = -100; // ring
    let tw = 34, th = 34; // target ring size
    let w = 34, h = 34;
    let snapX: number | null = null, snapY: number | null = null;
    let raf = 0;
    let down = false;

    const move = (e: PointerEvent) => {
      document.body.classList.add("has-cursor");
      tx = e.clientX;
      ty = e.clientY;
      const hot = (e.target as Element | null)?.closest?.(HOT) as HTMLElement | null;
      if (hot && !hot.closest("[data-no-snap]")) {
        const b = hot.getBoundingClientRect();
        const small = b.width < 220 && b.height < 80;
        if (small) {
          snapX = b.left + b.width / 2;
          snapY = b.top + b.height / 2;
          tw = b.width + 14;
          th = b.height + 10;
        } else {
          snapX = snapY = null;
          tw = th = 52;
        }
        document.body.classList.add("cursor-hot");
      } else {
        snapX = snapY = null;
        tw = th = 34;
        if (!document.body.dataset.sceneHot) document.body.classList.remove("cursor-hot");
      }
      go();
    };
    const onDown = () => { down = true; go(); };
    const onUp = () => { down = false; go(); };

    const tick = () => {
      const px = snapX ?? tx;
      const py = snapY ?? ty;
      rx += (px - rx) * 0.22;
      ry += (py - ry) * 0.22;
      w += (tw - w) * 0.25;
      h += (th - h) * 0.25;
      if (ring.current) {
        ring.current.style.width = `${w}px`;
        ring.current.style.height = `${h}px`;
        ring.current.style.transform = `translate3d(${rx - w / 2}px, ${ry - h / 2}px, 0) rotate(${snapX === null ? 45 : 0}deg) scale(${down ? 0.88 : 1})`;
        ring.current.style.borderRadius = snapX === null ? "2px" : "4px";
      }
      if (dot.current) dot.current.style.transform = `translate3d(${tx - 2}px, ${ty - 2}px, 0)`;
      const there = Math.abs(px - rx) + Math.abs(py - ry) + Math.abs(tw - w) + Math.abs(th - h) < 0.1;
      raf = there ? 0 : requestAnimationFrame(tick); // it rests with the mouse: drawn on and on, it kept the whole page being put together at the screen's full rate
    };
    const go = () => { raf ||= requestAnimationFrame(tick); };

    window.addEventListener("pointermove", move, { passive: true });
    window.addEventListener("pointerdown", onDown);
    window.addEventListener("pointerup", onUp);
    go();
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerdown", onDown);
      window.removeEventListener("pointerup", onUp);
      document.body.classList.remove("has-cursor", "cursor-hot");
    };
  }, [plain]);

  if (plain) return null;
  return (
    <>
      <div ref={ring} className="relic-cursor-ring" aria-hidden />
      <div ref={dot} className="relic-cursor-dot" aria-hidden />
    </>
  );
}
