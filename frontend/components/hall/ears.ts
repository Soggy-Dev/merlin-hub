/** The microphone, and nothing else that listens. What it hears stays in the page's memory until it goes to the speech model on this computer; no part of it is ever saved. */
export const RATE = 16000, FRAME = 512; // 32 ms

const WORKLET = `registerProcessor("merlin-ear", class extends AudioWorkletProcessor { constructor() { super(); this.b = new Float32Array(${FRAME}); this.n = 0; } process(input) { const c = input[0][0]; if (c) for (let i = 0; i < c.length; i++) { this.b[this.n++] = c[i]; if (this.n === ${FRAME}) { this.port.postMessage(this.b.slice()); this.n = 0; } } return true; } });`;

export interface Ear { close: () => void }
/** Opens the microphone. The browser's own mark shows it too. The browser also takes out what this computer plays, so he hardly hears himself. */
export async function open(onFrame: (f: Float32Array) => void, onLost: () => void): Promise<Ear> {
  const mic = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
  const ctx = new AudioContext({ sampleRate: RATE }), url = URL.createObjectURL(new Blob([WORKLET], { type: "text/javascript" }));
  let shut = false;
  const close = () => { if (shut) return; shut = true; mic.getTracks().forEach((t) => { t.onended = null; t.stop(); }); void ctx.close().catch(() => {}); };
  try { await ctx.audioWorklet.addModule(url); if (ctx.state !== "running") await ctx.resume(); } catch (e) { close(); throw e; } finally { URL.revokeObjectURL(url); }
  const ear = new AudioWorkletNode(ctx, "merlin-ear", { numberOfOutputs: 0 });
  ear.port.onmessage = (e) => { if (!shut) onFrame(e.data as Float32Array); };
  ctx.createMediaStreamSource(mic).connect(ear);
  mic.getTracks().forEach((t) => { t.onended = () => { close(); onLost(); }; }); // unplugged, or taken back in the browser
  return { close };
}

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
