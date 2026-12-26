"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";
import { alone, hearing, look, open, pcm, useHearing, weigh, which, type Beside, type Ear } from "./ears";
import { talking } from "./sound";
import Gear from "./Gear";
import { onScreen, SCREEN } from "./screen";
import { duck, early, readManner, speak, stop, tune, useVoice, type Who } from "./voice";
import { loud } from "./music";
import { useSteady } from "../steady";
import css from "./mic.module.css";

const HERE = process.env.NEXT_PUBLIC_BRIEFING_URL || "http://127.0.0.1:8787";
interface Source { title: string; url: string; from: string; at?: number | null; day?: string; entry: string; by?: string }
export interface Deed { stop?: boolean; open?: string; close?: boolean; entry?: string; read?: string; research?: string }
interface Answer { heard: string; who: Who; name: string; said: string; sources: Source[]; do: Deed; later: string; first?: boolean; goes_on?: boolean; parts?: string[]; links?: boolean }
interface Shown { heard: string; who: Who; name: string; said: string; sources: Source[]; note: string; ask?: string; links?: boolean }
type State = "idle" | "opening" | "listening" | "working";
const NOTHING: Shown = { heard: "", who: "merlin", name: "Merlin", said: "", sources: [], note: "" }, web = (u: string) => (/^https?:\/\//i.test(u) ? u : undefined);

const tell = async <T,>(path: string, body: unknown, sound = false): Promise<T> => {
  let r: Response;
  try { r = await fetch(`${HERE}/${path}`, { method: "POST", cache: "no-store", headers: { "Content-Type": sound ? "application/octet-stream" : "application/json" }, body: sound ? (body as BodyInit) : JSON.stringify(body), signal: AbortSignal.timeout(150_000) }); } catch { throw new Error("The briefing program isn’t answering. Start M.E.R.L.I.N from its desktop icon."); }
  const a = await r.json().catch(() => ({})); if (!r.ok) throw new Error(a.error || "That went wrong. Ask me again."); return a as T;
};

/** The topmost open board. A board makes everything outside it unreachable, so the button moves into it. */
const top = () => (typeof document === "undefined" ? null : ([...document.querySelectorAll("dialog[open]")].pop() ?? document.querySelector("main")) as HTMLElement | null);
const watch = (f: () => void) => { const o = new MutationObserver(f); o.observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ["open"] }); return () => o.disconnect(); };
/** Whether the key to talk belongs to something else just now. The space bar also presses buttons; any other key only matters where one can write. */
const taken = (code: string) => !!document.activeElement?.closest(`textarea, select, iframe, [contenteditable='true'], input${code === "Space" ? ", button, a, summary, [role='slider']" : ":not([type='checkbox'], [type='radio'], [type='range'])"}`);
const YES = /^\W*(yes|yeah|yep|yup|correct|right|exactly|that's (right|it)|i did)\b/i, NO = /^\W*(no|nope|wrong|not that)\b/i;
const TAIL = 260; // ms that he goes on listening after the button is let go: people let go on their last word
const PRE = 16, SEND = 4, MOST = 220; // frames: kept from before the button was pressed, sent at once, and at most while an answer is awaited
const OPEN = 8000, SLOW = 1100, SOUND = 1700; // ms in which no name is needed after an answer, and after which he says that it takes a moment: without an answer, and without the sound of one that is there. That sound takes about a second, and the line would only hold it up
/** What is told by the listener in the briefing, always.py. */
interface Heard { speech: boolean; off?: string; began?: boolean; over?: boolean; cut?: boolean; text?: string; ask?: string; called?: boolean; who?: Who }
const DEAF: Record<string, string> = { muted: "Muted: he doesn’t speak, and doesn’t listen for his name", locked: "Not listening: the computer is locked", game: "Not listening while a game is running", off: "" };

/** Talking to Merlin, and in the vault to the banker. The microphone is on while the button or the space bar is held, and, unless that is switched off under the gear, all the time the hall is open: then the briefing program on this computer waits for a name. */
export default function Mic({ away, onDo, onEntry, typed }: { away: boolean; onDo: (d: Deed) => void; onEntry: (id: string) => void; typed?: React.RefObject<((text: string) => void) | null> }) {
  const [ink, setInk] = useState(false), [fresh, setFresh] = useState(false); // `ink`: asked in writing, so the answer is written too. `fresh`: he has just become ready
  const { manner: m, speaking, trouble } = useVoice(), place = useSyncExternalStore(watch, top, () => null);
  const [state, setState] = useState<State>("idle"), [shown, setShown] = useState<Shown | null>(null), [waiting, setWaiting] = useState(false), [gear, setGear] = useState(false), [using, setUsing] = useState(""), [again, setAgain] = useState(0), [mending, setMending] = useState<string | null>(null), asked = useRef("");
  const known = useHearing(), mic = which(known);
  const held = useRef(false), kept = useRef<Float32Array[]>([]), ear = useRef<Ear | null>(null), steady = useRef<Ear | null>(null), turn = useRef(0), since = useRef(0), lately = useRef<Float32Array[]>([]), ending = useRef(false), next = useRef(0); // `next`: until when he listens without his name
  const telling = useRef(false), calling = useRef(false); telling.current = speaking === "talk"; // he is answering, so what begins over the end of it needs no name

  const ask = useSteady(async (body: { text: string } | { later: string }, heard: string, mine: number, before?: Promise<unknown>, sofar = ""): Promise<void> => {
    let line: Promise<unknown> | null = null; const began = Date.now(), who: Who = /^\W*(the |my |mister |mr\.? )?banker\b/i.test(heard) || onScreen().vault ? "banker" : "merlin";
    const slow = before ? undefined : setTimeout(() => { if (mine === turn.current) line = speak("talk", "", { who, line: "thinking" }); }, SLOW);
    const a = await tell<Answer>("private/talk", { ...body, screen: onScreen() }).finally(() => clearTimeout(slow)); const made = before && a.goes_on && a.parts?.length ? early(a.parts[0], a.who) : null; await before; await line;
    if (mine !== turn.current) return;
    if (a.do.stop) { stop(); setShown(null); setState("idle"); return; }
    if (a.said || a.sources.length) setShown({ heard: heard || a.heard, who: a.who, name: a.name, said: a.goes_on ? `${sofar} ${a.said}`.trim() : a.said, sources: a.sources, note: "", links: a.links }); else if (!a.goes_on) setShown(null);
    if (Object.keys(a.do).length) onDo(a.do);
    if (a.later && a.goes_on) return ask({ later: a.later }, heard || a.heard, mine, speak("talk", a.said, { who: a.who, parts: a.parts, made }), a.said); // the answer itself has begun: the rest is fetched while its first sentence is heard
    if (a.later) { // the rest is made while he says so; only what leaves this computer waits until he has said it, and "stop" still stops it
      const said = line && !a.first ? Promise.resolve() : speak("talk", a.said, { who: a.who, parts: a.parts });
      if (a.first) { await said; if (mine !== turn.current) return; }
      return ask({ later: a.later }, heard || a.heard, mine, said);
    }
    setState("idle");
    if (a.said) { await speak("talk", a.said, { who: a.who, parts: a.parts, made, by: before || line ? undefined : began + SOUND }); if (mine === turn.current) next.current = Date.now() + OPEN; }
  });
  const answer = useSteady(async (text: string) => { const mine = ++turn.current; asked.current = ""; setMending(null); setState("working"); setShown({ ...NOTHING, heard: text }); try { await ask({ text }, text, mine); } catch (e) { if (mine === turn.current) { setState("idle"); setShown({ ...NOTHING, heard: text, note: (e as Error).message }); } } });

  useEffect(() => { if (!typed) return; typed.current = (text) => { setInk(true); stop(); void answer(text); }; return () => { typed.current = null; }; }, [typed, answer]);
  /** What was heard, on its way to an answer. If the ears aren't sure, he asks first; "yes" then means what he asked. */
  const take = useSteady(async (text: string, ask: string) => {
    const doubt = asked.current; asked.current = "";
    if (doubt && YES.test(text)) return answer(doubt);
    if (doubt && NO.test(text)) { setState("idle"); setShown({ ...NOTHING, note: "Say it again, or click on the words to correct them.", heard: doubt }); return; }
    if (!ask) return answer(text);
    const mine = turn.current; asked.current = ask; setState("idle"); setShown({ ...NOTHING, heard: text, ask });
    await speak("talk", `Did you say: ${ask.replace(/[.?!]+$/, "")}?`, { who: "merlin" }); if (mine === turn.current) next.current = Date.now() + OPEN;
  });
  /** The words so far, while somebody still speaks. */
  const follow = useSteady(async (mine: number) => {
    for (let had = 0; held.current && mine === turn.current; await new Promise((r) => setTimeout(r, 220))) {
      const n = kept.current.length; if (n < 28 || n - had < 14) continue; had = n;
      try { const { text } = await tell<{ text: string }>("hear?part=1", pcm(kept.current.slice(0, n)), true); if (held.current && mine === turn.current && text) setShown({ ...NOTHING, heard: text }); } catch { return; }
    }
  });
  // ---- while it is held
  const begin = useSteady(async () => {
    if (held.current || away) return; setInk(false);
    held.current = true; turn.current++; since.current = performance.now(); kept.current = steady.current ? lately.current.slice(-PRE) : []; stop(); setMending(null); setShown(null); setState(steady.current ? "listening" : "opening"); setUsing(steady.current?.name ?? "");
    void tell("private/ready", {}).catch(() => {});
    if (m?.captions) void follow(turn.current); // only where the words are shown: it keeps the ears busy
    if (steady.current) return; // it is on already
    const start = async (lost = ""): Promise<void> => {
      try {
        const e = await open((f) => { if (!held.current || kept.current.length > 1700) return; if (!kept.current.length) setState("listening"); kept.current.push(f); }, () => { if (held.current) void start(ear.current?.name); });
        if (!held.current) return e.close();
        ear.current = e; setUsing(e.name); if (lost || e.fell) setShown({ ...NOTHING, note: `${lost || e.fell} isn’t connected${lost ? " any more" : ""}, so I’m using the Windows default: ${e.name}.` });
      } catch (e) { if (held.current) { held.current = false; setState("idle"); setShown({ ...NOTHING, note: (e as Error).message }); } }
    };
    await start();
  });
  const end = useSteady(async () => {
    if (!held.current) return;
    if (ending.current) return; ending.current = true; if (kept.current.length) await new Promise((r) => setTimeout(r, TAIL)); ending.current = false; if (!held.current) return;
    held.current = false; const sound = kept.current, mine = turn.current, name = ear.current?.name ?? steady.current?.name ?? "The microphone"; kept.current = []; ear.current?.close(); ear.current = null;
    if (sound.length < 12) { setState("idle"); setShown({ ...NOTHING, note: performance.now() - since.current < 900 ? "Hold it while you speak, then let go." : "I heard nothing." }); return; }
    const w = weigh(sound); if (w.silent) { setState("idle"); setShown({ ...NOTHING, note: `${name} sends only silence. It may be muted, or a headset that is switched off. Pick another one under the gear.` }); return; }
    setState("working");
    try {
      const { text, ask: doubt } = await tell<{ text: string; ask: string }>("hear", pcm(sound), true); if (mine !== turn.current) return;
      if (!text) { setState("idle"); setShown({ ...NOTHING, note: w.db < -34 ? `I heard no words. ${name} came in very quiet.` : "I heard no words." }); return; }
      await take(text, doubt);
    } catch (e) { if (mine === turn.current) { setState("idle"); setShown({ ...NOTHING, note: (e as Error).message }); } }
  });
  useEffect(() => {
    const down = (e: KeyboardEvent) => { if (e.code !== hearing().key.code || e.ctrlKey || e.altKey || e.metaKey || taken(e.code) || document.querySelector("main")?.dataset.ready !== "true") return; e.preventDefault(); if (!e.repeat) void begin(); }, up = (e: KeyboardEvent) => { if (e.code === hearing().key.code && held.current) { e.preventDefault(); void end(); } }, off = () => void end();
    const click = (e: MouseEvent) => { const a = (e.target as Element).closest?.("a[href]") as HTMLAnchorElement | null; if (a && web(a.href)) { SCREEN.article = a.getAttribute("href")!; SCREEN.clicked = Date.now(); } };
    window.addEventListener("keydown", down); window.addEventListener("keyup", up); window.addEventListener("blur", off); window.addEventListener("pointerup", off); window.addEventListener("pointercancel", off); document.addEventListener("click", click, true);
    return () => { window.removeEventListener("keydown", down); window.removeEventListener("keyup", up); window.removeEventListener("blur", off); window.removeEventListener("pointerup", off); window.removeEventListener("pointercancel", off); document.removeEventListener("click", click, true); held.current = false; ear.current?.close(); ear.current = null; turn.current++; };
  }, [begin, end]);

  // ---- waiting for a name, all the time the hall is open
  useEffect(() => { const t = setInterval(readManner, 10_000); return () => clearInterval(t); }, []); // this also tells the briefing that the hall is open, so ears and voice stay ready
  const why = !m?.hears ? "off" : !m.listen ? "off" : m.muted ? "muted" : m.locked ? "locked" : m.game ? "game" : "", listens = !!m && !why && !away && !gear;
  const heard = useSteady(async (a: Heard) => {
    if (held.current) return;
    if (a.began) duck(true); else if (!a.speech) duck(false);
    if (a.cut || (a.began && calling.current)) stop(); // his “Yes, Sir?” isn’t needed any more, and it would lie over the first words
    if (a.called) { const mine = ++turn.current; setState("idle"); setShown({ ...NOTHING, said: "Yes, Sir?", who: a.who ?? "merlin", name: a.who === "banker" ? "The banker" : "Merlin" }); next.current = Date.now() + OPEN; calling.current = true; await speak("talk", "", { who: a.who, line: "called" }); if (mine === turn.current) calling.current = false; if (mine === turn.current) next.current = Date.now() + OPEN; }
    else if (a.text) { next.current = 0; calling.current = false; stop(); await take(a.text, a.ask ?? ""); }
  });
  useEffect(() => {
    if (!listens) return;
    let gone = false, busy = false, out: [Float32Array, Beside, Float32Array][] = []; const one = Math.random().toString(36).slice(2);
    const send = async () => {
      if (busy || gone || out.length < SEND) return;
      busy = true; const part = out, open_ = telling.current || Date.now() < next.current; out = [];
      try { const a = await tell<Heard>(`private/listen?id=${one}&his=${part.map((x) => x[1]).join("")}&open=${+open_}`, pcm([...part.map((x) => x[0]), ...part.filter((x) => x[1]).map((x) => x[2])]), true); if (!gone) { talking("speech", !!a.speech); if (a.off) void readManner(); else void heard(a); } } catch { talking("speech", false); out = [...part, ...out].slice(-MOST); await new Promise((r) => setTimeout(r, 1000)); } // nothing is lost while the briefing is away for a moment
      busy = false; void send();
    };
    const frame = (f: Float32Array, beside: Beside, other: Float32Array) => {
      lately.current.push(f); if (lately.current.length > PRE) lately.current.shift();
      if (held.current) { out = []; if (kept.current.length < 1700) kept.current.push(f); return; }
      out.push([f, beside, other]); if (out.length > MOST) out.shift(); void send();
    };
    const back = alone(() => void open(frame, () => { steady.current = null; setWaiting(false); setAgain((n) => n + 1); }).then((e) => { if (gone) return e.close(); steady.current = e; setWaiting(true); }, (e: Error) => { if (!gone) setShown({ ...NOTHING, note: `I can’t listen for my name. ${e.message}` }); }));
    return () => { gone = true; back(); steady.current?.close(); steady.current = null; lately.current = []; setWaiting(false); duck(false); talking("speech", false); };
  }, [listens, heard, mic, again]);

  const ready = !!m?.warm?.ready;
  useEffect(() => { if (!ready) return; setFresh(true); const t = setTimeout(() => setFresh(false), 12_000); return () => clearTimeout(t); }, [ready]);

  // ---- what was said goes away by itself, unless it is being read
  const box = useRef<HTMLElement>(null);
  useEffect(() => { if (!shown || speaking || state !== "idle" || mending !== null) return; const t = setInterval(() => { if (!box.current?.matches(":hover, :focus-within")) setShown(null); }, shown.sources.length || shown.ask ? 25_000 : 11_000); return () => clearInterval(t); }, [shown, speaking, state, mending]);
  const shut = useCallback(() => { turn.current++; asked.current = ""; setMending(null); stop(); setShown(null); setState("idle"); }, []);
  const holds = state === "opening" || state === "listening"; useEffect(() => { talking("held", holds); return () => talking("held", false); }, [holds]); // no effect sounds while the button is held
  const deaf = !!m && !m.hears; if (!place || away || (deaf && !typed)) return null;
  const plain = !!m?.captions || ink, silent = !!(shown?.said && trouble), full = !!shown && (plain || silent || !!shown.note || mending !== null || (!!shown.ask && !waiting)); // the words only with captions, or if they can't be heard
  const lamp = state === "opening" ? "opening" : state === "listening" ? "listening" : speaking ? "speaking" : state === "working" ? "thinking" : waiting ? "listening" : "off";
  const words = state === "opening" ? "Opening the microphone…" : state === "listening" ? `Listening${using && `: ${using}`}` : lamp === "speaking" ? "Speaking" : lamp === "thinking" ? "Thinking" : m?.warm && !m.warm.ready ? "Warming up" : waiting ? "Ready, listening for a name" : DEAF[why] || (m?.warm?.ready ? "Ready" : "");
  loud.does = state === "idle" && !speaking ? "off" : lamp;
  return createPortal(
    <>
      {shown && (full || (shown.links && shown.sources.length > 0)) && <aside ref={box} className={css.words} aria-label="Merlin">
        {full && shown.heard && (mending === null ? <p className={css.heard}>{state === "idle" ? <button type="button" title="Click to correct it" onClick={() => setMending(shown.ask || shown.heard)}>“{shown.heard}”</button> : `“${shown.heard}”`}</p>
          : <form className={css.mend} onSubmit={(e) => { e.preventDefault(); const t = mending.trim(); if (t.length > 1) { stop(); void answer(t); } }}><input autoFocus aria-label="What you said" value={mending} maxLength={300} onChange={(e) => setMending(e.target.value)} onKeyDown={(e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); setMending(null); } }} /><button type="submit">Ask</button></form>)}
        {shown.ask && mending === null && <div role="status" className={css.asks}><p>Did you say “{shown.ask}”</p><button type="button" onClick={() => { stop(); void answer(shown.ask!); }}>Yes</button><button type="button" onClick={() => { stop(); setMending(shown.ask!); }}>Correct it</button></div>}
        <div role="status">{full && shown.said && <p className={css.said}><b>{shown.name}:</b> {shown.said}</p>}{(shown.note || (shown.said && trouble)) && <p className={css.note}>{shown.note || trouble}</p>}</div>
        {shown.sources.length > 0 && <ul>{shown.sources.map((s, i) => { const body = <>{s.title}<small>{[s.by && `Answered by ${s.by}`, s.from, s.day || s.at ? new Date(s.day ? `${s.day}T12:00:00` : s.at! * 1000).toLocaleDateString("en-US", { month: "short", day: "numeric" }) : ""].filter(Boolean).join(", ")}</small></>; return <li key={i}>{s.entry ? <button type="button" onClick={() => onEntry(s.entry)}>{body}</button> : web(s.url) ? <a href={s.url} target="_blank" rel="noopener noreferrer">{body}</a> : body}</li>; })}</ul>}
        <button type="button" className={css.shut} aria-label="Close" onClick={shut}>×</button>
      </aside>}
      {gear && <Gear onLeave={() => setGear(false)} />}
      {!deaf && <div className={css.mic} data-state={state} data-lamp={gear ? "listening" : lamp}>
        <button type="button" className={css.hold} aria-label="Hold to talk to Merlin" title={`${words && `${words}. `}Hold to talk to Merlin. ${known.hearing.key.name} does the same.`} aria-pressed={state === "listening"}
          onPointerDown={(e) => { if (e.button === 0) { e.preventDefault(); void begin(); } }} onContextMenu={(e) => e.preventDefault()} onKeyDown={(e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); e.stopPropagation(); if (!e.repeat) void begin(); } }} onKeyUp={(e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); void end(); } }}>
          <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden><rect x="9" y="3.5" width="6" height="11" rx="3" /><path d="M5.8 11.5a6.2 6.2 0 0 0 12.4 0M12 17.7v3M9 20.7h6" /></svg><i className={css.light} />
        </button>
        <button type="button" className={css.gear} aria-label="Voice settings" title="Voice settings" aria-expanded={gear} onClick={() => { setShown(null); void look(); setGear(!gear); }}>
          <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" aria-hidden><path d="M10.3 3h3.4l.5 2.6 1.9 1.1 2.5-.9 1.7 2.9-2 1.8v2.2l2 1.8-1.7 2.9-2.5-.9-1.9 1.1-.5 2.6h-3.4l-.5-2.6-1.9-1.1-2.5.9-1.7-2.9 2-1.8v-2.2l-2-1.8 1.7-2.9 2.5.9 1.9-1.1z" /><circle cx="12" cy="11.9" r="2.9" /></svg>
        </button>
        {m && <button type="button" className={css.gear} aria-label="Mute" title={m.muted ? "Muted. Click to let him speak and listen again." : "Mute: he doesn’t speak, and doesn’t listen for his name"} aria-pressed={m.muted} onClick={() => void tune({ muted: !m.muted })}>
          <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5z" />{m.muted ? <path d="M15.5 9.5l5 5M20.5 9.5l-5 5" /> : <path d="M15.5 9a4.2 4.2 0 0 1 0 6M18 6.8a7.4 7.4 0 0 1 0 10.4" />}</svg>
        </button>}
        <p className={css.state} role="status" data-quiet={!m?.captions && !fresh && state !== "opening" && state !== "listening" && (!m?.warm || m.warm.ready)}>{words}</p>
      </div>}
    </>, place);
}
