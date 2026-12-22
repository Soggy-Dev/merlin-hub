"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { Gate } from "./Portal";
import styles from "@/app/hall/hall.module.css";

/** Runs on this computer only. It is never sent through the tunnel. */
const EYE_ORIGIN = "http://localhost:4173";
const EYE_URL = `${EYE_ORIGIN}/`;
const KEEP = 60_000;

/** God's Eye View, behind the hall. Nothing is loaded until its node is pointed at. It is kept for a while after the return, so going straight back in is instant, and then closed to free its memory. */
export default function GodsEye({ gate, wanted, beyond, onLeave }: { gate: Gate; wanted: boolean; beyond: React.RefObject<boolean>; onLeave: () => void }) {
  const [shown, setShown] = useState(false);
  const [state, setState] = useState<"unasked" | "looking" | "up" | "down" | "refused">("unasked");
  const loaded = useRef(false), silence = useRef<ReturnType<typeof setTimeout>>(undefined);
  const seal = useRef<HTMLButtonElement>(null);
  const look = useCallback(async () => {
    setState("looking");
    try {
      await fetch(EYE_URL, { mode: "no-cors", cache: "no-store", signal: AbortSignal.timeout(4000) }); // any answer means it is running
      loaded.current = true;
      setState("up");
    } catch { setState("down"); }
  }, []);
  useEffect(() => {
    if (loaded.current) return;
    if (gate === "opening") void look();
    else if (wanted) { const t = setTimeout(() => { if (!loaded.current) void look(); }, 220); return () => clearTimeout(t); }
  }, [gate, wanted, look]);
  useEffect(() => {
    if (gate !== "shut" || state !== "up") return; // also while its node still has the keyboard, as it does right after the return
    const t = setTimeout(() => { clearTimeout(silence.current); silence.current = undefined; loaded.current = false; setShown(false); setState("unasked"); }, KEEP);
    return () => clearTimeout(t);
  }, [gate, wanted, state]);
  beyond.current = shown || state === "down" || state === "refused"; // the way through opens on something that can be seen
  useEffect(() => { // Esc belongs to God's Eye View while it has the keyboard; pressed twice quickly it is passed back to us
    const heard = (e: MessageEvent) => { if (e.origin === EYE_ORIGIN && e.data?.type === "merlin:return") onLeave(); else if (e.origin === EYE_ORIGIN && e.data?.type === "merlin:shown") { clearTimeout(silence.current); setShown(true); } else if (e.origin === EYE_ORIGIN && e.data?.type === "merlin:ready") { clearTimeout(silence.current); silence.current = setTimeout(() => setShown(true), 25000); } }; // ready: it is alive; shown: its own loading screen is over
    window.addEventListener("message", heard);
    return () => window.removeEventListener("message", heard);
  }, [onLeave]);
  useEffect(() => { // our drawn cursor cannot follow the pointer into the frame
    if (gate !== "open") return;
    document.body.dataset.portal = "open";
    return () => { delete document.body.dataset.portal; };
  }, [gate]);
  useEffect(() => { if (gate === "open") seal.current?.focus({ preventScroll: true }); }, [gate]);

  return (
    <section className={styles.beyond} data-gate={gate} aria-label="God's Eye View" inert={gate !== "open"}>
      {state === "up" && <iframe className={styles.globe} data-shown={shown} onLoad={() => { // a refused frame also "loads", but never says it is ready
        if (!shown && silence.current === undefined) silence.current = setTimeout(() => { loaded.current = false; setState("refused"); }, 5000);
      }} src={EYE_URL} title="God's Eye View" allow="microphone; fullscreen; autoplay; clipboard-write; geolocation" />}
      {gate !== "shut" && !shown && (state === "looking" || state === "up") && <p className={styles.unseen} role="status">Opening God’s Eye View</p>}
      {(state === "down" || state === "refused") && (
        <div className={styles.notice} role="alert">
          <h2>{state === "down" ? "God’s Eye View isn’t running" : "God’s Eye View won’t open here"}</h2>
          <p>{state === "down" ? "It starts with M.E.R.L.I.N’s desktop icon. You can also start it in a terminal, in its own folder, and then try again:" : "It was started without MERLIN’s settings. Stop it, start it like this in its own folder, then try again:"}</p>
          <pre>npx vite --config vite.merlin.config.js</pre>
          <button type="button" onClick={look}>Try again</button>
        </div>
      )}
      <button ref={seal} type="button" className={styles.seal} onClick={onLeave} aria-label="Return to the orb" data-tip="Return to the orb (press Esc twice)">
        <svg viewBox="0 0 64 64" aria-hidden="true">
          <path d="M32 3c6 0 8 4 13 6s10 2 12 8 0 9 2 15-1 10-5 14-4 9-10 11-8 4-14 4-9-3-15-5-8-5-9-11-5-8-4-14 4-8 6-13 5-8 11-10 7-5 13-5z" fill="#8d1216" />
          <circle cx="32" cy="32" r="19.5" fill="#6f0b10" stroke="#b8393a" strokeWidth="1.4" />
          <path d="M22 42V23l10 12 10-12v19" fill="none" stroke="#e39a86" strokeWidth="3.4" strokeLinejoin="round" strokeLinecap="round" />
        </svg>
      </button>
    </section>
  );
}
