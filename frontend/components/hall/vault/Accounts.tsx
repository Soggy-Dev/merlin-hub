"use client";

import { useEffect, useRef, useState } from "react";
import { dayName, GONE, post, when, type Money, type Proof, type Settings } from "./api";
import { Missing } from "./Money";
import { Manner } from "../Bell";
import css from "./vault.module.css";

const date = (d: string | null) => (d && !Number.isNaN(Date.parse(d)) ? new Date(`${d}T12:00:00`).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" }) : dayName(d));

/** How far back each account goes. */
export function Reach({ data }: { data: Money }) {
  if (!data.reach?.length) return null;
  return <section className={css.wide}><h3>How far back each account goes</h3>
        <table><thead><tr><th>Account</th><th>Starts</th><th>Newest</th><th>Received</th></tr></thead><tbody>{data.reach.map((r) => <tr key={r.id}><th scope="row">{r.name}<small>{r.subtype.replace(/^./, (c) => c.toUpperCase())}{r.balances && `, balances since ${date(r.balances)}`}</small></th><td>{r.count ? date(r.first) : GONE}</td><td>{r.count ? date(r.last) : GONE}</td><td>{r.count ? `${r.count.toLocaleString("en-US")} ${r.what}` : r.empty ? "Nothing in it yet" : r.lacks ? "Not provided" : "Nothing sent yet"}{r.lacks && <small>{r.lacks}</small>}</td></tr>)}</tbody></table>
        <p className={css.quiet}>I ask for two years, the most there is. A bank may send less, and none send old balances.</p></section>;
}

/** Connecting, repairing, and when each account was last read. Plaid's own window opens apart from the hall, so nothing from outside ever runs in here. */
export function Accounts({ data, settings, onSaid, onChanged, onSettings }: { data: Money; settings: Settings; onSaid: (s: string) => void; onChanged: () => void; onSettings: () => void }) {
  const [busy, setBusy] = useState(""), watch = useRef<ReturnType<typeof setInterval>>(undefined), real = settings.mode === "production", left = settings.limit - settings.used;
  useEffect(() => () => clearInterval(watch.current), []);
  const connect = async (what: { kind?: "bank" | "broker"; item?: string }) => {
    // Opened by the click itself, or the browser would block it; the address follows when it is known.
    const w = window.open("about:blank", "merlin-connect", "popup,width=980,height=860");
    setBusy(real && !what.item ? "Checking first that nothing private can be reached from outside. This takes up to a minute." : "Opening Plaid.");
    try {
      const { url } = await post<{ url: string }>("connect", what);
      if (!w) { onSaid("The browser blocked Plaid’s window. Allow pop-ups for the hall and try again."); setBusy(""); return; }
      w.location.replace(url); w.focus(); setBusy("Finish in Plaid’s window. This page follows by itself.");
      clearInterval(watch.current); watch.current = setInterval(() => { if (w.closed) { clearInterval(watch.current); setBusy(""); onChanged(); } }, 800);
    } catch (e) { w?.close(); setBusy(""); onSaid((e as Error).message); }
  };
  return (
    <>
      <Missing lines={data.missing} />
      <section className={css.wide}><h3>Connect</h3>
        {!settings.ready ? <p>Enter your Plaid keys first. <button type="button" onClick={onSettings}>Go to Settings</button></p> : <>
          <p>{real ? `${settings.used} of your ${settings.limit} real connections are used. Removing one doesn’t give it back, so repair a connection instead of adding it again.` : "This is Plaid’s practice mode. Sign in at any bank with the name user_good and the password pass_good."}</p>
          <p className={css.does}><button type="button" className={css.main} disabled={!!busy || (real && left <= 0)} onClick={() => connect({ kind: "bank" })}>Connect a bank or card</button><button type="button" disabled={!!busy || (real && left <= 0)} onClick={() => connect({ kind: "broker" })}>Connect Robinhood or another broker</button></p></>}
        {busy && <p role="status" className={css.busy}>{busy}</p>}
        <p className={css.quiet}>Read only: transactions, balances, debts and investments. Nothing here can move money or trade.</p></section>
      <Reach data={data} />
      {data.connections.map((c) => <section key={c.id} className={css.wide}><div className={css.over}><h3>{c.bank}</h3>{c.repair && <button type="button" className={css.main} disabled={!!busy} onClick={() => connect({ item: c.id })}>Repair</button>}{!c.repair && <button type="button" disabled={!!busy} onClick={() => connect({ item: c.id })}>Sign in again or change accounts</button>}</div>
        <p>{c.repair ? "This bank needs you to sign in again. Repairing keeps the connection and its history." : `Read ${when(c.ok)}.`}{c.wrong && !c.repair && ` ${c.wrong}`}{!c.history && " Older transactions are still coming in."}</p>
        <table><thead><tr><th>Account</th><th>Kind</th><th>Balance read</th></tr></thead><tbody>{c.accounts.map((a, i) => <tr key={i}><th scope="row">{a.called ?? a.name}{a.mask && ` ••${a.mask}`}{!!a.gone && <small>no longer shared by the bank</small>}</th><td>{a.subtype || a.type}</td><td>{when(a.at)}{!a.live && <small>stored balance, not live</small>}</td></tr>)}</tbody></table></section>)}
    </>
  );
}

const WHERE: Record<string, string> = { plaid_client: "Plaid dashboard, Developers, Keys", plaid_sandbox: "same page, Sandbox", plaid_production: "same page, Production", finnhub: "finnhub.io, Dashboard", tiingo: "tiingo.com, Account, API, Token", calendar: "Google Calendar on a computer: Settings, your calendar, Integrate calendar, “Secret address in iCal format”" };
function Key({ k, onDone }: { k: Settings["keys"][number]; onDone: (s: string) => void }) {
  const [value, setValue] = useState(""), [sure, setSure] = useState(false);
  const save = async (v: string) => { try { const a = await post("key", { name: k.id, value: v }); setValue(""); setSure(false); onDone(a.said ?? "Saved."); } catch (e) { onDone((e as Error).message); } };
  return <form className={css.key} onSubmit={(e) => { e.preventDefault(); if (value.trim()) void save(value); }}><label><span>{k.name}<small>{WHERE[k.id]}</small></span><input type="password" value={value} onChange={(e) => setValue(e.target.value)} autoComplete="off" spellCheck={false} data-1p-ignore data-lpignore="true" placeholder={k.set ? "Saved and locked. Paste to replace." : "Paste it here"} /></label>
    <button type="submit" disabled={!value.trim()}>Save</button>{k.set && (sure ? <><button type="button" onClick={() => save("")}>Remove it</button><button type="button" onClick={() => setSure(false)}>Keep it</button></> : <button type="button" onClick={() => setSure(true)}>Remove</button>)}</form>;
}

export function Keys({ settings, onSaid, onChanged }: { settings: Settings; onSaid: (s: string) => void; onChanged: () => void }) {
  const [proof, setProof] = useState<Proof | null>(settings.proof), [busy, setBusy] = useState(false), change = async (b: Record<string, unknown>) => { try { onSaid((await post("settings", b)).said ?? "Saved."); } catch (e) { onSaid((e as Error).message); } onChanged(); };
  const check = async () => { setBusy(true); try { setProof(await post<Proof>("prove", { deep: true })); } catch (e) { onSaid((e as Error).message); } setBusy(false); };
  return (
    <>
      <section className={css.wide}><h3>Keys</h3><p>They are encrypted on this computer as soon as you press Save, and are never shown again.</p>{settings.keys.map((k) => <Key key={k.id} k={k} onDone={(s) => { onSaid(s); onChanged(); }} />)}</section>
      <section className={css.wide}><h3>How they talk</h3><Manner /></section>
      <section className={css.wide}><h3>Practice or real</h3><p className={css.does}><span role="group" aria-label="Practice or real"><button type="button" aria-pressed={settings.mode === "sandbox"} onClick={() => change({ mode: "sandbox" })}>Practice (Sandbox)</button><button type="button" aria-pressed={settings.mode === "production"} onClick={() => change({ mode: "production" })}>Real accounts</button></span></p>
        <p className={css.quiet}>They are kept in separate files and never mixed. {settings.used} of {settings.limit} real connections used.</p>
        <p><label>Read my accounts every day at <input type="time" value={settings.money_at} onChange={(e) => e.target.value && change({ money_at: e.target.value })} /></label></p><p className={css.quiet}>If the computer was off then, it catches up when M.E.R.L.I.N. starts.</p></section>
      <section className={css.wide}><div className={css.over}><h3>Privacy check</h3><button type="button" disabled={busy} onClick={check}>{busy ? "Checking…" : "Check now"}</button></div>
        <p>It tries to get at your money from the public address, through the connector as each AI, and from inside Docker. A real account can only be connected right after this passes.</p>
        {proof && <><p><strong>{proof.passed ? "Passed" : "Not passed"}</strong>, {when(proof.at || Date.now() / 1000)}</p><table><tbody>{proof.rows.map((r) => <tr key={r.what}><th scope="row">{r.what}<small>{r.detail}</small></th><td>{r.ok ? "passed" : "FAILED"}</td></tr>)}</tbody></table></>}</section>
    </>
  );
}
