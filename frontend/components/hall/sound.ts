"use client";

import { useCallback, useEffect, useState } from "react";

/** Everything the hall sounds like, made here from noise and sine waves: no files. Browsers allow sound only after the first click or key press. */
const KEY = "merlin-muted";
let ctx: AudioContext | null = null, out: GainNode | null = null, noise: AudioBuffer | null = null, muted = false;

/** Twelve seconds of a low fire: a soft rumble, and crackles at uneven moments. Its end runs into its start. */
function fireBuffer(c: AudioContext) {
  const n = c.sampleRate * 12, over = c.sampleRate, b = c.createBuffer(2, n, c.sampleRate);
  for (let ch = 0; ch < 2; ch++) {
    const d = b.getChannelData(ch), raw = new Float32Array(n + over);
    let low = 0;
    for (let i = 0; i < raw.length; i++) { low = low * 0.985 + (Math.random() * 2 - 1) * 0.015; raw[i] = low * 1.5 * (0.8 + 0.2 * Math.sin((i / n) * Math.PI * 6 + ch)); }
    for (let i = 0; i < n; i++) d[i] = i < over ? raw[i] * (i / over) + raw[n + i] * (1 - i / over) : raw[i];
    for (let k = 0; k < 74; k++) {
      const at = Math.floor(Math.random() * (n - 4000)), len = 60 + Math.random() ** 2 * 900, loud = 0.05 + 0.5 * Math.random() ** 4;
      let prev = 0;
      for (let i = 0; i < len * 4; i++) { const w = Math.random() * 2 - 1, hp = w - prev * 0.6; prev = w; d[at + i] += hp * loud * Math.exp(-i / len); }
    }
  }
  return b;
}

function wake() {
  if (!ctx) {
    ctx = new AudioContext();
    out = ctx.createGain();
    out.gain.value = muted ? 0 : 1;
    out.connect(ctx.destination);
    noise = fireBuffer(ctx);
    const fire = ctx.createBufferSource(), level = ctx.createGain(), soften = ctx.createBiquadFilter();
    fire.buffer = noise; fire.loop = true;
    soften.type = "lowpass"; soften.frequency.value = 5200;
    level.gain.setValueAtTime(0, ctx.currentTime);
    level.gain.linearRampToValueAtTime(0.2, ctx.currentTime + 3);
    fire.connect(soften).connect(level).connect(out);
    fire.start();
  }
  if (!document.hidden) void ctx.resume();
}

const ready = () => (ctx && out && ctx.state === "running" ? { c: ctx, o: out, t: ctx.currentTime } : null);
function tone(from: number, to: number, peak: number, seconds: number, delay = 0, attack = 0.004) {
  const r = ready();
  if (!r) return;
  const osc = r.c.createOscillator(), v = r.c.createGain(), t = r.t + delay;
  osc.frequency.setValueAtTime(from, t);
  osc.frequency.exponentialRampToValueAtTime(to, t + Math.min(0.08, seconds));
  v.gain.setValueAtTime(0.0001, t);
  v.gain.exponentialRampToValueAtTime(peak, t + attack);
  v.gain.exponentialRampToValueAtTime(0.0001, t + seconds);
  osc.connect(v).connect(r.o);
  osc.start(t);
  osc.stop(t + seconds + 0.02);
}
/** Three knuckles on oak. */
export const knock = (at: number[]) => at.forEach((k) => [[96, 0.26, 0.16], [173, 0.14, 0.09], [410, 0.04, 0.03]].forEach(([f, g, d]) => tone(f * 1.25, f, g, d, k)));
/** The door falling shut. */
export const thud = () => { tone(92, 44, 0.3, 0.42); tone(190, 110, 0.08, 0.12); };
/** The orb taking the letter in: a low bell with a few high partials. */
export const chime = () => [[196, 0.13, 2.4], [392, 0.07, 1.9], [587, 0.045, 1.6], [988, 0.02, 1.1]].forEach(([f, g, d], i) => tone(f, f, g, d, i * 0.03, 0.012));
/** Air rushing past, rising and then falling. */
export function whoosh(seconds: number) {
  const r = ready();
  if (!r || !noise) return;
  const s = r.c.createBufferSource(), f = r.c.createBiquadFilter(), v = r.c.createGain();
  s.buffer = noise; s.playbackRate.value = 2.4;
  f.type = "bandpass"; f.Q.value = 0.9;
  f.frequency.setValueAtTime(260, r.t);
  f.frequency.exponentialRampToValueAtTime(1500, r.t + seconds * 0.45);
  f.frequency.exponentialRampToValueAtTime(420, r.t + seconds);
  v.gain.setValueAtTime(0.0001, r.t);
  v.gain.exponentialRampToValueAtTime(0.75, r.t + seconds * 0.3);
  v.gain.exponentialRampToValueAtTime(0.0001, r.t + seconds);
  s.connect(f).connect(v).connect(r.o);
  s.start(r.t, 2, seconds * 3);
}

/** Starts the fire at the first click or key press, pauses it in a hidden tab, and remembers whether it was muted. */
export function useSound() {
  const [off, setOff] = useState(false);
  useEffect(() => {
    try { muted = localStorage.getItem(KEY) === "1"; } catch { /* storage is blocked: start with sound */ }
    setOff(muted);
    const hidden = () => { if (ctx) void (document.hidden ? ctx.suspend() : ctx.resume()); };
    window.addEventListener("pointerdown", wake);
    window.addEventListener("keydown", wake);
    document.addEventListener("visibilitychange", hidden);
    return () => {
      window.removeEventListener("pointerdown", wake);
      window.removeEventListener("keydown", wake);
      document.removeEventListener("visibilitychange", hidden);
      void ctx?.close();
      ctx = out = noise = null;
    };
  }, []);
  const toggle = useCallback(() => {
    muted = !muted;
    setOff(muted);
    if (ctx && out) out.gain.setTargetAtTime(muted ? 0 : 1, ctx.currentTime, 0.12);
    try { localStorage.setItem(KEY, muted ? "1" : "0"); } catch { /* not remembered, still works */ }
  }, []);
  return { off, toggle };
}
