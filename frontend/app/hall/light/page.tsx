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
import { ago, type Entry } from "@/components/hall/entry";
import { markOpened } from "@/components/hall/fresh";
import Mic, { type Deed } from "@/components/hall/Mic";
import { useRecords } from "@/components/hall/records";
import { SCREEN } from "@/components/hall/screen";
import { boardFor, isBoard } from "@/components/hall/slates";
import { search } from "@/components/hall/useNodes";
import { speak, stop, useDaily, useHush, useVoice } from "@/components/hall/voice";
import { webOf } from "@/components/hall/web";
import { Board } from "@/components/hall/vault/Board";
import { askRoom, holdFull, type Room } from "../room";
import Inside, { seen } from "./Inside";
import css from "./light.module.css";

const Bell = dynamic(() => import("@/components/hall/Bell"), { ssr: false }), Vault = dynamic(() => import("@/components/hall/vault/Vault"), { ssr: false });
const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000", WS_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/ws";
const NONE: Entry[] = [];

/** The hall without the hall: only the orb, seen from inside. Everything Merlin does works here too; nothing of the 3D is loaded. */
export default function LightPage() {
  const agents = useAgents(), topics = useTopics(), [news, setNews] = useState(0), { records, all, failed, rate, reload } = useRecords(true, news);
  const { line, online, busy, ripple } = useFeed(setNews), cut = useConnectorDown(true), { speaking } = useVoice(); useHush(); useDaily(true);
  const [room, setRoom] = useState<Room | null>(null), [auto, setAuto] = useState(false), [still, setStill] = useState(false);
  const [hot, setHot] = useState(-1), [open, setOpen] = useState<Open | null>(null), [bell, setBell] = useState(false), [vault, setVault] = useState(false), [text, setText] = useState(""), typed = useRef<((t: string) => void) | null>(null);
  const web = useMemo(() => webOf(records ?? NONE, topics.map((t) => t.id)), [records, topics]), byId = useMemo(() => new Map((all ?? NONE).map((e) => [e.id, e])), [all]);
  const found = useMemo(() => (text.trim().length < 2 || !all ? null : new Set(search(all, text, topics, (id) => nameIn(agents, id)).map((e) => e.id))), [text, all, topics, agents]), hits = found && found.size && found.size < web.spots.length ? found : null;
  const shut = useCallback(() => setOpen(null), []), show = useCallback((to: Open | null) => { if (to?.entry) markOpened(to.entry); setHot(-1); setOpen(to); }, []);
  const onEntry = useSteady((id: string) => { const e = byId.get(id); if (e) show({ board: boardFor(e), entry: id }); });
  const changed = useCallback(() => { void reload(); }, [reload]), [note, setNote] = useState<Note | null>(null), noted = useRef(0), tell = useCallback((said: string, undo?: () => void) => setNote({ key: ++noted.current, text: said, undo }), []);
  const grok = useGrok(tell, changed);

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

  const spot = hot >= 0 && !open ? web.spots[hot] : undefined, e = spot && byId.get(spot.id), at = spot && seen(spot.x, spot.y), tight = !!room && room.limit > 0 && room.used >= room.limit, waiting = (records ?? NONE).filter((x) => x.rating === "needs_you").length;
  return (
    <main className={css.page} data-ready="true" data-reading={!!open || bell || vault}>
      <h1 className={css.unseen}>M.E.R.L.I.N., light mode</h1>
      <Inside web={web} hot={open ? -1 : hot} found={hits} reading={!!open || bell || vault} still={still} busy={busy || !!grok.busy} ripple={ripple} onHot={setHot} onPick={onEntry} />
      {e && at && <p className={css.label} role="tooltip" style={{ left: at[0], top: at[1] }} data-side={at[0] > innerWidth * 0.62 ? "left" : "right"}><b>{e.short_title || e.title}</b><small>{topics.find((t) => t.id === e.domain)?.name ?? e.domain}, {nameIn(agents, e.source_agent)}, {ago(e.created_at)}{e.rating === "needs_you" && <em>, needs you</em>}</small></p>}
      <ul className={css.unseen} aria-label="Entries">{web.spots.map((s, i) => { const x = byId.get(s.id); return <li key={s.id}><button type="button" onFocus={(f) => f.currentTarget.matches(":focus-visible") && setHot(i)} onBlur={() => setHot(-1)} onClick={() => onEntry(s.id)}>{x?.short_title || x?.title}{s.needs && ", needs you"}</button></li>; })}</ul>
      <nav className={css.does} aria-label="In light mode">
        <button type="button" onClick={() => show({ board: "needs", entry: null })}>Needs you{waiting > 0 && <b>{waiting}</b>}</button>
        <button type="button" onClick={() => show({ board: "needs", entry: null, brief: true })}>Brief</button>
        <button type="button" onClick={() => setVault(true)}>Vault</button>
        <button type="button" onClick={() => (speaking ? stop() : setBell(true))}>{speaking ? "Stop Merlin" : "Your day"}</button>
        <button type="button" onClick={back}>{tight ? "Full hall anyway" : "Full hall"}</button>
      </nav>
      <form className={css.ask} onSubmit={(f) => { f.preventDefault(); const t = text.trim(); if (t.length < 2 || !typed.current) return; typed.current(t); setText(""); }}>
        <input aria-label="Ask Merlin, or find an entry" placeholder="Ask Merlin, or find an entry" value={text} maxLength={600} autoComplete="off" onChange={(f) => setText(f.target.value)} onKeyDown={(f) => { if (f.key === "Escape") { f.stopPropagation(); setText(""); f.currentTarget.blur(); } }} />
        <button type="submit" disabled={text.trim().length < 2}>Ask</button>
      </form>
      <p className={css.line} role="status">{!online || failed ? "The hub isn’t answering. Trying again." : cut ? "Connector offline: other apps can’t reach the hub. Start M.E.R.L.I.N. from its icon again." : line || (hits ? `${hits.size} found` : records && !records.length ? "No entries yet." : auto && room ? `The 3D hall closed because memory was nearly full. ${room.freeGB} GB is free now.` : "")}</p>
      {open && <BoardView open={open} there records={records ?? NONE} all={all} agents={agents} topics={topics} still={still} onOpen={show} onClose={shut} onRate={rate} onChanged={changed} onAway={away} />}
      {vault && <Board name="The vault" onLeave={() => setVault(false)}><Vault onLeave={() => setVault(false)} /></Board>}
      {bell && <Board name="Merlin" onLeave={() => setBell(false)}><Bell onLeave={() => setBell(false)} /></Board>}
      <Mic away={false} onDo={onDo} onEntry={(id) => onDo({ entry: id })} typed={typed} />
      {!open && <Undo small note={note} onGone={() => setNote(null)} />}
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
          if (e.stage === "INGESTED" || e.stage === "SORTED" || e.stage.startsWith("AUDIT_")) onNews((n) => n + 1);
        } catch { /* not one of ours */ }
      };
      ws.onclose = () => { if (gone) return; setOnline(false); retry = setTimeout(connect, nextTry(failed++)); };
    };
    connect();
    return () => { gone = true; clearTimeout(retry); clearTimeout(clear); clearTimeout(ends); ws?.close(); };
  }, [onNews]);
  return { line, online, busy, ripple };
}
