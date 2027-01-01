"use client";

import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { nameIn, type AgentInfo } from "../agents";
import { askOpinion, auditInfo, dollars, moneyLine, startAudit, type AuditInfo, type AuditWish } from "../audit";
import { appOf, copy, useReply } from "../reply";
import { auditedBy } from "../status";
import { topicName, type Topic } from "../topics";
import { BOARDS, boardFor, onGreat, slateOn, waits, type BoardId } from "./slates";
import { AskLine, BriefPage, useBriefing } from "./Briefing";
import Chart from "./Chart";
import { ASK_EXPORT, setExport } from "../guard";
import { ago, ASKED, canAsk, canAudit, isHeavy, RATINGS, sizeOf, stepsOf, toneOf, type Asked, type Entry, type Rating, type Series, type StoredFile, type WorkedOut } from "./entry";
import { chartOf, pretty } from "./figure";
import { Badge } from "./OrbView";
import { sketchFigure, sketchSeries } from "./sketch";
import { inOrder } from "./useNodes";
import { speak, stop, useVoice } from "./voice";
import css from "./board.module.css";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
/** Which board is being read, and what on it: one entry, the morning brief, or the list of everything that belongs there. */
export interface Open { board: BoardId; entry: string | null; listed?: boolean; brief?: boolean }
const NOT = "not provided";
const amount = (v: number | null | undefined, unit = "") => (v == null || !Number.isFinite(v) ? NOT : `${v !== 0 && (Math.abs(v) < 1e-4 || Math.abs(v) >= 1e9) ? v.toExponential(2) : pretty(v)}${unit === "%" || unit === "°" ? unit : unit && ` ${unit}`}`);
const percent = (v: number | null | undefined) => (v == null ? NOT : `${pretty(Number(v.toPrecision(3)))}%`);
const sentence = (s: string) => s.trim().replace(/^./, (c) => c.toUpperCase()).replace(/([^.!?])$/, "$1.");

/* ---------- a page that turns instead of scrolling ---------- */
function Leaves({ children, single, foot }: { children: React.ReactNode; single: boolean; foot: React.ReactNode }) {
  const box = useRef<HTMLDivElement>(null), flow = useRef<HTMLDivElement>(null), [n, setN] = useState(1), [at, setAt] = useState(0), wheel = useRef(0);
  useLayoutEffect(() => {
    // Half a page is a page too: rounded down, what stood on it could not be reached.
    const read = () => { const f = flow.current, b = box.current; if (!f || !b) return; const gap = parseFloat(getComputedStyle(f).columnGap) || 0; setN(Math.max(1, Math.ceil((f.scrollWidth + gap) / (b.clientWidth + gap) - 0.1))); };
    read(); void document.fonts.ready.then(read);
    const o = new ResizeObserver(read); o.observe(box.current!); for (const c of flow.current!.children) o.observe(c);
    return () => o.disconnect();
  }, [children, single]);
  const here = Math.min(at, n - 1), turn = useCallback((by: number) => setAt((a) => Math.max(0, Math.min(n - 1, Math.min(a, n - 1) + by))), [n]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => { const by = e.key === "ArrowRight" || e.key === "PageDown" ? 1 : e.key === "ArrowLeft" || e.key === "PageUp" ? -1 : 0; if (by) { e.preventDefault(); turn(by); } };
    window.addEventListener("keydown", key); return () => window.removeEventListener("keydown", key);
  }, [turn]);
  return (
    <>
      <div ref={box} className={css.box} onWheel={(e) => { if (e.timeStamp - wheel.current > 420 && Math.abs(e.deltaY) > 8) { wheel.current = e.timeStamp; turn(Math.sign(e.deltaY)); } }}>
        <div ref={flow} className={css.flow} data-single={single} style={{ transform: `translateX(calc(${-here} * (100% + var(--gap))))` }}>{children}</div>
      </div>
      <footer className={css.foot}>
        {foot}
        {n > 1 && <nav aria-label="Pages"><button type="button" onClick={() => turn(-1)} disabled={!here} aria-label="Page before"><Arrow back /></button><span aria-live="polite">Page {here + 1} of {n}</span><button type="button" onClick={() => turn(1)} disabled={here === n - 1} aria-label="Next page"><Arrow /></button></nav>}
      </footer>
    </>
  );
}
const Arrow = ({ back }: { back?: boolean }) => <svg viewBox="0 0 24 24" aria-hidden><path d={back ? "M15 4 L7 12 L15 20" : "M9 4 L17 12 L9 20"} /></svg>;

/* ---------- the parts an entry can have ---------- */
/** Series that share both axes are drawn together, three at most. */
function groupsOf(series: Series[], fits: WorkedOut["fits"] = []) {
  const all = new Map<string, { s: Series; fit: { slope: number; start: number; r2: number } | null }[]>();
  series.forEach((s, i) => { if (s.x.length < 2) return; const k = [s.x_label, s.x_unit, s.y_label, s.y_unit].join("|"); all.set(k, [...(all.get(k) ?? []), { s, fit: fits?.[i] ?? null }]); });
  return [...all.values()].flatMap((g) => Array.from({ length: Math.ceil(g.length / 3) }, (_, i) => g.slice(i * 3, i * 3 + 3)));
}
function Trends({ entry, still }: { entry: Entry; still: boolean }) {
  const groups = useMemo(() => groupsOf(entry.details?.series ?? [], entry.worked_out?.fits), [entry.details, entry.worked_out]);
  return groups.map((g, i) => (
    <section key={i} className={css.whole}>
      <h3>{g.length === 1 ? g[0].s.name : "Trends"}</h3>
      <Chart className={css.chart} still={still} label={g.map(({ s }) => `${s.name}: ${s.x.map((x, k) => `${pretty(x)} ${s.x_unit ?? ""} ${pretty(s.y[k])} ${s.y_unit ?? ""}`).join(", ")}`).join(". ")} draw={(pen, box, ink, size) => sketchSeries(pen, g, box, ink, size)} />
      {g.map(({ s, fit }) => <p key={s.name} className={css.note}>{g.length > 1 && `${s.name}: `}{s.kind ? `${s.kind}, ` : ""}{fit ? `best straight line y = ${pretty(Number(fit.slope.toPrecision(4)))}x ${fit.start < 0 ? "−" : "+"} ${pretty(Math.abs(Number(fit.start.toPrecision(4))))}, R² ${pretty(Number(fit.r2.toFixed(3)))}` : "too few points for a line"}</p>)}
    </section>
  ));
}
function Calculations({ entry }: { entry: Entry }) {
  const all = entry.details?.equations ?? [];
  if (!all.length) return null;
  return <section><h3>Calculations</h3>{all.map((q, i) => {
    const w = entry.worked_out?.equations?.[i], given = Object.entries(q.inputs ?? {});
    return <div key={i} className={css.sum}><p className={css.formula}>{q.formula}</p>{given.length > 0 && <p>{given.map(([k, v]) => `${k} = ${amount(v, q.units?.[k])}`).join(", ")}</p>}
      <p><b>{w?.value == null ? "Not worked out: the formula can’t be read" : `= ${amount(w.value, q.unit)}`}</b>{w?.agrees === true && ", same as the sender’s result"}{w?.agrees === false && <strong> The sender wrote {amount(q.result, q.unit)}.</strong>}{w?.value == null && q.result != null && `. The sender wrote ${amount(q.result, q.unit)}`}</p></div>;
  })}</section>;
}
function Simulation({ entry }: { entry: Entry }) {
  const c = entry.details?.cfd, w = entry.worked_out?.cfd;
  if (!c) return null;
  const meshes = [...(c.meshes ?? [])].sort((a, b) => a.cells - b.cells), rest = Object.entries(c.residuals ?? {});
  const rows: [string, React.ReactNode][] = [
    ["Solver", c.solver || NOT], ["Setup", c.setup || NOT],
    [c.quantity ? `${c.quantity}, finest mesh` : "Result, finest mesh", amount(w?.finest, c.unit)],
    ["Change from the mesh before", percent(w?.mesh_change_percent)],
    ["Residuals", rest.length ? rest.map(([k, v]) => `${k} ${v.toExponential(1)}`).join(", ") : NOT],
    ["y+", amount(c.y_plus)], ["Mass in and out differ by", percent(w?.mass_imbalance_percent)],
    ["Hand calculation", c.hand_calculation == null ? NOT : `${amount(c.hand_calculation, c.unit)}, ${percent(w?.from_hand_percent)} apart`],
    ["Real test", c.test_value == null ? NOT : `${amount(c.test_value, c.unit)}, ${percent(w?.from_test_percent)} apart${c.test_source ? ` (${c.test_source})` : ""}`],
  ];
  return (
    <>
      <section><h3>Simulation<em data-tone={w?.validated ? "green" : "amber"}>{w?.validated ? "compared with a test" : "unvalidated"}</em></h3><dl className={css.rows}>{rows.map(([k, v]) => <div key={k} data-gap={v === NOT}><dt>{k}</dt><dd>{v}</dd></div>)}</dl></section>
      {meshes.length > 0 && <section className={css.whole}><h3>Meshes</h3><table><thead><tr><th>Mesh</th><th>Cells</th><th>{c.quantity || "Result"}{c.unit && ` (${c.unit})`}</th></tr></thead><tbody>{meshes.map((m, i) => <tr key={i}><td>{m.name || i + 1}</td><td>{m.cells.toLocaleString("en-US")}</td><td>{amount(m.value)}</td></tr>)}</tbody></table></section>}
    </>
  );
}

/** Folded away until it is wanted: the original text and everything else that is not needed to act. */
const Fold = ({ name, open, children }: { name: string; open?: boolean; children: React.ReactNode }) => <details className={css.fold} open={open}><summary>{name}</summary><div>{children}</div></details>;
/** Text whose web addresses can be clicked. Only http and https: the words come from somebody else. */
export const Linked = ({ text }: { text: string }) => <>{text.split(/(https?:\/\/[^\s<>"]*[^\s<>".,;:!?)\]}*'])/).map((s, i) => (i % 2 ? <a key={i} href={s} target="_blank" rel="noopener noreferrer">{s}</a> : s))}</>;
const count = (n: number, one: string, many: string) => `${n === 1 ? "one" : n} ${n === 1 ? one : many}`;

/** What the audits cost this month and how many are left today. Read again whenever `after` changes. */
function AuditMoney({ after }: { after: unknown }) {
  const [info, setInfo] = useState<AuditInfo | null>(null);
  useEffect(() => { let gone = false; void auditInfo().then((i) => { if (!gone) setInfo(i); }); return () => { gone = true; }; }, [after]);
  return info && <small className={css.money} data-stopped={info.paid.stopped}>{moneyLine(info)}</small>;
}

/** Export control: the question about an entry that mentions it, and the switch for this entry. The one for a whole topic is in Settings (Kept.tsx), where it isn't pressed by mistake. */
function ExportPart({ entry, topic, question, onDone }: { entry: Entry; topic: string; question?: boolean; onDone: () => void }) {
  const [wrong, setWrong] = useState(""), state = entry.export_state;
  const go = async (what: Promise<unknown>) => { try { await what; setWrong(""); onDone(); } catch (e) { setWrong((e as Error).message); } };
  if (question) return state === "held" ? <div className={css.audit}><button type="button" className={css.main} onClick={() => go(setExport(entry.id, "cleared"))}>{ASK_EXPORT.no}</button><button type="button" onClick={() => go(setExport(entry.id, "controlled"))}>{ASK_EXPORT.yes}</button>{wrong && <p role="alert">{wrong}</p>}</div> : null;
  return (
    <div className={css.export}>
      <label><input type="checkbox" role="switch" checked={state === "controlled"} disabled={!!entry.export_topic} onChange={(e) => go(setExport(entry.id, e.target.checked ? "controlled" : "cleared"))} />Export controlled</label>
      <small>{entry.export_topic ? `All of ${topic} is switched on in Settings.` : state === "controlled" ? "It stays on this PC. No cloud model sees it." : "When on, it stays on this PC and no cloud model sees it."}</small>
      {wrong && <p role="alert">{wrong}</p>}
    </div>
  );
}

/** What another of the owner's own plans thinks of it. Asked only when its button is pressed; the audit stays as it is. */
function Opinions({ entry, onDone }: { entry: Entry; onDone: () => void }) {
  const [asking, setAsking] = useState<Asked | null>(null), [wrong, setWrong] = useState(""), who = canAsk(entry), had = entry.opinions ?? [];
  if (!who.length && !had.length) return null;
  const go = async (by: Asked) => { setAsking(by); setWrong(""); const no = await askOpinion(entry.id, by); setAsking(null); if (no) setWrong(no); else onDone(); };
  return (
    <section>
      <h3>Second opinion</h3>
      <div className={css.audit}>{who.map((by) => <button key={by} type="button" disabled={!!asking} onClick={() => void go(by)}>{asking === by ? `Asking ${ASKED[by]}…` : `Ask ${ASKED[by]}`}</button>)}</div>
      {wrong && <p role="alert">{wrong}</p>}
      {had.map((o, i) => <details key={o.by} className={css.fold} open={i === 0}><summary>{ASKED[o.by]}</summary><div>{o.text.split(/\n+/).map((p, n) => <p key={n}>{p}</p>)}<p className={css.note}>{o.model}, {Math.round(o.seconds)} s, {when(o.at)}</p></div></details>)}
    </section>
  );
}

/** Every file of the entry, each with its download. Many of them, as a ZIP brings, fold away. */
function Files({ entry }: { entry: Entry }) {
  const all = entry.stored ?? [], unseen = new Set(entry.large_files?.map((f) => f.name));
  if (!all.length) return null;
  const rows = (some: StoredFile[]) => <ul className={css.large}>{some.map((f) => <li key={f.id}><span>{f.name}<small>{sizeOf(f.size_bytes)}{unseen.has(f.name) && ", not audited"}{!f.here && ", not on this computer"}</small></span>{f.here && <a className={css.main} href={`${API_URL}/api/files/${f.id}/file`} aria-label={`Download ${f.name}, ${sizeOf(f.size_bytes)}`}>Download</a>}</li>)}</ul>;
  return <section className={css.whole}><h3>Files</h3>{rows(all.slice(0, 6))}{all.length > 6 && <Fold name={`${all.length - 6} more`}>{rows(all.slice(6))}</Fold>}</section>;
}

/** Files the entry names and doesn't have (backend/missing.py). It goes away by itself when they arrive. */
function Lacks({ entry }: { entry: Entry }) {
  const all = entry.files_missing ?? [];
  if (!all.length) return null;
  return <div className={css.lacks}><p><strong>Files missing</strong></p><ul className={css.files}>{all.slice(0, 5).map((f) => <li key={f}>{f}</li>)}</ul>{all.length > 5 && <Fold name={`${all.length - 5} more`}><ul className={css.files}>{all.slice(5).map((f) => <li key={f}>{f}</li>)}</ul></Fold>}<p className={css.note}>The entry mentions {all.length === 1 ? "it" : "them"}, but {all.length === 1 ? "it was" : "they were"} never attached. You can drag {all.length === 1 ? "it" : "them"} onto this page.</p></div>;
}

/** One entry in the order it is needed: what it is, what the owner must do, its numbers. The words it came with are folded away underneath. */
function EntryPage({ entry, who, topic, still, onAudit, onDone, auditing, trouble, reply }: { entry: Entry; who: string; topic: string; onDone: () => void; still: boolean; onAudit: ((wish?: AuditWish) => void) | null; auditing: boolean; trouble: string; reply: React.ReactNode }) {
  const v = toneOf(entry), steps = stepsOf(entry), figure = useMemo(() => chartOf(entry), [entry]), nums = entry.metrics.filter((m) => m.label), big = nums.length <= 6 ? nums : [], sure = entry.details?.confidence, open = entry.unconfirmed ?? [], ask = entry.audit_ask_usd ?? 0, neon = entry.audit_route === "drone", cfd = entry.details?.cfd, wrong = entry.discrepancies.length, mine = waits(entry);
  return (
    <>
      <section data-lead><h3>In short</h3><p className={css.short}>{entry.preview || sentence(entry.short_title || entry.title)}</p><Lacks entry={entry} /></section>
      <section className={css.todo} data-waits={mine}>
        <h3>What you need to do</h3>
        {mine ? <p className={css.short}>{entry.asks ? sentence(entry.asks) : entry.rated_by === "you" ? "You marked this as needing you." : "The audit found something wrong. Look at it below."}</p> : <p className={css.short}>Nothing.</p>}
        {entry.why && entry.rated_by !== "you" && <p className={css.note}>{mine && "Why: "}{entry.why}</p>}
        <ExportPart entry={entry} topic={topic} question onDone={onDone} />
      </section>
      {reply}
      <section>
        <h3>Can you trust it?</h3>
        <p>{!v.audited ? `Not checked yet, so these are ${who}’s own words and numbers.` : wrong ? `The audit made ${count(wrong, "remark", "remarks")}.` : entry.audit_light ? "Only a light check so far. It found nothing wrong, but it is no proof." : v.tone === "amber" ? "The audit found nothing wrong, but could not confirm everything." : "The audit recalculated its numbers and confirmed it."}{cfd && !entry.worked_out?.cfd?.validated && " The simulation has no real test to compare with."}</p>
        {entry.source_notice && <p><strong>Unverified source.</strong> {entry.source_notice}</p>}{entry.triage_warning && <p>{entry.triage_warning}</p>}
        {auditedBy(entry).map((line) => <p key={line} className={css.note}>{line}</p>)}
        {open.length > 0 && <><p><strong>Not confirmed:</strong></p><ul>{open.slice(0, 6).map((o, i) => <li key={i}>{sentence(o)}</li>)}</ul>{open.length > 6 && <p className={css.note}>And {open.length - 6} more.</p>}</>}
        {entry.audit_route === "private" && !v.audited && <p className={css.note}>This is about your own finances, so it never goes to Gemini.</p>}
        {onAudit && ask > 0 && !auditing && <p role="alert"><strong>This audit could cost up to {dollars(ask)}.</strong> <button type="button" className={css.main} onClick={() => onAudit({ neon: entry.audit_ask_neon, approve_usd: ask })}>Run it anyway</button></p>}
        {onAudit && <div className={css.audit}><button type="button" className={css.main} onClick={() => onAudit()} disabled={auditing}>{auditing ? "Auditing…" : "Run audit"}</button>{neon && !auditing && <button type="button" onClick={() => onAudit({ neon: true })}>Audit with Neon</button>}<AuditMoney after={auditing} /></div>}
        {trouble && <p role="alert"><strong>{trouble}</strong></p>}
        <ExportPart entry={entry} topic={topic} onDone={onDone} />
      </section>
      <Opinions entry={entry} onDone={onDone} />
      {big.length > 0 && <section><h3>Figures</h3><dl className={css.figures}>{big.map((m, i) => <div key={i}><dd>{m.value == null || typeof m.value === "number" ? amount(m.value, m.unit) : `${m.value} ${m.unit ?? ""}`}</dd><dt>{m.label}</dt></div>)}</dl></section>}
      {figure && <section className={css.whole}><h3>{figure.title || "Chart"}</h3><Chart className={css.chart} still={still} label={figure.describe} draw={(pen, box, ink, size) => sketchFigure(pen, figure.panels, box, ink, size)} /></section>}
      <Files entry={entry} />
      <Simulation entry={entry} /><Trends entry={entry} still={still} /><Calculations entry={entry} />
      {!big.length && nums.length > 0 && <section><h3>Figures</h3><dl className={css.rows}>{nums.map((m, i) => <div key={i}><dt>{m.label}</dt><dd>{m.value == null || typeof m.value === "number" ? amount(m.value, m.unit) : `${m.value} ${m.unit ?? ""}`}</dd></div>)}</dl></section>}
      {wrong > 0 && <Fold name={`What the audit remarked (${wrong})`}><ul className={css.wrong}>{entry.discrepancies.map((d, i) => { const q = entry.doubts?.[i]; return <li key={i} data-tone={q?.intentional ? "amber" : "red"}><Badge tone={q?.intentional ? "amber" : "red"} /><div><p>{sentence(d)}</p>{q?.assumption && <p className={css.note}>This assumes: {sentence(q.assumption)}</p>}{q?.intentional && <p className={css.note}>It could be meant this way. Check this.</p>}</div></li>; })}</ul></Fold>}
      {v.audited && entry.executive_summary && <Fold name="The auditor’s summary"><p>{entry.executive_summary}</p><p className={css.note}>{entry.python_verification_output ? "It recalculated the numbers." : "It read the entry but ran no calculation."}</p></Fold>}
      {steps.length > 0 && <Fold name={`Next steps it suggests (${steps.length})`}><ol>{steps.map((s, i) => <li key={i}>{sentence(s)}</li>)}</ol></Fold>}
      {(sure || entry.details?.assumptions?.length) && <Fold name={`How sure ${who} is`}>{sure && <p>{who} gives it {sure} confidence.</p>}{entry.details?.assumptions?.length ? <><p>It assumes:</p><ul>{entry.details.assumptions.map((a, i) => <li key={i}>{sentence(a)}</li>)}</ul></> : null}</Fold>}
      <Fold name={`Everything ${who} wrote`} open={entry.source_agent === "GROK"}>{(entry.summary || "No text came with it.").split(/\n+/).map((p, i) => <p key={i}><Linked text={p} /></p>)}</Fold>
      {entry.trends.length > 0 && <Fold name="Compared with earlier entries"><ul>{entry.trends.map((t, i) => <li key={i}>{sentence(t)}</li>)}</ul></Fold>}
      {entry.files.length > 0 && !entry.stored?.length && <Fold name={`Files (${entry.files.length})`}><ul className={css.files}>{entry.files.map((f) => <li key={f}>{f}</li>)}</ul></Fold>}
    </>
  );
}

/* ---------- writing back ---------- */
type Mail = ReturnType<typeof useReply>;
const when = (at: string) => new Date(at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
/** Where the reply stands, and what was sent. Nothing at all while nobody has written one. */
function ReplyPart({ entry, who, app, mail }: { entry: Entry; who: string; app: string; mail: Mail }) {
  const r = entry.reply;
  if (!mail.state) return null;
  return (
    <section className={css.mail}>
      <h3>Your reply<em data-tone={mail.state === "Picked up" ? "green" : mail.state === "Approved" ? "blue" : "amber"}>{mail.state}</em></h3>
      {mail.draft !== null ? <p>Only you can see this draft. <button type="button" onClick={mail.begin}>Go on writing</button></p>
        : r && <><p>{r.picked_up_at ? `${who} picked it up on ${when(r.picked_up_at)}.` : `Approved ${when(r.approved_at)}. ${who} hasn’t picked it up yet.`}</p>
          <p><a href={app} target="_blank" rel="noopener noreferrer">Open {who}</a><button type="button" onClick={async () => mail.setSaid((await copy(r.text)) ? "Copied." : "It couldn’t be copied. Select the text below instead.")}>Copy</button></p></>}
      {mail.said && <p className={css.note} role="status">{mail.said}</p>}
      {r && mail.draft === null && <Fold name="What you wrote">{r.text.split(/\n+/).map((p, i) => <p key={i}>{p}</p>)}</Fold>}
    </section>
  );
}
/** The sheet on which a reply is written. It starts at the owner's own answer. */
function ReplyPage({ who, mail }: { who: string; mail: Mail }) {
  const sheet = useRef<HTMLTextAreaElement>(null);
  useEffect(() => { const t = sheet.current!, at = t.value.indexOf("My answer: "); t.focus(); if (at >= 0) t.setSelectionRange(at + 11, at + 11); }, []);
  return (
    <>
      <div className={css.write}>
        <label htmlFor="reply-sheet">Reply to {who}</label>
        <textarea id="reply-sheet" ref={sheet} value={mail.draft ?? ""} maxLength={8000} onChange={(e) => mail.edit(e.target.value)} />
        <p className={css.note}>Only you can see this until you approve it. Approving also copies it.</p>
      </div>
      <footer className={css.foot}><div className={css.does}>
        <button type="button" className={css.main} onClick={mail.approve} disabled={mail.busy || !mail.draft?.trim()}>{mail.busy ? "Approving…" : "Approve"}</button>
        <button type="button" onClick={mail.cancel} disabled={mail.busy}>Cancel</button><span role="status">{mail.said}</span>
      </div></footer>
    </>
  );
}

/* ---------- a list of what belongs on a board ---------- */
function ListPage({ board, records, agents, onOpen }: { board: BoardId; records: Entry[]; agents: AgentInfo[] | null; onOpen: (id: string) => void }) {
  const parts: [string, Entry[]][] = board === "needs" ? [["", inOrder(records.filter(waits))]] : board === "results" ? [["", records.filter((e) => e.rating === "result" || (!e.rating && e.metrics.length > 0))]] : (() => {
    const mine = records.filter(onGreat), future = (e: Entry) => !!e.details?.series?.some((s) => s.kind === "projected"), sims = mine.filter((e) => e.details?.cfd && !future(e)), next = mine.filter(future);
    return [["Simulations", sims], ["Future designs", next], ["Data and calculations", mine.filter((e) => !sims.includes(e) && !next.includes(e))]] as [string, Entry[]][];
  })();
  const some = parts.filter(([, l]) => l.length);
  if (!some.length) return <p className={css.none}>{board === "needs" ? "Nothing waits for you." : board === "results" ? "No results yet." : "Nothing here yet. Simulations, trends and calculations appear here, and you can move any entry here from its own page."}</p>;
  return some.map(([name, list]) => <section key={name} data-list>{name && <h3>{name}</h3>}<ul className={css.list}>{list.map((e) => { const v = toneOf(e); return <li key={e.id}><button type="button" onClick={() => onOpen(e.id)}><Badge tone={v.tone} /><span><b>{e.short_title || e.title}</b><small>{nameIn(agents, e.source_agent)}, {ago(e.created_at)}, {v.say.toLowerCase()}{!!e.files_missing?.length && ", files missing"}</small>{board === "needs" && e.asks && <small className={css.asks}>{sentence(e.asks)}</small>}</span></button></li>; })}</ul></section>);
}

/** An entry as Merlin reads it: what matters first, then the words it came with. */
export const aloud = (e: Entry) => [e.short_title || e.title, e.preview, waits(e) ? `What you need to do: ${e.asks ? sentence(e.asks) : "look at what the audit found."}` : "You need to do nothing.", `${toneOf(e).say}.`, ...e.discrepancies, e.executive_summary && `The auditor writes: ${e.executive_summary}`, e.summary && `The original reads: ${e.summary}`].filter(Boolean).join("\n");

/** The things one seldom does with an entry, out of the way until they are asked for. */
function More({ children }: { children: React.ReactNode }) {
  const box = useRef<HTMLDetailsElement>(null), shut = () => { if (box.current) box.current.open = false; };
  return (
    <details ref={box} className={css.more} onClick={(e) => (e.target as HTMLElement).tagName === "BUTTON" && shut()} onBlur={(e) => !e.currentTarget.contains(e.relatedTarget) && shut()}
      onKeyDown={(e) => { if (e.key === "Escape" && box.current?.open) { e.preventDefault(); e.stopPropagation(); shut(); (box.current.firstElementChild as HTMLElement).focus(); } }}>
      <summary>More</summary><div>{children}</div>
    </details>
  );
}

/** What is written on the board being read. It lies exactly on the slate, which the viewer stands straight in front of. */
export default function BoardView({ open, there, records, all, agents, topics, still, onOpen, onClose, onRate, onChanged, onAway }: {
  open: Open; there: boolean; records: Entry[]; all: Entry[] | null; agents: AgentInfo[] | null; topics: Topic[]; still: boolean;
  onOpen: (o: Open) => void; onClose: () => void; onRate: (id: string, r: Rating) => void; onChanged: () => void; onAway: (e: Entry, how: "archive" | "trash") => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null), [size, setSize] = useState<[number, number]>([0, 0]), [run, setRun] = useState<{ id: string; why: string } | null>(null), [said, setSaid] = useState("");
  const { speaking, trouble } = useVoice();
  useEffect(() => () => stop(), [open.entry]);
  const entry = open.entry ? all?.find((e) => e.id === open.entry) ?? null : null, id = open.entry, brief = !!open.brief && !id, news = useBriefing(!!open.brief);
  useEffect(() => { const fit = () => setSize(slateOn(open.board, window.innerWidth, window.innerHeight)); fit(); window.addEventListener("resize", fit); return () => window.removeEventListener("resize", fit); }, [open.board]);
  useEffect(() => { const d = dialog.current!; if (there && !d.open) { d.showModal(); (d.firstElementChild as HTMLElement).focus({ preventScroll: true }); } else if (!there && d.open) d.close(); }, [there]);
  useEffect(() => { if (!there) return; document.body.dataset.reading = "1"; return () => { delete document.body.dataset.reading; }; }, [there]);
  useEffect(() => setSaid(""), [id]);
  const sender = entry ? nameIn(agents, entry.source_agent) : "", app = entry ? appOf(agents, entry.source_agent) : null, mail = useReply(entry, sender, onChanged), { writing, leave } = mail;
  const up = useCallback(() => { if (writing) leave(); else if (open.entry && open.listed) onOpen({ board: open.board, entry: null, brief: open.brief }); else onClose(); }, [open, onOpen, onClose, writing, leave]);

  // The audit runs in the backend. Ask until it is no longer in flight, then read the entries again.
  const running = !!run && !run.why && run.id === id;
  useEffect(() => {
    if (!run || run.why) return;
    let gone = false, timer: ReturnType<typeof setTimeout>;
    const ask = async () => {
      try {
        if (!(await (await fetch(`${API_URL}/api/audit/running`)).json()).audits_in_flight.includes(run.id)) {
          const e = (await (await fetch(`${API_URL}/api/submissions/${run.id}`)).json()) as Entry;
          if (gone) return;
          setRun(e.audit_ask_usd || (toneOf(e).audited && !e.audit_note) ? null : { id: run.id, why: e.audit_note || e.executive_summary || "The audit was put off." }); onChanged(); return;
        }
      } catch { /* the hub may be restarting; ask again */ }
      if (!gone) timer = setTimeout(ask, 1500);
    };
    timer = setTimeout(ask, 1200);
    return () => { gone = true; clearTimeout(timer); };
  }, [run, onChanged]);
  const audit = async (wish?: AuditWish) => {
    const { started, say } = await startAudit(id!, wish);
    setRun({ id: id!, why: started ? "" : say }); if (started) setSaid(say);
  };
  const mark = async (body: Partial<Pick<Entry, "is_baseline" | "on_board">>, done: string) => {
    try { const r = await fetch(`${API_URL}/api/submissions/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }); if (!r.ok) throw new Error(); setSaid(done); onChanged(); return true; }
    catch { setSaid("That wasn’t saved. Try again."); return false; }
  };
  const move = async () => { const to = !entry!.on_board; if (await mark({ on_board: to }, "")) { if (to) onOpen({ ...open, board: "great" }); else onClose(); } };

  const v = entry && toneOf(entry), who = sender, at = BOARDS.find((b) => b.id === open.board)!, title = entry ? entry.short_title || entry.title : brief ? "Morning brief" : at.label;
  const short = !!entry && open.board !== "great" && !isHeavy(entry) && entry.metrics.length < 3;
  const heavyHere = !!entry && !entry.on_board && boardFor(entry) === "great"; // it belongs here by itself, so there is nothing to move back
  return (
    <dialog ref={dialog} className={css.view} aria-labelledby="board-title" onCancel={(e) => { e.preventDefault(); up(); }} onKeyDown={(e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); up(); } }} onClick={(e) => e.target === e.currentTarget && onClose()}>
      <article tabIndex={-1} className={css.slate} data-board={open.board} style={{ width: size[0], height: size[1], "--s": `${size[1] / 860}px` } as React.CSSProperties}>
        <header className={css.head}>
          {v && <Badge tone={v.tone} />}
          <div><h2 id="board-title">{title}</h2>
            {entry && v && <p>{v.say}. From {who}, {new Date(entry.created_at ?? 0).toLocaleString(undefined, { dateStyle: "long", timeStyle: "short" })}, {topicName(topics, entry.domain)}{entry.is_baseline && ", current baseline"}{entry.is_test && ", test entry"}{mail.state && `, reply: ${mail.state.toLowerCase()}`}{entry.short_title && entry.short_title !== entry.title && <><br />{entry.title}</>}</p>}</div>
          {brief && news.brief && <p>{new Date(news.brief.made * 1000).toLocaleString(undefined, { weekday: "long", hour: "2-digit", minute: "2-digit" })}{news.brief.early && ", so far"}</p>}
          {entry && writing && <button type="button" onClick={leave}>Back to the entry</button>}
          {entry && !writing && <button type="button" aria-pressed={speaking === entry.id} onClick={() => (speaking === entry.id ? stop() : void speak(entry.id, aloud(entry)))}>{speaking === entry.id ? "Stop reading" : "Read aloud"}</button>}
          {entry && open.listed && !writing && <button type="button" onClick={up}>{open.brief ? "Back to the brief" : "Back to the list"}</button>}
          <button type="button" className={css.close} onClick={onClose} aria-label="Close"><svg viewBox="0 0 24 24" aria-hidden><path d="M5 5 L19 19 M19 5 L5 19" /></svg></button>
        </header>
        {entry && writing ? <ReplyPage who={who} mail={mail} /> : <Leaves key={`${open.board}${id}${brief ? news.said?.question : ""}`} single={short} foot={entry ? (
          <div className={css.does}>
            {app && <button type="button" className={css.main} onClick={mail.begin}>{mail.draft !== null ? "Go on with your reply" : "Write reply"}</button>}
            <span role="group" aria-label="Rating">{RATINGS.map((r) => <button key={r.id} type="button" aria-pressed={entry.rating === r.id} onClick={() => onRate(entry.id, r.id)}>{r.name}</button>)}</span>
            <More>{!heavyHere && <button type="button" onClick={move}>{entry.on_board ? "Put back into the orb" : "Move to the Great Board"}</button>}
            <button type="button" onClick={() => mark({ is_baseline: !entry.is_baseline }, entry.is_baseline ? "Baseline cleared." : "This is now the baseline.")}>{entry.is_baseline ? "Clear baseline" : "Set as baseline"}</button>
              <button type="button" onClick={() => onAway(entry, "archive")}>Archive</button></More>
            <button type="button" className={css.burn} onClick={() => onAway(entry, "trash")}>Delete</button><span role="status">{said || trouble}</span>
          </div>) : brief ? <><AskLine onAsk={news.ask} busy={!!news.said?.busy} /><div className={css.does}><button type="button" onClick={() => onOpen({ board: "needs", entry: null })}>What needs you</button></div></>
          : open.board !== "great" ? <div className={css.does}>{open.board === "needs" && <button type="button" onClick={() => onOpen({ board: "needs", entry: null, brief: true })}>Morning brief</button>}<button type="button" onClick={() => onOpen({ board: "great", entry: null })}>Go to the Great Board</button><AuditMoney after={records} /></div> : <div className={css.does}><AuditMoney after={records} /></div>}>
          {entry ? <EntryPage entry={entry} who={who} topic={topicName(topics, entry.domain)} onDone={onChanged} still={still} onAudit={canAudit(entry) ? audit : null} auditing={running} trouble={run?.id === id ? run?.why ?? "" : ""} reply={app ? <ReplyPart entry={entry} who={who} app={app} mail={mail} /> : null} />
            : id ? <p className={css.none}>{all ? "This entry is no longer here." : "Can’t reach the hub, so this entry can’t be shown."}</p>
            : brief ? <BriefPage {...news} onEntry={(e) => onOpen({ board: "needs", entry: e, listed: true, brief: true })} />
            : <ListPage board={open.board} records={records} agents={agents} onOpen={(e) => onOpen({ board: open.board, entry: e, listed: true })} />}
        </Leaves>}
      </article>
    </dialog>
  );
}
