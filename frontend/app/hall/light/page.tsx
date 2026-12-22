"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { nextTry } from "@/components/again";
import { useAgents } from "@/components/agents";
import { toneOf, type Entry } from "@/components/hall/entry";
import { useRecords } from "@/components/hall/records";
import { askRoom, askSmall, holdFull, type Room } from "../room";
import css from "./light.module.css";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000", WS_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/ws";
const FIRST = 20;

/** The hall without the hall: entries keep arriving and can be read, and nothing is drawn in 3D. */
export default function LightPage() {
  const agents = useAgents(), [news, setNews] = useState(0), [line, setLine] = useState(""), [online, setOnline] = useState(true), [room, setRoom] = useState<Room | null>(null), [auto, setAuto] = useState(false), [many, setMany] = useState(FIRST), [open, setOpen] = useState<string | null>(null);
  const { records } = useRecords(true, news), topicNames = useTopics(), clear = useRef<ReturnType<typeof setTimeout>>(undefined);
  const nameOf = (id: string) => agents?.find((a) => a.id === id)?.name ?? id;

  useEffect(() => { document.title = "M.E.R.L.I.N, light mode"; setAuto(location.search.includes("auto")); setOpen(location.hash.slice(1) || null); }, []);
  useEffect(() => {
    const look = () => { void askRoom().then(setRoom); void askSmall(); };
    look();
    const t = setInterval(look, 60_000);
    return () => clearInterval(t);
  }, []);
  useEffect(() => {
    let ws: WebSocket | undefined, retry: ReturnType<typeof setTimeout>, gone = false;
    const say = (s: string) => { clearTimeout(clear.current); setLine(s); clear.current = setTimeout(() => setLine(""), 9000); };
    let failed = 0;
    const connect = () => {
      ws = new WebSocket(WS_URL);
      ws.onopen = () => { failed = 0; setOnline(true); setNews((n) => n + 1); }; // whatever came while the line was down
      ws.onmessage = (m) => {
        try {
          const e = JSON.parse(m.data) as { stage: string; payload?: { title?: string; topic?: string } };
          if (e.stage === "INGESTED") say(`New: ${e.payload?.title ?? "an entry"}`);
          if (e.stage === "SORTED") say(`Gemma filed “${e.payload?.title ?? "an entry"}” under ${e.payload?.topic}`);
          if (e.stage === "INGESTED" || e.stage === "SORTED" || e.stage.startsWith("AUDIT_")) setNews((n) => n + 1);
        } catch { /* not one of ours */ }
      };
      ws.onclose = () => { if (gone) return; setOnline(false); retry = setTimeout(connect, nextTry(failed++)); };
    };
    connect();
    return () => { gone = true; clearTimeout(retry); clearTimeout(clear.current); ws?.close(); };
  }, []);
  const back = useCallback(async () => {
    holdFull();
    try { await fetch(`${API_URL}/api/light?on=false`, { method: "POST", signal: AbortSignal.timeout(2000) }); } catch { /* it ends by itself */ }
    location.assign("/hall");
  }, []);

  const tight = !!room && room.limit > 0 && room.used >= room.limit;
  return (
    <main className={css.page}>
      <header className={css.head}>
        <div>
          <h1>Light mode</h1>
          <p>{auto ? "The 3D hall closed because this computer’s memory was nearly full." : "The 3D hall is closed."} Entries are still received.{room && ` Memory: ${room.used}% used, ${room.freeGB} GB free.`}</p>
        </div>
        <button type="button" onClick={back}>{tight ? "Open the full hall anyway" : "Open the full hall"}</button>
      </header>
      <p className={css.line} role="status">{!online ? "The hub isn’t answering. Trying again." : line}</p>
      {!records ? <p className={css.empty}>Reading the entries</p> : !records.length ? <p className={css.empty}>No entries yet.</p> : (
        <ul className={css.list}>
          {records.slice(0, many).map((e) => <Row key={e.id} e={e} who={nameOf(e.source_agent)} topic={topicNames[e.domain] ?? e.domain} open={open === e.id} onOpen={() => setOpen(open === e.id ? null : e.id)} />)}
        </ul>
      )}
      {records && records.length > many && <button type="button" className={css.more} onClick={() => setMany((n) => n + 40)}>{records.length - many} more</button>}
    </main>
  );
}

function useTopics() {
  const [names, setNames] = useState<Record<string, string>>({});
  useEffect(() => { fetch("/topics.json").then((r) => r.json()).then((t: { topics: { id: string; name: string }[] }) => setNames(Object.fromEntries(t.topics.map((x) => [x.id, x.name])))).catch(() => { /* the ids are readable too */ }); }, []);
  return names;
}

function Row({ e, who, topic, open, onOpen }: { e: Entry; who: string; topic: string; open: boolean; onOpen: () => void }) {
  const v = toneOf(e);
  return (
    <li className={css.row} data-tone={v.tone}>
      <button type="button" aria-expanded={open} onClick={onOpen}>
        <span className={css.title}>{e.short_title || e.title}</span>
        <span className={css.by}><b>{v.say}</b> {who}, {topic}{e.created_at ? `, ${new Date(e.created_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}` : ""}</span>
      </button>
      {open && (
        <div className={css.body}>
          {v.audited && <p className={css.finding}>{e.executive_summary}</p>}
          <p>{e.summary}</p>
          {e.discrepancies.length > 0 && <><h2>Problems found</h2><ul>{e.discrepancies.map((d, i) => <li key={i}>{d}</li>)}</ul></>}
          {v.audited && e.next_steps.length > 0 && <><h2>Next</h2><ul>{e.next_steps.map((d, i) => <li key={i}>{d}</li>)}</ul></>}
          {e.metrics.length > 0 && <><h2>Figures</h2><ul>{e.metrics.map((m, i) => <li key={i}>{m.label}: {m.value.toLocaleString("en-US")} {m.unit}</li>)}</ul></>}
        </div>
      )}
    </li>
  );
}
