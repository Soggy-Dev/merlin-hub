"use client";

import { useEffect, useRef, useState } from "react";
import type * as THREE from "three";
import { nextTry } from "../again";
import type { AgentInfo } from "../agents";
import type { Agent } from "./HallCharacters";
import { DOOR, RHYTHM, WING, type Catch } from "./mail";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const WS_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/ws";

/** A scroll that burns, or comes back out of the fire, and what is written on it. */
export interface Burn { back: boolean; title: string; by: string; text: string }
/** What the scene is acting out. Read every frame, so it lives in a ref rather than in state. */
export interface Live {
  letters: { who: string; raven: boolean }[]; // waiting at the door or for the raven, by who sent them
  hands: Catch | null; // the letter Gemma has to do with right now
  wing: { t: number; who: string } | null; // the raven is out, and for how long
  busy: boolean; // Merlin is reading or auditing
  worker: Agent | null; // whose entry it is
  burstAt: number; // seconds (performance clock) of the last pulse through the orb
  gulpAt: number; // the same, for a letter going in: a deeper pulse
  gaze: THREE.Vector3 | null; // something everyone looks at: the door, or a letter in flight
  thanks: Partial<Record<Agent, number>>; // when each member's last letter was picked up, same clock
  poke: Partial<Record<Agent, number>>; // when each was last clicked, same clock
  spark: { at: number; pos: THREE.Vector3; hue: string; wide: number; kind: number } | null; // the last shower of sparks; see BURST_VERT for the kinds
  burns: Burn[]; // scrolls waiting to burn, or to come back
  fetching: boolean; // something was asked for and has not come yet: the orb's rings turn until it has
  sorting: boolean; // Gemma is reading an entry to sort it
}
export const now = () => performance.now() / 1000;

interface Evt { submission_id: string; agent: string; stage: string; message?: string; payload?: { title?: string; topic?: string; audit_status?: string; source_agent?: string } | null }

const VERDICT: Record<string, string> = { VERIFIED: "verified", DISCREPANCY_FOUND: "discrepancy found", MISMATCH_DETECTED: "mismatch found", UNVERIFIED: "not confirmed" };

/** Follows the backend's event feed. Add ?rehearse to the address to watch the animations without a real entry, and &audit=40 for an audit of 40 seconds. */
export function useLive(ready: boolean, agents: AgentInfo[] | null) {
  const live = useRef<Live>({ letters: [], busy: false, worker: null, burstAt: -99, gulpAt: -99, gaze: null, thanks: {}, hands: null, wing: null, poke: {}, spark: null, burns: [], fetching: false, sorting: false });
  const [status, setStatus] = useState("");
  const [news, setNews] = useState(0); // goes up when an entry arrives or its audit ends

  useEffect(() => {
    if (!ready || !agents) return;
    const council = agents.filter((a) => a.model !== "none");
    const seat = (a?: string): Agent | null => council.find((c) => c.id === a)?.id ?? null;
    const nameOf = (a?: string) => (a === "USER" ? "you" : agents.find((c) => c.id === a)?.name ?? "an unknown sender");
    const known = new Map<string, { title: string; agent: string }>();
    const came = new Map<string, number>(), filing: ReturnType<typeof setTimeout>[] = [];
    const running = new Map<string, ReturnType<typeof setTimeout>>();
    let stopped = -99, clear: ReturnType<typeof setTimeout> | undefined, retry: ReturnType<typeof setTimeout> | undefined, ws: WebSocket | undefined, gone = false;
    const say = (text: string, seconds?: number) => {
      clearTimeout(clear);
      setStatus(text);
      if (seconds) clear = setTimeout(() => setStatus(""), seconds * 1000);
    };
    const finish = (id: string) => {
      clearTimeout(running.get(id));
      const was = running.delete(id);
      live.current.busy = running.size > 0;
      if (!running.size) live.current.sorting = false;
      const next = [...running.keys()].pop();
      live.current.worker = next ? seat(known.get(next)?.agent) : null;
      return was;
    };
    const start = async (id: string, sorting: boolean) => {
      live.current.sorting = sorting;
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
      say(`${live.current.sorting ? "Gemma is sorting" : "Merlin is reading"} \u201c${known.get(id)!.title}\u201d`);
    };
    const on = (e: Evt) => {
      const id = e.submission_id;
      if (e.stage === "INGESTED" || e.stage === "RATED" || e.stage.startsWith("AUDIT_") || e.stage.startsWith("REPLY_") || e.stage === "FILE_ATTACHED") setNews((n) => n + 1);
      if (e.stage === "INGESTED") {
        known.set(id, { title: e.payload?.title ?? "an entry", agent: e.agent });
        const by = agents.find((a) => a.id === e.agent), raven = !!by?.raven && !!seat(e.agent), waiting = live.current.letters.length;
        if (waiting < 6) live.current.letters.push({ who: seat(e.agent) ?? "", raven });
        came.set(id, now() + waiting * RHYTHM + (raven ? WING.hit : DOOR.hit) + 0.8); // when its letter will have reached the orb
        say(raven ? `By raven for ${nameOf(e.agent)}: ${known.get(id)!.title} (from X, unverified)` : `New from ${nameOf(e.agent)}: ${known.get(id)!.title}`, 9);
      } else if (e.stage === "SORTED") { // often done before the letter has reached the orb, so it is shown after that
        const title = e.payload?.title ?? "an entry", wait = Math.max(0, (came.get(id) ?? -99) - now()) * 1000;
        filing.push(setTimeout(() => { live.current.sorting = true; say(`Gemma is filing \u201c${title}\u201d under ${e.payload?.topic}`, 8); }, wait), setTimeout(() => { if (!running.size) live.current.sorting = false; setNews((n) => n + 1); }, wait + 4500));
      } else if (e.stage === "TRIAGING" || e.stage === "TRIAGED" || e.stage === "AUDITING") {
        void start(id, e.stage === "TRIAGING");
      } else if (e.stage === "SPEND_STOPPED") {
        clearTimeout(clear); setStatus(e.message ?? ""); clear = setTimeout(() => setStatus(""), 60_000); // the audit's own end, a moment later, must not hide it
        stopped = now();
      } else if (e.stage.startsWith("AUDIT_")) {
        if (!finish(id)) return; // filed without an audit: the letter is the whole story
        live.current.burstAt = now();
        const title = known.get(id)?.title ?? "Entry";
        if (now() - stopped > 60) say(e.stage === "AUDIT_COMPLETE" ? `${title}: ${VERDICT[e.payload?.audit_status ?? ""] ?? "audit finished"}` : `${title}: audit put off until later`, 9);
      }
    };

    if (new URLSearchParams(location.search).has("rehearse")) {
      const timers: ReturnType<typeof setTimeout>[] = [];
      const act = () => {
        const ask = new URLSearchParams(location.search), only = ask.get("rehearse")?.toUpperCase();
        const who = seat(only) ?? council[Math.floor(Math.random() * council.length)].id, title = "Rehearsal letter, nothing is saved";
        const step = (s: number, stage: string, payload: Evt["payload"] = { title }, id = "rehearsal") => timers.push(setTimeout(() => on({ submission_id: id, agent: who, stage, payload }), s * 1000));
        for (let i = 1; i < Math.min(6, Number(ask.get("letters")) || 1); i++) step(i * 0.4, "INGESTED", { title }, `rehearsal-${i}`);
        step(0, "INGESTED"); step(1, "SORTED", { title, topic: "General" }); step(16, "AUDITING"); const long = Math.min(600, Number(ask.get("audit")) || 5); step(16 + long, "AUDIT_COMPLETE", { title, audit_status: "" });
        timers.push(setTimeout(act, (23 + long) * 1000));
      };
      timers.push(setTimeout(act, 1500));
      return () => { timers.forEach(clearTimeout); clearTimeout(clear); filing.forEach(clearTimeout); running.forEach(clearTimeout); };
    }

    let failed = 0;
    const connect = () => {
      ws = new WebSocket(WS_URL);
      ws.onopen = () => { if (failed) setNews((n) => n + 1); failed = 0; }; // whatever came while the line was down
      ws.onmessage = (m) => { try { on(JSON.parse(m.data)); } catch { /* not one of ours */ } };
      ws.onclose = () => {
        [...running.keys()].forEach(finish); // we may miss the end of an audit while disconnected
        setStatus("");
        if (!gone) retry = setTimeout(connect, nextTry(failed++));
      };
    };
    connect();
    return () => { gone = true; clearTimeout(retry); clearTimeout(clear); filing.forEach(clearTimeout); running.forEach(clearTimeout); ws?.close(); };
  }, [ready, agents]);

  return { live, status, news };
}
