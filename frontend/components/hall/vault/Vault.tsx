"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Covered, Down, get, post, type Money, type Settings } from "./api";
import { Accounts, Keys } from "./Accounts";
import { Board, Broken } from "./Board";
import { Overview, Reports } from "./Money";
import { Holdings } from "./Stocks";
import css from "./vault.module.css";

const TABS = [["money", "Money"], ["stocks", "Stocks"], ["reports", "Reports"], ["accounts", "Accounts"], ["settings", "Settings"]] as const;
type Tab = (typeof TABS)[number][0];

/** What lies behind the steel door on the right. It is loaded when the door is opened, and leaving throws away everything it had read. */
export default function Vault({ onLeave }: { onLeave: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null), [tab, setTab] = useState<Tab>("money"), [money, setMoney] = useState<Money | null>(null), [settings, setSettings] = useState<Settings | null>(null), [wrong, setWrong] = useState({ money: "", settings: "" }), [said, setSaid] = useState(""), [covered, setCovered] = useState(false);
  const read = useCallback(async () => { // each on its own: what one can't give costs only the boards that need it
    const [m, s] = await Promise.allSettled([get<Money>("money"), get<Settings>("settings")]), no = (r: PromiseSettledResult<unknown>) => (r.status === "rejected" ? (r.reason as Error).message : "");
    if (m.status === "fulfilled") setMoney(m.value); else if (m.reason instanceof Down) setMoney(null);
    if (s.status === "fulfilled") { setSettings(s.value); if (!s.value.keys.some((k) => k.id.startsWith("plaid") && k.set)) setTab((t) => (t === "money" ? "settings" : t)); }
    setWrong({ money: no(m), settings: no(s) });
  }, []);
  const reading = !!money?.reading;
  useEffect(() => { const d = dialog.current!; if (!d.open) d.showModal(); void read(); }, [read]);
  useEffect(() => { const t = setInterval(read, reading ? 2500 : 60_000); return () => clearInterval(t); }, [read, reading]);
  useEffect(() => { document.body.dataset.reading = "1"; return () => { delete document.body.dataset.reading; }; }, []);
  useEffect(() => { if (!said) return; const t = setTimeout(() => setSaid(""), 9000); return () => clearTimeout(t); }, [said]);
  const again = async () => { try { setSaid((await post("read", {})).said ?? ""); } catch (e) { setSaid((e as Error).message); } void read(); };
  const board = () => {
    if (tab === "stocks") return <Holdings onSaid={setSaid} />;
    const why = (tab !== "settings" && wrong.money) || (tab === "settings" || tab === "accounts" ? wrong.settings : ""), wait = why ? <Broken why={why} onRetry={read} /> : <p className={css.quiet}>Opening…</p>, late = why && <p role="alert" className={css.missing}>{why}</p>;
    if (tab === "settings") return settings ? <>{late}<Keys settings={settings} onSaid={setSaid} onChanged={read} /></> : wait;
    if (!money) return wait;
    if (tab === "accounts") return settings ? <>{late}<Accounts data={money} settings={settings} onSaid={setSaid} onChanged={read} onSettings={() => setTab("settings")} /></> : wait;
    if (!money.connections.length) return <section className={css.wide}><h3>Nothing connected yet</h3><p>{money.ready ? "Connect a bank to see your money here." : "Start by entering your Plaid keys."} <button type="button" className={css.main} onClick={() => setTab(money.ready ? "accounts" : "settings")}>{money.ready ? "Connect a bank" : "Go to Settings"}</button></p></section>;
    return <>{late}{tab === "money" ? <Overview data={money} onSaid={setSaid} onChanged={read} /> : <Reports data={money} onSaid={setSaid} onChanged={read} />}</>;
  };
  return (
    <Covered.Provider value={covered}>
      <dialog ref={dialog} className={css.view} aria-labelledby="vault-title" onCancel={(e) => { e.preventDefault(); onLeave(); }} onKeyDown={(e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); onLeave(); } }}>
        <article className={css.slate}>
          <header className={css.head}><h2 id="vault-title">The vault</h2>
            <nav aria-label="In the vault">{TABS.map(([id, name]) => <button key={id} type="button" aria-current={tab === id ? "page" : undefined} onClick={() => setTab(id)}>{name}</button>)}</nav>
            <label className={css.cover}><input type="checkbox" role="switch" checked={covered} onChange={(e) => setCovered(e.target.checked)} />Hide amounts</label>
            {settings?.ready && !!money?.connections.length && <button type="button" onClick={again} disabled={reading}>{reading ? "Reading…" : "Update now"}</button>}
            <button type="button" onClick={onLeave}>Leave and lock</button></header>
          <div className={css.body} key={tab} tabIndex={-1}>
            <Board name={tab} onRetry={read}>{board()}</Board>
          </div>
          <p role="status" className={css.said} data-shown={!!said}>{said}</p>
        </article>
      </dialog>
    </Covered.Provider>
  );
}
