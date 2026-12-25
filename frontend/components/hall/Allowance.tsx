"use client";

import { useEffect, useState } from "react";
import { usageToday, type PlanUse, type Usage } from "@/components/audit";
import styles from "@/app/hall/hall.module.css";

const clock = (iso: string) => new Date(iso).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });

/** "4:29 PM", or "Mon, Dec 28, 7:57 PM" when that isn't today. */
const when = (iso: string) => {
  const d = new Date(iso);
  return d.toDateString() === new Date().toDateString() ? clock(iso) : d.toLocaleString(undefined, { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
};
/** The two halves always make 100. */
const used = (n: number) => `${n > 0 && n < 1 ? "under 1" : Math.round(n)}%`, left = (n: number) => `${n > 0 && n < 1 ? "over 99" : 100 - Math.round(n)}%`;

/** What is used and left of a plan, for each of its windows. */
function Plan({ of, plan }: { of: string; plan: Partial<PlanUse> }) {
  if (plan.state === "reading") return <p>Asking {of}…</p>;
  if (!plan.windows?.length) return <p>Unknown. {of} didn’t say how much is used, so I ask it anyway.</p>;
  const guess = plan.state === "estimate";
  return <>
    {plan.windows.map((w) => (
      <div key={w.kind}>
        <p>{w.kind === "WEEKLY" ? "This week" : "Five hours"}: <b>{guess && "about "}{used(w.used)}</b> used, <b>{guess && "about "}{left(w.used)}</b> left. {w.resets_at ? `Resets ${when(w.resets_at)}.` : "Reset date unknown."}</p>
        <meter min={0} max={100} value={w.used} aria-label={`${used(w.used)} used`} />
      </div>
    ))}
    {plan.stopped && <p>{plan.stopped}.</p>}
    <p>{guess ? `This is my own estimate, because ${of} couldn’t be read.` : `As ${of} says${plan.read_at ? `, read at ${clock(plan.read_at)}` : ""}.`}</p>
  </>;
}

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
          <p>{k.per_day} a day is the hub’s safety limit, not Google’s.</p>
        </>}
        {now?.google_plan && <><h3>Your Google plan</h3><Plan of="Google" plan={now.google_plan} /></>}
      </div>
    );
  }
  if (of === "GROK") {
    const g = now?.grok, n = (x: number) => x.toLocaleString();
    return (
      <div className={styles.allowance}>
        <h3>Free plan</h3>
        {!now ? <p>Counting…</p> : !g ? <p>The router isn’t running, so I can’t count.</p> : <>
          <Plan of="Grok" plan={g} />
          <p>{!g.runs ? "Nothing asked here today." : <>Today <b>{n(g.new + g.cached)}</b> tokens in {g.runs === 1 ? "1 run" : `${g.runs} runs`}.</>} One run per question, {g.max_steps} steps at most.</p>
        </>}
      </div>
    );
  }
  return null;
}
