"use client";

import { useEffect, useRef } from "react";
import { dance, loud } from "@/components/hall/music";
import { under, type Web } from "@/components/hall/web";

/**
 * The orb from inside, on a plain canvas. Everything that stands still is painted once on a sheet of its own; a frame only lays that sheet down and adds the core, the sparks on the links and the ripples.
 * At most 30 frames a second, and none at all while nothing happens, while something is read, and while the window is hidden.
 */
const GAP = 1000 / 30, AFTER = 900, RIPPLE = 2200; // ms between frames, how long it goes on after the last thing that happened, and how long a new entry makes a ripple
interface Props { web: Web; hot: number; found: Set<string> | null; reading: boolean; still: boolean; busy: boolean; ripple: { id: string; key: number } | null; onHot: (i: number) => void; onPick: (id: string) => void }
export const PLACE = { x: 0, y: 0, w: 1, h: 1 }; // where the orb is in the window, so that a label finds its node
export const seen = (x: number, y: number): [number, number] => [PLACE.x + x * PLACE.w, PLACE.y + y * PLACE.h];

const glows = new Map<string, HTMLCanvasElement>();
/** A soft light in one colour, painted once. */
function glow(hue: string) {
  let c = glows.get(hue); if (c) return c;
  c = document.createElement("canvas"); c.width = c.height = 128; const g = c.getContext("2d")!, f = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  f.addColorStop(0, `${hue}ff`); f.addColorStop(0.16, `${hue}b0`); f.addColorStop(0.42, `${hue}38`); f.addColorStop(1, `${hue}00`); g.fillStyle = f; g.fillRect(0, 0, 128, 128); glows.set(hue, c); return c;
}

export default function Inside(props: Props) {
  const canvas = useRef<HTMLCanvasElement>(null), now = useRef(props), stir = useRef<(paint?: boolean, longer?: number) => void>(() => {});
  now.current = props;
  const { web, hot, found, reading, busy, ripple, still } = props;
  useEffect(() => { stir.current(true); }, [web, hot, found, reading, still]);
  useEffect(() => { stir.current(); }, [busy]);
  useEffect(() => { if (ripple) stir.current(false, RIPPLE); }, [ripple]);

  useEffect(() => {
    const c = canvas.current!, g = c.getContext("2d", { alpha: false })!, sheet = document.createElement("canvas"), s = sheet.getContext("2d")!;
    let timer: ReturnType<typeof setTimeout> | undefined, raf = 0, last = 0, acted = performance.now(), dirty = true, w = 0, h = 0, px = 1, gone = false, t = 0;
    const mood = { listening: 0, thinking: 0, speaking: 0 }; let rippled = 0, began = -9;
    const fit = () => {
      px = Math.min(1.5, window.devicePixelRatio || 1); w = window.innerWidth; h = window.innerHeight; c.width = sheet.width = Math.round(w * px); c.height = sheet.height = Math.round(h * px);
      const high = Math.min(h * 0.47, w * 0.45); Object.assign(PLACE, { x: w / 2, y: h * 0.485, h: high, w: Math.min(w * 0.45, high * 1.5) }); stir.current(true);
    };
    const paint = () => {
      const { web, hot, found, reading } = now.current, at = web.spots.map((q) => seen(q.x, q.y)), unit = PLACE.h, [cx, cy] = seen(0, 0);
      s.setTransform(px, 0, 0, px, 0, 0); s.globalCompositeOperation = "source-over"; s.globalAlpha = 1;
      const deep = s.createRadialGradient(cx, cy, 0, cx, cy, Math.hypot(w, h) * 0.56); deep.addColorStop(0, "#1b1526"); deep.addColorStop(0.3, "#0e0f1f"); deep.addColorStop(0.72, "#070812"); deep.addColorStop(1, "#030308"); s.fillStyle = deep; s.fillRect(0, 0, w, h);
      const rim = (from: number, wide: number, bright: number) => { const f = s.createConicGradient(from, cx, cy), part = wide / (Math.PI * 2); f.addColorStop(0, "#cfdcff00"); f.addColorStop(part / 2, `#cfdcff${Math.round(bright * 255).toString(16).padStart(2, "0")}`); f.addColorStop(part, "#cfdcff00"); f.addColorStop(1, "#cfdcff00"); s.strokeStyle = f; for (const [line, k] of [[1.5, 1], [7, 0.35], [18, 0.16]]) { s.globalAlpha = k; s.lineWidth = line; s.beginPath(); s.ellipse(cx, cy, PLACE.w * 1.1, PLACE.h * 1.04, 0, 0, 7); s.stroke(); } };
      rim(3.3, 1.9, 0.5); rim(0.15, 1.3, 0.24);
      if (reading) return; // what is read lies over it: only the ground is left
      // The glass from inside: its ribs run away to the far side, and the rim catches the light.
      s.strokeStyle = "#8ea2d8"; s.lineWidth = 1;
      for (let i = 1; i < 7; i++) { const k = Math.sin((i / 7) * Math.PI / 2); s.globalAlpha = 0.035 + 0.045 * k * k; s.beginPath(); s.ellipse(cx, cy, PLACE.w * 1.1 * k, PLACE.h * 1.04 * k, 0, 0, 7); s.stroke(); }
      for (let i = 0; i < 18; i++) { const a = (i / 18) * Math.PI * 2, line = s.createLinearGradient(cx, cy, cx + Math.cos(a) * PLACE.w * 1.1, cy + Math.sin(a) * PLACE.h * 1.04); line.addColorStop(0.25, "#8ea2d800"); line.addColorStop(1, "#8ea2d822"); s.globalAlpha = 0.8; s.strokeStyle = line; s.beginPath(); s.moveTo(cx, cy); s.lineTo(cx + Math.cos(a) * PLACE.w * 1.1, cy + Math.sin(a) * PLACE.h * 1.04); s.stroke(); }
      s.globalCompositeOperation = "lighter";
      const hue = new Map(web.topics.map((q) => [q.id, q.hue]));
      for (const q of web.topics) { const [x, y] = seen(q.x, q.y), rx = q.r * PLACE.w * 1.9, ry = q.r * PLACE.h * 1.9; s.globalAlpha = 0.13; s.drawImage(glow(q.hue), x - rx, y - ry, rx * 2, ry * 2); }
      const lit = (i: number) => (found ? found.has(web.spots[i].id) : true);
      for (const l of web.links) {
        const [ax, ay] = at[l.a], [bx, by] = at[l.b], on = hot === l.a || hot === l.b, pull = l.near ? 0.1 : 0.34, mx = (ax + bx) / 2 + (cx - (ax + bx) / 2) * pull, my = (ay + by) / 2 + (cy - (ay + by) / 2) * pull;
        s.globalAlpha = on ? 0.9 : lit(l.a) && lit(l.b) ? (l.near ? 0.3 : 0.17) : 0.05; s.lineWidth = on ? 1.6 : 0.9; if (l.near) s.strokeStyle = hue.get(web.spots[l.a].topic)!; else { const f = s.createLinearGradient(ax, ay, bx, by); f.addColorStop(0, hue.get(web.spots[l.a].topic)!); f.addColorStop(1, hue.get(web.spots[l.b].topic)!); s.strokeStyle = f; }
        s.beginPath(); s.moveTo(ax, ay); s.quadraticCurveTo(mx, my, bx, by); s.stroke();
      }
      web.spots.forEach((q, i) => {
        const [x, y] = at[i], r = q.r * unit, k = i === hot ? 1.5 : 1, on = lit(i), color = hue.get(q.topic)!, wide = r * 5.2 * k * (q.needs ? 1.25 : 1);
        s.globalCompositeOperation = "lighter"; s.globalAlpha = on ? (i === hot ? 0.95 : 0.42 + 0.26 * q.seed) : 0.1; s.drawImage(glow(color), x - wide, y - wide, wide * 2, wide * 2);
        s.globalCompositeOperation = "source-over"; s.globalAlpha = on ? 1 : 0.25; s.fillStyle = color; s.beginPath(); s.arc(x, y, r * 0.78 * k, 0, 7); s.fill(); s.fillStyle = "#fff6e6"; s.globalAlpha = on ? 0.85 : 0.1; s.beginPath(); s.arc(x, y, r * 0.34 * k, 0, 7); s.fill();
        if (q.needs) { s.globalAlpha = on ? 0.95 : 0.2; s.strokeStyle = "#ffc873"; s.lineWidth = 2; s.beginPath(); s.arc(x, y, r * 1.55 * k, 0, 7); s.stroke(); } // a ring: it waits for the owner
      });
    };
    const draw = (at: number) => {
      const p = now.current, dt = Math.min(0.1, (at - last) / 1000 || GAP / 1000); last = at; if (!p.still) t += dt;
      if (dirty) { paint(); dirty = false; }
      g.setTransform(1, 0, 0, 1, 0, 0); g.globalCompositeOperation = "source-over"; g.globalAlpha = 1; g.drawImage(sheet, 0, 0);
      const does = loud.does, to = { listening: +(does === "listening" || does === "opening"), thinking: +(does === "thinking" || p.busy), speaking: +(does === "speaking") }, talk = does === "speaking";
      for (const k of ["listening", "thinking", "speaking"] as const) mood[k] += (to[k] - mood[k]) * (1 - Math.exp(-dt * 6));
      const beat = dance(dt), voice = talk ? beat.low : 0;
      if (p.reading) return;
      g.setTransform(px, 0, 0, px, 0, 0); g.globalCompositeOperation = "lighter"; const [cx, cy] = seen(0, 0), u = PLACE.h;
      // The core: small and warm at rest, wide and blue-white while he listens, beating with his words.
      const r = u * (0.17 + 0.03 * mood.listening + 0.13 * voice + 0.012 * mood.thinking * Math.sin(t * 5)); g.globalAlpha = 0.6 + 0.4 * Math.max(mood.listening, mood.speaking); g.drawImage(glow("#ffb45e"), cx - r * 1.6, cy - r * 1.6, r * 3.2, r * 3.2);
      g.globalAlpha = 0.9 * mood.listening; if (g.globalAlpha > 0.01) g.drawImage(glow("#8fc4ff"), cx - r * 1.9, cy - r * 1.9, r * 3.8, r * 3.8);
      g.fillStyle = "#fff3da"; g.globalAlpha = 0.9; g.beginPath(); g.arc(cx, cy, u * (0.02 + 0.016 * voice), 0, 7); g.fill();
      if (mood.listening > 0.02) for (let i = 0; i < 3; i++) { const k = 1 - ((t * 0.55 + i / 3) % 1); g.globalAlpha = 0.5 * mood.listening * (1 - k) * (p.still ? 0.6 : 1); g.strokeStyle = "#a9d2ff"; g.lineWidth = 1.5; g.beginPath(); g.ellipse(cx, cy, PLACE.w * (0.12 + 0.42 * k), u * (0.12 + 0.42 * k), 0, 0, 7); g.stroke(); } // rings that come in: he takes in what is said
      if (mood.speaking > 0.02) for (let i = 0; i < 3; i++) { const k = (t * 0.5 + i / 3) % 1; g.globalAlpha = mood.speaking * (0.12 + 0.6 * voice) * (1 - k); g.strokeStyle = "#ffcf8a"; g.lineWidth = 1.5 + 2 * voice; g.beginPath(); g.ellipse(cx, cy, PLACE.w * (0.1 + 0.86 * k), u * (0.1 + 0.86 * k), 0, 0, 7); g.stroke(); } // and go out while he talks
      const { links, spots, topics } = p.web, hue = (id: string) => topics.find((q) => q.id === id)?.hue ?? "#a89a86";
      if (mood.speaking > 0.02) for (const q of topics) { const [x, y] = seen(q.x, q.y), wide = q.r * 1.5; g.globalAlpha = 0.34 * voice * mood.speaking; g.drawImage(glow(q.hue), x - wide * PLACE.w, y - wide * u, 2 * wide * PLACE.w, 2 * wide * u); }
      if (mood.thinking > 0.02 && links.length && !p.still) for (let i = 0; i < 26; i++) { // thoughts run along the links, each time another one
        const v = t * 0.9 + i * 0.381, turn = Math.floor(v), k = v - turn, l = links[(turn * 7919 + i * 104729) % links.length], [ax, ay] = seen(spots[l.a].x, spots[l.a].y), [bx, by] = seen(spots[l.b].x, spots[l.b].y), pull = l.near ? 0.1 : 0.34, mx = (ax + bx) / 2 + (cx - (ax + bx) / 2) * pull, my = (ay + by) / 2 + (cy - (ay + by) / 2) * pull, z = 1 - k;
        const x = z * z * ax + 2 * z * k * mx + k * k * bx, y = z * z * ay + 2 * z * k * my + k * k * by, wide = u * 0.032; g.globalAlpha = mood.thinking * Math.sin(k * Math.PI); g.drawImage(glow(hue(spots[l.a].topic)), x - wide, y - wide, wide * 2, wide * 2); g.drawImage(glow("#fff0d0"), x - wide * 0.4, y - wide * 0.4, wide * 0.8, wide * 0.8);
      }
      if (p.ripple && p.ripple.key !== rippled) { rippled = p.ripple.key; began = at; }
      const since = (at - began) / 1000, fresh = since < RIPPLE / 1000 ? spots.find((q) => q.id === p.ripple?.id) : undefined;
      if (fresh) { const [x, y] = seen(fresh.x, fresh.y), k = (since * 1000) / RIPPLE; g.strokeStyle = hue(fresh.topic); g.lineWidth = 2; g.globalAlpha = (1 - k) * 0.9; g.beginPath(); g.arc(x, y, u * (0.02 + 0.16 * k), 0, 7); g.stroke(); } // something new came in here
      const count = window as unknown as { __drawn?: number }; count.__drawn = (count.__drawn ?? 0) + 1; // for the test that counts frames
    };
    const wanted = () => dirty || (!now.current.reading && !document.hidden && (loud.does !== "off" || (now.current.hot < 0 && (now.current.busy || performance.now() - acted < AFTER)))); // under a label only his voice still moves it
    const beat = () => {
      timer = undefined; raf = requestAnimationFrame((at) => { raf = 0; if (gone || !wanted()) return; if (at - last < GAP - 1) return beat(); draw(at); timer = setTimeout(beat, GAP - 7); });
    };
    stir.current = (again, longer = 0) => { if (again) dirty = true; else acted = performance.now() + longer; // a new picture of what stands still is one frame
      if (!timer && !raf && !gone) beat(); };
    // His lamp changes without telling anybody here: four short looks a second cost nothing.
    const look = setInterval(() => { if (loud.does !== "off" && !timer && !raf && !document.hidden) stir.current(); }, 250), back = () => { if (!document.hidden) stir.current(true); };
    fit(); window.addEventListener("resize", fit); document.addEventListener("visibilitychange", back);
    return () => { gone = true; clearTimeout(timer); cancelAnimationFrame(raf); clearInterval(look); window.removeEventListener("resize", fit); document.removeEventListener("visibilitychange", back); };
  }, []);

  const find = (e: React.PointerEvent | React.MouseEvent) => under(now.current.web, (e.clientX - PLACE.x) / PLACE.w, (e.clientY - PLACE.y) / PLACE.h, 10 / PLACE.h);
  return <canvas ref={canvas} aria-hidden style={{ position: "fixed", inset: 0, width: "100vw", height: "100dvh", cursor: hot >= 0 ? "pointer" : "default" }} onPointerMove={(e) => { const i = find(e); if (i !== now.current.hot) props.onHot(i); }} onPointerLeave={() => props.onHot(-1)} onClick={(e) => { const i = find(e); if (i >= 0) props.onPick(now.current.web.spots[i].id); }} />;
}
