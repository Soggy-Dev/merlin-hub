"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";
import { Finder, hearing, look, open, pcm, useHearing, weigh, which, type Ear } from "./ears";
import Gear from "./Gear";
import { onScreen, SCREEN } from "./screen";
import { pause, readManner, resume, speak, stop, useVoice, type Who } from "./voice";
import { useSteady } from "../steady";
import css from "./mic.module.css";

const HERE = process.env.NEXT_PUBLIC_BRIEFING_URL || "http://127.0.0.1:8787";
interface Source { title: string; url: string; from: string; at?: number | null; day?: string; entry: string; by?: string }
export interface Deed { stop?: boolean; open?: string; close?: boolean; entry?: string; read?: string }
interface Answer { heard: string; who: Who; name: string; said: string; sources: Source[]; do: Deed; later: string; first?: boolean }
interface Shown { heard: string; who: Who; name: string; said: string; sources: Source[]; note: string; ask?: string }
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

/** Talking to Merlin, and in the vault to the banker. The microphone is on while the button or the space bar is held, or, if that is switched on under the bell, while the word "Merlin" is waited for. */
export default function Mic({ away, onDo, onEntry }: { away: boolean; onDo: (d: Deed) => void; onEntry: (id: string) => void }) {
  const { manner: m, speaking, trouble } = useVoice(), place = useSyncExternalStore(watch, top, () => null);
  const [state, setState] = useState<State>("idle"), [shown, setShown] = useState<Shown | null>(null), [waiting, setWaiting] = useState(false), [hidden, setHidden] = useState(false), [gear, setGear] = useState(false), [using, setUsing] = useState(""), [again, setAgain] = useState(0), [mending, setMending] = useState<string | null>(null), asked = useRef("");
  const known = useHearing(), mic = which(known);
  const held = useRef(false), kept = useRef<Float32Array[]>([]), ear = useRef<Ear | null>(null), steady = useRef<Ear | null>(null), turn = useRef(0), since = useRef(0), ending = useRef(false), next = useRef(0); // `next`: until when he listens without his name
  const talking = useRef(false); talking.current = !!speaking;

  const ask = useSteady(async (body: { text: string } | { later: string }, heard: string, mine: number, before?: Promise<unknown>): Promise<void> => {
    const a = await tell<Answer>("private/talk", { ...body, screen: onScreen() }); await before;
    if (mine !== turn.current) return;
    if (a.do.stop) { stop(); setShown(null); setState("idle"); return; }
    if (a.said || a.sources.length) setShown({ heard: heard || a.heard, who: a.who, name: a.name, said: a.said, sources: a.sources, note: "" }); else setShown(null);
    if (Object.keys(a.do).length) onDo(a.do);
    if (a.later) { // the rest is made while he says so; only what leaves this computer waits until he has said it, and "stop" still stops it
      const said = speak("talk", a.said, { who: a.who });
      if (a.first) { await said; if (mine !== turn.current) return; }
      return ask({ later: a.later }, heard || a.heard, mine, said);
    }
    setState("idle");
    if (a.said) { await speak("talk", a.said, { who: a.who }); if (mine === turn.current && a.said.trim().endsWith("?")) next.current = Date.now() + 9000; }
  });
  const answer = useSteady(async (text: string) => { const mine = ++turn.current; asked.current = ""; setMending(null); setState("working"); setShown({ ...NOTHING, heard: text }); try { await ask({ text }, text, mine); } catch (e) { if (mine === turn.current) { setState("idle"); setShown({ ...NOTHING, heard: text, note: (e as Error).message }); } } });

  /** What was heard, on its way to an answer. If the ears aren't sure, he asks first; "yes" then means what he asked. */
  const take = useSteady(async (text: string, ask: string) => {
    const doubt = asked.current; asked.current = "";
    if (doubt && YES.test(text)) return answer(doubt);
    if (doubt && NO.test(text)) { setState("idle"); setShown({ ...NOTHING, note: "Say it again, or click on the words to correct them.", heard: doubt }); return; }
    if (!ask) return answer(text);
    const mine = turn.current; asked.current = ask; setState("idle"); setShown({ ...NOTHING, heard: text, ask });
    await speak("talk", `Did you say: ${ask.replace(/[.?!]+$/, "")}?`, { who: "merlin" }); if (mine === turn.current) next.current = Date.now() + 9000;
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
    if (held.current || away) return;
    held.current = true; turn.current++; since.current = performance.now(); kept.current = []; stop(); setMending(null); setShown(null); setState(steady.current ? "listening" : "opening"); setUsing(steady.current?.name ?? "");
    void tell("private/ready", {}).catch(() => {});
    void follow(turn.current);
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

  // ---- waiting for his name, only if it is switched on
  useEffect(() => { const see = () => setHidden(document.hidden); see(); document.addEventListener("visibilitychange", see); return () => document.removeEventListener("visibilitychange", see); }, []);
  const wake = !!m?.wake; useEffect(() => { if (!wake) return; const t = setInterval(readManner, 10_000); return () => clearInterval(t); }, [wake]);
  const listens = wake && !!m?.hears && !m.hush && !m.muted && !m.locked && !hidden && !away;
  const heard = useSteady(async (sound: Float32Array[]) => {
    const mine = turn.current, spoke = talking.current, free = Date.now() < next.current;
    try {
      const a = await tell<{ text: string; spoke: boolean; called?: boolean }>(`private/wake?speaking=${+spoke}&open=${+free}`, pcm(sound), true);
      if (held.current || mine !== turn.current) return;
      if (a.called) { stop(); next.current = Date.now() + 9000; setShown({ ...NOTHING, note: "" , said: "Yes?" }); void tell("private/ready", {}).catch(() => {}); return; }
      if (a.text) { next.current = 0; stop(); await take(a.text, ""); } else if (spoke && a.spoke) stop(); else resume(); // somebody spoke, though not to him: he still doesn't talk over them
    } catch { resume(); }
  });
  useEffect(() => {
    if (!listens) return;
    let gone = false; const find = new Finder();
    const frame = (f: Float32Array) => { if (held.current) { find.reset(); if (kept.current.length < 1700) kept.current.push(f); return; } const got = find.hear(f, talking.current); if (got === "begun") pause(); else if (got) void heard(got); };
    void open(frame, () => { steady.current = null; setWaiting(false); setAgain((n) => n + 1); }).then((e) => { if (gone) return e.close(); steady.current = e; setWaiting(true); }, (e: Error) => { if (!gone) setShown({ ...NOTHING, note: `I can’t listen for my name. ${e.message}` }); });
    return () => { gone = true; steady.current?.close(); steady.current = null; setWaiting(false); resume(); };
  }, [listens, heard, mic, again]);

  // ---- what was said goes away by itself, unless it is being read
  const box = useRef<HTMLElement>(null);
  useEffect(() => { if (!shown || speaking || state !== "idle" || mending !== null) return; const t = setInterval(() => { if (!box.current?.matches(":hover, :focus-within")) setShown(null); }, shown.sources.length || shown.ask ? 25_000 : 11_000); return () => clearInterval(t); }, [shown, speaking, state, mending]);
  const shut = useCallback(() => { turn.current++; asked.current = ""; setMending(null); stop(); setShown(null); setState("idle"); }, []);
  if (!place || away || (m && !m.hears)) return null;
  const words = state === "opening" ? "Opening the microphone…" : state === "listening" ? `Listening${using && `: ${using}`}` : state === "working" ? "One moment…" : waiting ? "Listening for “Merlin”" : wake && m && (m.hush || m.muted) ? `Not listening: ${m.muted ? "muted" : "quiet hours"}` : "";
  return createPortal(
    <>
      {shown && <aside ref={box} className={css.words} aria-label="Merlin">
        {shown.heard && (mending === null ? <p className={css.heard}>{state === "idle" ? <button type="button" title="Click to correct it" onClick={() => setMending(shown.ask || shown.heard)}>“{shown.heard}”</button> : `“${shown.heard}”`}</p>
          : <form className={css.mend} onSubmit={(e) => { e.preventDefault(); const t = mending.trim(); if (t.length > 1) { stop(); void answer(t); } }}><input autoFocus aria-label="What you said" value={mending} maxLength={300} onChange={(e) => setMending(e.target.value)} onKeyDown={(e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); setMending(null); } }} /><button type="submit">Ask</button></form>)}
        {shown.ask && mending === null && <div role="status" className={css.asks}><p>Did you say “{shown.ask}”</p><button type="button" onClick={() => { stop(); void answer(shown.ask!); }}>Yes</button><button type="button" onClick={() => { stop(); setMending(shown.ask!); }}>Correct it</button></div>}
        <div role="status">{shown.said && <p className={css.said}><b>{shown.name}:</b> {shown.said}</p>}{(shown.note || (shown.said && trouble)) && <p className={css.note}>{shown.note || trouble}</p>}</div>
        {shown.sources.length > 0 && <ul>{shown.sources.map((s, i) => { const body = <>{s.title}<small>{[s.by && `Answered by ${s.by}`, s.from, s.day || s.at ? new Date(s.day ? `${s.day}T12:00:00` : s.at! * 1000).toLocaleDateString("en-US", { month: "short", day: "numeric" }) : ""].filter(Boolean).join(", ")}</small></>; return <li key={i}>{s.entry ? <button type="button" onClick={() => onEntry(s.entry)}>{body}</button> : web(s.url) ? <a href={s.url} target="_blank" rel="noopener noreferrer">{body}</a> : body}</li>; })}</ul>}
        <button type="button" className={css.shut} aria-label="Close" onClick={shut}>×</button>
      </aside>}
      {gear && <Gear onLeave={() => setGear(false)} />}
      <div className={css.mic} data-state={state} data-on={state === "listening" || waiting || gear}>
        <button type="button" className={css.hold} aria-label="Hold to talk to Merlin" title={`Hold to talk to Merlin. ${known.hearing.key.name} does the same.`} aria-pressed={state === "listening"}
          onPointerDown={(e) => { if (e.button === 0) { e.preventDefault(); void begin(); } }} onContextMenu={(e) => e.preventDefault()} onKeyDown={(e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); e.stopPropagation(); if (!e.repeat) void begin(); } }} onKeyUp={(e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); void end(); } }}>
          <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden><rect x="9" y="3.5" width="6" height="11" rx="3" /><path d="M5.8 11.5a6.2 6.2 0 0 0 12.4 0M12 17.7v3M9 20.7h6" /></svg><i className={css.light} />
        </button>
        <button type="button" className={css.gear} aria-label="Voice settings" title="Voice settings" aria-expanded={gear} onClick={() => { setShown(null); void look(); setGear(!gear); }}>
          <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" aria-hidden><path d="M10.3 3h3.4l.5 2.6 1.9 1.1 2.5-.9 1.7 2.9-2 1.8v2.2l2 1.8-1.7 2.9-2.5-.9-1.9 1.1-.5 2.6h-3.4l-.5-2.6-1.9-1.1-2.5.9-1.7-2.9 2-1.8v-2.2l-2-1.8 1.7-2.9 2.5.9 1.9-1.1z" /><circle cx="12" cy="11.9" r="2.9" /></svg>
        </button>
        <p className={css.state} role="status">{words}</p>
      </div>
    </>, place);
}
