import { useSyncExternalStore } from "react";

/** The microphone, and nothing else that listens. What it hears stays in the page's memory until it goes to the speech model on this computer; no part of it is ever saved. */
export const RATE = 16000, FRAME = 512; // 32 ms

const WORKLET = `registerProcessor("merlin-ear", class extends AudioWorkletProcessor { constructor() { super(); this.b = new Float32Array(${FRAME}); this.n = 0; } process(input) { const c = input[0][0]; if (c) for (let i = 0; i < c.length; i++) { this.b[this.n++] = c[i]; if (this.n === ${FRAME}) { this.port.postMessage(this.b.slice()); this.n = 0; } } return true; } });`;

export interface Device { id: string; label: string }
/** What is chosen for this browser. Devices have other ids in every browser, so this stays here and not with the rest of the settings. */
export interface Hearing { mic: Device | null; out: Device | null; sense: number; clean: boolean; key: { code: string; name: string } }
const FIRST: Hearing = { mic: null, out: null, sense: 50, clean: true, key: { code: "Space", name: "Space bar" } }, KEPT = "merlin-hearing";
interface Known { hearing: Hearing; mics: Device[]; outs: Device[]; usual: string; usualOut: string }
let known: Known = { hearing: FIRST, mics: [], outs: [], usual: "", usualOut: "" }, watching = false;
const listeners = new Set<() => void>(), put = (k: Partial<Known>) => { known = { ...known, ...k }; listeners.forEach((l) => l()); };
const plain = (label: string) => label.replace(/^(Default|Communications) - /, "").replace(/ \([0-9a-f]{4}:[0-9a-f]{4}\)$/, "");

/** The microphones and loudspeakers by their real names. The names are only given once the microphone has been allowed. */
export async function look() {
  const all = (await navigator.mediaDevices?.enumerateDevices().catch(() => [])) ?? [];
  const some = (kind: MediaDeviceKind) => all.filter((d) => d.kind === kind && d.label && !["default", "communications"].includes(d.deviceId)).map((d) => ({ id: d.deviceId, label: plain(d.label) }));
  const usual = (kind: MediaDeviceKind) => plain(all.find((d) => d.kind === kind && d.deviceId === "default")?.label ?? "");
  put({ mics: some("audioinput"), outs: some("audiooutput"), usual: usual("audioinput"), usualOut: usual("audiooutput") });
}
export const change = (h: Partial<Hearing>) => { put({ hearing: { ...known.hearing, ...h } }); try { localStorage.setItem(KEPT, JSON.stringify(known.hearing)); } catch { /* private window: it holds until the page is closed */ } };
export const hearing = () => known.hearing;
/** The one that is chosen, if it is connected: by its id, or by its name when the browser has given it a new one. */
const found = (want: Device | null, among: Device[]) => (want && (among.find((d) => d.id === want.id) ?? among.find((d) => d.label === want.label))) || null;
export const missing = (k = known) => (k.hearing.mic && k.mics.length && !found(k.hearing.mic, k.mics) ? k.hearing.mic.label : "");
export const speaker = (k = known) => found(k.hearing.out, k.outs)?.id ?? "";
const subscribe = (l: () => void) => {
  listeners.add(l);
  if (!watching) {
    watching = true;
    try { const h = JSON.parse(localStorage.getItem(KEPT) ?? "null"); if (h && typeof h === "object") known = { ...known, hearing: { ...FIRST, ...h } }; } catch { /* unreadable: as it was at first */ }
    navigator.mediaDevices?.addEventListener("devicechange", () => void look()); void look();
  }
  return () => { listeners.delete(l); };
}, none = known;
export const useHearing = () => useSyncExternalStore(subscribe, () => known, () => none);
/** Changes whenever another microphone, or the same one in another way, has to be opened. */
export const which = (k: Known) => `${found(k.hearing.mic, k.mics)?.id ?? `usual ${k.usual}`}|${k.hearing.clean}`;

export interface Ear { close: () => void; name: string; fell: string; rate: number }
export class Deaf extends Error {}
const why = (e: unknown, name: string) => {
  const kind = (e as DOMException)?.name;
  return kind === "NotAllowedError" ? "The microphone is blocked for this page. Allow it with the icon at the left of the browser’s address bar." : kind === "NotFoundError" ? "No microphone is connected." : kind === "NotReadableError" || kind === "AbortError" ? `${name || "The microphone"} can’t be opened. Another program may hold it, or Windows blocks it under Settings, Privacy, Microphone.` : e instanceof Deaf ? e.message : "The microphone can’t be opened.";
};
/** The part that turns sound into frames is set up once and kept, asleep: every tenth of a second it takes is cut off the first word. */
let table: Promise<AudioContext> | null = null, using = 0;
const warm = () => (table ??= (async () => { const c = new AudioContext({ sampleRate: RATE }), url = URL.createObjectURL(new Blob([WORKLET], { type: "text/javascript" })); try { await c.audioWorklet.addModule(url); } finally { URL.revokeObjectURL(url); } return c; })());
/** Opens the chosen microphone, or the one Windows uses. The browser's own mark shows it too, and it takes out what this computer plays, so he hardly hears himself. */
export async function open(onFrame: (f: Float32Array) => void, onLost: () => void): Promise<Ear> {
  void warm().catch(() => {}); if (!known.mics.length) await look(); const h = known.hearing, chosen = found(h.mic, known.mics);
  const how = { echoCancellation: true, noiseSuppression: h.clean, autoGainControl: true, channelCount: 1 }, id = chosen?.id ?? (known.usual ? "default" : "");
  let mic: MediaStream;
  try { mic = await navigator.mediaDevices.getUserMedia({ audio: id ? { ...how, deviceId: { exact: id } } : how }); } catch (e) { throw new Deaf(why(e, chosen?.label ?? known.usual)); }
  const track = mic.getAudioTracks()[0], real = track.getSettings();
  if (id && real.deviceId && real.deviceId !== id) { track.stop(); throw new Deaf(`The browser opened ${plain(track.label)} instead of ${chosen?.label ?? "the Windows default"}, so I didn’t listen.`); }
  if (!known.mics.length) void look(); // the names are known from the first permission on
  let shut = false, ctx: AudioContext;
  const close = () => { if (shut) return; shut = true; mic.getTracks().forEach((t) => { t.onended = null; t.stop(); }); ear?.disconnect(); src?.disconnect(); if (!--using) void ctx?.suspend().catch(() => {}); };
  let ear: AudioWorkletNode | null = null, src: MediaStreamAudioSourceNode | null = null; using++;
  try { ctx = await warm(); if (ctx.state !== "running") await ctx.resume(); } catch { table = null; close(); throw new Deaf("The microphone can’t be opened."); }
  ear = new AudioWorkletNode(ctx, "merlin-ear", { numberOfOutputs: 0 });
  ear.port.onmessage = (e) => { if (shut) return; const f = e.data as Float32Array, k = gain(); if (k !== 1) for (let i = 0; i < f.length; i++) f[i] = Math.max(-1, Math.min(1, f[i] * k)); onFrame(f); };
  src = ctx.createMediaStreamSource(mic); src.connect(ear);
  track.onended = () => { close(); void look().then(onLost); }; // unplugged, or taken back in the browser
  return { close, name: plain(track.label) || "The microphone", fell: h.mic && !chosen ? h.mic.label : "", rate: real.sampleRate ?? 0 };
}
/** Sensitivity as a factor: a quarter at 0, as it comes at 50, four times at 100. */
const gain = () => 4 ** ((known.hearing.sense - 50) / 50);

/** How a recording came in: decibels below full, for the loudest tenth of it, and whether it hit the ceiling. */
export function weigh(frames: Float32Array[]) {
  const all = frames.map(loudness).sort((a, b) => b - a), top = all.slice(0, Math.max(1, all.length / 10)); let peak = 0;
  for (const f of frames) for (const x of f) peak = Math.max(peak, Math.abs(x));
  return { db: 20 * Math.log10(Math.max(1e-6, top.reduce((a, b) => a + b, 0) / top.length)), peak, silent: peak < 0.0004 };
}
export type Verdict = "Too quiet" | "Good" | "Too loud";
export const verdict = (w: { db: number; peak: number }): Verdict => (w.peak >= 0.985 || w.db > -7 ? "Too loud" : w.db < -34 ? "Too quiet" : "Good");

/** 16-bit sound, as the speech model wants it. */
export function pcm(frames: Float32Array[]) {
  const out = new Int16Array(frames.length * FRAME); let n = 0;
  for (const f of frames) for (let i = 0; i < f.length; i++) out[n++] = Math.max(-1, Math.min(1, f[i])) * 32767;
  return out;
}
export const loudness = (f: Float32Array) => { let s = 0; for (let i = 0; i < f.length; i++) s += f[i] * f[i]; return Math.sqrt(s / f.length); };

const BEFORE = 16, SURE = 5, LONGEST = 375; // half a second kept from before the first word, 160 ms until it counts as speech, 12 s at most
/** Finds speech in a microphone that is always on, by how far it stands out from the room. A steady noise, like a fan, becomes the room. */
export class Finder {
  floor = 0.004; on = false; private run = 0; private still = 0; private loud = 0; private kept: Float32Array[] = [];
  /** "begun" when somebody starts to speak, the sound once they have finished, and null in between. */
  hear(f: Float32Array, quick = false): "begun" | Float32Array[] | null {
    const l = loudness(f), voice = l > Math.max(0.007, this.floor * 2.8);
    this.floor += (l - this.floor) * (voice ? 0.004 : 0.06);
    this.kept.push(f);
    if (!this.on) {
      this.run = voice ? this.run + 1 : Math.max(0, this.run - 1);
      if (this.run < SURE) { if (this.kept.length > BEFORE) this.kept.shift(); return null; }
      this.on = true; this.still = 0; this.loud = this.run; return "begun";
    }
    if (voice) { this.still = 0; this.loud++; } else this.still++;
    if (this.still < (quick ? 14 : 22) && this.kept.length < LONGEST) return null;
    const all = this.kept; this.reset(); return all;
  }
  reset() { this.on = false; this.run = this.still = this.loud = 0; this.kept = []; }
}
