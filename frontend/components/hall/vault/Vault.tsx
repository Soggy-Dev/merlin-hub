"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Covered, Down, get, post, type Money, type Settings } from "./api";
import { Accounts, Keys } from "./Accounts";
import { Overview, Reports } from "./Money";
import { Holdings } from "./Stocks";
import css from "./vault.module.css";

const TABS = [["money", "Money"], ["stocks", "Stocks"], ["reports", "Reports"], ["accounts", "Accounts"], ["settings", "Settings"]] as const;
type Tab = (typeof TABS)[number][0];

/** What lies behind the heavy door. It is loaded when the door is opened, and leaving throws away everything it had read. */
export default function Vault({ onLeave }: { onLeave: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null), [tab, setTab] = useState<Tab>("money"), [money, setMoney] = useState<Money | null>(null), [settings, setSettings] = useState<Settings | null>(null), [why, setWhy] = useState(""), [said, setSaid] = useState(""), [covered, setCovered] = useState(false);
  const read = useCallback(async () => { try { const [m, s] = await Promise.all([get<Money>("money"), get<Settings>("settings")]); setMoney(m); setSettings(s); setWhy(""); if (!s.keys.some((k) => k.id.startsWith("plaid") && k.set)) setTab((t) => (t === "money" ? "settings" : t)); } catch (e) { setWhy((e as Error).message); if (e instanceof Down) setMoney(null); } }, []);
  const reading = !!money?.reading;
  useEffect(() => { const d = dialog.current!; if (!d.open) d.showModal(); void read(); }, [read]);
  useEffect(() => { const t = setInterval(read, reading ? 2500 : 60_000); return () => clearInterval(t); }, [read, reading]);
  useEffect(() => { document.body.dataset.reading = "1"; return () => { delete document.body.dataset.reading; }; }, []);
  useEffect(() => { if (!said) return; const t = setTimeout(() => setSaid(""), 9000); return () => clearTimeout(t); }, [said]);
  const again = async () => { try { setSaid((await post("read", {})).said ?? ""); } catch (e) { setSaid((e as Error).message); } void read(); };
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
            {why && <p role="alert" className={css.missing}>{why}</p>}
            {!money || !settings ? !why && <p className={css.quiet}>Opening…</p>
              : tab === "settings" ? <Keys settings={settings} onSaid={setSaid} onChanged={read} />
              : tab === "accounts" ? <Accounts data={money} settings={settings} onSaid={setSaid} onChanged={read} onSettings={() => setTab("settings")} />
              : tab === "stocks" ? <Holdings onSaid={setSaid} />
              : !money.connections.length ? <section className={css.wide}><h3>Nothing connected yet</h3><p>{settings.ready ? "Connect a bank to see your money here." : "Start by entering your Plaid keys."} <button type="button" className={css.main} onClick={() => setTab(settings.ready ? "accounts" : "settings")}>{settings.ready ? "Connect a bank" : "Go to Settings"}</button></p></section>
              : tab === "money" ? <Overview data={money} /> : <Reports data={money} onSaid={setSaid} />}
          </div>
          <p role="status" className={css.said} data-shown={!!said}>{said}</p>
        </article>
      </dialog>
    </Covered.Provider>
  );
}
