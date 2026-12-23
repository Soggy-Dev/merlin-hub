"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Badge } from "./OrbView";
import css from "./board.module.css";

const URL_ = process.env.NEXT_PUBLIC_BRIEFING_URL || "http://127.0.0.1:8787"; // on this computer only
interface Line { text: string; url?: string; tone?: "red" | "amber"; entry?: string; note?: string }
interface Brief { made: number; early?: boolean; sections: { title: string; lines: Line[] }[]; silent: string[]; without_model?: string }
interface Note { n: number; title: string; source: string; url: string; entry: string }
interface Answer { question: string; answer: string; why?: string; notes: Note[]; by: string; busy?: boolean }
const web = (u?: string) => (u && /^https?:\/\//i.test(u) ? u : undefined);

/** The morning brief and the answers, both from the briefing program on this computer. */
export function useBriefing(on: boolean) {
  const [brief, setBrief] = useState<Brief | null>(null), [down, setDown] = useState(false), [said, setSaid] = useState<Answer | null>(null), busy = useRef(false);
  useEffect(() => {
    if (!on) return;
    let gone = false;
    const read = async () => { try { const b = (await (await fetch(`${URL_}/brief`, { signal: AbortSignal.timeout(8000) })).json()) as Brief; if (!gone) { setBrief(b); setDown(false); } } catch { if (!gone) setDown(true); } };
    void read(); const every = setInterval(read, 60_000);
    return () => { gone = true; clearInterval(every); };
  }, [on]);
  const ask = useCallback(async (question: string) => {
    if (busy.current || question.trim().length < 2) return;
    busy.current = true; setSaid({ question, answer: "", notes: [], by: "", busy: true });
    try {
      const r = await fetch(`${URL_}/ask`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question }) }), a = await r.json();
      setSaid(r.ok ? { question, ...a } : { question, answer: "", why: a.error ?? "That went wrong.", notes: [], by: "" });
    } catch { setSaid({ question, answer: "", why: "The briefing isn’t running on this computer, so I can’t answer.", notes: [], by: "" }); }
    busy.current = false;
  }, []);
  return { brief, down, said, ask };
}

function Said({ line, onEntry }: { line: Line; onEntry: (id: string) => void }) {
  const url = web(line.url), body = <>{line.text}{line.note && <small>{line.note}</small>}</>;
  return <li data-tone={line.tone}>{line.tone && <Badge tone={line.tone} />}{line.entry ? <button type="button" onClick={() => onEntry(line.entry!)}>{body}</button> : url ? <a href={url} target="_blank" rel="noopener noreferrer">{body}</a> : <p>{body}</p>}</li>;
}

export function BriefPage({ brief, down, said, onEntry }: { brief: Brief | null; down: boolean; said: Answer | null; onEntry: (id: string) => void }) {
  return (
    <>
      {said && <section className={css.whole} aria-live="polite"><h3>{said.question}</h3>
        {said.busy ? <p>Merlin is reading what it has collected…</p> : <>{(said.answer || said.why) && <p>{(said.answer || said.why!).split(/(\[\d+\])/).map((t, i) => (/^\[\d+\]$/.test(t) ? <sup key={i}>{t.slice(1, -1)}</sup> : t))}</p>}
          {said.notes.length > 0 && <ol className={css.sources}>{said.notes.map((n) => <li key={n.n} value={n.n}>{n.entry ? <button type="button" onClick={() => onEntry(n.entry)}>{n.title}</button> : web(n.url) ? <a href={web(n.url)} target="_blank" rel="noopener noreferrer">{n.title}</a> : n.title}<small>{n.source}</small></li>)}</ol>}</>}
      </section>}
      {down && !brief && <p className={css.none}>The briefing isn’t running. Start M.E.R.L.I.N from its desktop icon.</p>}
      {brief && !brief.sections.length && <p className={css.none}>Nothing has been collected yet. The first reading takes about a minute.</p>}
      {brief?.sections.map((s) => <section key={s.title}><h3>{s.title}</h3><ul className={css.brief}>{s.lines.map((l, i) => <Said key={i} line={l} onEntry={onEntry} />)}</ul></section>)}
      {brief && (brief.silent.length > 0 || brief.without_model) && <section><p className={css.note}>{brief.silent.length > 0 && `Not answering lately: ${brief.silent.join(", ")}. `}{brief.without_model}</p></section>}
    </>
  );
}

/** The same question in writing. */
export function AskLine({ onAsk, busy }: { onAsk: (q: string) => void; busy: boolean }) {
  const [text, setText] = useState("");
  return (
    <form className={css.ask} onSubmit={(e) => { e.preventDefault(); if (busy || text.trim().length < 2) return; onAsk(text.trim()); setText(""); }}>
      <label><span>Ask Merlin</span><input value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => /^(Arrow|Page|Home|End)/.test(e.key) && e.stopPropagation()} maxLength={600} placeholder="What needs me today?" autoComplete="off" /></label>
      <button type="submit" disabled={busy}>{busy ? "Reading…" : "Ask"}</button>
    </form>
  );
}
