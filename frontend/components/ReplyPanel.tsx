"use client";

import { useEffect, useRef } from "react";
import { nameIn, type AgentInfo } from "./agents";
import { appOf, copy, useReply, type Answerable } from "./reply";

const TONE: Record<string, string> = { Draft: "border-amber-500/50 text-amber-300", Approved: "border-sky-500/50 text-sky-300", "Picked up": "border-emerald-500/50 text-emerald-300" };
const BUTTON = "min-h-9 px-3 py-1.5 rounded-lg border border-slate-700 hover:bg-slate-800 disabled:opacity-50", MAIN = "min-h-9 px-3 py-1.5 rounded-lg border border-amber-500/60 bg-amber-500/10 text-amber-200 hover:bg-amber-500/20 disabled:opacity-50";
const when = (at: string) => new Date(at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });

/** The dashboard's way to write back to the sender of an entry; the hall has its own in BoardView. Nothing for senders that can't be answered. */
export default function ReplyPanel({ entry, agents, onApproved }: { entry: Answerable & { source_agent: string }; agents: AgentInfo[] | null; onApproved: () => void }) {
  const who = nameIn(agents, entry.source_agent), app = appOf(agents, entry.source_agent), mail = useReply(entry, who, onApproved), sheet = useRef<HTMLTextAreaElement>(null), r = entry.reply;
  useEffect(() => { const t = sheet.current; if (!mail.writing || !t) return; const at = t.value.indexOf("My answer: "); t.focus(); if (at >= 0) t.setSelectionRange(at + 11, at + 11); }, [mail.writing]);
  if (!app || (entry.deleted_at && !r)) return null;
  return (
    <section aria-label="Your reply" className="border border-slate-800 rounded-xl p-4 text-sm text-slate-200 space-y-3">
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-xs uppercase tracking-wider text-amber-300">Your reply to {who}</h3>
        {mail.state && <span className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${TONE[mail.state]}`}>{mail.state}</span>}
      </div>
      {mail.writing ? (
        <>
          <textarea ref={sheet} aria-label={`Reply to ${who}`} rows={14} maxLength={8000} value={mail.draft ?? ""} onChange={(e) => mail.edit(e.target.value)} onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); mail.leave(); } }} className="w-full resize-y rounded-lg border border-slate-700 bg-[#0b0907] p-3 leading-relaxed text-slate-100" />
          <p className="text-xs text-slate-400">Only you can see this until you approve it. Approving also copies it.</p>
          <div className="flex flex-wrap gap-2 text-xs"><button type="button" onClick={mail.approve} disabled={mail.busy || !mail.draft?.trim()} className={MAIN}>{mail.busy ? "Approving…" : "Approve"}</button><button type="button" onClick={mail.cancel} disabled={mail.busy} className={BUTTON}>Cancel</button></div>
        </>
      ) : (
        <>
          {r && mail.draft === null && <p>{r.picked_up_at ? `${who} picked it up on ${when(r.picked_up_at)}.` : `Approved ${when(r.approved_at)}. ${who} hasn’t picked it up yet.`}</p>}
          <div className="flex flex-wrap gap-2 text-xs">
            {r && mail.draft === null && <><a href={app} target="_blank" rel="noopener noreferrer" className={`${MAIN} inline-flex items-center`}>Open {who}</a><button type="button" onClick={async () => mail.setSaid((await copy(r.text)) ? "Copied." : "It couldn’t be copied. Select the text below instead.")} className={BUTTON}>Copy</button></>}
            {!entry.deleted_at && <button type="button" onClick={mail.begin} className={r && mail.draft === null ? BUTTON : MAIN}>{mail.draft !== null ? "Go on with your reply" : r ? "Write another reply" : "Write reply"}</button>}
          </div>
          {r && mail.draft === null && <details><summary className="text-xs text-slate-400">What you wrote</summary><p className="mt-2 whitespace-pre-wrap">{r.text}</p></details>}
        </>
      )}
      {mail.said && <p role="status" className="text-amber-200">{mail.said}</p>}
    </section>
  );
}
