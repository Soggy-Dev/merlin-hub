"use client";

import { useCallback, useEffect, useState } from "react";
import { heard } from "./ears";

/** The hall's short effects, made here from noise and sine waves: no files, and nothing that goes on in the background. Browsers allow sound only after the first click or key press.
 *  All of them go through `begin`: none starts while the owner talks, one that sounds stops as soon as he begins, and the microphone is told of each (see ears.ts), so that it never counts as his voice. */
const KEY = "merlin-muted";
const SOFT = 0.5, LONGEST = 0.9; // how loud all of them are, and the most seconds that one may last
let ctx: AudioContext | null = null, out: GainNode | null = null, noise: AudioBuffer | null = null, muted = false, allowed = false;
let ends = 0, check: ReturnType<typeof setTimeout> | undefined; // when the last one is over, by the clock of the sound card
const playing = new Set<AudioScheduledSourceNode>(), talkers = new Set<string>();

/** Whether the hall's own sound is off. */
export const hushed = () => muted;
/** Somebody talks to him, by the button (`held`) or in the open hall (`speech`): what sounds stops, and nothing starts until it is over. */
export function talking(how: "held" | "speech", on: boolean) { if (on) { talkers.add(how); quiet(); } else talkers.delete(how); }

/** All of it is over: the microphone is as it was, and the sound card may sleep. */
function rest() { clearTimeout(check); check = undefined; playing.clear(); heard(false, 1000 * (ctx?.outputLatency || 0), "effect"); void ctx?.suspend().catch(() => {}); }
function watch(late = 0) { check = setTimeout(() => { const left = ctx ? ends - ctx.currentTime : 0; if (left > 0 && late < 40) watch(late + 1); else rest(); }, ctx ? Math.max(50, (ends - ctx.currentTime) * 1000 + 40) : 0); } // `late`: a sound card that never starts isn't waited for
/** Fades out what sounds, in a twentieth of a second. */
function quiet() {
  if (!ctx || !out || !check) return;
  out.gain.setTargetAtTime(0, ctx.currentTime, 0.012); ends = ctx.currentTime + 0.05; for (const s of playing) s.stop(ends);
  clearTimeout(check); watch();
}
function wake() {
  if (allowed) return;
  if (!ctx) { ctx = new AudioContext(); out = ctx.createGain(); out.gain.value = SOFT; out.connect(ctx.destination); }
  const mine = ctx; void mine.resume().then(() => { if (mine === ctx && !allowed) { allowed = true; if (!check) void mine.suspend().catch(() => {}); } }, () => {});
}
/** The one way to a sound: null when there may be none now. */
function begin(seconds: number) {
  if (!ctx || !out || !allowed || muted || talkers.size || document.hidden) return null;
  const t = ctx.currentTime; if (!check) { heard(true, 0, "effect"); out.gain.cancelScheduledValues(0); out.gain.value = SOFT; ends = 0; void ctx.resume().catch(() => {}); }
  ends = Math.max(ends, t + seconds); clearTimeout(check); watch();
  return { c: ctx, o: out, t };
}
const keep = <S extends AudioScheduledSourceNode>(s: S) => { playing.add(s); s.onended = () => playing.delete(s); return s; };
function tone(from: number, to: number, peak: number, seconds: number, delay = 0, attack = 0.004) {
  const long = Math.min(seconds, LONGEST - delay), r = long > 0 ? begin(delay + long) : null;
  if (!r) return;
  const osc = keep(r.c.createOscillator()), v = r.c.createGain(), t = r.t + delay;
  osc.frequency.setValueAtTime(from, t);
  osc.frequency.exponentialRampToValueAtTime(to, t + Math.min(0.08, long));
  v.gain.setValueAtTime(0.0001, t);
  v.gain.exponentialRampToValueAtTime(peak, t + attack);
  v.gain.exponentialRampToValueAtTime(0.0001, t + long);
  osc.connect(v).connect(r.o);
  osc.start(t);
  osc.stop(t + long);
}
/** Noise through one filter, for whatever rushes, rustles or burns. `pitch` and `loud`: [value, at which part of the time] */
function rush(seconds: number, type: BiquadFilterType, q: number, pitch: [number, number][], loud: [number, number][]) {
  const long = Math.min(seconds, LONGEST), r = begin(long);
  if (!r) return;
  if (!noise) { noise = new AudioBuffer({ length: 48000, sampleRate: 48000 }); const d = noise.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1; } // one second of it, made for the first effect that needs it
  const s = keep(r.c.createBufferSource()), f = r.c.createBiquadFilter(), v = r.c.createGain();
  s.buffer = noise; f.type = type; f.Q.value = q;
  pitch.forEach(([x, k], i) => (i ? f.frequency.exponentialRampToValueAtTime(x, r.t + k * long) : f.frequency.setValueAtTime(x, r.t)));
  loud.forEach(([x, k], i) => (i ? v.gain.exponentialRampToValueAtTime(x, r.t + k * long) : v.gain.setValueAtTime(x, r.t)));
  s.connect(f).connect(v).connect(r.o); s.start(r.t, Math.random() * (1 - long), long);
}
const hiss = (seconds: number, pitch: number, peak: number) => rush(seconds, "bandpass", 0.7, [[pitch, 0]], [[peak, 0], [0.0001, 1]]);
/** The door slammed: a deep blow, the boards, and the iron on them. */
export const slam = () => { tone(88, 38, 0.3, 0.5); tone(170, 92, 0.12, 0.2); tone(420, 300, 0.04, 0.09); hiss(0.12, 700, 0.12); tone(1240, 1180, 0.012, 0.3, 0.02); };
/** Something heavy set down. */
export const thump = (delay = 0) => { tone(104, 52, 0.2, 0.3, delay); tone(230, 150, 0.05, 0.09, delay); };
/** Paper on stone. */
export const slap = (hard: number) => { hiss(0.07, 2600, 0.14 * hard); tone(210, 120, 0.05 * hard, 0.07); };
/** Parchment catching fire. */
export const blaze = (seconds: number) => rush(seconds, "lowpass", 0.7, [[300, 0], [2600, 0.2], [600, 1]], [[0.0001, 0], [0.1, 0.15], [0.0001, 1]]);
/** Hammer on iron. */
export const clink = (delay = 0) => [[2140, 0.05, 0.4], [3370, 0.028, 0.3], [5120, 0.012, 0.2]].forEach(([f, g, d]) => tone(f, f, g, d, delay, 0.002));
/** Light gathering. */
export const shimmer = () => [523, 659, 784, 1047, 1319].forEach((f, i) => tone(f, f * 1.004, 0.024, 0.55, i * 0.07, 0.04));
/** A coin struck by a thumb, or set down on others. */
export const ping = (loud = 1) => [[2640, 0.05, 0.6], [4120, 0.026, 0.4], [6350, 0.012, 0.25]].forEach(([f, g, d]) => tone(f, f * 0.998, g * loud, d * (0.35 + 0.65 * loud), 0, 0.002));
/** A ring of keys, shaken. */
export const jingle = () => [0, 0.07, 0.13, 0.24, 0.31, 0.42].forEach((d, i) => { const f = [3150, 4200, 3620, 4750, 3300, 3900][i]; tone(f, f * 0.996, 0.016, 0.22, d, 0.002); tone(f * 1.51, f * 1.5, 0.007, 0.14, d + 0.01, 0.002); });
/** Keys. */
export const tick = (delay = 0) => tone(1500, 900, 0.022, 0.03, delay, 0.001);
/** Two short notes, as an old radio gives between messages. */
export const beep = (hz: number) => { tone(hz, hz, 0.03, 0.09, 0, 0.006); tone(hz * 1.5, hz * 1.5, 0.024, 0.12, 0.11, 0.006); };
/** The orb taking the letter in: a low bell with a few high partials. */
export const chime = () => [[196, 0.12, 0.9], [392, 0.07, 0.8], [587, 0.045, 0.7], [988, 0.02, 0.5]].forEach(([f, g, d], i) => tone(f, f, g, d, i * 0.03, 0.012));
/** Air rushing past, rising and then falling. */
export const whoosh = (seconds: number) => rush(Math.min(seconds, 0.7), "bandpass", 0.9, [[260, 0], [1500, 0.45], [420, 1]], [[0.0001, 0], [0.09, 0.3], [0.0001, 1]]);

if (process.env.NEXT_PUBLIC_EFFECTS && typeof window !== "undefined") Object.assign(window, { __effects: { wake, slam, chime, whoosh, clink, blaze, thump, shimmer, jingle, tick, beep, slap, ping } }); // only in the build for tools/hall_ears.py, which plays them at certain moments

/** Allows sound at the first click or key press, and remembers whether it was turned off. */
export function useSound() {
  const [off, setOff] = useState(false);
  useEffect(() => {
    try { muted = localStorage.getItem(KEY) === "1"; } catch { /* storage is blocked: start with sound */ }
    setOff(muted);
    if (matchMedia("(display-mode: standalone)").matches) wake(); // the desktop window may play from the start
    const hidden = () => { if (document.hidden) quiet(); };
    window.addEventListener("pointerdown", wake);
    window.addEventListener("keydown", wake);
    document.addEventListener("visibilitychange", hidden);
    return () => {
      window.removeEventListener("pointerdown", wake);
      window.removeEventListener("keydown", wake);
      document.removeEventListener("visibilitychange", hidden);
      if (check) rest();
      void ctx?.close().catch(() => {});
      ctx = out = null; allowed = false;
    };
  }, []);
  const toggle = useCallback(() => {
    muted = !muted;
    setOff(muted);
    if (muted) quiet();
    try { localStorage.setItem(KEY, muted ? "1" : "0"); } catch { /* not remembered, still works */ }
  }, []);
  return { off, toggle };
}
