"use client";

import { useCallback, useContext, useEffect, useState } from "react";
import { Covered, dayName, get, monthName, post, step, useMoney, veil, when, type Account, type Marks, type Money, type Move, type Report } from "./api";
import { Broken } from "./Board";
import { Lines, Pairs } from "./Plot";
import css from "./vault.module.css";

const BLUE = "#4a8fe0", ORANGE = "#cf8a26";
const EVERY: Record<string, string> = { week: "weekly", "two weeks": "every two weeks", month: "monthly", "three months": "every three months", year: "yearly" };
export const Tile = ({ name, children, note }: { name: string; children: React.ReactNode; note?: React.ReactNode }) => <div className={css.tile}><dt>{name}</dt><dd>{children}</dd>{note && <small>{note}</small>}</div>;
export const Missing = ({ lines: all }: { lines: string[] }) => { const note = all.find((l) => l.startsWith("This is Plaid")), lines = all.filter((l) => l !== note); return <>{note && <p className={css.practice}>{note}</p>}{lines.length > 0 && <section className={css.missing} aria-label="What is missing"><h3>What’s missing</h3><ul>{lines.map((l) => <li key={l}>{l}</li>)}</ul></section>}</>; };
const short = (cents: number) => { const d = Math.abs(cents) / 100, s = cents < 0 ? "−" : ""; return d >= 1e6 ? `${s}$${+(d / 1e6).toFixed(2)}M` : d >= 1000 ? `${s}$${+(d / 1000).toFixed(2)}k` : `${s}$${Math.round(d)}`; };
const nameOf = (a: Account) => a.called ?? `${a.bank} ${a.name}`;
/** Said wherever money coming in is shown while some of it still waits for the owner's word. */
export const waitsFor = (n?: number) => (n ? `${n === 1 ? "One deposit isn’t" : `${n} deposits aren’t`} counted as money in, because only you know what ${n === 1 ? "it was" : "they were"}. ${n === 1 ? "It is" : "They are"} listed in Reports.` : "");
const kindOf = (a: Account) => (a.subtype || a.type || "Account").replace(/^./, (c) => c.toUpperCase());

/** With `only`, just those sections: a piece of the room's wall opens its own. */
export function Overview({ data, only }: { data: Money; only?: string[] }) {
  const on = (k: string) => !only || only.includes(k);
  const say = useMoney(), covered = useContext(Covered), axis = (v: number) => (covered ? "•••" : short(v)), days = data.by_day, breaks = days.flatMap((d, i) => (i && d.known !== days[i - 1].known ? [i] : []));
  const have = data.accounts.filter((a) => !a.gone && !["credit", "loan"].includes(a.type)), owe = data.accounts.filter((a) => !a.gone && ["credit", "loan"].includes(a.type));
  const row = (a: Account) => <tr key={a.id}><th scope="row">{nameOf(a)}{a.mask && ` ••${a.mask}`}<small>{kindOf(a)}, read {when(a.at)}{!a.live && ", stored balance"}</small></th><td>{say(a.current, { currency: a.currency })}{a.available != null && a.available !== a.current && <small>{say(a.available, { currency: a.currency })} available</small>}</td></tr>;
  return (
    <>
      {on("missing") && <Missing lines={data.missing} />}
      {on("tiles") && <dl className={css.tiles}>
        <Tile name="Net worth" note={data.worth.left_out.length ? `Without ${data.worth.left_out.join(", ")}` : "Everything that is connected"}>{say(data.worth.net)}</Tile>
        <Tile name="You have">{say(data.worth.have)}</Tile>{data.worth.retirement && <Tile name={data.worth.retirement.name} note="part of your net worth, apart from regular investing">{say(data.worth.retirement.amount)}</Tile>}<Tile name="You owe">{say(owe.length && owe.every((a) => a.current == null) ? null : data.worth.owe)}</Tile>
        <Tile name="Subscriptions" note="a month, from what repeats">{say(data.subscriptions_monthly)}</Tile>
      </dl>}
      <div className={css.two}>
        {on("worth") && <section><h3>Net worth by day</h3>
          <Lines x={days.map((d) => d.day)} lines={[{ name: "Net worth", color: BLUE, y: days.map((d) => d.net) }]} breaks={breaks} show={(v) => say(v)} axis={axis} name={(d) => dayName(d)} label="Net worth by day. Use the left and right arrow keys to read a day." />
          <p className={css.quiet}>Banks don’t share old balances, so this starts on the day you connected. The line breaks where an account was added.</p></section>}
        {on("flow") && <section><h3>Money in and spending</h3>
          {data.months.length ? <Pairs x={data.months.map((m) => m.month)} sets={[{ name: "Money in", color: BLUE, y: data.months.map((m) => Math.max(0, m.money_in)) }, { name: "Spending", color: ORANGE, y: data.months.map((m) => Math.max(0, m.net_spent)) }]} show={(v) => say(v)} axis={axis} name={(m) => monthName(m)} label="Money in and spending by month" /> : <p className={css.quiet}>No transactions yet.</p>}
          {!!data.unclear && <p className={css.quiet}>{waitsFor(data.unclear)}</p>}
          {data.months.length > 0 && <details><summary>Show as a table</summary><table><thead><tr><th>Month</th><th>In</th><th>Spent</th><th>Kept</th></tr></thead><tbody>{[...data.months].reverse().map((m) => <tr key={m.month}><th scope="row">{monthName(m.month, true)}{m.partial && <small>not the whole month</small>}</th><td>{say(m.money_in)}</td><td>{say(m.net_spent)}</td><td>{say(m.kept)}</td></tr>)}</tbody></table></details>}</section>}
        {on("balances") && <section><h3>Balances</h3>{have.length ? <table><tbody>{have.map(row)}</tbody></table> : <p className={css.quiet}>No accounts yet.</p>}</section>}
        {on("debt") && <section><h3>Card and loan debt</h3>{owe.length ? <table><tbody>{owe.map((a) => <tr key={a.id}><th scope="row">{nameOf(a)}{a.mask && ` ••${a.mask}`}<small>{a.debt?.due ? `${a.debt.overdue ? "Overdue, was due" : "Due"} ${dayName(a.debt.due)}, at least ${say(a.debt.least)}` : "The bank gave no due date"}, read {when(a.at)}</small></th><td>{say(a.current, { currency: a.currency })}{a.most != null && <small>of {say(a.most, { round: true })}</small>}</td></tr>)}</tbody></table> : <p className={css.quiet}>None connected.</p>}</section>}
        {on("bills") && <section><h3>Bills in the next 30 days</h3>{data.bills.length ? <table><tbody>{data.bills.map((b, i) => <tr key={i}><th scope="row">{b.name}<small>{b.overdue ? "Overdue since" : b.sure ? "Due" : "Expected around"} {(b.day ? dayName(b.day) : "an unknown day")}{!b.sure && ", worked out from past payments"}</small></th><td>{say(b.amount)}{!!b.statement && <small>minimum; statement {say(b.statement)}</small>}</td></tr>)}</tbody></table> : <p className={css.quiet}>None found.</p>}</section>}
        {on("subs") && <section><h3>Subscriptions</h3>{data.subscriptions.length ? <table><tbody>{data.subscriptions.map((s) => <tr key={s.name}><th scope="row">{s.name}<small>{EVERY[s.every] ?? s.every}, next around {dayName(s.next)}{s.rose > 0 && `, went up by ${say(s.rose)}`}</small></th><td>{say(s.amount)}</td></tr>)}</tbody></table> : <p className={css.quiet}>None found yet. It takes three payments to be sure.</p>}</section>}
      </div>
    </>
  );
}

function Charges({ moves, choices, onFix }: { moves: Move[]; choices: Money["choices"]; onFix: (m: Move, category: string, always: boolean) => void }) {
  const say = useMoney(), [open, setOpen] = useState<string | null>(null), [find, setFind] = useState(""), [most, setMost] = useState(60), q = find.trim().toLowerCase();
  const got = q ? moves.filter((m) => `${m.name} ${m.said} ${m.where} ${choices.find((c) => c.id === m.category)?.name}`.toLowerCase().includes(q)) : moves;
  return (
    <section className={css.wide}><div className={css.over}><h3>Every transaction</h3><label>Find <input value={find} onChange={(e) => { setFind(e.target.value); setMost(60); }} type="search" autoComplete="off" /></label></div>
      {!got.length ? <p className={css.quiet}>{q ? "Nothing matches." : "Nothing in this time."}</p> : <table className={css.moves}><thead><tr><th>Day</th><th>What</th><th>Category</th><th>Account</th><th>Amount</th></tr></thead><tbody>{got.slice(0, most).map((m) => (
        <tr key={m.id} data-quiet={["moved", "card"].includes(m.kind)}><td>{dayName(m.day)}</td><th scope="row">{m.name}{m.pending && <em>pending</em>}{m.said && m.said.toLowerCase() !== m.name.toLowerCase() && <small>{m.said}</small>}</th>
          <td>{open === m.id ? <Fix move={m} choices={choices} onDone={(c, a) => { setOpen(null); if (c) onFix(m, c, a); }} /> : <button type="button" onClick={() => setOpen(m.id)} title="Change the category">{m.kind === "card" ? "Card payment, not spending" : choices.find((c) => c.id === m.category)?.name ?? m.category}{m.fixed && <small>set by you</small>}{m.marked && <small>marked by rule</small>}</button>}</td>
          <td>{m.where}</td><td>{say(-m.amount, { currency: m.currency, sign: true })}</td></tr>))}</tbody></table>}
      {got.length > most && <button type="button" onClick={() => setMost((n) => n + 200)}>Show more ({got.length - most} left)</button>}
    </section>
  );
}
function Fix({ move, choices, onDone }: { move: Move; choices: Money["choices"]; onDone: (category: string | null, always: boolean) => void }) {
  const [to, setTo] = useState(move.category), [always, setAlways] = useState(true);
  return <form className={css.fix} onSubmit={(e) => { e.preventDefault(); onDone(to, always); }}><select autoFocus value={to} onChange={(e) => setTo(e.target.value)} aria-label="Category">{choices.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>
    <label><input type="checkbox" checked={always} onChange={(e) => setAlways(e.target.checked)} />Always for {move.name}</label><span><button type="submit">Save</button><button type="button" onClick={() => onDone(null, false)}>Cancel</button></span></form>;
}

/** What a deposit was. The bank doesn't know, so the owner says it, one at a time: the next one through the same app can be something else. */
function Deposits({ marks, choices, onFix, onUnmark }: { marks: Marks; choices: Money["choices"]; onFix: (m: Move, category: string) => void; onUnmark: (id?: string) => void }) {
  const say = useMoney(), [most, setMost] = useState(20), others = choices.filter((c) => c.id !== "INCOME" && c.id !== "TRANSFER");
  if (!marks.unclear.length && !marks.marked.length) return null;
  return <>
    {marks.unclear.length > 0 && <section className={css.wide}><h3>Deposits only you can explain</h3><p className={css.quiet}>{marks.unclear.length === 1 ? "This one counts" : `These ${marks.unclear.length} count`} as moved money, not as income, until you say what {marks.unclear.length === 1 ? "it was" : "they were"}. Your choice can be changed later under “Every transaction”.</p>
      <table className={css.moves}><thead><tr><th>Day</th><th>Deposit</th><th>What was it?</th><th>Amount</th></tr></thead><tbody>{marks.unclear.slice(0, most).map((m) => <tr key={m.id}><td>{dayName(m.day)}</td><th scope="row">{m.name}<small>{m.why}</small></th>
        <td><span className={css.which}><button type="button" onClick={() => onFix(m, "INCOME")}>Income</button><button type="button" onClick={() => onFix(m, "TRANSFER")}>My own money</button><select value="" aria-label={`Something else: ${m.name}`} onChange={(e) => e.target.value && onFix(m, e.target.value)}><option value="">Paid back for…</option>{others.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></span></td><td>{say(-m.amount, { currency: m.currency, sign: true })}</td></tr>)}</tbody></table>
      {marks.unclear.length > most && <button type="button" onClick={() => setMost((n) => n + 100)}>Show more ({marks.unclear.length - most} left)</button>}</section>}
    {marks.marked.length > 0 && <section className={css.wide}><div className={css.over}><h3>Income, marked by rule</h3><button type="button" onClick={() => onUnmark()}>Undo all automatic marks</button></div>
      <table className={css.moves}><tbody>{marks.marked.map((m) => <tr key={m.id}><td>{dayName(m.day)}</td><th scope="row">{m.name}<small>{m.marked}</small></th><td><button type="button" onClick={() => onUnmark(m.id)}>Undo</button></td><td>{say(-m.amount, { currency: m.currency, sign: true })}</td></tr>)}</tbody></table></section>}
  </>;
}

export function Reports({ data, onSaid, onChanged }: { data: Money; onSaid: (s: string) => void; onChanged?: () => void }) {
  const say = useMoney(), covered = useContext(Covered), [kind, setKind] = useState<Report["kind"]>("day"), [day, setDay] = useState(() => step("day", data.today, -1)), [r, setR] = useState<Report | null>(null), [why, setWhy] = useState(""), [old, setOld] = useState(false), [marks, setMarks] = useState<Marks | null>(null);
  const read = useCallback(async () => { setOld(true); get<Marks>("marks").then(setMarks, () => setMarks(null)); try { setR(await get<Report>(`report?kind=${kind}&day=${day}`)); setWhy(""); } catch (e) { setWhy((e as Error).message); } setOld(false); }, [kind, day]);
  useEffect(() => { void read(); }, [read, data]);
  const fix = async (m: Move, category: string, always: boolean) => { try { const a = await post("category", { move: m.id, category, always }); onSaid(a.said ?? ""); void read(); onChanged?.(); } catch (e) { onSaid((e as Error).message); } };
  const unmark = async (id?: string) => { try { onSaid((await post("unmark", id ? { move: id } : { all: true })).said ?? ""); void read(); onChanged?.(); } catch (e) { onSaid((e as Error).message); } };
  const title = !r ? "" : r.kind === "month" ? monthName(r.start.slice(0, 7), true) : r.kind === "week" ? `${dayName(r.start)} to ${dayName(r.end)}` : dayName(r.start, true), most = Math.max(1, ...(r?.categories ?? []).map((c) => c.amount));
  const than = (now: number, was?: number) => { if (was == null) return undefined; const d = now - was, same = r!.kind === "day" ? "the day before" : `the same days of the ${r!.kind} before`; return d === 0 ? `As much as ${same}` : <>{say(Math.abs(d))} {d > 0 ? "more" : "less"} than {same}</>; };
  return (
    <>
      <div className={css.filters}><span role="group" aria-label="Length">{(["day", "week", "month"] as const).map((k) => <button key={k} type="button" aria-pressed={kind === k} onClick={() => { setKind(k); setDay(k === "day" ? step("day", data.today, -1) : data.today); }}>{{ day: "Day", week: "Week", month: "Month" }[k]}</button>)}</span>
        <button type="button" onClick={() => setDay(step(kind, day, -1))}>Earlier</button><strong aria-live="polite">{title}</strong><button type="button" disabled={step(kind, day, 1) > data.today} onClick={() => setDay(step(kind, day, 1))}>Later</button></div>
      {why && (r ? <p role="alert" className={css.missing}>{why}</p> : <Broken why={why} onRetry={read} />)}
      {r && <div className={css.page} data-old={old}>
        {!r.covers && <p className={css.missing}>Your history doesn’t reach this far, so these figures are not complete.</p>}
        {r.words && <p className={css.words}>{veil(r.words, covered)}<small>Written by Gemma on this computer. Every figure is worked out in code.</small></p>}
        <dl className={css.tiles}><Tile name="Money in" note={than(r.money_in, r.before?.money_in)}>{say(r.money_in)}</Tile><Tile name="Spent" note={than(r.net_spent, r.before?.net_spent)}>{say(r.net_spent)}</Tile><Tile name={r.kept < 0 ? "Short" : "Kept"}>{say(Math.abs(r.kept))}</Tile><Tile name="Fees" note={r.pending ? <>{say(r.pending)} of the spending is pending</> : undefined}>{say(r.fees)}</Tile></dl>
        <div className={css.two}>
          <section><h3>By category</h3>{r.categories.length ? <ul className={css.bars}>{r.categories.map((c) => <li key={c.id}><span>{c.name}</span><b>{say(c.amount)}</b><i style={{ width: `${Math.max(0.5, (100 * Math.max(0, c.amount)) / most)}%` }} />{c.before != null && r.kind !== "day" && <small>{say(c.before)} the {r.kind} before</small>}</li>)}</ul> : <p className={css.quiet}>No spending.</p>}</section>
          <section><h3>By merchant</h3>{r.merchants.length ? <table><tbody>{r.merchants.map((m) => <tr key={m.name}><th scope="row">{m.name}</th><td>{say(m.amount)}</td></tr>)}</tbody></table> : <p className={css.quiet}>No spending.</p>}</section>
          <section><h3>Unusual charges</h3>{r.unusual.length ? <table><tbody>{r.unusual.map((m) => <tr key={m.id}><th scope="row">{m.name}<small>{dayName(m.day)}. {veil(m.why ?? "", covered)}</small></th><td>{say(m.amount)}</td></tr>)}</tbody></table> : <p className={css.quiet}>Nothing stood out.</p>}</section>
          <section><h3>Fees, and what isn’t spending</h3><table><tbody>{r.fees_list.map((m) => <tr key={m.id}><th scope="row">{m.name}<small>{dayName(m.day)}, fee</small></th><td>{say(m.amount)}</td></tr>)}
            {([["Card payments", r.card], ["Moved to other accounts", r.moved], ["Came from other accounts", r.moved_in], ["Cash taken out", r.cash], ["Loan payments", r.loan]] as const).filter(([, v]) => v).map(([n, v]) => <tr key={n}><th scope="row">{n}<small>not counted as spending</small></th><td>{say(v)}</td></tr>)}
            {r.worth && <tr><th scope="row">Net worth changed<small>{r.worth.accounts < r.worth.of ? `Known for ${r.worth.accounts} of ${r.worth.of} accounts` : "All accounts"}</small></th><td>{say(r.worth.change, { sign: true })}</td></tr>}</tbody></table>
            {!r.worth && <p className={css.quiet}>The change in net worth isn’t known: there are no balances from before.</p>}{r.foreign.length > 0 && <p className={css.quiet}>Also spent in {[...new Set(r.foreign.map((f) => f.currency))].join(", ")}. That is not in the totals.</p>}</section>
          {marks && <Deposits marks={marks} choices={data.choices} onFix={(m, c) => fix(m, c, false)} onUnmark={unmark} />}
          <Charges moves={r.moves} choices={data.choices} onFix={fix} />
        </div></div>}
    </>
  );
}
