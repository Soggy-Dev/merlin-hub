"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Chart from "./Chart";
import { pretty, readFigure } from "./figure";
import { nameIn, useAgents } from "../agents";
import { findingOf, headlineOf, statsOf, verdictOf, type Entry, type Stat, type Tone } from "./entry";
import css from "./results.module.css";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const CLOSE_MS = 460;

/** A wax seal; its mark repeats the verdict in shape, so colour is never the only cue. */
function Seal({ tone }: { tone: Tone }) {
  const wax = { green: "#2f6b34", red: "#8e1a18", amber: "#b26a0c", grey: "#6d655b" }[tone];
  const edge = Array.from({ length: 48 }, (_, i) => { const a = (i / 48) * Math.PI * 2, r = 45 + 2.6 * Math.sin(a * 5 + 1) + 1.6 * Math.sin(a * 9); return `${(50 + r * Math.cos(a)).toFixed(1)},${(50 + r * Math.sin(a)).toFixed(1)}`; }).join(" ");
  const mark = { green: "M31 51 L45 65 L70 36", red: "M34 34 L66 66 M66 34 L34 66", amber: "M50 27 V56 M50 69 V71", grey: "M50 29 V51 L64 60" }[tone];
  return (
    <svg className={css.seal} viewBox="0 0 100 100" aria-hidden>
      <polygon points={edge} fill={wax} />
      <circle cx="50" cy="50" r="33" fill="none" stroke="#0004" strokeWidth="3" /><circle cx="50" cy="51.5" r="33" fill="none" stroke="#fff3" strokeWidth="1.5" />
      <path d={mark} fill="none" stroke="#0005" strokeWidth="9" strokeLinecap="round" strokeLinejoin="round" transform="translate(0 1.5)" />
      <path d={mark} fill="none" stroke="#f7e6c6" strokeWidth="7" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

/** Counts from the last figure shown to the new one. The real value is always there for screen readers. */
function Count({ to, still, delay }: { to: number; still: boolean; delay: number }) {
  const [shown, setShown] = useState(still ? to : 0);
  const from = useRef(still ? to : 0), first = useRef(true);
  useEffect(() => {
    if (still) { setShown(to); from.current = to; return; }
    const a = from.current, wait = first.current ? delay : 0, t0 = performance.now() + wait;
    first.current = false;
    let raf = requestAnimationFrame(function step(t) {
      const x = Math.min(1, Math.max(0, (t - t0) / 900)), v = a + (to - a) * (1 - (1 - x) ** 3);
      from.current = v; setShown(x === 1 ? to : v);
      if (x < 1) raf = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(raf);
  }, [to, still, delay]);
  const whole = Number.isInteger(to), places = whole ? 0 : Math.min(3, String(to).split(".")[1]?.length ?? 0);
  return <><span aria-hidden>{shown === to ? pretty(to) : shown.toLocaleString("en-US", { minimumFractionDigits: places, maximumFractionDigits: places })}</span><span className={css.unseen}>{pretty(to)}</span></>;
}

function Figures({ stats, still, note }: { stats: Stat[]; still: boolean; note?: string }) {
  if (!stats.length) return null;
  return (
    <div className={css.stats}>
      {note && <p className={css.statNote}>{note}</p>}
      <dl>
        {stats.map((s, i) => (
          <div key={s.label} data-word={!!s.word}>
            <dd>{s.word ?? <><Count to={s.value!} still={still} delay={480 + i * 130} />{s.unit && <small>{/^(%|°)$/.test(s.unit) ? s.unit : ` ${s.unit}`}</small>}</>}</dd>
            <dt>{s.label}</dt>
          </div>
        ))}
      </dl>
    </div>
  );
}

type Run = { state: "idle" | "running" } | { state: "failed"; why: string };

/** One entry, written up on a board that is let down into the hall. It comes down once it has something to show. */
export default function Results({ id, still, news, onWait, onBurn, onClose, onChanged }: { id: string; still: boolean; news: number; onWait: (waiting: boolean) => void; onBurn: (way: "away" | "back") => void; onClose: () => void; onChanged: () => void }) {
  const agents = useAgents();
  const dialog = useRef<HTMLDialogElement>(null);
  const [entry, setEntry] = useState<Entry | null>(null);
  const [lost, setLost] = useState("");
  const [closing, setClosing] = useState(false);
  const [run, setRun] = useState<Run>({ state: "idle" });
  const [said, setSaid] = useState("");

  const load = useCallback(async () => {
    try {
      const r = await fetch(`${API_URL}/api/submissions/${id}`);
      if (!r.ok) throw new Error(r.status === 404 ? "This entry is no longer in MERLIN." : `MERLIN answered with an error (${r.status}).`);
      const e = (await r.json()) as Entry;
      setEntry(e); setLost("");
      return e;
    } catch (e) { setLost(e instanceof TypeError ? "Can’t reach the MERLIN hub. Check that the backend is running, then try again." : (e as Error).message); return null; }
  }, [id]);
  useEffect(() => { void load(); }, [load, news]);

  const here = !!entry || !!lost;
  useEffect(() => {
    if (!here) { onWait(true); return () => onWait(false); }
    const d = dialog.current!;
    if (!d.open) d.showModal();
    document.body.dataset.reading = "1";
    return () => { delete document.body.dataset.reading; if (d.open) d.close(); };
  }, [here, onWait]);
  const close = useCallback(() => setClosing(true), []);
  useEffect(() => {
    if (!closing) return;
    const t = setTimeout(() => { dialog.current?.close(); onClose(); }, still ? 0 : CLOSE_MS);
    return () => clearTimeout(t);
  }, [closing, still, onClose]);

  // The audit runs in the backend. Ask until it is no longer in flight, then read the entry again.
  useEffect(() => {
    if (run.state !== "running") return;
    let gone = false, timer: ReturnType<typeof setTimeout>;
    const ask = async () => {
      try {
        const s = await (await fetch(`${API_URL}/api/audit/status`)).json();
        if (gone) return;
        if (!s.audits_in_flight.includes(id)) {
          const e = await load();
          if (gone) return;
          setRun(e && !verdictOf(e.audit_status).audited ? { state: "failed", why: e.executive_summary || "The audit was put off." } : { state: "idle" });
          onChanged();
          return;
        }
      } catch { /* the hub may be restarting; ask again */ }
      if (!gone) timer = setTimeout(ask, 1500);
    };
    timer = setTimeout(ask, 1200);
    return () => { gone = true; clearTimeout(timer); };
  }, [run.state, id, load, onChanged]);

  const audit = async () => {
    setSaid("");
    try {
      const r = await fetch(`${API_URL}/api/submissions/${id}/audit`, { method: "POST" });
      setRun(r.ok || r.status === 409 ? { state: "running" } : { state: "failed", why: `The audit didn’t start (error ${r.status}).` });
    } catch { setRun({ state: "failed", why: "The audit didn’t start: can’t reach the MERLIN hub." }); }
  };
  const archive = async () => {
    if (!entry || (!entry.archived && !window.confirm(`Archive "${entry.title}"? You can restore it from the archive view.`))) return;
    if (await mark({ archived: !entry.archived }, entry.archived ? "Restored." : "Archived.")) { onBurn(entry.archived ? "back" : "away"); close(); }
  };
  const mark = async (body: Partial<Pick<Entry, "archived" | "is_test" | "is_baseline">>, done: string) => {
    try {
      const r = await fetch(`${API_URL}/api/submissions/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (!r.ok) throw new Error();
      setSaid(done); if (!("archived" in body)) await load(); onChanged();
      return true;
    } catch { setSaid("That change wasn’t saved. Try again."); return false; }
  };

  const verdict = verdictOf(entry?.audit_status ?? ""), chartJson = JSON.stringify(entry?.plotly_chart ?? null);
  const figure = useMemo(() => (verdict.audited ? readFigure(JSON.parse(chartJson)) : null), [chartJson, verdict.audited]);
  const stats = useMemo(() => (entry ? statsOf(entry, figure?.drawn ?? []) : []), [entry, figure]);
  const running = run.state === "running", canAudit = !!entry && !entry.archived && (!verdict.audited || verdict.tone === "amber");
  const when = entry?.created_at ? new Date(entry.created_at).toLocaleString(undefined, { dateStyle: "long", timeStyle: "short" }) : "";
  const auditButton = canAudit && <button type="button" className={css.audit} onClick={audit} disabled={running}>{running ? "Auditing…" : "Run audit"}</button>;

  return (
    <dialog
      ref={dialog}
      className={css.view}
      data-closing={closing}
      aria-labelledby="results-title"
      onCancel={(e) => { e.preventDefault(); close(); }}
      onKeyDown={(e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); } }}
      onClick={(e) => e.target === e.currentTarget && close()}
    >
      <div className={css.scroll}>
        <i className={css.chain} data-side="left" aria-hidden /><i className={css.chain} data-side="right" aria-hidden /><i className={css.tray} aria-hidden><b /><b /><b /></i>
        <article className={css.sheet} data-tone={verdict.tone} aria-busy={!entry && !lost}>
          <button type="button" className={css.close} onClick={close} aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden><path d="M5 5 L19 19 M19 5 L5 19" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" /></svg></button>
          {!entry ? (
            <div className={css.lost}>
              <h2 id="results-title">{lost ? "This entry didn’t open" : "Opening the entry…"}</h2>
              {lost && <><p>{lost}</p><button type="button" className={css.audit} onClick={() => void load()}>Try again</button></>}
            </div>
          ) : (
            <>
              <header className={css.head}>
                <Seal tone={verdict.tone} />
                <div>
                  <p className={css.verdict}>{verdict.say}</p>
                  <h2 id="results-title">{verdict.audited ? findingOf(entry) : headlineOf(entry.title)}</h2>
                  <p className={css.from}>{verdict.audited && <>{entry.title}<br /></>}From {nameIn(agents, entry.source_agent)}, {when}{entry.is_baseline && ". Current baseline"}{entry.is_test && ". Test entry"}{entry.archived && ". Archived"}</p>
                </div>
              </header>
              {entry.source_notice && <p className={css.warning}><strong>Unverified source.</strong> {entry.source_notice}</p>}
              {entry.triage_warning && <p className={css.warning}>{entry.triage_warning}</p>}

              {verdict.audited ? (
                <div className={css.body} data-chart={!!figure || stats.length > 0}>
                  <Figures stats={stats} still={still} note={verdict.tone === "amber" ? `Reported by ${nameIn(agents, entry.source_agent)}, not checked` : undefined} />
                  {figure ? <figure className={css.figure}><figcaption>{figure.title}</figcaption><Chart figure={figure} still={still} className={css.chart} /></figure>
                    : <div className={css.summary}><p>{entry.executive_summary}</p><p className={css.none}>The auditor didn’t draw a chart for this entry.</p></div>}
                </div>
              ) : (
                <div className={css.body} data-chart={stats.length > 0}>
                  <Figures stats={stats} still={still} note={`Reported by ${nameIn(agents, entry.source_agent)}, not checked`} />
                  <div className={css.summary}><p>{entry.summary || "No summary came with this entry."}</p></div>
                </div>
              )}

              {!verdict.audited && canAudit && <div className={css.ask}>{auditButton}<p>{running ? "Merlin is checking the numbers. This can take a minute." : "Sends this one entry to your audit model."}</p></div>}
              {run.state === "failed" && <p className={css.trouble} role="alert">{run.why}</p>}

              {verdict.audited && entry.next_steps.length > 0 && (
                <section className={css.steps}><h3>Next steps</h3><ol>{entry.next_steps.slice(0, 3).map((s) => <li key={s} title={s}>{s}</li>)}</ol></section>
              )}

              <details className={css.more}>
                <summary>Full counsel</summary>
                <div>
                  {verdict.audited && <><h4>The auditor’s summary</h4><p>{entry.executive_summary || "None given."}</p></>}
                  {entry.discrepancies.length > 0 && <><h4>Discrepancies</h4><ul>{entry.discrepancies.map((d) => <li key={d}>{d}</li>)}</ul></>}
                  {verdict.audited && entry.next_steps.length > 0 && <><h4>All next steps</h4><ul>{entry.next_steps.map((d) => <li key={d}>{d}</li>)}</ul></>}
                  {entry.metrics.length > 0 && <><h4>All figures</h4><table><tbody>{entry.metrics.map((m, i) => <tr key={i}><th scope="row">{m.label}</th><td>{typeof m.value === "number" ? pretty(m.value) : String(m.value)} {m.unit}</td></tr>)}</tbody></table></>}
                  {verdict.audited && <><h4>What was submitted</h4><p>{entry.summary || "No summary came with this entry."}</p></>}
                  {verdict.audited && entry.python_verification_output && <><h4>Python check</h4><pre>{entry.python_verification_output}</pre></>}
                  {entry.files.length > 0 && <><h4>Files</h4><p>{entry.files.join(", ")}</p></>}
                  <h4>Entry number</h4><p>{entry.id}</p>
                </div>
              </details>
              {entry.trends.length > 0 && <details className={css.more}><summary>Trends</summary><div><ul>{entry.trends.map((d) => <li key={d}>{d}</li>)}</ul></div></details>}

              <footer className={css.actions}>
                {verdict.audited && auditButton}
                <button type="button" onClick={() => mark({ is_baseline: !entry.is_baseline }, entry.is_baseline ? "Baseline cleared." : "This is now the baseline.")}>{entry.is_baseline ? "Clear baseline" : "Set as baseline"}</button>
                <button type="button" onClick={() => mark({ is_test: !entry.is_test }, entry.is_test ? "Test tag removed." : "Tagged as a test.")}>{entry.is_test ? "Remove test tag" : "Tag as test"}</button>
                <button type="button" onClick={archive}>{entry.archived ? "Restore" : "Archive"}</button>
                <span role="status">{said}</span>
              </footer>
            </>
          )}
        </article>
      </div>
    </dialog>
  );
}

const EXAMPLE = readFigure({ data: [{ type: "bar", x: ["a", "b", "c"], y: [1, 2, 3], text: ["1", "2", "3"] }, { type: "scatter", mode: "lines+markers", x: ["a", "b", "c"], y: [2, 1, 3] }], layout: { title: "Example" } });
/** Drawn once, too faint to see, while the hall is loading. The browser prepares its own drawing programs the first time it meets each kind of element, which would otherwise hold up the first board for a third of a second. */
export function Rehearsal() {
  return (
    <div className={css.rehearsal} aria-hidden inert>
      <div className={css.scroll}>
        <i className={css.chain} data-side="left" /><i className={css.tray}><b /><b /><b /></i>
        <article className={css.sheet} data-tone="red">
          <header className={css.head}><Seal tone="red" /><div><p className={css.verdict}>Example</p><h2>Example</h2><p className={css.from}>Example</p></div></header>
          <p className={css.warning}><strong>Example.</strong> Example</p>
          <div className={css.body} data-chart>
            <Figures stats={[{ label: "Example", value: 1234.5, unit: "m" }, { label: "Example 2", word: "Missing" }] as Stat[]} still={false} />
            {EXAMPLE && <figure className={css.figure}><figcaption>Example</figcaption><Chart figure={EXAMPLE} still={false} className={css.chart} /></figure>}
          </div>
          <section className={css.steps}><h3>Example</h3><ol><li>Example</li></ol></section>
          <footer className={css.actions}><button type="button" className={css.audit}>Example</button><button type="button">Example</button></footer>
        </article>
      </div>
    </div>
  );
}
