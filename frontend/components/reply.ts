import { useCallback, useEffect, useState } from "react";
import type { AgentInfo } from "./agents";

/** What the owner answered to the sender of an entry (backend: ReplyRow). A draft is not one: it stays in this browser. */
export interface Reply { id: string; status: "approved" | "picked_up"; text: string; approved_at: string; picked_up_at: string | null }
/** The parts of an entry that a reply is made from. */
export interface Answerable {
  id: string; title: string; short_title: string; asks: string; why: string; rated_by: string;
  metrics: { label: string; value: number; unit?: string }[]; reply?: Reply | null; deleted_at?: string | null;
}

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000", KEY = "merlin-reply-";
const line = (s: string) => s.trim().replace(/\s+/g, " ").replace(/([^.!?”"’)])([”"’)]*)$/, "$1$2.");
const wordsOf = (s: string) => new Set((s.toLowerCase().match(/[\p{L}\d]{4,}/gu) ?? []).map((w) => w.replace(/s$/, "")));

/** The figures that what is asked is about; the first few when it names none. */
function figuresFor(e: Answerable) {
  const about = wordsOf(`${e.asks} ${e.why}`), all = (e.metrics ?? []).filter((m) => m.label), named = all.filter((m) => [...wordsOf(m.label)].some((w) => about.has(w)));
  return (named.length ? named : all).slice(0, 6);
}

/** A first draft, put together from the entry itself. Nothing here is written by a model. */
export function firstDraft(e: Answerable, who: string): string {
  const figures = figuresFor(e), why = e.rated_by === "you" ? "" : e.why;
  return [
    `Hi ${who},`,
    `This is about your M.E.R.L.I.N. entry “${e.title}” (ID ${e.id}).`,
    [`What M.E.R.L.I.N. told me to do: ${e.asks ? line(e.asks) : "Nothing."}`, why && `Its reason: ${line(why)}`].filter(Boolean).join("\n"),
    figures.length ? `Figures:\n${figures.map((m) => `- ${m.label}: ${typeof m.value === "number" ? m.value.toLocaleString("en-US", { maximumFractionDigits: 6 }) : m.value}${m.unit ? ` ${m.unit}` : ""}`).join("\n")}` : "",
    "My answer: ",
    "Once you have read this, please mark it as picked up: call get_pending_replies in M.E.R.L.I.N., then ack_reply.",
  ].filter(Boolean).join("\n\n");
}

const read = (id: string) => { try { return localStorage.getItem(KEY + id); } catch { return null; } };
const keep = (id: string, words: string | null) => { try { if (words === null) localStorage.removeItem(KEY + id); else localStorage.setItem(KEY + id, words); } catch { /* storage is blocked: the draft lasts as long as the page */ } };

export const stateOf = (r: Reply | null | undefined, draft: boolean) => (draft ? "Draft" : r?.status === "picked_up" ? "Picked up" : r ? "Approved" : "");
export const appOf = (agents: AgentInfo[] | null, sender: string) => agents?.find((a) => a.id === sender)?.app ?? null;
export const copy = async (words: string) => { try { await navigator.clipboard.writeText(words); return true; } catch { return false; } };

/** Writing back to the sender of `entry`. Until `approve` has succeeded the words never leave this page. */
export function useReply(entry: Answerable | null, who: string, onApproved: () => void) {
  const id = entry?.id ?? null, [draft, setDraft] = useState<string | null>(null), [writing, setWriting] = useState(false), [busy, setBusy] = useState(false), [said, setSaid] = useState("");
  useEffect(() => { setDraft(id ? read(id) : null); setWriting(false); setBusy(false); setSaid(""); }, [id]);
  const edit = useCallback((words: string) => { if (id) { setDraft(words); keep(id, words); } }, [id]);
  const begin = () => { if (!entry) return; setSaid(""); if (draft === null) edit(firstDraft(entry, who)); setWriting(true); };
  const cancel = () => { if (id) keep(id, null); setDraft(null); setWriting(false); setSaid(""); };
  const approve = async () => {
    if (!id || !draft?.trim() || busy) return;
    const words = draft.trim(); setBusy(true); setSaid("");
    try {
      const r = await fetch(`${API_URL}/api/submissions/${id}/reply`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: words }) });
      if (!r.ok) { const why = (await r.json().catch(() => null))?.detail; throw new Error(typeof why === "string" ? why : `the hub answered ${r.status}`); }
      const copied = await copy(words);
      keep(id, null); setDraft(null); setWriting(false); onApproved();
      setSaid(copied ? `Approved and copied. ${who} can pick it up now.` : `Approved, and ${who} can pick it up now. It couldn’t be copied, so use Copy below.`);
    } catch (e) { setSaid(`Not approved: ${e instanceof TypeError ? "the hub can’t be reached" : (e as Error).message}. Your draft is kept.`); } finally { setBusy(false); }
  };
  return { draft, writing, busy, said, setSaid, begin, edit, cancel, approve, leave: () => setWriting(false), state: stateOf(entry?.reply, draft !== null) };
}
