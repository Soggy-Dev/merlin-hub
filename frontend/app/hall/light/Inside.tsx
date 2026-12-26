"use client";

import { useEffect, useRef } from "react";
import { dance, loud } from "@/components/hall/music";
import type { Node, Web } from "@/components/hall/web";
import { orbOn, type Mood, type Orb, type Wish } from "./orb";

/** What is pointed at: a light, or the middle of a topic. */
export interface Hot { node: Node | null; topic: number }
interface Props extends Wish { hot: Hot | null; busy: boolean; label: React.RefObject<HTMLElement | null>; onHot: (h: Hot | null) => void; onPick: (n: Node | null) => void; onMood: (m: Mood) => void; onBlind: () => void }
/** What Merlin really does, by the lamp of the talk button; while something is audited or researched he is at work too. */
const moodOf = (busy: boolean): Mood => (loud.does === "speaking" ? "Speaking" : loud.does === "thinking" ? "Thinking" : loud.does === "off" ? (busy ? "Thinking" : "Ready") : "Listening");

/** The orb from inside. All drawing is in orb.ts; this hands it what the page knows, and tells the page what is pointed at. */
export default function Inside(props: Props) {
  const canvas = useRef<HTMLCanvasElement>(null), now = useRef(props), orb = useRef<Orb | null>(null); now.current = props;
  const { web, lit, rest, aside, still, go, busy, hot } = props;
  useEffect(() => { orb.current?.wake(); }, [web, lit, rest, aside, still, go, busy]);

  useEffect(() => {
    let told: Mood = "Ready", at = 0;
    const tell = () => { const m = moodOf(now.current.busy), work = m === "Thinking" && loud.does === "off"; if (m !== told) { told = m; at = performance.now(); now.current.onMood(m); } return work && performance.now() - at > 14_000 ? "Ready" : m; }; // an audit can take minutes: the orb shows it, and then rests
    const follow = () => { const { hot, web, label } = now.current, l = label.current, o = orb.current; if (!hot || !l || !o || !web.topics[hot.topic]) return; const [x, y] = o.at(hot.node?.p ?? web.topics[hot.topic].p), w = l.offsetWidth; l.style.transform = `translate(${Math.round(Math.min(innerWidth - w - 12, Math.max(12, x - w / 2)))}px,${Math.round(y > 120 ? y - l.offsetHeight - 22 : y + 24)}px)`; };
    follows.current = follow;
    try { orb.current = orbOn(canvas.current!, () => now.current, tell, (dt) => Math.min(1, dance(dt).low * 1.15), follow); } catch (e) { console.error("The orb can't be drawn:", e); }
    if (!orb.current) now.current.onBlind();
    const look = setInterval(() => { if (tell() !== "Ready" && !now.current.rest) orb.current?.wake(); }, 200); // at rest nobody tells the orb that he was called: five looks a second cost nothing
    return () => { clearInterval(look); orb.current?.end(); orb.current = null; };
  }, []);
  const follows = useRef(() => {}); useEffect(() => follows.current(), [hot]);

  const point = (e: React.PointerEvent) => { const o = orb.current; if (!o) return; o.point(e.clientX, e.clientY); const h = o.under(e.clientX, e.clientY), was = now.current.hot; if (h?.node !== was?.node || h?.topic !== was?.topic) props.onHot(h); };
  return <canvas ref={canvas} aria-hidden style={{ position: "fixed", inset: 0, width: "100%", height: "100%", display: "block", cursor: hot ? "pointer" : "default" }} onPointerMove={point} onPointerLeave={() => props.onHot(null)} onClick={(e) => props.onPick(orb.current?.under(e.clientX, e.clientY)?.node ?? null)} />;
}
