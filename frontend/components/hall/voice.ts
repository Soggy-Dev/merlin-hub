"use client";

import { useEffect, useSyncExternalStore } from "react";
import { hushed } from "./sound";
import { loud } from "./music";
import { brace, heard, speaker } from "./ears";

/** The voice of Merlin and of the banker. It is made on this computer, one sentence at a time, so the first is heard while the next is still being made. */
export const HERE = process.env.NEXT_PUBLIC_BRIEFING_URL || "http://127.0.0.1:8787";
export type Who = "merlin" | "banker";
export interface Manner { voice: string; banker: string; listen: boolean; captions: boolean; game?: string; warm?: { ready: boolean; model: boolean; why: string } | null; volume: number; banker_volume: number; speed: number; banker_speed: number; ears: string; muted: boolean; quiet: boolean; from: string; to: string; hush: boolean; here: boolean; hears: boolean; locked: boolean; choices: { id: string; name: string }[]; banker_choices: { id: string; name: string }[] }
interface State { manner: Manner | null; speaking: string; trouble: string }
let state: State = { manner: null, speaking: "", trouble: "" };
const listeners = new Set<() => void>();
const set = (s: Partial<State>) => { state = { ...state, ...s }; listeners.forEach((l) => l()); };

const ask = async (path: string, body?: unknown) => {
  const r = await fetch(`${HERE}/private/${path}`, { cache: "no-store", signal: AbortSignal.timeout(60_000), ...(body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }) });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || "The voice isn’t answering.");
  return r;
};
let readAt = 0;
export const readManner = async () => { try { set({ manner: await (await ask("voice")).json() }); readAt = Date.now(); } catch { set({ manner: null }); } };
export const tune = async (b: Partial<Manner>) => {
  if (state.manner) set({ manner: { ...state.manner, ...b } });
  const loudness = whose === "banker" ? b.banker_volume : b.volume; if (level && loudness != null) level.gain.value = loudness / 100;
  if (b.muted) stop();
  try { set({ manner: await (await ask("voice", b)).json() }); } catch { void readManner(); }
};

let ctx: AudioContext | null = null, level: GainNode | null = null, ear: AnalyserNode | null = null, turn = 0, whose: Who = "merlin", raf = 0, until = 0; // `until`: when the sound that was scheduled last is over, by the clock of the sound card
const late = () => 1000 * (ctx?.outputLatency || 0);
const sounding = new Set<AudioBufferSourceNode>();
function listen() { // how loud the voice is at this moment, for the orb
  const d = new Uint8Array(ear!.fftSize); ear!.getByteTimeDomainData(d);
  let sum = 0; for (const x of d) sum += ((x - 128) / 128) ** 2;
  loud.voice = Math.min(1, Math.sqrt(sum / d.length) * 5.5); raf = requestAnimationFrame(listen);
}
export function stop() {
  turn++; for (const s of sounding) s.stop(); sounding.clear(); heard(false, late()); until = 0; cancelAnimationFrame(raf); loud.voice = 0;
  if (state.speaking) set({ speaking: "" });
}
/** Which loudspeaker the voices come from. One that is gone is the Windows default again. */
export const CHOICE = typeof AudioContext !== "undefined" && "setSinkId" in AudioContext.prototype;
export async function through() { const c = ctx as (AudioContext & { setSinkId?: (id: string) => Promise<void>; sinkId?: string }) | null, id = speaker(); if (c?.setSinkId && c.sinkId !== id) await c.setSinkId(id).catch(() => c.setSinkId!("").catch(() => {})); }
/** Plays a recording back once, as it was heard. */
export async function replay(frames: Float32Array[], rate: number) {
  stop(); whose = "merlin"; ready(); await through(); await ctx!.resume(); level!.gain.value = 1;
  const n = frames[0]?.length ?? 0, sound = ctx!.createBuffer(1, Math.max(1, n * frames.length), rate); frames.forEach((f, i) => sound.getChannelData(0).set(f, i * n)); await play(sound, turn);
}
const ready = () => { if (!ctx) { ctx = new AudioContext(); level = ctx.createGain(); ear = ctx.createAnalyser(); ear.fftSize = 512; level.connect(ear).connect(ctx.destination); } };
const full = () => (whose === "banker" ? state.manner?.banker_volume : state.manner?.volume) ?? 80;
/** Softer while somebody seems to speak, so that they are heard better, and as before if it was nothing. */
export const duck = (on: boolean) => { if (ctx && level && state.speaking) level.gain.setTargetAtTime((full() / 100) * (on ? 0.25 : 1), ctx.currentTime, 0.04); };
/** Begins exactly when the piece before it is over: that is known to the sound card beforehand, while a message that something has ended comes late, and is heard as a hitch. */
const play = (sound: AudioBuffer, mine: number) => new Promise<void>((done) => { if (mine !== turn) return done(); const s = ctx!.createBufferSource(); s.buffer = sound; s.connect(level!); s.onended = () => { if (sounding.delete(s) && !sounding.size) heard(false, late()); done(); }; sounding.add(s); heard(true); const at = Math.max(ctx!.currentTime, until); until = at + sound.duration; s.start(at); });

const make = async (p: string, how: { who?: Who; voice?: string; sample?: boolean; line?: string }) => ctx!.decodeAudioData(await (await ask("say", { text: p, who: how.who, voice: how.voice, sample: how.sample, line: how.line })).arrayBuffer());
/** The sound of what he says next, made while he is still speaking, so that one sentence follows the other without a gap. */
export const early = (text: string, who: Who) => { ready(); const sound = make(text, { who }); sound.catch(() => {}); return sound; };

/** Says it. `made`: the sound of the first part, if there is one already. `line`: one of the short lines that are ready, `parts`: the text as the briefing has already cut it. `by`: when he says "one moment" first if the sound isn't there yet. `unasked`: not in quiet hours, and not if the browser won't allow sound yet. Tells whether it was said to the end. */
export async function speak(id: string, text: string, how: { unasked?: boolean; who?: Who; voice?: string; sample?: boolean; line?: "thinking" | "called"; parts?: string[]; made?: Promise<AudioBuffer> | null; by?: number; begun?: () => void } = {}): Promise<boolean> {
  stop(); const mine = turn;
  if (!state.manner || Date.now() - readAt > 15_000) await readManner(); const m = state.manner; // the open hall reads it every ten seconds
  if (mine !== turn) return false;
  if (!m?.here) { if (!how.unasked) set({ trouble: m ? "The voice isn’t installed on this computer." : "The briefing program isn’t answering, so nothing can be read aloud." }); return false; }
  if (how.unasked && (m.hush || m.muted || hushed())) return false;
  if (m.muted || hushed()) { set({ trouble: m.muted ? "The voice is muted. Turn it on under the bell." : "The hall’s sound is off. Turn it on at the bottom right." }); return false; }
  set({ trouble: "", speaking: id }); brace();
  try {
    ready(); await through(); whose = how.who ?? "merlin";
    if (ctx!.state !== "running") await Promise.race([ctx!.resume(), new Promise((r) => setTimeout(r, 600))]);
    if (ctx!.state !== "running") throw new Error("The browser only allows sound after a click.");
    level!.gain.cancelScheduledValues(0); level!.gain.value = full() / 100;
    const parts: string[] = how.sample ? ["sample"] : how.line ? ["line"] : how.parts ?? (await (await ask("words", { text: text.slice(0, 30_000) })).json()).parts;
    let next = parts.length ? how.made?.catch(() => make(parts[0], how)) ?? make(parts[0], how) : null; cancelAnimationFrame(raf); raf = requestAnimationFrame(listen);
    if (next && how.by && !(await Promise.race([next.then(() => true), new Promise<boolean>((r) => setTimeout(() => r(false), Math.max(0, how.by! - Date.now())))])) && mine === turn)
      await play(await ctx!.decodeAudioData(await (await ask("say", { text: "", who: how.who, line: "thinking" })).arrayBuffer()), mine);
    let heard: Promise<void> = Promise.resolve(), before = heard; // each piece is made while the one before is heard, and handed over as soon as it is there
    for (let i = 0; next && mine === turn; i++) {
      const sound = await next; next = i + 1 < parts.length && mine === turn ? make(parts[i + 1], how) : null; next?.catch(() => {});
      if (!i && mine === turn) how.begun?.();
      await before; before = heard; heard = play(sound, mine); // never more than one waits its turn, so stopping him wastes little
    }
    await heard;
    if (mine !== turn) return false;
    stop(); return true;
  } catch (e) { if (mine === turn) { stop(); if (!how.unasked) set({ trouble: (e as Error).message }); } return false; }
}

/** The first time the hall opens on a day, Merlin gives the briefing. It waits a little for what is still being read, and for the first click if the browser wants one. */
export function useDaily(ready: boolean) {
  useEffect(() => {
    if (!ready) return;
    let gone = false, wake: (() => void) | null = null;
    const off = () => { if (wake) for (const k of ["pointerup", "keyup"]) window.removeEventListener(k, wake); wake = null; };
    const go = async () => {
      try {
        await ask("place?open=1"); let d = { day: "", text: "", said: true, waiting: false };
        for (let i = 0; i < 12 && !gone; i++) { d = await (await ask("spoken")).json(); if (d.said || (i && !d.waiting)) break; await new Promise((r) => setTimeout(r, i ? 1500 : 700)); }
        if (gone || d.said) return;
        const say = async () => {
          const talk = speak("daily", d.text, { unasked: true, begun: () => { void ask("spoken", { day: d.day }).catch(() => {}); off(); } });
          await talk;
        };
        await readManner(); if (gone || !state.manner?.here || state.manner.hush || state.manner.muted || hushed()) return; // it stays under the bell, and is said at the next opening outside quiet hours
        wake = () => { if (!state.speaking) void say(); }; for (const k of ["pointerup", "keyup"]) window.addEventListener(k, wake);
        await say();
      } catch { /* the briefing isn't running: the hall opens all the same */ }
    };
    void go();
    return () => { gone = true; off(); };
  }, [ready]);
}

const subscribe = (l: () => void) => { listeners.add(l); return () => { listeners.delete(l); }; }, first: State = state;
export const useVoice = () => useSyncExternalStore(subscribe, () => state, () => first);
/** Escape silences whoever speaks before it closes anything. */
export function useHush() {
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key === "Escape" && state.speaking) { e.preventDefault(); e.stopImmediatePropagation(); stop(); } };
    window.addEventListener("keydown", key, true); void readManner();
    return () => { window.removeEventListener("keydown", key, true); stop(); };
  }, []);
}
