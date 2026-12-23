"use client";

import { useCallback, useEffect, useState } from "react";

/** Everything the hall sounds like, made here from noise and sine waves: no files. Browsers allow sound only after the first click or key press. */
const KEY = "merlin-muted";
let ctx: AudioContext | null = null, out: GainNode | null = null, noise: AudioBuffer | null = null, muted = false;

/** Twelve seconds of a low fire: a soft rumble, and crackles at uneven moments. Its end runs into its start. Made in small steps, because all at once it holds up the picture for a fifth of a second. */
function* fireBuffer(): Generator<undefined, AudioBuffer> {
  const rate = 48000, n = rate * 12, over = rate, b = new AudioBuffer({ numberOfChannels: 2, length: n, sampleRate: rate }), pause = (i: number) => i % 24000 === 23999;
  for (let ch = 0; ch < 2; ch++) {
    const d = b.getChannelData(ch), raw = new Float32Array(n + over);
    let low = 0;
    for (let i = 0; i < raw.length; i++) { low = low * 0.985 + (Math.random() * 2 - 1) * 0.015; raw[i] = low * 1.5 * (0.8 + 0.2 * Math.sin((i / n) * Math.PI * 6 + ch)); if (pause(i)) yield; }
    for (let i = 0; i < n; i++) { d[i] = i < over ? raw[i] * (i / over) + raw[n + i] * (1 - i / over) : raw[i]; if (pause(i)) yield; }
    for (let k = 0; k < 74; k++) {
      const at = Math.floor(Math.random() * (n - 4000)), len = 60 + Math.random() ** 2 * 900, loud = 0.05 + 0.5 * Math.random() ** 4;
      let prev = 0;
      for (let i = 0; i < len * 4; i++) { const w = Math.random() * 2 - 1, hp = w - prev * 0.6; prev = w; d[at + i] += hp * loud * Math.exp(-i / len); }
      if (k % 8 === 7) yield;
    }
  }
  return b;
}

/** Whether the hall's own sound is off. */
export const hushed = () => muted;

let making = false;
/** Prepares the fire while the hall opens; it starts to burn as soon as it is ready and sound is allowed. */
function kindle() {
  if (noise || making) return;
  making = true;
  const steps = fireBuffer(), step = () => { const s = steps.next(); if (!s.done) { setTimeout(step, 6); return; } noise = s.value; making = false; burn(); };
  setTimeout(step, 300);
}
let burning = false;
function burn() {
  if (!ctx || !out || !noise || burning) return;
  burning = true;
  const fire = ctx.createBufferSource(), level = ctx.createGain(), soften = ctx.createBiquadFilter();
  fire.buffer = noise; fire.loop = true;
  soften.type = "lowpass"; soften.frequency.value = 5200;
  level.gain.setValueAtTime(0, ctx.currentTime);
  level.gain.linearRampToValueAtTime(0.2, ctx.currentTime + 3);
  fire.connect(soften).connect(level).connect(out);
  fire.start();
}

function wake() {
  if (!ctx) {
    ctx = new AudioContext();
    out = ctx.createGain();
    out.gain.value = muted ? 0 : 1;
    out.connect(ctx.destination);
    burn();
  }
  if (!document.hidden) void ctx.resume();
}

const ready = () => (ctx && out && noise && ctx.state === "running" ? { c: ctx, o: out, t: ctx.currentTime } : null);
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
function hiss(seconds: number, pitch: number, peak: number) {
  const r = ready();
  if (!r || !noise) return;
  const s = r.c.createBufferSource(), f = r.c.createBiquadFilter(), v = r.c.createGain();
  s.buffer = noise; s.playbackRate.value = 3; f.type = "bandpass"; f.frequency.value = pitch; f.Q.value = 0.7;
  v.gain.setValueAtTime(peak * 2.4, r.t); v.gain.exponentialRampToValueAtTime(0.0001, r.t + seconds);
  s.connect(f).connect(v).connect(r.o); s.start(r.t, Math.random() * 8, seconds * 4);
}
/** Three knuckles on oak. */
export const knock = (at: number[]) => at.forEach((k) => [[96, 0.26, 0.16], [173, 0.14, 0.09], [410, 0.04, 0.03]].forEach(([f, g, d]) => tone(f * 1.25, f, g, d, k)));
/** The door slammed: a deep blow, the boards, and the iron on them. */
export const slam = () => { tone(88, 38, 0.5, 0.6); tone(170, 92, 0.2, 0.2); tone(420, 300, 0.05, 0.09); hiss(0.12, 700, 0.5); tone(1240, 1180, 0.012, 0.3, 0.02); };
/** Something heavy set down. */
export const thump = (delay = 0) => { tone(104, 52, 0.24, 0.3, delay); tone(230, 150, 0.05, 0.09, delay); };
/** Paper on stone. */
export const slap = (hard: number) => { hiss(0.07, 2600, 0.5 * hard); tone(210, 120, 0.05 * hard, 0.07); };
/** Parchment catching fire. */
export function blaze(seconds: number) {
  const r = ready();
  if (!r || !noise) return;
  const s = r.c.createBufferSource(), f = r.c.createBiquadFilter(), v = r.c.createGain();
  s.buffer = noise; s.playbackRate.value = 1.7; f.type = "lowpass"; f.frequency.setValueAtTime(300, r.t); f.frequency.exponentialRampToValueAtTime(3200, r.t + 0.22); f.frequency.exponentialRampToValueAtTime(700, r.t + seconds);
  v.gain.setValueAtTime(0.0001, r.t); v.gain.exponentialRampToValueAtTime(1.5, r.t + 0.12); v.gain.exponentialRampToValueAtTime(0.0001, r.t + seconds);
  s.connect(f).connect(v).connect(r.o); s.start(r.t, Math.random() * 6, seconds * 2);
}
/** Hammer on iron. */
export const clink = (delay = 0) => [[2140, 0.05, 0.5], [3370, 0.028, 0.36], [5120, 0.012, 0.2]].forEach(([f, g, d]) => tone(f, f, g, d, delay, 0.002));
/** Light gathering. */
export const shimmer = () => [523, 659, 784, 1047, 1319].forEach((f, i) => tone(f, f * 1.004, 0.022, 1.1, i * 0.09, 0.05));
/** A coin struck by a thumb, or set down on others. */
export const ping = (loud = 1) => [[2640, 0.05, 0.9], [4120, 0.026, 0.6], [6350, 0.012, 0.35]].forEach(([f, g, d]) => tone(f, f * 0.998, g * loud, d * (0.35 + 0.65 * loud), 0, 0.002));
/** A ring of keys, shaken. */
export const jingle = () => [0, 0.07, 0.13, 0.24, 0.31, 0.42].forEach((d, i) => { const f = [3150, 4200, 3620, 4750, 3300, 3900][i]; tone(f, f * 0.996, 0.016, 0.22, d, 0.002); tone(f * 1.51, f * 1.5, 0.007, 0.14, d + 0.01, 0.002); });
/** Keys. */
export const tick = (delay = 0) => tone(1500, 900, 0.022, 0.03, delay, 0.001);
/** Two short notes, as an old radio gives between messages. */
export const beep = (hz: number) => { tone(hz, hz, 0.03, 0.09, 0, 0.006); tone(hz * 1.5, hz * 1.5, 0.024, 0.12, 0.11, 0.006); };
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
    kindle();
    if (matchMedia("(display-mode: standalone)").matches) wake(); // the desktop window may play from the start
    const hidden = () => { if (ctx) void (document.hidden ? ctx.suspend() : ctx.resume()); };
    window.addEventListener("pointerdown", wake);
    window.addEventListener("keydown", wake);
    document.addEventListener("visibilitychange", hidden);
    return () => {
      window.removeEventListener("pointerdown", wake);
      window.removeEventListener("keydown", wake);
      document.removeEventListener("visibilitychange", hidden);
      void ctx?.close();
      ctx = out = null; burning = false;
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
