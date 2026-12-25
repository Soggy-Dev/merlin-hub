"use client";

import { useCallback, useEffect, useState } from "react";
import { HERE } from "./voice";
import css from "./mic.module.css";

export interface Row { id: string; at: number; heard: string; meant: string; ask: string; model: string; way: string; seconds: number }
interface Kept { on: boolean; rows: Row[]; said?: string }

/** The last ten things he heard: the sound, the words, the model and the time. Off unless the owner turns it on; the briefing program keeps them in local/ for a day. */
export function Lately() {
  const [k, setK] = useState<Kept | null>(null), [said, setSaid] = useState("");
  const send = useCallback(async (body?: unknown) => {
    try {
      const r = await fetch(`${HERE}/private/heard`, body === undefined ? { cache: "no-store" } : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }), a = await r.json();
      if (!r.ok) throw new Error(a.error);
      setK((old) => (old && !a.said && old.on === a.on && old.rows.map((x) => x.id).join() === a.rows.map((x: Row) => x.id).join() ? old : a)); if (body !== undefined) setSaid(a.said ?? ""); // the same list stays, or a recording that plays would stop
    } catch (e) { setSaid((e instanceof TypeError ? "" : (e as Error).message) || "The briefing program isn’t answering."); }
  }, []);
  useEffect(() => { void send(); const t = setInterval(() => { if (!document.hidden) void send(); }, 4000); return () => clearInterval(t); }, [send]);
  if (!k?.rows) return <p role="status" className={css.told}>{said}</p>;
  return (
    <>
      <label className={css.tick}><input type="checkbox" role="switch" checked={k.on} onChange={(e) => void send({ on: e.target.checked })} />Keep the last ten things he heard</label>
      <small>Only what he took as meant for him, never what was said without a name. It stays on this computer, in local/briefing/last-heard, and is deleted after 24 hours. Turning it off deletes it too.</small>
      <div className={css.does}><button type="button" disabled={!k.rows.length} onClick={() => void send({ delete: true })}>Delete all</button></div>
      <p role="status" className={css.told}>{said}</p>
      {k.rows.length ? <ul className={css.lines}>{k.rows.map((r) => (
        <li key={r.id} className={css.past}>
          <p>{r.heard || "Nothing"}</p>
          {r.meant && r.meant !== r.heard && <p>Taken as: {r.meant}</p>}{r.ask && <p>He asked first: {r.ask}</p>}
          <small>{new Date(r.at * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit", second: "2-digit" })}, {r.model}, {r.way}, {r.seconds} s</small>
          <audio controls preload="none" crossOrigin="anonymous" src={`${HERE}/private/heard?sound=${r.id}`} aria-label={`Recording: ${r.heard || "nothing"}`} />
        </li>))}</ul> : <p>{k.on ? "Nothing yet." : ""}</p>}
    </>
  );
}
