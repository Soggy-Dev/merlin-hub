"use client";

import { useState } from "react";
import { dayName, post, useMoney, type Money, type Repeat } from "./api";
import css from "./vault.module.css";

const EVERY: Record<string, string> = { week: "weekly", "two weeks": "every two weeks", month: "monthly", "three months": "every three months", year: "yearly" };
const STATE: Record<string, [string, string]> = { confirmed: ["Confirmed", "Three or more payments, or you said so"], likely: ["Likely", "Two payments so far"], possible: ["Possible", "One payment to a known subscription"] };

/** What is known about when it comes, in one line. */
export function when(s: Repeat, say: (v: number) => string) {
  const out = [s.every ? EVERY[s.every] ?? s.every : "how often isn’t known yet"];
  if (s.ended) out.push(`last on ${dayName(s.last)}, so it may have stopped`); else if (s.next) out.push(`next around ${dayName(s.next)}`); else out.push(`paid once, on ${dayName(s.last)}`);
  if (s.rose > 0) out.push(`went up by ${say(s.rose)}${s.before ? ` from ${say(s.before)}` : ""}`);
  const line = out.join(", "); return line[0].toUpperCase() + line.slice(1);
}

/** Subscriptions and bills that come back. The owner confirms, renames or dismisses them, and it is remembered. */
export function Repeats({ data, onSaid, onChanged }: { data: Money; onSaid?: (s: string) => void; onChanged?: () => void }) {
  const say = useMoney(), [naming, setNaming] = useState(""), [name, setName] = useState(""), [busy, setBusy] = useState("");
  const tell = async (s: Repeat, b: { word?: string; name?: string; every?: string }) => { setBusy(s.id!); try { const r = await post("repeat", { id: s.id, word: s.state === "dismissed" ? "" : s.yours ? "confirmed" : "", ...b }); onSaid?.(r.said ?? ""); setNaming(""); onChanged?.(); } catch (e) { onSaid?.((e as Error).message); } setBusy(""); };
  const row = (s: Repeat) => { const [state, why] = STATE[s.state ?? "confirmed"] ?? STATE.confirmed; return (
    <tr key={s.id ?? s.name} data-quiet={s.ended || s.state === "possible"}>
      <th scope="row">{naming === s.id && s.id ? <form className={css.rename} onSubmit={(e) => { e.preventDefault(); void tell(s, { name }); }}><input autoFocus aria-label={`New name for ${s.name}`} value={name} maxLength={60} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); setNaming(""); } }} /><button type="submit">Save</button></form>
        : <>{s.name} <span className={css.state} data-state={s.state ?? "confirmed"} title={s.yours ? "You confirmed it" : why}>{state}</span></>}
        <small>{s.bill ? `${s.bill}, ${when(s, say).replace(/^./, (c) => c.toLowerCase())}` : when(s, say)}</small>
        {s.id && onChanged && <span className={css.does}>
          {s.state === "possible" ? <><button type="button" disabled={!!busy} onClick={() => void tell(s, { word: "confirmed", every: "month" })}>It’s monthly</button><button type="button" disabled={!!busy} onClick={() => void tell(s, { word: "confirmed", every: "year" })}>It’s yearly</button></> : !s.yours && s.state !== "confirmed" && <button type="button" disabled={!!busy} onClick={() => void tell(s, { word: "confirmed" })}>Confirm</button>}
          <button type="button" disabled={!!busy} onClick={() => { setName(s.name); setNaming(naming === s.id ? "" : s.id!); }}>Rename</button><button type="button" disabled={!!busy} onClick={() => void tell(s, { word: "dismissed" })}>Dismiss</button></span>}</th>
      <td>{say(s.amount)}{s.every !== "month" && s.monthly > 0 && <small>{say(s.monthly)} a month</small>}</td></tr>); };
  const table = (all: Repeat[], total: number, none: string) => (all.length ? <table><tbody>{all.map(row)}</tbody>{all.some((s) => s.monthly > 0 && !s.ended) && <tfoot><tr><th scope="row">A month, in all{all.some((s) => s.state === "possible" || s.ended) && <small>without what is only possible or has stopped</small>}</th><td>{say(total)}</td></tr></tfoot>}</table> : <p className={css.quiet}>{none}</p>);
  const gone = data.dismissed ?? [], days = data.history ?? 0;
  return (
    <>
      <section><h3>Subscriptions</h3>{table(data.subscriptions, data.subscriptions_monthly, "None found in what the bank has sent.")}</section>
      <section><h3>Bills that come back</h3>{table(data.standing ?? [], data.standing_monthly ?? 0, "No rent, phone, insurance, loan or utility bills found in what the bank has sent.")}
        {!!days && <p className={css.quiet}>Worked out on this computer from {days} days of payments, since {dayName(data.first ?? "")}. The bank has sent nothing older{days < 370 ? ", so a yearly one only shows once it has come twice" : ""}.</p>}
        {gone.length > 0 && <details><summary>Dismissed ({gone.length})</summary><table><tbody>{gone.map((s) => <tr key={s.id}><th scope="row">{s.name}</th><td>{onChanged && <span className={css.does}><button type="button" disabled={!!busy} onClick={() => void tell(s, { word: "" })}>Bring back</button></span>}</td></tr>)}</tbody></table></details>}</section>
    </>
  );
}
