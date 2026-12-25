"use client";

import { useEffect, useRef, useState } from "react";
import { FRAME, RATE, change, loudness, missing, open, pcm, useHearing, verdict, weigh, which, type Device, type Ear } from "./ears";
import { CHOICE, replay, speak, stop, through, tune, useVoice, type Who } from "./voice";
import { useSteady } from "../steady";
import { Lately } from "./Lately";
import css from "./mic.module.css";

const HERE = process.env.NEXT_PUBLIC_BRIEFING_URL || "http://127.0.0.1:8787";
/** What the speech model makes of a recording. It is not kept anywhere. */
export async function understand(frames: Float32Array[]): Promise<string> {
  let r: Response;
  try { r = await fetch(`${HERE}/hear?test=1`, { method: "POST", cache: "no-store", headers: { "Content-Type": "application/octet-stream" }, body: pcm(frames) as BodyInit, signal: AbortSignal.timeout(60_000) }); } catch { throw new Error("The briefing program isn’t answering, so I can’t say what I heard."); }
  const a = await r.json().catch(() => ({})); if (!r.ok) throw new Error(a.error || "That went wrong."); return a.text as string;
}

interface Clips { sentences: { text: string; read: boolean }[]; busy: string; using: string; models: { id: string; name: string }[]; said?: string; results: { clips: number; models: { id: string; name: string; wrong: number; words: number; seconds: number; gb: number; lines: { meant: string; heard: string; wrong: number; asks?: boolean; seconds?: number }[] }[] } | null }
/** Fifteen sentences in the owner's own voice, and which speech model makes the fewest mistakes in them on the way the hall uses. `record` takes from the microphone that is on for the level. */
export function Reading({ record, again }: { record: (on: boolean) => Float32Array[]; again: string }) {
  const [c, setC] = useState<Clips | null>(null), [on, setOn] = useState(-1), [said, setSaid] = useState("");
  const send = async (path: string, body?: unknown, sound = false) => { try { const r = await fetch(`${HERE}/private/${path}`, body === undefined ? { cache: "no-store" } : { method: "POST", headers: { "Content-Type": sound ? "application/octet-stream" : "application/json" }, body: sound ? (body as BodyInit) : JSON.stringify(body) }), a = await r.json(); if (!r.ok) throw new Error(a.error); setC(a); if (a.said) setSaid(a.said); } catch (e) { setSaid((e as Error).message || "The briefing program isn’t answering."); } };
  useEffect(() => { void send("clips"); setOn(-1); }, [again]);
  useEffect(() => { if (!c?.busy) return; const t = setInterval(() => void send("clips"), 2000); return () => clearInterval(t); }, [c?.busy]);
  if (!c?.sentences) return <p className={css.told}>{said}</p>;
  const press = (n: number) => { setSaid(""); if (on === n) { const s = record(false); setOn(-1); if (s.length < 20) return setSaid("That was too short. Press Read, speak, then press Done."); if (weigh(s).silent) return setSaid("Only silence came in. Look at the level above."); void send(`clip?n=${n}`, pcm(s), true); } else { void send("clips", { reading: true }); record(true); setOn(n); } };
  const read = c.sentences.filter((s) => s.read).length;
  return (
    <>
      <small>Read each one as you would say it to him. Press Read, speak, then press Done. The recordings stay on this computer, in local/briefing/ears-test, and are deleted after a week at the latest.</small>
      <ol className={css.lines}>{c.sentences.map((s, n) => <li key={n} data-on={on === n}><span>{s.text}</span><button type="button" disabled={!!c.busy || (on >= 0 && on !== n)} onClick={() => press(n)}>{on === n ? "Done" : s.read ? "Again" : "Read"}</button></li>)}</ol>
      <div className={css.does}><button type="button" disabled={!read || !!c.busy || on >= 0} onClick={() => void send("clips", { compare: true })}>{c.busy ? "Testing" : `Test ${read} of ${c.sentences.length}`}</button><button type="button" disabled={!read || !!c.busy || on >= 0} onClick={() => void send("clips", { delete: true })}>Delete the recordings</button></div>
      <p role="status" className={css.told}>{c.busy || said}</p>
      {c.results && !c.busy && <ul className={css.lines}>{c.results.models.map((m) => <li key={m.id}><details><summary>{m.name}: {m.wrong} of {m.words} words wrong, {m.seconds} s</summary>{m.lines.map((l, i) => <p key={i} data-wrong={l.wrong > 0}>You said: {l.meant}<br />He heard: {l.heard || "nothing"}{l.wrong ? ` (${l.wrong} wrong)` : ""}{l.asks ? ", and would ask “Did you say…?”" : ""}{l.seconds ? `, after ${l.seconds} s` : ""}</p>)}{!m.lines.length && <p>The sentences are deleted.</p>}</details>
        <button type="button" aria-pressed={c.using === m.id} disabled={c.using === m.id} onClick={() => void tune({ ears: m.id }).then(() => send("clips"))}>{c.using === m.id ? "In use" : "Use it"}</button></li>)}</ul>}
    </>
  );
}

const SECONDS = 5, FULL = Math.round((SECONDS * RATE) / FRAME);
type Test = { at: "no" | "recording" | "playing"; left: number; said: string };

/** Voice settings: which microphone and loudspeaker, how well he hears, and how loud and fast both of them speak. While it is open the microphone is on, for the level only: nothing of it is sent or kept. */
export default function Gear({ onLeave }: { onLeave: () => void }) {
  const known = useHearing(), h = known.hearing, { manner: m, speaking, trouble } = useVoice(), box = useRef<HTMLDivElement>(null);
  const bar = useRef<HTMLElement>(null), word = useRef<HTMLElement>(null), take = useRef<Float32Array[] | null>(null), reading = useRef<Float32Array[] | null>(null), done = useRef<(() => void) | null>(null);
  const [name, setName] = useState(""), [why, setWhy] = useState(""), [test, setTest] = useState<Test>({ at: "no", left: 0, said: "" }), [pressing, setPressing] = useState(false), [again, setAgain] = useState(0), [past, setPast] = useState(false);
  const mic = which(known), gone = missing(known);

  useEffect(() => { // the level
    let shut = false, ear: Ear | null = null, n = 0; const lately: Float32Array[] = []; setWhy("");
    void open((f) => {
      lately.push(f); if (lately.length > 70) lately.shift();
      if (take.current) { take.current.push(f); if (take.current.length >= FULL) done.current?.(); }
      if (reading.current && reading.current.length < 600) reading.current.push(f);
      if (++n % 2) return;
      const db = 20 * Math.log10(Math.max(1e-6, loudness(f))), w = weigh(lately), v = w.silent ? "Silent" : verdict(w);
      if (bar.current) bar.current.style.transform = `scaleX(${Math.max(0, Math.min(1, (db + 60) / 60)).toFixed(3)})`;
      if (word.current && word.current.textContent !== v) { word.current.textContent = v; word.current.dataset.v = v; }
    }, () => { if (!shut) setAgain((x) => x + 1); }).then((e) => { if (shut) return e.close(); ear = e; setName(e.name); }, (e: Error) => { if (!shut) setWhy(e.message); });
    return () => { shut = true; ear?.close(); };
  }, [mic, again]);
  useEffect(() => { box.current?.focus(); return () => { take.current = null; done.current?.(); }; }, []);
  useEffect(() => { void through(); }, [h.out, known.outs]);

  const trial = useSteady(async () => {
    if (test.at !== "no") return;
    stop(); take.current = []; setTest({ at: "recording", left: SECONDS, said: "" });
    const tick = setInterval(() => setTest((t) => (t.at === "recording" ? { ...t, left: Math.max(1, t.left - 1) } : t)), 1000);
    await Promise.race([new Promise<void>((r) => { done.current = r; }), new Promise((r) => setTimeout(r, (SECONDS + 2) * 1000))]); clearInterval(tick); done.current = null;
    const sound = take.current; take.current = null; if (!sound) return; // the panel was closed
    const w = weigh(sound);
    if (!sound.length || w.silent) return setTest({ at: "no", left: 0, said: `${name || "The microphone"} sent only silence. It may be muted, or a headset that is switched off.` });
    setTest({ at: "playing", left: 0, said: "" });
    const text = understand(sound).then((t) => (t ? `I heard: “${t}”` : "I heard no words."), (e: Error) => e.message);
    await replay(sound, RATE); const said = await text; sound.length = 0; // nothing of it is left
    setTest({ at: "no", left: 0, said: `${said} Level: ${verdict(w).toLowerCase()}. The recording is deleted.` });
  });
  useEffect(() => { // the next key that is pressed becomes the one to talk
    if (!pressing) return;
    const key = (e: KeyboardEvent) => { e.preventDefault(); e.stopImmediatePropagation(); if (["Escape", "Tab", "Enter", "NumpadEnter"].includes(e.code) || /^(Shift|Control|Alt|Meta|OS)/.test(e.code)) { if (e.code === "Escape") setPressing(false); return; } change({ key: { code: e.code, name: e.code === "Space" ? "Space bar" : e.key.length === 1 ? e.key.toUpperCase() : e.key } }); setPressing(false); };
    window.addEventListener("keydown", key, true); return () => window.removeEventListener("keydown", key, true);
  }, [pressing]);

  const pick = (label: string, chosen: Device | null, all: Device[], usual: string, put: (d: Device | null) => void) => (
    <label className={css.row}><span>{label}</span><select value={chosen ? (all.find((d) => d.id === chosen.id) ?? all.find((d) => d.label === chosen.label))?.id ?? "gone" : ""} onChange={(e) => put(all.find((d) => d.id === e.target.value) ?? null)}>
      <option value="">Windows default{usual && ` (${usual})`}</option>{all.map((d) => <option key={d.id} value={d.id}>{d.label}</option>)}{chosen && !all.some((d) => d.id === chosen.id || d.label === chosen.label) && <option value="gone" disabled>{chosen.label} (not connected)</option>}</select></label>);
  const voice = (who: Who, title: string, volume: number, speed: number) => (
    <fieldset><legend>{title}</legend>
      <label className={css.row}><span>Volume</span><input type="range" min={0} max={100} step={5} value={volume} onChange={(e) => void tune({ [who === "banker" ? "banker_volume" : "volume"]: Number(e.target.value) })} /><output>{volume}%</output></label>
      <label className={css.row}><span>Speed</span><input type="range" min={0.8} max={1.25} step={0.05} value={speed} onChange={(e) => void tune({ [who === "banker" ? "banker_speed" : "speed"]: Number(e.target.value) })} /><output>{speed.toFixed(2)}×</output></label>
      <button type="button" onClick={() => (speaking === `try-${who}` ? stop() : void speak(`try-${who}`, "", { who, sample: true }))}>{speaking === `try-${who}` ? "Stop" : "Listen"}</button></fieldset>);
  return (
    <div ref={box} role="dialog" aria-labelledby="gear-title" tabIndex={-1} className={`${css.words} ${css.panel}`} onKeyDown={(e) => { if (e.key === "Escape" && !pressing) { e.preventDefault(); e.stopPropagation(); onLeave(); } }}>
      <h2 id="gear-title">Voice settings</h2><button type="button" className={css.shut} aria-label="Close the voice settings" onClick={onLeave}>×</button>
      <section><h3>Microphone</h3>
        {pick("Microphone", h.mic, known.mics, known.usual, (mic) => change({ mic }))}
        {(why || gone) && <p role="alert" className={css.note}>{why || `${gone} isn’t connected, so I’m using the Windows default${known.usual && `: ${known.usual}`}.`}</p>}
        <div className={css.row}><span>Level</span><div className={css.meter}><i ref={bar} /></div><b ref={word} className={css.verdict} /></div>
        <label className={css.row}><span>Sensitivity</span><input type="range" min={0} max={100} step={5} value={h.sense} onChange={(e) => change({ sense: Number(e.target.value) })} /><output>{h.sense}</output></label>
        <label className={css.tick}><input type="checkbox" checked={h.clean} onChange={(e) => change({ clean: e.target.checked })} />Noise reduction</label>
        <div className={css.does}><button type="button" disabled={test.at !== "no" || !!why} onClick={() => void trial()}>{test.at === "recording" ? `Speak now, ${test.left} s` : test.at === "playing" ? "Playing it back" : "Test my mic"}</button></div>
        <p role="status" className={css.told}>{test.said}</p>
        <details className={css.more}><summary>Read fifteen sentences, so he hears you better</summary><Reading again={mic} record={(on) => { const had = reading.current ?? []; reading.current = on ? [] : null; return had; }} /></details>
        <details className={css.more} onToggle={(e) => setPast(e.currentTarget.open)}><summary>Last heard: what he understood</summary>{past && <><Lately /><a href="/hall/heard" target="_blank" rel="noreferrer">Open as a page</a></>}</details>
      </section>
      <section><h3>Talking to them</h3>
        <div className={css.row}><span>Talk key</span><button type="button" aria-pressed={pressing} onClick={() => setPressing(!pressing)}>{pressing ? "Press a key" : h.key.name}</button></div>
        {m && <label className={css.tick}><input type="checkbox" role="switch" checked={m.listen} onChange={(e) => void tune({ listen: e.target.checked })} />Listen for a name</label>}
        {m && <label className={css.tick}><input type="checkbox" role="switch" checked={m.captions} onChange={(e) => void tune({ captions: e.target.checked })} />Captions: show what was said</label>}
        {m && <small>{m.listen ? "Say “Merlin”, “Banker” or the name of another character, then ask. For eight seconds after an answer you need no name. While he speaks, his name or “stop” interrupts him. The sound stays on this computer and isn’t saved, unless you turn on “Last heard” above. It stops while a game runs, when he is muted and when the computer is locked." : "Off: the microphone is only on while you hold the button or the talk key, and while this panel is open."}</small>}
      </section>
      {m?.here && <section><h3>Their voices</h3>
        {CHOICE && pick("Speaker", h.out, known.outs, known.usualOut, (out) => change({ out }))}
        {voice("merlin", "Merlin", m.volume, m.speed)}{voice("banker", "The banker", m.banker_volume, m.banker_speed)}
        {trouble && <p role="alert" className={css.note}>{trouble}</p>}
      </section>}
    </div>
  );
}
