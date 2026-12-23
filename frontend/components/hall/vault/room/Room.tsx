"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Raycaster, Vector2, Vector3 } from "three";
import { Covered, Down, get, post, type Money, type Performance, type Report, type Settings, type Stocks, type Trend } from "../api";
import { Accounts, Keys, Reach } from "../Accounts";
import { Board, Broken } from "../Board";
import { Overview, Reports } from "../Money";
import { ROOM, type Way } from "../safe";
import { Holdings } from "../Stocks";
import slate from "../vault.module.css";
import { layout, probe, type Piece, type Tip } from "./pieces";
import { SCREEN } from "../../screen";
import css from "./room.module.css";
import { ASKED, clear, EYE, look, tell, useKnown } from "./store";

const ray = new Raycaster(), at = new Vector2(), spot = new Vector3();
/** What the pointer is on: the wall is a piece of a cylinder, so this is a sum and no search. */
export function under(x: number, y: number, pieces: Piece[]) {
  if (!EYE.camera) return null; ray.setFromCamera(at.set((x / window.innerWidth) * 2 - 1, 1 - (y / window.innerHeight) * 2), EYE.camera); const { origin: o, direction: d } = ray.ray, ox = o.x - ROOM.x, oz = o.z - ROOM.z, a = d.x * d.x + d.z * d.z, b = ox * d.x + oz * d.z, c = ox * ox + oz * oz - ROOM.r ** 2, t = (-b + Math.sqrt(Math.max(0, b * b - a * c))) / a;
  const s = Math.atan2(oz + t * d.z, ox + t * d.x) * ROOM.r, h = o.y + t * d.y, p = pieces.find((q) => s >= q.s && s <= q.s + q.w && h >= q.y && h <= q.y + q.h); return p ? { p, x: s - p.s, y: p.y + p.h - h } : null;
}
/** Where a point of the wall is on the page. */
export function onPage(p: Piece, x: number, y: number) { if (!EYE.camera) return null; const a = (p.s + x) / ROOM.r; spot.set(ROOM.x + ROOM.r * Math.cos(a), p.y + p.h - y, ROOM.z + ROOM.r * Math.sin(a)).project(EYE.camera); return { x: (spot.x * 0.5 + 0.5) * window.innerWidth, y: (0.5 - spot.y * 0.5) * window.innerHeight }; }
/** The counter, with the ledger on it. */
const onCounter = (x: number, y: number) => { if (!EYE.camera) return false; spot.set(13.55, 0.80, ROOM.z).project(EYE.camera); const cx = (spot.x * 0.5 + 0.5) * window.innerWidth, cy = (0.5 - spot.y * 0.5) * window.innerHeight, u = window.innerHeight / 900; return Math.abs(x - cx) < 210 * u && y > cy - 40 * u && y < cy + 170 * u; };

/** The banker: from the top of his hat to the counter. */
const onBanker = (x: number, y: number) => { if (!EYE.camera) return false; const at = (h: number) => { spot.set(14.2, h, ROOM.z).project(EYE.camera!); return { x: (spot.x * 0.5 + 0.5) * window.innerWidth, y: (0.5 - spot.y * 0.5) * window.innerHeight }; }, top = at(1.94), foot = at(0.93), tall = foot.y - top.y, k = (y - top.y) / tall; return k > 0 && k < 1 && Math.abs(x - top.x) < tall * (k < 0.6 ? 0.30 : 0.44); };

export const MORE: Record<string, string[]> = { portfolio: ["parts", "missing", "tiles", "portfolio"], holdings: ["parts", "missing", "table", "chart", "checks", "watch", "news"], gains: ["parts", "tiles", "history"], alerts: ["alerts"], stock: ["chart", "news"] };
const READ = { trend: "trend?span=3m" };

/** The page's side of the room: what is asked for, the buttons that are always there, a way through the wall for the keyboard, and the full details beside a piece that was opened. */
export default function Room({ way, onLeave, onFlat }: { way: Way; onLeave: () => void; onFlat: () => void }) {
  const d = useKnown(), pieces = layout(d), [tip, setTip] = useState<(Tip & { p: Piece }) | null>(null), [ledger, setLedger] = useState<"accounts" | "settings">("accounts"), box = useRef<HTMLElement>(null), inside = way === "inside", reading = !!d.money?.reading, asked = useRef(new Map<string, number>()), first = useRef(true), here = useRef(true);
  const say = useCallback((said: string) => tell({ said }), []);
  const read = useCallback(async () => { // each on its own: what one can't give costs only the pieces that need it
    const no = (e: unknown) => (e as Error).message, put = <T,>(ask: Promise<T>, got: (v: T) => void, lost: (e: unknown) => void) => ask.then((v) => { if (here.current) got(v); }, (e) => { if (here.current) lost(e); });
    await Promise.all([
      put(get<Money>("money"), (money) => { tell({ money, why: { ...look().why, money: "" } }); if (money.connections.length && asked.current.get("odd") !== Math.max(...money.accounts.map((a) => a.at), 0)) { asked.current.set("odd", Math.max(...money.accounts.map((a) => a.at), 0)); void put(get<Report>(`report?kind=week&day=${money.today}`), (r) => tell({ odd: r.unusual.length }), () => {}); } if (first.current && !money.connections.length) { setLedger(money.ready ? "accounts" : "settings"); tell({ open: "ledger" }); } first.current = false; }, (e) => tell({ ...(e instanceof Down ? { money: null } : {}), why: { ...look().why, money: no(e) } })),
      put(get<Settings>("settings"), (settings) => tell({ settings, why: { ...look().why, settings: "" } }), (e) => tell({ why: { ...look().why, settings: no(e) } })),
      put(get<Stocks>("stocks?part=regular"), (stocks) => {
        tell({ stocks, why: { ...look().why, stocks: "" } }); if (!stocks.rows.length) return;
        const fresh = Math.max(0, ...stocks.rows.map((r) => r.price_at ?? 0)), ask = <T,>(key: string, path: string, got: (v: T) => void) => { if (asked.current.get(key) === fresh) return; asked.current.set(key, fresh); void put(get<T>(path), got, () => asked.current.delete(key)); };
        ask<Performance>("", `${READ.trend}&part=regular`, (line) => tell({ line }));
        for (const p of layout(look())) if (p.symbol) ask<Trend>(p.symbol, `${READ.trend}&symbol=${encodeURIComponent(p.symbol)}`, (t) => tell({ trends: { ...look().trends, [p.symbol!]: t } }));
      }, (e) => tell({ ...(e instanceof Down ? { stocks: null } : {}), why: { ...look().why, stocks: no(e) } })),
    ]);
  }, []);
  useEffect(() => { here.current = true; void read(); document.body.dataset.reading = "1"; return () => { here.current = false; delete document.body.dataset.reading; clear(); }; }, [read]);
  useEffect(() => { const t = setInterval(read, reading ? 2500 : 60_000); return () => clearInterval(t); }, [read, reading]);
  useEffect(() => { if (!d.said) return; const t = setTimeout(() => say(""), 9000); return () => clearTimeout(t); }, [d.said, say]);
  const back = useCallback(() => { const was = look().open; tell({ open: null }); setTip(null); if (was) requestAnimationFrame(() => box.current?.querySelector<HTMLElement>(`[data-piece="${CSS.escape(was)}"]`)?.focus({ preventScroll: true })); }, []), leave = useCallback(() => { tell({ open: null, hot: null }); setTip(null); onLeave(); }, [onLeave]);
  const open = (id: string) => { setTip(null); if (id !== "ledger") ASKED.push({ deed: "point", piece: id }); tell({ open: id === "movers" || id === "more" ? "holdings" : id, hot: null }); };
  useEffect(() => { // Escape: what is open, then the wall, then out
    if (!inside) return; const key = (e: KeyboardEvent) => { if (e.key !== "Escape" || e.defaultPrevented) return; e.preventDefault(); e.stopPropagation(); if (look().open) back(); else leave(); };
    window.addEventListener("keydown", key); return () => window.removeEventListener("keydown", key);
  }, [inside, back, leave]);
  useEffect(() => { if (inside && !look().open) box.current?.focus({ preventScroll: true }); }, [inside]);
  const again = async () => { try { say((await post("read", {})).said ?? ""); } catch (e) { say((e as Error).message); } void read(); };
  const point = (p: Piece | null, x = 0, y = 0, step?: number) => { const t = p && probe(p, look(), x, y, step); if (look().hot !== (p?.id ?? null)) tell({ hot: p?.id ?? null }); EYE.asked = p ? p.id : ""; EYE.askedAt = t ? t.i : -1; setTip(t ? { ...t, p: p! } : null); };
  const move = (e: React.PointerEvent) => { EYE.x = (e.clientX / window.innerWidth) * 2 - 1; EYE.y = 1 - (e.clientY / window.innerHeight) * 2; if (!inside) return; const man = !d.open && onBanker(e.clientX, e.clientY), u = man ? null : under(e.clientX, e.clientY, pieces); EYE.banker = man; point(u?.p ?? null, u?.x, u?.y); e.currentTarget.toggleAttribute("data-over", man || !!u || onCounter(e.clientX, e.clientY)); };
  const press = (e: React.MouseEvent) => { if (!inside) return; if (!d.open && onBanker(e.clientX, e.clientY)) { ASKED.push({ deed: "coin" }); return; } const u = under(e.clientX, e.clientY, pieces); if (u) open(u.p.id); else if (onCounter(e.clientX, e.clientY)) open("ledger"); else if (d.open) back(); };
  const keys = (p: Piece) => (e: React.KeyboardEvent) => { const by = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0; if (!by) return; e.preventDefault(); point(p, 0, 0, tip?.p.id === p.id ? Math.max(0, tip.i + by) : by > 0 ? 0 : 1e6); };
  const place = tip && onPage(tip.p, tip.x, tip.y), piece = pieces.find((p) => p.id === d.open), title = d.open === "ledger" ? "The ledger" : piece?.name ?? "";
  const symbol = piece?.symbol ?? ""; useEffect(() => { SCREEN.piece = d.open ?? ""; SCREEN.symbol = symbol; return () => { SCREEN.piece = SCREEN.symbol = ""; }; }, [d.open, symbol]);
  if (way === "shut") return null;
  return (
    <Covered.Provider value={d.covered}>
      <section ref={box} className={css.room} aria-label="The vault" tabIndex={-1} data-inside={inside}>
        <div className={css.wall} onPointerMove={move} onPointerLeave={() => { EYE.banker = false; point(null); }} onClick={press} aria-hidden data-wall />
        {inside && <>
          <nav aria-label="On the wall" className={css.keys} inert={!!d.open}>{pieces.map((p) => <button key={p.id} type="button" data-piece={p.id} onFocus={(e) => e.currentTarget.matches(":focus-visible") && point(p, 0, 0, probe(p, d, 0, 0, 1e6) ? 1e6 : undefined)} onBlur={() => point(null)} onKeyDown={keys(p)} onClick={() => open(p.id)}>{p.kind === "plaque" && p.symbol ? `${p.symbol}, one stock` : p.name}</button>)}<button type="button" data-piece="ledger" onClick={() => open("ledger")}>The ledger: accounts and settings</button><button type="button" onClick={() => ASKED.push({ deed: "coin" })}>The banker: toss a coin</button></nav>
          {tip && place && !d.open && <div className={css.tip} role="status" style={{ ...(place.x > window.innerWidth / 2 ? { right: window.innerWidth - place.x + 16 } : { left: place.x + 16 }), top: Math.max(12, Math.min(window.innerHeight - 170, place.y - 60)) }}><span>{tip.title}</span>{tip.lines.map((l, i) => <p key={i}><i style={{ background: l.color ?? "transparent" }} /><b>{l.value}</b>{l.name}</p>)}</div>}
          {tip && place && !d.open && !["holdings", "flow", "movers", "balances", "bills", "alerts"].includes(tip.p.kind) && <i className={css.mark} style={{ left: place.x, top: place.y }} />}
          {d.open && <article className={`${slate.slate} ${css.page}`} key={d.open} aria-label={title}>
            <header className={slate.head}><h2>{title}</h2>{d.open === "ledger" && <nav aria-label="In the ledger">{(["accounts", "settings"] as const).map((k) => <button key={k} type="button" aria-current={ledger === k ? "page" : undefined} onClick={() => setLedger(k)}>{k === "accounts" ? "Accounts" : "Settings"}</button>)}</nav>}<button type="button" autoFocus onClick={back}>Back to the wall</button></header>
            <div className={slate.body} tabIndex={-1}><Board name={title} onRetry={read}><Details id={d.open} piece={piece} ledger={ledger} onLedger={setLedger} onSaid={say} onChanged={read} onFlat={onFlat} /></Board></div>
          </article>}
          <div className={css.does}>{reading && <span role="status">Reading your accounts…</span>}<label><input type="checkbox" role="switch" checked={d.covered} onChange={(e) => { setTip(null); tell({ covered: e.target.checked }); }} />Hide amounts</label>
            {!d.open && <button type="button" onClick={() => open("ledger")}>Accounts and settings</button>}{d.settings?.ready && !!d.money?.connections.length && <button type="button" onClick={again} disabled={reading}>Update now</button>}<button type="button" onClick={leave}>Leave and lock</button></div>
          <p role="status" className={css.said} data-shown={!!d.said} data-beside={!!d.open}>{d.said}</p></>}
      </section>
    </Covered.Provider>
  );
}

/** The same boards as on the flat page, only those that belong to the piece. */
function Details({ id, piece, ledger, onLedger, onSaid, onChanged, onFlat }: { id: string; piece?: Piece; ledger: "accounts" | "settings"; onLedger: (l: "accounts" | "settings") => void; onSaid: (s: string) => void; onChanged: () => void; onFlat: () => void }) {
  const { money, settings, why } = useKnown(), wait = (w: string) => (w ? <Broken why={w} onRetry={onChanged} /> : <p className={slate.quiet}>Opening…</p>);
  if (id === "ledger") return <>{ledger === "settings" ? (settings ? <Keys settings={settings} onSaid={onSaid} onChanged={onChanged} /> : wait(why.settings)) : settings && money ? <Accounts data={money} settings={settings} onSaid={onSaid} onChanged={onChanged} onSettings={() => onLedger("settings")} /> : wait(why.settings || why.money)}<p className={slate.does}><button type="button" onClick={onFlat}>Open the flat page instead</button></p></>;
  if (id.startsWith("stock:")) return <Holdings onSaid={onSaid} only={MORE.stock} first={piece?.symbol ?? id.slice(6)} />;
  if (MORE[id]) return <Holdings onSaid={onSaid} only={MORE[id]} />;
  if (!money) return wait(why.money);
  if (id === "flow") return <><Overview data={money} only={["flow"]} /><Reports data={money} onSaid={onSaid} onChanged={onChanged} /></>;
  if (id === "balances") return <><Overview data={money} only={["missing", "balances", "debt"]} /><Reach data={money} /></>;
  return <Overview data={money} only={{ worth: ["missing", "tiles", "worth"], bills: ["bills"], subs: ["subs"] }[id] ?? []} onSaid={onSaid} onChanged={onChanged} />;
}
