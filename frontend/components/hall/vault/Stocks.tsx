"use client";

import { useCallback, useContext, useEffect, useRef, useState } from "react";
import { Covered, dayName, get, GONE, percent, post, price, useMoney, when, type Performance, type Rules, type Stocks, type Trend } from "./api";
import { Broken } from "./Board";
import { Missing, Tile } from "./Money";
import { Lines } from "./Plot";
import css from "./vault.module.css";

const BLUE = "#4a8fe0", ORANGE = "#cf8a26", PINK = "#b0508a", GREEN = "#3aa873";
const SPANS = [["1w", "1 week"], ["1m", "1 month"], ["3m", "3 months"], ["1y", "1 year"], ["all", "All"]] as const;
const KIND: Record<string, string> = { crypto: "Crypto", options: "Option", cash: "Cash", stock: "Stock", fund: "Fund", bond: "Bond" };
const count = (s: string | null) => s == null || s === "" || !Number.isFinite(Number(s)) ? GONE : Number(s).toLocaleString("en-US", { maximumFractionDigits: 6 });
const day = (d: string | null, long: boolean) => (long && d && !Number.isNaN(Date.parse(d)) ? new Date(`${d}T12:00:00`).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" }) : dayName(d));
/** A purchase or a sale has shares and a price; a deposit or a dividend has none to miss. */
const dealt = (t: { type: string }) => t.type === "buy" || t.type === "sell";
const Spans = ({ span, onSpan }: { span: string; onSpan: (s: string) => void }) => <div className={css.filters}><div role="group" aria-label="How far back">{SPANS.map(([id, name]) => <button key={id} type="button" aria-pressed={span === id} onClick={() => onSpan(id)}>{name}</button>)}</div></div>;

/** A chart's figures, asked for again when its choice or the prices behind it change. */
function useChart<T>(symbol: string, span: string, fresh: number, part = "") {
  const [got, setGot] = useState<{ key: string; data: T } | null>(null), [why, setWhy] = useState(""), key = `${part}/${symbol}/${span}`;
  useEffect(() => { let on = true; get<T>(`trend?span=${span}${symbol && `&symbol=${encodeURIComponent(symbol)}`}${part && `&part=${part}`}`).then((data) => { if (on) { setGot({ key, data }); setWhy(""); } }, (e: Error) => on && setWhy(e.message)); return () => { on = false; }; }, [key, symbol, span, fresh, part]);
  return { data: got?.data ?? null, old: got?.key !== key, why };
}

function Portfolio({ fresh, part, name }: { fresh: number; part: string; name: string }) {
  const say = useMoney(), [span, setSpan] = useState("3m"), { data: p, old, why } = useChart<Performance>("", span, fresh, part), far = span === "1y" || span === "all";
  return (
    <section className={css.wide}><div className={css.over}><h3>{name} against the S&amp;P 500</h3><Spans span={span} onSpan={setSpan} /></div>
      {why && <p role="alert" className={css.missing}>{why}</p>}
      {p && <div className={css.page} data-old={old}>{p.missing ? <p className={css.quiet}>{p.missing}</p> : <>
        <Lines x={p.days} lines={[{ name: "Your holdings", color: BLUE, y: p.line }, ...(p.index ? [{ name: "S&P 500 (the fund SPY)", color: ORANGE, y: p.index }] : [])]} show={(v) => percent(v)} axis={(v) => `${v < 0 ? "−" : ""}${Math.abs(v)}%`} name={(d) => day(d, far)} height={250} label="Change of your holdings against the S&P 500, in percent. Use the left and right arrow keys to read a day." />
        <dl className={css.tiles}><Tile name="Your holdings" note={`since ${day(p.from, true)}`}>{percent(p.change)}</Tile><Tile name="S&P 500" note="same days">{percent(p.index_change)}</Tile><Tile name="Volatility" note="how much it swings, a year">{percent(p.swing, false)}</Tile><Tile name="Deepest fall" note={`from a high; ${percent(p.below)} from it now`}>{percent(p.deepest)}</Tile></dl>
        <p className={css.quiet}>Money you put in or took out is not counted as a gain. Dividends are left out of both lines.{p.broken && ` The trades I was given don’t explain your holdings before ${day(p.broken, true)}, so the line starts after it.`}{p.left_out.length > 0 && ` Not in the line, because daily prices are missing: ${p.left_out.join(", ")}.`}</p>
        <details><summary>Show as a table</summary><table><thead><tr><th>Day</th><th>Your holdings</th><th>S&amp;P 500</th><th>Value of the shares</th></tr></thead><tbody>{p.days.map((d, i) => <tr key={d}><th scope="row">{day(d, true)}</th><td>{percent(p.line[i])}</td><td>{percent(p.index?.[i])}</td><td>{say(p.value[i])}</td></tr>).reverse().slice(0, 260)}</tbody></table></details></>}</div>}
    </section>
  );
}

function Chart({ symbol, fresh, onClose }: { symbol: string; fresh: number; onClose?: () => void }) {
  const [span, setSpan] = useState("1y"), { data: t, old, why } = useChart<Trend>(symbol, span, fresh), far = span === "1y" || span === "all", box = useCallback((e: HTMLElement | null) => e?.scrollIntoView({ block: "nearest", behavior: "smooth" }), []);
  return (
    <section ref={box} className={css.wide} aria-label={`${symbol} over time`}><div className={css.over}><h3>{symbol} over time</h3><Spans span={span} onSpan={setSpan} />{onClose && <button type="button" onClick={onClose}>Close the chart</button>}</div>
      {why && <p role="alert" className={css.missing}>{why}</p>}
      {t && <div className={css.page} data-old={old}>{t.missing ? <p className={css.quiet}>{t.missing}</p> : <>
        <Lines x={t.days} lines={[{ name: symbol, color: BLUE, y: t.price }, { name: "50-day average", color: PINK, y: t.a50, thin: true }, { name: "200-day average", color: GREEN, y: t.a200, thin: true }, ...(t.index ? [{ name: "S&P 500 from the same start", color: ORANGE, y: t.index, dash: true, thin: true }] : [])]} show={price} axis={(v) => `$${v.toLocaleString("en-US")}`} name={(d) => day(d, far)} height={270} label={`Price of ${symbol} with its averages. Use the left and right arrow keys to read a day.`} />
        <dl className={css.tiles}><Tile name="Change" note={`since ${day(t.from, true)}${t.full ? "" : ", as far as prices go"}`}>{percent(t.change)}</Tile><Tile name="S&P 500" note="same days">{percent(t.index_change)}</Tile>
          <Tile name={t.year ? "52-week high" : "High so far"} note="closing prices">{price(t.high)}</Tile><Tile name={t.year ? "52-week low" : "Low so far"} note="closing prices">{price(t.low)}</Tile><Tile name="Volatility" note="how much it swings, a year">{percent(t.swing, false)}</Tile><Tile name="Deepest fall" note={`from a high; ${percent(t.below)} from it now`}>{percent(t.deepest)}</Tile></dl>
        <p className={css.quiet}>50-day average {price(t.last50)}, 200-day average {price(t.last200)}. Splits are taken out of old prices; dividends are not added.</p>
        <details><summary>Show as a table</summary><table><thead><tr><th>Day</th><th>Price</th><th>50-day</th><th>200-day</th></tr></thead><tbody>{t.days.map((d, i) => <tr key={d}><th scope="row">{day(d, true)}</th><td>{price(t.price[i])}</td><td>{t.a50[i] == null ? "too early" : price(t.a50[i])}</td><td>{t.a200[i] == null ? "too early" : price(t.a200[i])}</td></tr>).reverse().slice(0, 260)}</tbody></table></details></>}</div>}
    </section>
  );
}

function History({ data }: { data: Stocks }) {
  const say = useMoney(), covered = useContext(Covered), [what, setWhat] = useState<"trades" | "dividends" | "sold">("trades"), [most, setMost] = useState(40), r = data.realized, shares = (s: string | null) => (covered ? "•••" : count(s));
  const rows = what === "trades" ? data.trades : what === "dividends" ? data.dividends.rows : r.sold;
  return (
    <section className={css.wide}><div className={css.over}><h3>History</h3><div className={css.filters}><div role="group" aria-label="Which history">{([["trades", "Trades"], ["dividends", "Dividends"], ["sold", "Gains on sales"]] as const).map(([id, name]) => <button key={id} type="button" aria-pressed={what === id} onClick={() => { setWhat(id); setMost(40); }}>{name}</button>)}</div></div></div>
      <p className={css.quiet}>{data.trades_from ? `The broker’s history starts on ${day(data.trades_from, true)}.` : "The broker has sent no history yet."} {what === "dividends" ? `${say(data.dividends.year)} in the last year, ${say(data.dividends.total)} in all.` : what === "sold" ? `${say(r.gain, { sign: true })} on sales whose cost is known, oldest shares first. This is not a tax form.${r.unknown ? ` ${r.unknown} sale${r.unknown > 1 ? "s" : ""} can’t be worked out: when and for how much the shares were bought is not provided. I don’t guess it.` : ""}` : ""}</p>
      {!rows.length ? <p className={css.quiet}>Nothing here yet.</p> : what === "trades" ? <table><thead><tr><th>Day</th><th>What</th><th>Shares</th><th>Price</th><th>Amount</th></tr></thead><tbody>{data.trades.slice(0, most).map((t) => <tr key={t.id}><td>{day(t.day, true)}</td><th scope="row">{(t.subtype || t.type || "Trade").replace(/^./, (c) => c.toUpperCase())} {t.symbol}<small>{t.name}</small></th><td>{Number(t.shares) ? shares(t.shares) : dealt(t) ? GONE : ""}</td><td>{Number(t.price) ? price(Number(t.price)) : dealt(t) ? GONE : ""}</td><td>{say(t.amount, { sign: true })}{!!t.fees && <small>fees {say(t.fees)}</small>}</td></tr>)}</tbody></table>
        : what === "dividends" ? <table><tbody>{data.dividends.rows.slice(0, most).map((d, i) => <tr key={i}><td>{day(d.day, true)}</td><th scope="row">{d.symbol || d.name}</th><td>{say(d.amount)}</td></tr>)}</tbody></table>
        : <table><thead><tr><th>Day</th><th>Sold</th><th>Received</th><th>Cost</th><th>Gain or loss</th></tr></thead><tbody>{r.sold.slice(0, most).map((s, i) => <tr key={i}><td>{day(s.day, true)}</td><th scope="row">{shares(s.shares)} {s.symbol || s.name}</th><td>{say(s.got)}</td><td>{s.cost == null ? "Not provided" : say(s.cost)}</td><td>{s.gain == null ? "Not known" : say(s.gain, { sign: true })}</td></tr>)}</tbody></table>}
      {rows.length > most && <button type="button" onClick={() => setMost((n) => n + 200)}>Show more ({rows.length - most} left)</button>}
    </section>
  );
}

function Alerts({ rules, onSave }: { rules: Rules; onSave: (r: Partial<Rules>) => void }) {
  const [r, setR] = useState(rules), num = (k: "move" | "earnings" | "weight", before: string, after: string, max: number) => <label>{before} <input type="number" min={0} max={max} step={1} value={r[k]} onChange={(e) => setR({ ...r, [k]: Math.max(0, Math.min(max, Number(e.target.value) || 0)) })} /> {after}</label>;
  return <details><summary>Change the alerts</summary><form className={css.rules} onSubmit={(e) => { e.preventDefault(); onSave(r); }}>{num("move", "A daily move of", "% or more", 100)}{num("weight", "One stock above", "% of the portfolio", 100)}{num("earnings", "Earnings within", "days", 30)}<label><input type="checkbox" checked={r.highs} onChange={(e) => setR({ ...r, highs: e.target.checked })} />New 52-week highs and lows</label><button type="submit" className={css.main}>Save alerts</button><small>Zero turns an alert off.</small></form></details>;
}

/** With `only`, just those sections: a piece of the room's wall opens its own. `first` is the stock whose chart is open at the start. */
export function Holdings({ onSaid, only, first }: { onSaid: (s: string) => void; only?: string[]; first?: string }) {
  const on = (k: string) => !only || only.includes(k);
  const say = useMoney(), covered = useContext(Covered), [data, setData] = useState<Stocks | null>(null), [why, setWhy] = useState(""), [open, setOpen] = useState<string | null>(first ?? null), [add, setAdd] = useState(""), [part, setPart] = useState("regular"), latest = useRef(part);
  const read = useCallback(async () => { try { const a = await get<Stocks>(`stocks?part=${part}`); if (latest.current === part) { setData(a); setWhy(""); } } catch (e) { setWhy((e as Error).message); } }, [part]);
  const reading = !!data?.reading, tell = async (path: string, body: unknown) => { try { onSaid((await post(path, body)).said ?? ""); } catch (e) { onSaid((e as Error).message); } void read(); };
  useEffect(() => { void read(); const t = setInterval(read, reading ? 4000 : 60_000); return () => clearInterval(t); }, [read, reading]);
  if (!data) return why ? <Broken why={why} onRetry={read} /> : <p className={css.quiet}>Counting…</p>;
  const newest = Math.max(0, ...data.rows.map((r) => r.price_at ?? 0), ...data.watch.map((w) => w.at ?? 0)), pick = (s: string) => <button type="button" className={css.pick} aria-pressed={open === s} onClick={() => setOpen(open === s ? null : s)} title={`Chart of ${s}`}>{s}</button>;
  const parts = data.parts ?? [], here = parts.find((p) => p.id === (data.part ?? part))?.name;
  return (
    <>
      {why && <p role="alert" className={css.missing}>{why}</p>}
      {on("parts") && parts.length > 1 && <div className={css.filters}><div role="group" aria-label="Which accounts">{parts.map((p) => <button key={p.id} type="button" aria-pressed={part === p.id} onClick={() => { latest.current = p.id; setPart(p.id); setOpen(null); }}>{p.name}</button>)}</div></div>}
      {on("missing") && <Missing lines={[...(data.env === "sandbox" ? ["This is Plaid’s practice data. No real account is shown."] : []), ...data.notes, ...data.missing]} />}
      {on("tiles") && data.rows.length > 0 && <dl className={css.tiles}>
        <Tile name="Holdings" note={newest ? `${data.open ? "Newest price" : "Market closed; newest price"} ${when(newest)}` : "at the broker’s own prices"}>{say(data.total)}</Tile>
        <Tile name="Today" note={data.today == null ? "needs live prices" : `${percent(data.today_percent)}, ${data.today_known} of ${data.rows.length} with a live price`}>{say(data.today, { sign: true })}</Tile>
        <Tile name="Unrealized gain" note={`${data.cost && data.gain != null ? `${percent((data.gain / data.cost) * 100)} on what they cost` : "no cost given"}${data.gain_unknown && data.gain != null ? `; without ${data.gain_unknown} whose cost is not provided` : ""}`}>{say(data.gain, { sign: true })}</Tile>
        <Tile name="Realized gain" note={data.realized.unknown ? `without ${data.realized.unknown} sale${data.realized.unknown > 1 ? "s" : ""} whose cost is not provided` : "from sales in the history"}>{say(data.realized.gain, { sign: true })}</Tile></dl>}
      {(on("alerts") || on("checks")) && <div className={css.two}>
        {on("alerts") && <section><h3>Alerts</h3>{data.alerts.length ? <ul className={css.list}>{data.alerts.map((a) => <li key={a.symbol + a.kind}>{a.text}</li>)}</ul> : <p className={css.quiet}>Nothing crossed your lines today.</p>}<Alerts key={JSON.stringify(data.rules)} rules={data.rules} onSave={(r) => tell("alerts", r)} /></section>}
        {on("checks") && <section><h3>Does it add up?</h3>{data.checks.length ? <table><tbody>{data.checks.map((c) => <tr key={c.account}><th scope="row">{c.account}<small>{c.gap == null ? "Can’t be checked: a total or a value is missing" : c.fits ? "Matches the broker’s total" : `Off by ${say(Math.abs(c.gap))}`}, read {when(c.at)}</small></th><td>{say(c.broker)}<small>I count {say(c.holdings)}</small></td></tr>)}</tbody></table> : <p className={css.quiet}>No broker is connected yet. Use “Connect a broker” under Accounts.</p>}</section>}
      </div>}
      {on("table") && data.rows.length > 0 && <section className={css.wide}><h3>What you hold</h3>
        <table><thead><tr><th>Holding</th><th>Shares</th><th>Average cost</th><th>Price</th><th>Value</th><th>Today</th><th>Gain or loss</th><th>Share</th></tr></thead><tbody>{data.rows.map((r, i) => (
          <tr key={i}><th scope="row">{["stock", "fund"].includes(r.kind) && r.symbol ? pick(r.symbol) : r.symbol && r.kind === "crypto" ? r.symbol : null} {r.name}<small>{KIND[r.kind] ?? r.kind}, {r.account}</small></th><td>{covered ? "•••" : count(r.shares)}</td><td>{r.kind === "cash" ? "" : r.average == null ? GONE : covered ? "•••••" : price(r.average)}</td>
            <td>{r.kind === "cash" ? "" : <>{price(r.price)}<small>{r.price_at ? when(r.price_at) : r.price_day ? `broker’s, ${day(r.price_day, false)}` : "broker’s, date not available"}</small></>}</td><td>{say(r.value, { currency: r.currency || "USD" })}</td><td>{r.today == null ? (r.kind === "cash" ? "" : GONE) : <>{say(r.today, { sign: true })}<small>{percent(r.today_percent)}</small></>}</td>
            <td>{r.kind === "cash" ? "" : r.gain == null ? GONE : <>{say(r.gain, { sign: true })}<small>{percent(r.gain_percent)}</small></>}</td><td>{r.share == null ? GONE : percent(r.share, false)}</td></tr>))}</tbody></table></section>}
      {on("chart") && open && <Chart key={open} symbol={open} fresh={newest} onClose={first && open === first ? undefined : () => setOpen(null)} />}
      {on("portfolio") && data.rows.length > 0 && <Portfolio key={data.part} fresh={newest} part={data.part ?? "regular"} name={parts.length > 1 && here ? here : "Your portfolio"} />}
      {!data.rows.length && here && <p className={css.quiet}>Nothing is held in {here} yet.</p>}
      {(on("watch") || on("news")) && <div className={css.two}>
        {on("watch") && <section><h3>Watchlist</h3>{data.watch.length > 0 && <table><tbody>{data.watch.map((w) => <tr key={w.symbol}><th scope="row">{pick(w.symbol)}<small>{w.at ? when(w.at) : "no price yet; check the symbol if this stays"}</small></th><td>{price(w.price)}<small>{w.today_percent != null && `${percent(w.today_percent)} today`}</small></td><td><button type="button" onClick={() => tell("watch", { symbol: w.symbol, off: true })} aria-label={`Take ${w.symbol} off the watchlist`}>Remove</button></td></tr>)}</tbody></table>}
          <form className={css.does} onSubmit={(e) => { e.preventDefault(); if (add.trim()) { void tell("watch", { symbol: add }); setAdd(""); } }}><input type="search" value={add} onChange={(e) => setAdd(e.target.value)} placeholder="Ticker symbol" aria-label="Ticker symbol to watch" autoComplete="off" spellCheck={false} /><button type="submit">Watch it</button></form>
          {data.earnings.length > 0 && <><h3 className={css.next}>Next earnings</h3><table><tbody>{data.earnings.slice(0, 12).map((e) => <tr key={e.symbol}><th scope="row">{e.symbol}</th><td>{dayName(e.day)}<small>{{ bmo: "before the market opens", amc: "after it closes" }[e.hour] ?? ""}</small></td></tr>)}</tbody></table></>}</section>}
        {on("news") && <section><h3>Headlines</h3>{data.news.length ? <ul className={css.list}>{data.news.slice(0, 15).map((n) => <li key={n.url}><a href={n.url} target="_blank" rel="noopener noreferrer">{n.title}</a><small>{n.symbols.split(",").join(", ")}: {n.source}, {when(n.at)}</small></li>)}</ul> : <p className={css.quiet}>None in the last week.</p>}</section>}
      </div>}
      {on("history") && <History data={data} />}
      <p className={css.quiet}>Facts and past prices only: nothing here says what a price will do, or what to buy or sell.</p>
    </>
  );
}
