"use client";

import { useEffect, useState } from "react";
import { usageToday, type Usage } from "@/components/audit";
import styles from "@/app/hall/hall.module.css";

const clock = (iso: string) => new Date(iso).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });

/** On a character's card: what today has used of the plan or key behind it. Read again every half minute while the card is open. */
export default function Allowance({ of }: { of: string }) {
  const [now, setNow] = useState<Usage | null>(null);
  useEffect(() => {
    let gone = false;
    const read = () => void usageToday().then((u) => { if (!gone) setNow(u); });
    read();
    const t = setInterval(read, 30_000);
    return () => { gone = true; clearInterval(t); };
  }, []);
  if (of === "GEMINI") {
    const k = now?.free_key;
    return (
      <div className={styles.allowance}>
        <h3>Free key today</h3>
        {!now ? <p>Counting…</p> : !k ? <p>The router isn’t running, so I can’t count.</p> : <>
          <p><b>{k.used}</b> used, <b>{k.left}</b> left</p>
          <meter min={0} max={k.per_day} value={k.used} aria-label={`${k.used} of ${k.per_day} requests used`} />
          <p>{k.spoken} spoken, {k.used - k.spoken} audits. {k.used_up ? "Your Google plan or Gemma answers now." : k.left_for_audits ? `The last ${k.kept_for_spoken} are kept for your questions.` : "Audits wait; the rest is for your questions."} Starts again at {clock(k.resets_at)}.</p>
          <p>{k.per_day} a day is my own careful limit, not Google’s.</p>
        </>}
      </div>
    );
  }
  if (of === "GROK") {
    const g = now?.grok, n = (x: number) => x.toLocaleString();
    return (
      <div className={styles.allowance}>
        <h3>Tokens today</h3>
        {!now ? <p>Counting…</p> : !g ? <p>The router isn’t running, so I can’t count.</p> : !g.runs ? <p>None. Grok hasn’t been asked anything here today.</p> : <>
          <p><b>{n(g.new + g.cached)}</b> in {g.runs === 1 ? "1 run" : `${g.runs} runs`}: {n(g.new)} new, {n(g.cached)} cached</p>
        </>}
        <p>One run per question, {g?.max_steps ?? 8} steps at most. Grok’s own window isn’t counted.</p>
      </div>
    );
  }
  return null;
}
