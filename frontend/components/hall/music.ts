"use client";

import { useCallback, useEffect, useState } from "react";

const URL_ = process.env.NEXT_PUBLIC_BRIEFING_URL || "http://127.0.0.1:8787", KEY = "merlin-music"; // on this computer only
/** How loud the music is right now, 0 to 1: bass, middle, treble. All 0 while the switch is off, and then the orb is as it always was. */
const heard = { low: 0, mid: 0, high: 0 };
/** How loud Merlin is right now; the orb pulses with the words too. */
export const loud: { voice: number; does: "off" | "opening" | "listening" | "thinking" | "speaking" } = { voice: 0, does: "off" }; // `does`: the lamp of the talk button
export const shown = { low: 0, mid: 0, high: 0, beat: 0, mean: 0 };

/** Once per frame: rises at once with a beat, falls back softly. */
export function dance(dt: number) {
  const fall = 1 - Math.exp(-dt * 7), rise = 1 - Math.exp(-dt * 30);
  for (const k of ["low", "mid", "high"] as const) { const now = Math.max(heard[k], k === "high" ? 0 : loud.voice * (k === "low" ? 0.9 : 0.6)); shown[k] += (now - shown[k]) * (now > shown[k] ? rise : fall); }
  shown.mean += (shown.low - shown.mean) * (1 - Math.exp(-dt * 1.4));
  shown.beat = Math.max(0, shown.low - shown.mean) * 1.6 + shown.low * 0.25;
  return shown;
}
const quiet = () => { heard.low = heard.mid = heard.high = 0; };

/** The switch. `null` while the program that measures the music is not running: there is nothing to switch then. */
export function useMusic(allowed: boolean) {
  const [here, setHere] = useState(false), [on, setOn] = useState(false);
  useEffect(() => { try { setOn(localStorage.getItem(KEY) === "1"); } catch { /* storage is blocked: off */ } }, []);
  useEffect(() => {
    if (!allowed || here) return;
    let gone = false;
    const look = async () => { try { const a = await (await fetch(`${URL_}/health`, { signal: AbortSignal.timeout(4000) })).json(); if (!gone && a.music) setHere(true); } catch { /* not running: look again later */ } };
    void look(); const every = setInterval(look, 60_000);
    return () => { gone = true; clearInterval(every); };
  }, [allowed, here]);
  useEffect(() => {
    if (!allowed || !here || !on) return;
    let line: EventSource | null = null, again: ReturnType<typeof setTimeout> | undefined;
    const stop = () => { clearTimeout(again); line?.close(); line = null; quiet(); };
    const start = () => {
      stop(); if (document.hidden) return; // nothing listens while the hall is out of sight
      line = new EventSource(`${URL_}/music`);
      line.onmessage = (e) => { const [low, mid, high] = JSON.parse(e.data) as number[]; heard.low = low; heard.mid = mid; heard.high = high; };
      line.onerror = () => { stop(); again = setTimeout(start, 10_000); };
    };
    start(); document.addEventListener("visibilitychange", start);
    return () => { document.removeEventListener("visibilitychange", start); stop(); };
  }, [allowed, here, on]);
  const toggle = useCallback(() => setOn((v) => { try { localStorage.setItem(KEY, v ? "0" : "1"); } catch { /* not remembered */ } return !v; }), []);
  return { music: here && allowed ? on : null, toggleMusic: toggle };
}
