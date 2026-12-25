import { useSyncExternalStore } from "react";

/** The microphone, and nothing else that listens. What it hears stays in the page's memory until it goes to the speech model on this computer; no part of it is ever saved. */
export const RATE = 16000, FRAME = 512; // 32 ms

const WORKLET = `registerProcessor("merlin-ear", class extends AudioWorkletProcessor { constructor() { super(); this.b = [new Float32Array(${FRAME}), new Float32Array(${FRAME})]; this.n = this.two = 0; } process(input) { const a = input[0][0], b = input[1] && input[1][0]; if (a || b) { const len = (a || b).length; if (b) this.two += len; for (let i = 0; i < len; i++) { this.b[0][this.n] = a ? a[i] : 0; this.b[1][this.n++] = b ? b[i] : 0; if (this.n === ${FRAME}) { this.port.postMessage([currentTime, this.b[0].slice(), this.two >= ${FRAME} ? this.b[1].slice() : undefined]); this.n = this.two = 0; } } } return true; } });`;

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
let table: Promise<AudioContext> | null = null, using = 0, opened = 0;
/** The table where sound is cut into frames. It plays nothing, so it has no loudspeaker: with one it follows the loudspeaker's clock, and whenever that stutters on a busy computer, what the microphone heard meanwhile is lost (5% was, measured). */
const warm = () => (table ??= (async () => { const c = new AudioContext({ sampleRate: RATE, sinkId: { type: "none" } } as AudioContextOptions), url = URL.createObjectURL(new Blob([WORKLET], { type: "text/javascript" })); try { await c.audioWorklet.addModule(url); } finally { URL.revokeObjectURL(url); } return c; })());
const AFTER = 150; // ms that the room still holds his voice once he is silent; longer costs the first words of whoever interrupts him
/** From when to when Merlin was heard last, told by voice.ts. */
const his = { from: Infinity, until: -Infinity }, calmers = new Set<(on: boolean) => void>(); let wanted = 0;
/** He is about to speak: the microphone without his echo is opened, which takes a moment. */
export const brace = () => { wanted++; calmers.forEach((f) => f(true)); };
/** `late`: ms until the loudspeaker is silent, too, which takes longest without a cable. */
export const heard = (on: boolean, late = 0) => {
  const now = performance.now(); if (on) { brace(); if (now > his.until + AFTER) his.from = now; his.until = Infinity; return; }
  his.until = Math.min(his.until, now + late); const mine = wanted; setTimeout(() => { if (mine === wanted) calmers.forEach((f) => f(false)); }, AFTER + late);
};
/** Opens the chosen microphone, or the one Windows uses: the one way in, for the hall, the button, the settings and the recorder.
 *  It is opened as it is. While Merlin speaks it is opened a second time with the browser's echo canceller, or he would hear himself, and frames from then on come from that one. Only then: the hall's fire gives the
 *  canceller something to do all the time, and it cut whole words of the owner's out, also from the plain one beside it (the first sentence after opening was lost in every run, see HANDOFF.md).
 *  The second thing `onFrame` gets is whether he was heard, the third is the plain frame in any case. */
export async function open(onFrame: (f: Float32Array, his: boolean, plain: Float32Array) => void, onLost: () => void): Promise<Ear> {
  void warm().catch(() => {}); if (!known.mics.length) await look(); const h = known.hearing, chosen = found(h.mic, known.mics);
  const how = { echoCancellation: false, noiseSuppression: h.clean, autoGainControl: true, channelCount: 1 }, id = chosen?.id ?? (known.usual ? "default" : "");
  const get = (more = {}) => navigator.mediaDevices.getUserMedia({ audio: { ...how, ...more, ...(id ? { deviceId: { exact: id } } : {}) } });
  let mic: MediaStream;
  try { mic = await get(); } catch (e) { throw new Deaf(why(e, chosen?.label ?? known.usual)); }
  const track = mic.getAudioTracks()[0], real = track.getSettings();
  if (id && real.deviceId && real.deviceId !== id) { track.stop(); throw new Deaf(`The browser opened ${plain(track.label)} instead of ${chosen?.label ?? "the Windows default"}, so I didn’t listen.`); }
  if (!known.mics.length) void look(); // the names are known from the first permission on
  let shut = false, ctx: AudioContext, still: ((on: boolean) => void) | null = null, late = Infinity; // `late`: how much later than recorded a frame gets here at least; a busy page gets it later still
  const mics = [mic], parts: AudioNode[] = [], end = (m: MediaStream) => m.getTracks().forEach((t) => { t.onended = null; t.stop(); }), close = () => { if (shut) return; shut = true; if (still) calmers.delete(still); mics.forEach(end); parts.forEach((p) => p.disconnect()); if (!--using) void ctx?.suspend().catch(() => {}); }; using++;
  try { ctx = await warm(); if (ctx.state !== "running") await ctx.resume(); } catch { table = null; close(); throw new Deaf("The microphone can’t be opened."); }
  const ear = new AudioWorkletNode(ctx, "merlin-ear", { numberOfInputs: 2, numberOfOutputs: 0 });
  ear.port.onmessage = (e) => {
    if (shut) return; const [at, plain_, calm_] = e.data as [number, Float32Array, Float32Array?], now = performance.now(); late = Math.min(late, now - at * 1000);
    const t = at * 1000 + late, mine = t >= his.from && t < his.until + AFTER, f = (mine && calm_) || plain_, k = gain(); if (k !== 1) for (const x of new Set([f, plain_])) for (let i = 0; i < x.length; i++) x[i] = Math.max(-1, Math.min(1, x[i] * k)); onFrame(f, mine, plain_);
  };
  const into = (m: MediaStream, i: number) => { const src = ctx.createMediaStreamSource(m); src.connect(ear, 0, i); parts.push(src); return src; };
  into(mic, 0); parts.push(ear);
  let asked = 0, calm: MediaStream | null = null, src: AudioNode | undefined;
  still = (on) => {
    if (on && !asked && !shut) { const n = asked = ++opened; get({ echoCancellation: true }).then((m) => { if (shut || asked !== n) return end(m); calm = m; mics.push(m); src = into(m, 1); }, () => { if (asked === n) asked = 0; }); } // without it he may hear himself, which the briefing notices by his words
    if (!on) { asked = 0; if (calm) { end(calm); mics.splice(mics.indexOf(calm), 1); calm = null; src!.disconnect(); parts.splice(parts.indexOf(src!), 1); } }
  };
  calmers.add(still); if (his.until === Infinity) still(true);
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

/** One microphone for all windows of the hall: two that listen would both answer. Runs `go` once this window has the turn, and gives it back with the function that is returned. */
export function alone(go: () => void): () => void {
  let done = () => {}, gone = false; const off = new AbortController();
  if (!navigator.locks) { go(); return () => {}; }
  void navigator.locks.request("merlin-ear", { signal: off.signal }, () => new Promise<void>((r) => { if (gone) return r(); done = r; go(); })).catch(() => {});
  return () => { gone = true; done(); off.abort(); };
}
