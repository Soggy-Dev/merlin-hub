"use client";

import { useEffect, useRef, useState } from "react";
import type * as THREE from "three";
import type { AgentInfo } from "../agents";
import type { Agent } from "./HallCharacters";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const WS_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/ws";

/** What the scene is acting out. Read every frame, so it lives in a ref rather than in state. */
export interface Live {
  letters: number; // waiting at the door
  busy: boolean; // Merlin is reading or auditing
  worker: Agent | null; // whose entry it is
  burstAt: number; // seconds (performance clock) of the last pulse through the orb
  gulpAt: number; // the same, for a letter going in: a deeper pulse
  gaze: THREE.Vector3 | null; // something everyone looks at: the door, or a letter in flight
  thanks: Partial<Record<Agent, number>>; // when each member last handed something in, same clock
}
export const now = () => performance.now() / 1000;

interface Evt { submission_id: string; agent: string; stage: string; payload?: { title?: string; audit_status?: string; source_agent?: string } | null }

const VERDICT: Record<string, string> = { VERIFIED: "verified", DISCREPANCY_FOUND: "discrepancy found", MISMATCH_DETECTED: "mismatch found", UNVERIFIED: "could not be verified" };

/** Follows the backend's event feed. Add ?rehearse to the address to watch the animations without a real entry. */
export function useLive(ready: boolean, agents: AgentInfo[] | null) {
  const live = useRef<Live>({ letters: 0, busy: false, worker: null, burstAt: -99, gulpAt: -99, gaze: null, thanks: {} });
  const [status, setStatus] = useState("");
  const [news, setNews] = useState(0); // goes up when an entry arrives or its audit ends

  useEffect(() => {
    if (!ready || !agents) return;
    const council = agents.filter((a) => a.model !== "none");
    const seat = (a?: string): Agent | null => council.find((c) => c.id === a)?.id ?? null;
    const nameOf = (a?: string) => (a === "USER" ? "you" : agents.find((c) => c.id === a)?.name ?? "an unknown sender");
    const known = new Map<string, { title: string; agent: string }>();
    const running = new Map<string, ReturnType<typeof setTimeout>>();
    let clear: ReturnType<typeof setTimeout> | undefined, retry: ReturnType<typeof setTimeout> | undefined, ws: WebSocket | undefined, gone = false;
    const say = (text: string, seconds?: number) => {
      clearTimeout(clear);
      setStatus(text);
      if (seconds) clear = setTimeout(() => setStatus(""), seconds * 1000);
    };
    const finish = (id: string) => {
      clearTimeout(running.get(id));
      const was = running.delete(id);
      live.current.busy = running.size > 0;
      const next = [...running.keys()].pop();
      live.current.worker = next ? seat(known.get(next)?.agent) : null;
      return was;
    };
    const start = async (id: string) => {
      clearTimeout(running.get(id));
      running.set(id, setTimeout(() => { finish(id); setStatus(""); }, 10 * 60_000)); // never think forever if the end is missed
      live.current.busy = true;
      if (!known.has(id)) {
        try {
          const r = await (await fetch(`${API_URL}/api/submissions/${id}`)).json();
          known.set(id, { title: r.title ?? "an entry", agent: r.source_agent });
        } catch { known.set(id, { title: "an entry", agent: "" }); }
      }
      if (!running.has(id)) return; // finished while we were asking
      live.current.worker = seat(known.get(id)!.agent);
      say(`Merlin is reading \u201c${known.get(id)!.title}\u201d`);
    };
    const on = (e: Evt) => {
      const id = e.submission_id;
      if (e.stage === "INGESTED" || e.stage.startsWith("AUDIT_")) setNews((n) => n + 1);
      if (e.stage === "INGESTED") {
        known.set(id, { title: e.payload?.title ?? "an entry", agent: e.agent });
        live.current.letters = Math.min(live.current.letters + 1, 3);
        const from = seat(e.agent);
        if (from) live.current.thanks[from] = now();
        say(`New from ${nameOf(e.agent)}: ${known.get(id)!.title}`, 9);
      } else if (e.stage === "TRIAGING" || e.stage === "TRIAGED" || e.stage === "AUDITING") {
        void start(id);
      } else if (e.stage.startsWith("AUDIT_")) {
        if (!finish(id)) return; // filed without an audit: the letter is the whole story
        live.current.burstAt = now();
        const title = known.get(id)?.title ?? "Entry";
        say(e.stage === "AUDIT_COMPLETE" ? `${title}: ${VERDICT[e.payload?.audit_status ?? ""] ?? "audit finished"}` : `${title}: audit put off until later`, 9);
      }
    };

    if (new URLSearchParams(location.search).has("rehearse")) {
      const timers: ReturnType<typeof setTimeout>[] = [];
      const act = () => {
        const only = new URLSearchParams(location.search).get("rehearse")?.toUpperCase();
        const who = seat(only) ?? council[Math.floor(Math.random() * council.length)].id, title = "Rehearsal letter, nothing is saved";
        const step = (s: number, stage: string, payload: Evt["payload"] = { title }) => timers.push(setTimeout(() => on({ submission_id: "rehearsal", agent: who, stage, payload }), s * 1000));
        step(0, "INGESTED"); step(6.5, "TRIAGING"); step(16, "AUDIT_COMPLETE", { title, audit_status: "" });
        timers.push(setTimeout(act, 23_000));
      };
      timers.push(setTimeout(act, 1500));
      return () => { timers.forEach(clearTimeout); clearTimeout(clear); running.forEach(clearTimeout); };
    }

    const connect = () => {
      ws = new WebSocket(WS_URL);
      ws.onmessage = (m) => { try { on(JSON.parse(m.data)); } catch { /* not one of ours */ } };
      ws.onclose = () => {
        [...running.keys()].forEach(finish); // we may miss the end of an audit while disconnected
        setStatus("");
        if (!gone) retry = setTimeout(connect, 2500);
      };
    };
    connect();
    return () => { gone = true; clearTimeout(retry); clearTimeout(clear); running.forEach(clearTimeout); ws?.close(); };
  }, [ready, agents]);

  return { live, status, news };
}
