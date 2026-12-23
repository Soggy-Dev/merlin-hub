"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";
import { Finder, open, pcm, type Ear } from "./ears";
import { onScreen, SCREEN } from "./screen";
import { pause, readManner, resume, speak, stop, useVoice, type Who } from "./voice";
import { useSteady } from "../steady";
import css from "./mic.module.css";

const HERE = process.env.NEXT_PUBLIC_BRIEFING_URL || "http://127.0.0.1:8787";
interface Source { title: string; url: string; from: string; at?: number | null; day?: string; entry: string; by?: string }
export interface Deed { stop?: boolean; open?: string; close?: boolean; entry?: string; read?: string }
interface Answer { heard: string; who: Who; name: string; said: string; sources: Source[]; do: Deed; later: string; first?: boolean }
interface Shown { heard: string; who: Who; name: string; said: string; sources: Source[]; note: string }
type State = "idle" | "listening" | "working";
const NOTHING: Shown = { heard: "", who: "merlin", name: "Merlin", said: "", sources: [], note: "" }, web = (u: string) => (/^https?:\/\//i.test(u) ? u : undefined);

const tell = async <T,>(path: string, body: unknown, sound = false): Promise<T> => {
  let r: Response;
  try { r = await fetch(`${HERE}/${path}`, { method: "POST", cache: "no-store", headers: { "Content-Type": sound ? "application/octet-stream" : "application/json" }, body: sound ? (body as BodyInit) : JSON.stringify(body), signal: AbortSignal.timeout(150_000) }); } catch { throw new Error("The briefing program isn’t answering. Start M.E.R.L.I.N from its desktop icon."); }
  const a = await r.json().catch(() => ({})); if (!r.ok) throw new Error(a.error || "That went wrong. Ask me again."); return a as T;
};

/** The topmost open board. A board makes everything outside it unreachable, so the button moves into it. */
const top = () => (typeof document === "undefined" ? null : ([...document.querySelectorAll("dialog[open]")].pop() ?? document.querySelector("main")) as HTMLElement | null);
const watch = (f: () => void) => { const o = new MutationObserver(f); o.observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ["open"] }); return () => o.disconnect(); };
/** Whether the space bar belongs to something else just now. */
const taken = () => !!document.activeElement?.closest("input, textarea, select, button, a, summary, iframe, [contenteditable='true'], [role='slider']");

/** Talking to Merlin, and in the vault to the banker. The microphone is on while the button or the space bar is held, or, if that is switched on under the bell, while the word "Merlin" is waited for. */
export default function Mic({ away, onDo, onEntry }: { away: boolean; onDo: (d: Deed) => void; onEntry: (id: string) => void }) {
  const { manner: m, speaking, trouble } = useVoice(), place = useSyncExternalStore(watch, top, () => null);
  const [state, setState] = useState<State>("idle"), [shown, setShown] = useState<Shown | null>(null), [waiting, setWaiting] = useState(false), [hidden, setHidden] = useState(false);
  const held = useRef(false), kept = useRef<Float32Array[]>([]), ear = useRef<Ear | null>(null), steady = useRef<Ear | null>(null), turn = useRef(0), since = useRef(0), next = useRef(0); // `next`: until when he listens without his name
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
  const answer = useSteady(async (text: string) => { const mine = ++turn.current; setState("working"); try { await ask({ text }, text, mine); } catch (e) { if (mine === turn.current) { setState("idle"); setShown({ ...NOTHING, heard: text, note: (e as Error).message }); } } });

  // ---- while it is held
  const begin = useSteady(async () => {
    if (held.current || away) return;
    held.current = true; turn.current++; since.current = performance.now(); kept.current = []; stop(); setShown(null); setState("listening");
    void tell("private/ready", {}).catch(() => {});
    if (steady.current) return; // it is on already
    try { const e = await open((f) => { if (held.current && kept.current.length < 1700) kept.current.push(f); }, () => {}); if (held.current) ear.current = e; else e.close(); }
    catch { if (held.current) { held.current = false; setState("idle"); setShown({ ...NOTHING, note: "The microphone isn’t allowed or not connected. Allow it for this page in the browser’s address bar." }); } }
  });
  const end = useSteady(async () => {
    if (!held.current) return;
    held.current = false; const sound = kept.current, mine = turn.current; kept.current = []; ear.current?.close(); ear.current = null;
    if (sound.length < 12) { setState("idle"); setShown({ ...NOTHING, note: performance.now() - since.current < 700 ? "Hold it while you speak, then let go." : "I heard nothing." }); return; }
    setState("working");
    try {
      const { text } = await tell<{ text: string }>("hear", pcm(sound), true); if (mine !== turn.current) return;
      if (!text) { setState("idle"); setShown({ ...NOTHING, note: "I heard no words." }); return; }
      await answer(text);
    } catch (e) { if (mine === turn.current) { setState("idle"); setShown({ ...NOTHING, note: (e as Error).message }); } }
  });
  useEffect(() => {
    const down = (e: KeyboardEvent) => { if (e.key !== " " || e.ctrlKey || e.altKey || e.metaKey || taken() || document.querySelector("main")?.dataset.ready !== "true") return; e.preventDefault(); if (!e.repeat) void begin(); }, up = (e: KeyboardEvent) => { if (e.key === " " && held.current) { e.preventDefault(); void end(); } }, off = () => void end();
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
      if (a.text) { next.current = 0; stop(); await answer(a.text); } else if (spoke && a.spoke) stop(); else resume(); // somebody spoke, though not to him: he still doesn't talk over them
    } catch { resume(); }
  });
  useEffect(() => {
    if (!listens) return;
    let gone = false; const find = new Finder();
    const frame = (f: Float32Array) => { if (held.current) { find.reset(); if (kept.current.length < 1700) kept.current.push(f); return; } const got = find.hear(f, talking.current); if (got === "begun") pause(); else if (got) void heard(got); };
    void open(frame, () => { steady.current = null; setWaiting(false); }).then((e) => { if (gone) return e.close(); steady.current = e; setWaiting(true); }, () => setShown({ ...NOTHING, note: "I can’t wait for my name: the microphone isn’t allowed or not connected." }));
    return () => { gone = true; steady.current?.close(); steady.current = null; setWaiting(false); resume(); };
  }, [listens, heard]);

  // ---- what was said goes away by itself, unless it is being read
  const box = useRef<HTMLElement>(null);
  useEffect(() => { if (!shown || speaking || state !== "idle") return; const t = setInterval(() => { if (!box.current?.matches(":hover, :focus-within")) setShown(null); }, shown.sources.length ? 25_000 : 11_000); return () => clearInterval(t); }, [shown, speaking, state]);
  const shut = useCallback(() => { turn.current++; stop(); setShown(null); setState("idle"); }, []);
  if (!place || away || (m && !m.hears)) return null;
  const words = state === "listening" ? "Listening" : state === "working" ? "One moment…" : waiting ? "Listening for “Merlin”" : wake && m && (m.hush || m.muted) ? `Not listening: ${m.muted ? "muted" : "quiet hours"}` : "";
  return createPortal(
    <>
      {shown && <aside ref={box} className={css.words} aria-label="Merlin">
        {shown.heard && <p className={css.heard}>“{shown.heard}”</p>}
        <div role="status">{shown.said && <p className={css.said}><b>{shown.name}:</b> {shown.said}</p>}{(shown.note || (shown.said && trouble)) && <p className={css.note}>{shown.note || trouble}</p>}</div>
        {shown.sources.length > 0 && <ul>{shown.sources.map((s, i) => { const body = <>{s.title}<small>{[s.by && `Answered by ${s.by}`, s.from, s.day || s.at ? new Date(s.day ? `${s.day}T12:00:00` : s.at! * 1000).toLocaleDateString("en-US", { month: "short", day: "numeric" }) : ""].filter(Boolean).join(", ")}</small></>; return <li key={i}>{s.entry ? <button type="button" onClick={() => onEntry(s.entry)}>{body}</button> : web(s.url) ? <a href={s.url} target="_blank" rel="noopener noreferrer">{body}</a> : body}</li>; })}</ul>}
        <button type="button" className={css.shut} aria-label="Close" onClick={shut}>×</button>
      </aside>}
      <div className={css.mic} data-state={state} data-on={state === "listening" || waiting}>
        <button type="button" className={css.hold} aria-label="Hold to talk to Merlin" title="Hold to talk to Merlin. The space bar does the same." aria-pressed={state === "listening"}
          onPointerDown={(e) => { if (e.button === 0) { e.preventDefault(); void begin(); } }} onContextMenu={(e) => e.preventDefault()} onKeyDown={(e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); e.stopPropagation(); if (!e.repeat) void begin(); } }} onKeyUp={(e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); void end(); } }}>
          <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden><rect x="9" y="3.5" width="6" height="11" rx="3" /><path d="M5.8 11.5a6.2 6.2 0 0 0 12.4 0M12 17.7v3M9 20.7h6" /></svg><i className={css.light} />
        </button>
        <p className={css.state} role="status">{words}</p>
      </div>
    </>, place);
}
