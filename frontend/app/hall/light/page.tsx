"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { nextTry } from "@/components/again";
import { nameIn, useAgents } from "@/components/agents";
import { useTopics } from "@/components/topics";
import { useSteady } from "@/components/steady";
import Undo, { type Note } from "@/components/Undo";
import { useGrok } from "@/components/hall/AskGrok";
import BoardView, { aloud, type Open } from "@/components/hall/BoardView";
import { useConnectorDown } from "@/components/hall/connector";
import Drop from "@/components/hall/Drop";
import type { Entry } from "@/components/hall/entry";
import { markOpened } from "@/components/hall/fresh";
import Mic, { type Deed } from "@/components/hall/Mic";
import { useRecords } from "@/components/hall/records";
import { SCREEN } from "@/components/hall/screen";
import { boardFor, isBoard } from "@/components/hall/slates";
import { search } from "@/components/hall/useNodes";
import { speak, stop, useDaily, useHush, useVoice } from "@/components/hall/voice";
import { webOf, type Node } from "@/components/hall/web";
import { Board } from "@/components/hall/vault/Board";
import { askRoom, holdFull, type Room } from "../room";
import Inside, { type Hot } from "./Inside";
import type { Mood } from "./orb";
import css from "./light.module.css";

const Bell = dynamic(() => import("@/components/hall/Bell"), { ssr: false }), Vault = dynamic(() => import("@/components/hall/vault/Vault"), { ssr: false });
const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000", WS_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/ws";
const NONE: Entry[] = [];

/** The hall without the hall: only the orb, seen from inside. Everything Merlin does works here too; nothing of the 3D hall is loaded. */
export default function LightPage() {
  const agents = useAgents(), topics = useTopics(), [news, setNews] = useState(0), { records, all, failed, rate, reload } = useRecords(true, news);
  const { line, online, busy, ripple } = useFeed(setNews), cut = useConnectorDown(true), { speaking, manner } = useVoice(); useHush(); useDaily(true);
  const [room, setRoom] = useState<Room | null>(null), [auto, setAuto] = useState(false), [still, setStill] = useState(false);
  const [hot, setHot] = useState<Hot | null>(null), [mood, setMood] = useState<Mood>("Ready"), [needs, setNeeds] = useState(false), [fresh, setFresh] = useState(""), [blind, setBlind] = useState(false), label = useRef<HTMLParagraphElement>(null), [open, setOpen] = useState<Open | null>(null), [bell, setBell] = useState(false), [vault, setVault] = useState(false), [text, setText] = useState(""), typed = useRef<((t: string) => void) | null>(null);
  // The orb is laid out anew only when an entry came, went, or changed its topic or whether it waits, not each time the list is read.
  const shape = (records ?? NONE).map((e) => `${e.id} ${e.domain} ${e.rating === "needs_you"}`).join("|") + topics.length, web = useMemo(() => webOf(records ?? NONE, topics.map((t) => t.id)), [shape]); // eslint-disable-line react-hooks/exhaustive-deps
  const byId = useMemo(() => new Map((all ?? NONE).map((e) => [e.id, e])), [all]), nodeOf = useMemo(() => new Map(web.nodes.map((n) => [n.id, n])), [web]), waiting = useMemo(() => (records ?? NONE).filter((e) => e.rating === "needs_you").sort((a, b) => (b.created_at ?? "").localeCompare(a.created_at ?? "")).flatMap((e) => nodeOf.get(e.id) ?? []), [nodeOf]); // eslint-disable-line react-hooks/exhaustive-deps -- newest first; `nodeOf` is new whenever one more or one less waits
  const hits = useMemo(() => (text.trim().length < 2 || !all ? null : search(all, text, topics, (id) => nameIn(agents, id)).flatMap((e) => nodeOf.get(e.id) ?? [])), [text, all, topics, agents, nodeOf]);
  // What is lit, and the way from it to the core: what is pointed at, else what is being read, what was typed, what needs the owner, or what has just come in.
  const lit = useMemo((): Node[] | null => {
    const one = (id: string | null | undefined) => { const n = id ? nodeOf.get(id) : undefined; return n ? [n] : null; };
    return (hot && !open ? (hot.node ? one(hot.node.id) : web.nodes.filter((n) => n.topic === hot.topic)) : null) ?? one(open?.entry) ?? (hits?.length ? hits : null) ?? (needs && waiting.length ? waiting : null) ?? one(fresh);
  }, [hot, open, hits, needs, waiting, fresh, web, nodeOf]);
  const shut = useCallback(() => setOpen(null), []), show = useCallback((to: Open | null) => { if (to?.entry) markOpened(to.entry); setHot(null); setOpen(to); }, []);
  useEffect(() => { if (!ripple) return; setFresh(ripple.id); const t = setTimeout(() => setFresh(""), 2600); return () => clearTimeout(t); }, [ripple]); // a new entry shows itself for a moment
  const onEntry = useSteady((id: string) => { const e = byId.get(id); if (e) show({ board: boardFor(e), entry: id }); });
  const changed = useCallback(() => { void reload(); }, [reload]), [note, setNote] = useState<Note | null>(null), noted = useRef(0), tell = useCallback((said: string, undo?: () => void) => setNote({ key: ++noted.current, text: said, undo }), []);
  const grok = useGrok(tell, changed), tellOver = useCallback((text: string) => setNote({ key: ++noted.current, text, over: true }), []), opened = open?.entry ? byId.get(open.entry) : undefined;

  useEffect(() => { document.title = "M.E.R.L.I.N, light mode"; setAuto(location.search.includes("auto")); const q = matchMedia("(prefers-reduced-motion: reduce)"), f = () => setStill(q.matches); f(); q.addEventListener("change", f); return () => q.removeEventListener("change", f); }, []);
  const asked = useRef(false);
  useEffect(() => { if (asked.current || !all) return; asked.current = true; const id = location.hash.slice(1); if (id) onEntry(id); }, [all, onEntry]); // what was being read in the hall
  useEffect(() => { const look = () => void askRoom().then(setRoom); look(); const t = setInterval(look, 60_000); return () => clearInterval(t); }, []);
  useEffect(() => { Object.assign(SCREEN, { entry: open?.entry ?? "", board: open?.board ?? "", vault, list: bell || !!open?.brief }); }, [open, vault, bell]);

  const away = useCallback((e: Entry, how: "archive" | "trash") => {
    const name = e.short_title || e.title, send = async (action: string) => { const r = await fetch(`${API_URL}/api/submissions/many`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ids: [e.id], action }) }); if (!r.ok) throw new Error(String(r.status)); };
    setOpen(null);
    const saved = send(how).then(() => true, () => { tell(`“${name}” is still here: the hub didn’t save that. Try again.`); return false; }).finally(reload);
    tell(how === "archive" ? "Archived" : "In the trash for 30 days", async () => {
      setNote(null); if (!(await saved)) return;
      try { await send(how === "archive" ? "unarchive" : "restore"); tell(`“${name}” is back.`); } catch { tell(`“${name}” couldn’t be brought back just now. You can restore it on the dashboard.`); }
      void reload();
    });
  }, [reload, tell]);
  // The same requests as in the hall. What is private is shut before anything else opens.
  const onDo = useSteady((d: Deed) => {
    if (d.research) return void grok.ask(d.research);
    if (d.close) return open ? shut() : bell ? setBell(false) : setVault(false);
    if (d.read) { const e = byId.get(d.read); if (!e) return; if (!vault && !bell) onEntry(e.id); setTimeout(() => void speak(e.id, aloud(e)), vault || bell ? 0 : 350); return; }
    if (d.open === "vault") { shut(); setBell(false); return setVault(true); }
    if (d.open === "bell") return setBell(true);
    setVault(false); setBell(false);
    if (d.entry) return onEntry(d.entry);
    if (d.open === "topics") return shut();
    if (d.open === "brief") return show({ board: "needs", entry: null, brief: true });
    if (d.open && isBoard(d.open)) show({ board: d.open, entry: null });
  });
  const back = useCallback(async () => {
    holdFull();
    try { await fetch(`${API_URL}/api/light?on=false`, { method: "POST", signal: AbortSignal.timeout(2000) }); } catch { /* it ends by itself */ }
    location.assign("/hall");
  }, []);

  const reading = !!open || bell || vault, tight = !!room && room.limit > 0 && room.used >= room.limit, said = hot && !open ? web.topics[hot.topic] : undefined, name = (id: string) => topics.find((t) => t.id === id)?.name ?? id;
  const about = (n: Node) => { const e = byId.get(n.id); return e?.short_title || e?.title || "An entry"; }, tone = (topic: number) => ({ color: `rgb(${web.topics[topic].hue.map((v) => Math.floor(v * 200 + 55)).join(" ")})` }), at = open?.entry ? nodeOf.get(open.entry) : undefined;
  useEffect(() => { if (!needs || reading) return; const key = (e: KeyboardEvent) => { if (e.key === "Escape" && !e.defaultPrevented) setNeeds(false); }; window.addEventListener("keydown", key); return () => window.removeEventListener("keydown", key); }, [needs, reading]);
  // One word for what he does, as the lamp of the talk button has it.
  const word = mood !== "Ready" ? (busy && mood === "Thinking" ? "Working" : mood) : !manner ? "" : manner.muted ? "Muted" : manner.warm && !manner.warm.ready ? "Warming up" : manner.locked || manner.game ? "Not listening" : "Ready";
  return (
    <main className={css.page} data-ready="true" data-reading={reading} data-side={at && web.nodes[at.at].p[0] > 0 ? "left" : at ? "right" : undefined}>
      <h1 className={css.unseen}>M.E.R.L.I.N., light mode</h1>
      <Inside web={web} lit={lit} hot={open ? null : hot} rest={reading || needs} aside={needs} still={still} go={!!records || failed} busy={busy || !!grok.busy} label={label} onHot={setHot} onPick={(n) => (n ? onEntry(n.id) : setNeeds(false))} onMood={setMood} onBlind={() => setBlind(true)} />
      {hot && said && <p ref={label} className={css.label} role="tooltip">{hot.node ? about(hot.node) : name(said.id)}<small style={tone(hot.topic)}>{hot.node ? `${name(said.id)}${hot.node.needs ? ", needs you" : ""}` : `${said.count} ${said.count === 1 ? "entry" : "entries"}`}</small></p>}
      <ul className={css.unseen} aria-label="Entries">{web.nodes.map((n) => <li key={n.id}><button type="button" onFocus={(f) => f.currentTarget.matches(":focus-visible") && setHot({ node: n, topic: n.topic })} onBlur={() => setHot(null)} onClick={() => onEntry(n.id)}>{about(n)}{n.needs && ", needs you"}</button></li>)}</ul>
      <nav className={css.does} aria-label="In light mode">
        <button type="button" aria-expanded={needs} onClick={() => setNeeds(!needs)}>Needs you{waiting.length > 0 && <b>{waiting.length}</b>}</button>
        <button type="button" onClick={() => show({ board: "needs", entry: null, brief: true })}>Brief</button>
        <button type="button" onClick={() => setVault(true)}>Vault</button>
        <button type="button" onClick={() => (speaking ? stop() : setBell(true))}>{speaking ? "Stop Merlin" : "Your day"}</button>
        <button type="button" onClick={back}>{tight ? "Full hall anyway" : "Full hall"}</button>
      </nav>
      {needs && !reading && <section className={css.card} aria-labelledby="needs-title"><h2 id="needs-title">Needs you</h2>
        {waiting.length ? <ul>{waiting.map((n) => <li key={n.id}><button type="button" onClick={() => onEntry(n.id)} onPointerEnter={() => setHot({ node: n, topic: n.topic })} onPointerLeave={() => setHot(null)}>{about(n)}<small><i style={tone(n.topic)}>{name(web.topics[n.topic].id)}</i>{byId.get(n.id)?.asks && `. ${byId.get(n.id)!.asks}`}</small></button></li>)}</ul> : <p>Nothing needs you just now.</p>}
        <button type="button" className={css.shut} onClick={() => setNeeds(false)}>Close</button></section>}
      <form className={css.ask} onSubmit={(f) => { f.preventDefault(); const t = text.trim(); if (t.length < 2 || !typed.current) return; typed.current(t); setText(""); }}>
        <input aria-label="Ask Merlin, or find an entry" placeholder="Ask Merlin, or find an entry" value={text} maxLength={600} autoComplete="off" onChange={(f) => setText(f.target.value)} onKeyDown={(f) => { if (f.key === "Escape") { f.preventDefault(); f.stopPropagation(); setText(""); f.currentTarget.blur(); } }} />
        {text.trim().length > 1 ? <button type="submit">Ask</button> : <span aria-hidden>{word}</span>}
      </form>
      <p className={css.line} role="status">{!online || failed ? "The hub isn’t answering. Trying again." : blind ? "The orb can’t be drawn on this computer just now. Everything else works." : cut ? "Connector offline: other apps can’t reach the hub. Start M.E.R.L.I.N. from its icon again." : line || (hits ? (hits.length ? `${hits.length} found` : "Nothing found. Press Enter to ask Merlin.") : records && !records.length ? "No entries yet." : auto && room ? `The 3D hall closed because memory was nearly full. ${room.freeGB} GB is free now.` : "")}</p>
      {open && <BoardView open={open} there records={records ?? NONE} all={all} agents={agents} topics={topics} still={still} onOpen={show} onClose={shut} onRate={rate} onChanged={changed} onAway={away} />}
      {vault && <Board name="The vault" onLeave={() => setVault(false)}><Vault onLeave={() => setVault(false)} /></Board>}
      {bell && <Board name="Merlin" onLeave={() => setBell(false)}><Bell onLeave={() => setBell(false)} /></Board>}
      <Mic away={false} onDo={onDo} onEntry={(id) => onDo({ entry: id })} typed={typed} />
      <Drop entry={opened ? { id: opened.id, name: opened.short_title || opened.title } : null} away={vault} onSay={tellOver} onDone={changed} />
      {(!open || note?.over) && <Undo small note={note} onGone={() => setNote(null)} />}
    </main>
  );
}

/** What the hub reports: a line in words, whether something is being read or audited, and where a new entry came in. */
function useFeed(onNews: React.Dispatch<React.SetStateAction<number>>) {
  const [line, setLine] = useState(""), [online, setOnline] = useState(true), [busy, setBusy] = useState(false), [ripple, setRipple] = useState<{ id: string; key: number } | null>(null);
  useEffect(() => {
    let ws: WebSocket | undefined, retry: ReturnType<typeof setTimeout>, clear: ReturnType<typeof setTimeout>, ends: ReturnType<typeof setTimeout>, gone = false, failed = 0, key = 0;
    const say = (s: string) => { clearTimeout(clear); setLine(s); clear = setTimeout(() => setLine(""), 9000); }, work = (on: boolean) => { clearTimeout(ends); setBusy(on); if (on) ends = setTimeout(() => setBusy(false), 5 * 60_000); }; // never for ever, if the end is missed
    const connect = () => {
      ws = new WebSocket(WS_URL);
      ws.onopen = () => { failed = 0; setOnline(true); onNews((n) => n + 1); }; // whatever came while the line was down
      ws.onmessage = (m) => {
        try {
          const e = JSON.parse(m.data) as { stage: string; submission_id?: string; payload?: { title?: string; topic?: string } }, name = e.payload?.title ?? "an entry";
          if (e.stage === "INGESTED") say(`New: ${name}`);
          if (e.stage === "SORTED") { say(`Filed “${name}” under ${e.payload?.topic}`); if (e.submission_id) setTimeout(() => setRipple({ id: e.submission_id!, key: ++key }), 900); }
          if (e.stage === "AUDITING") work(true); else if (e.stage.startsWith("AUDIT_")) work(false);
          if (e.stage === "INGESTED" || e.stage === "SORTED" || e.stage === "FILE_ATTACHED" || e.stage.startsWith("AUDIT_")) onNews((n) => n + 1);
        } catch { /* not one of ours */ }
      };
      ws.onclose = () => { if (gone) return; setOnline(false); retry = setTimeout(connect, nextTry(failed++)); };
    };
    connect();
    return () => { gone = true; clearTimeout(retry); clearTimeout(clear); clearTimeout(ends); ws?.close(); };
  }, [onNews]);
  return { line, online, busy, ripple };
}
