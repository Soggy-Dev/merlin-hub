"use client";

import { useEffect, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Compass,
  FileArchive,
  GitBranch,
  ShieldCheck,
  TrendingUp,
  Upload,
  Users,
} from "lucide-react";
import MerlinChart from "@/components/MerlinChart";
import { useAgents } from "@/components/agents";
import { nextTry } from "@/components/again";
import { auditInfo as readAuditInfo, dollars, moneyLine, startAudit, type AuditInfo, type AuditWish } from "@/components/audit";
import ReplyPanel from "@/components/ReplyPanel";
import type { Reply } from "@/components/reply";
import { sizeOf, type LargeFile } from "@/components/hall/entry";
import { topicName, useTopics } from "@/components/topics";
import { ASK_EXPORT, cardLine, readCard, setExport, setExportTopic, staysHere, switchCard, type Card, type Guarded } from "@/components/guard";
import CouncilStage from "@/components/CouncilStage";
import { auditedBy, statusStyle } from "@/components/status";
import Undo, { type Note } from "@/components/Undo";

const SECRET_KEY = "merlin-ingest-secret"; // kept in this browser only, for uploads
const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const WS_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/ws";

interface Submission extends Guarded {
  id: string;
  created_at?: string;
  source_agent: string;
  domain: string;
  title: string;
  summary: string;
  local_visual_notes?: string;
  triage_warning?: string;
  source_notice?: string;
  audit_status: string;
  audit_model?: string;
  audit_tries?: { model: string; problem: string }[];
  audit_light?: boolean;
  audit_route?: string;
  audit_note?: string;
  audit_ask_usd?: number;
  audit_ask_neon?: boolean;
  audit_cost_usd?: number;
  unconfirmed?: string[];
  executive_summary: string;
  metrics: { label: string; value: number; unit?: string }[];
  discrepancies: string[];
  trends: string[];
  next_steps: string[];
  python_verification_output?: string;
  plotly_chart?: { data: any[]; layout?: Record<string, any> } | null;
  images: { id: string; filename: string; url: string; uploaded_by: string }[];
  files: string[];
  large_files?: LargeFile[];
  archived: boolean;
  is_test: boolean;
  is_baseline: boolean;
  rating: "" | "needs_you" | "result" | "noise";
  short_title: string;
  asks: string;
  why: string;
  rated_by: string;
  reply: Reply | null;
  deleted_at: string | null;
}

type TestView = "hide" | "show" | "only";
type Place = "active" | "archive" | "trash";
const RATING_NAMES = { "": "Not rated yet", needs_you: "Needs you", result: "Result", noise: "Noise" };
const TRASH_DAYS = 30; // as in backend/db.py
const daysLeft = (deleted: string) => Math.max(0, Math.ceil(TRASH_DAYS - (Date.now() - new Date(deleted).getTime()) / 864e5));

export default function MerlinDashboard() {
  const [submissions, setSubmissions] = useState<Submission[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [domainFilter, setDomainFilter] = useState("ALL");
  const topics = useTopics();
  const [liveStatus, setLiveStatus] = useState<string>(
    "M.E.R.L.I.N. is listening for Claude MCP, ChatGPT Action, GitHub & Inbox pushes..."
  );
  const [wsConnected, setWsConnected] = useState(false);
  const [showManualUpload, setShowManualUpload] = useState(false);
  const [place, setPlace] = useState<Place>("active");
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [testView, setTestView] = useState<TestView>("hide");
  const [showHud, setShowHud] = useState(true);
  const [drawerOpen, setDrawerOpen] = useState(false); // the hall is the hero; details open on demand
  const [feedOpen, setFeedOpen] = useState(true);
  const [auditInfo, setAuditInfo] = useState<AuditInfo | null>(null);
  const [card, setCard] = useState<Card | null>(null); // who has the graphics card; null while the hub or the router is away
  // The WebSocket handler is bound once, so it reads the current view from a ref.
  const viewRef = useRef({ place: "active" as Place, testView: "hide" as TestView });

  const [title, setTitle] = useState("");
  const [summary, setSummary] = useState("");
  const agents = useAgents();
  const [agent, setAgent] = useState("USER");
  const [files, setFiles] = useState<File[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [askSecret, setAskSecret] = useState(false);
  const [secret, setSecret] = useState("");
  const [uploadError, setUploadError] = useState("");
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [note, setNote] = useState<Note | null>(null), [forGood, setForGood] = useState<string | null>(null), noted = useRef(0);
  const tell = (text: string, undo?: () => void) => setNote({ key: ++noted.current, text, undo });

  async function refreshSubmissions(selectNewest = false) {
    try {
      const view = viewRef.current;
      const query = `limit=500&archived=${view.place === "archive"}&trashed=${view.place === "trash"}&include_test=${view.place === "trash" || view.testView !== "hide"}&only_test=${view.place !== "trash" && view.testView === "only"}`;
      const res = await fetch(`${API_URL}/api/submissions?${query}`);
      if (!res.ok) return;
      const data: Submission[] = await res.json();
      if (view !== viewRef.current) return; // the view changed while this was loading
      setSubmissions(data);
      if (data.length > 0) setSelectedId((now) => (selectNewest || !now ? data[0].id : now)); // asked here, as the WebSocket handler only knows the first render
    } catch {
      // Backend still starting up
    }
  }

  useEffect(() => {
    refreshSubmissions(true);
    refreshAuditInfo();
    let ws: WebSocket | undefined;
    let retry: ReturnType<typeof setTimeout> | undefined;
    let disposed = false; // set on unmount so a closing socket cannot schedule a reconnect
    let failed = 0;
    const connect = () => {
      if (disposed) return;
      ws = new WebSocket(WS_URL);
      ws.onopen = () => { if (failed) void refreshSubmissions(); failed = 0; setWsConnected(true); }; // whatever came while the line was down
      ws.onclose = () => {
        setWsConnected(false);
        if (!disposed) retry = setTimeout(connect, nextTry(failed++));
      };
      ws.onmessage = (msg) => {
        const evt = JSON.parse(msg.data);
        setLiveStatus(`[${evt.agent}] ${evt.message}`);
        if (evt.stage === "AUDIT_COMPLETE") {
          refreshSubmissions(true);
          refreshAuditInfo();
        } else if (["AUDIT_DEFERRED", "AUDIT_SKIPPED", "SORTED", "RATED", "REPLY_APPROVED", "REPLY_PICKED_UP", "FILE_ATTACHED"].includes(evt.stage)) {
          refreshSubmissions(); // keep the current selection
          refreshAuditInfo();
        }
      };
    };
    connect();
    return () => {
      disposed = true;
      if (retry) clearTimeout(retry);
      ws?.close();
    };
  }, []);

  useEffect(() => {
    viewRef.current = { place, testView };
    setChosen(new Set());
    refreshSubmissions();
  }, [place, testView]);

  useEffect(() => {
    let gone = false;
    const read = () => void readCard().then((c) => { if (!gone) setCard(c); }, () => { if (!gone) setCard(null); });
    read();
    const t = setInterval(read, 10_000);
    return () => { gone = true; clearInterval(t); };
  }, []);

  // Read-only: reports gating and quota state, never starts an audit.
  async function refreshAuditInfo() {
    const info = await readAuditInfo();
    if (info) setAuditInfo(info); // none while the backend is still starting up
  }

  // The owner's own switches: export control, and the local models' place on the graphics card.
  async function guard(what: Promise<unknown>) {
    try { await what; } catch (e) { tell((e as Error).message); }
    await refreshSubmissions();
  }
  async function pauseCard() {
    try { setCard(await switchCard(card?.manual === "paused" ? "auto" : "paused")); } catch (e) { tell((e as Error).message); }
  }

  async function runAudit(id: string, wish?: AuditWish) {
    setLiveStatus(`Manual audit requested for #${id}...`);
    const { started, say } = await startAudit(id, wish);
    if (!started) setLiveStatus(`No audit for #${id}`);
    if (say) tell(say);
    refreshAuditInfo();
  }

  // Several entries at once, without asking first: everything here can be taken back, right away or from the archive or the trash.
  // Only the trash can delete for good, and that asks on the page itself.
  const DONE = { archive: "archived", unarchive: "restored", trash: `moved to the trash, where they stay for ${TRASH_DAYS} days`, restore: "restored from the trash" };
  const OPPOSITE = { archive: "unarchive", unarchive: "archive", trash: "restore", restore: "trash" } as const;
  async function send(path: string, body?: object, undoing = false) {
    try {
      const res = await fetch(`${API_URL}${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
      if (!res.ok) throw new Error(`the hub answered ${res.status}`);
      const out = (await res.json()) as { action?: keyof typeof DONE; count: number; ids: string[] }, action = out.action ?? "archive";
      const say = action === "trash" && out.count === 1 ? `moved to the trash, where it stays for ${TRASH_DAYS} days` : DONE[action];
      tell(out.count ? `${out.count} ${out.count === 1 ? "entry" : "entries"} ${say}.` : "There was nothing to change.", undoing || !out.count ? undefined : () => { setNote(null); void send("/api/submissions/many", { ids: out.ids, action: OPPOSITE[action] }, true); });
      setChosen(new Set());
    } catch (e) {
      tell(`Nothing was changed: ${e instanceof TypeError ? "the hub can’t be reached" : (e as Error).message}.`);
    }
    await refreshSubmissions();
  }
  const changeMany = async (ids: string[], action: keyof typeof OPPOSITE) => { if (ids.length) await send("/api/submissions/many", { ids, action }); };
  const clearTests = () => send("/api/submissions/trash-tests");
  const archiveErrors = () => send("/api/submissions/bulk-archive", { kind: "quota_errors" });

  async function changeSubmission(id: string, method: "PATCH" | "DELETE", body?: { domain?: string; archived?: boolean; is_test?: boolean; is_baseline?: boolean; rating?: string }) {
    try {
      const res = await fetch(`${API_URL}/api/submissions/${id}`, {
        method,
        headers: body ? { "Content-Type": "application/json" } : undefined,
        body: body ? JSON.stringify(body) : undefined,
      });
      if (!res.ok) setLiveStatus(`Change to #${id} failed (HTTP ${res.status})`);
    } catch {
      setLiveStatus(`Change to #${id} failed: backend unreachable`);
    }
    await refreshSubmissions();
  }

  // Only react to files; dragging selected text or links keeps the browser's default.
  const hasFiles = (e: React.DragEvent) => e.dataTransfer.types.includes("Files");

  function handleDragOver(e: React.DragEvent) {
    if (!hasFiles(e)) return;
    e.preventDefault(); // without this the browser opens the file instead
    setDragging(true);
  }

  function handleDragLeave(e: React.DragEvent) {
    if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false);
  }

  function handleDrop(e: React.DragEvent) {
    if (!hasFiles(e)) return;
    e.preventDefault();
    setDragging(false);
    const dropped = Array.from(e.dataTransfer.files);
    setFiles((current) => [...current, ...dropped]);
    setShowManualUpload(true);
  }

  async function handleManualSubmit(e: React.FormEvent) {
    e.preventDefault();
    if ((!title.trim() && files.length === 0) || submitting) return;
    const key = secret.trim() || localStorage.getItem(SECRET_KEY) || "";
    if (!key) {
      setAskSecret(true);
      setUploadError("Paste your ingest secret once. This browser remembers it.");
      return;
    }
    setSubmitting(true);
    setUploadError("");
    try {
      const fd = new FormData();
      fd.append("source_agent", agent);
      fd.append("title", title.trim() || files[0]?.name || "Manual Upload");
      fd.append("summary", summary.trim());
      files.forEach((f) => fd.append("files", f));
      const res = await fetch(`${API_URL}/api/ingest`, { method: "POST", body: fd, headers: { "X-Merlin-Secret": key } });
      if (res.status === 401) {
        localStorage.removeItem(SECRET_KEY);
        setAskSecret(true);
        setUploadError("MERLIN didn't accept that secret. Copy MERLIN_INGEST_SECRET from .env and try again.");
        return;
      }
      if (!res.ok) {
        setUploadError(`Nothing was submitted (error ${res.status}).`);
        return;
      }
      localStorage.setItem(SECRET_KEY, key);
      setSecret("");
      setAskSecret(false);
      setTitle("");
      setSummary("");
      setFiles([]);
      setShowManualUpload(false);
    } catch {
      setUploadError("Nothing was submitted: can't reach the MERLIN hub.");
    } finally {
      setSubmitting(false);
    }
  }

  const filtered = submissions.filter((s) => domainFilter === "ALL" || s.domain === domainFilter);
  const active = filtered.find((s) => s.id === selectedId) || filtered[0] || null;
  const picked = filtered.filter((s) => chosen.has(s.id)).map((s) => s.id);

  const agentBadge = (a: string) => {
    const color = agents?.find((x) => x.id === a)?.color ?? "#94a3b8";
    return { color, backgroundColor: `${color}26`, borderColor: `${color}4d` };
  };

  return (
    <div
      className="tips relative h-screen overflow-hidden bg-[#070605] text-slate-100"
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
      onDrop={handleDrop}
    >
      {dragging && (
        <div className="pointer-events-none fixed inset-3 z-50 flex items-center justify-center rounded-2xl border-2 border-dashed border-amber-400 bg-[#070605]/80 text-amber-300 text-sm font-semibold">
          Drop files to add them to Manual Drop
        </div>
      )}
      {/* The 3D hall is the page; everything below floats over it as glass panels. Gaps let drags and clicks reach the scene. */}
      {showHud && (
        <CouncilStage
          items={filtered}
          activeId={active?.id ?? null}
          onSelect={(id) => {
            setSelectedId(id);
            setDrawerOpen(true);
          }}
        />
      )}
      <div className="pointer-events-none relative z-10 flex h-screen flex-col gap-3 p-4">
      {/* Header */}
      <header className="pointer-events-auto relic-panel flex flex-wrap items-center justify-between gap-4 px-4 py-2">
        <div className="flex items-center gap-3">
          <div className="h-10 w-10 rounded-xl bg-amber-500/15 border border-amber-400/40 flex items-center justify-center">
            <Compass className="h-5 w-5 text-amber-300" />
          </div>
          <div>
            <h1 className="font-display text-xl font-bold tracking-[0.3em] text-amber-300">M.E.R.L.I.N.</h1>
            <p className="text-xs text-slate-400">
              Multi-agent Executive Reasoning, Logistics &amp; Intelligence Network
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 text-xs">
          <button
            onClick={() => setShowManualUpload((v) => !v)}
            className="px-3 py-1.5 rounded-full border border-slate-700 bg-slate-800/70 hover:bg-slate-700 text-slate-200 flex items-center gap-1.5 transition"
          >
            <Upload className="h-3.5 w-3.5" /> Manual Drop
          </button>
          <span className="px-3 py-1.5 rounded-full border border-purple-500/30 bg-purple-500/10 text-purple-300 flex items-center gap-1.5">
            <GitBranch className="h-3.5 w-3.5" /> MCP + GitHub + Tunnel Ready
          </span>
          {auditInfo && (
            <span
              tabIndex={0}
              data-tip={[moneyLine(auditInfo), ...auditInfo.models.map((m) => `${m.model}${m.paid ? " (paid key)" : ""}: ${m.calls_today}${m.daily_cap === null ? "" : ` of ${m.daily_cap}`} requests today${m.failed_today ? `, ${m.failed_today} failed` : ""}${m.available ? "" : " (unavailable)"}`)].join("\n")}
              className={`px-3 py-1.5 rounded-full border flex items-center gap-1.5 ${
                auditInfo.auto_audit_enabled ? "border-emerald-500/40 text-emerald-300" : "border-sky-500/40 text-sky-300"
              }`}
            >
              <ShieldCheck className="h-3.5 w-3.5" /> Auto-audit {auditInfo.auto_audit_enabled ? "ON" : "PAUSED"}
            </span>
          )}
          {card && (
            <button onClick={pauseCard} aria-pressed={card.manual === "paused"} data-tip={`${cardLine(card)}\nGames and simulations pause them by themselves.`} className={`px-3 py-1.5 rounded-full border ${card.free ? "border-slate-700 text-slate-200" : "border-amber-500/50 text-amber-300"} hover:bg-slate-700`}>
              {card.manual === "paused" ? "Resume local models" : card.free ? "Pause local models" : "Local models wait"}
            </button>
          )}
          <span
            className={`px-3 py-1.5 rounded-full border flex items-center gap-1.5 ${
              wsConnected ? "border-emerald-500/40 text-emerald-400" : "border-rose-500/40 text-rose-400"
            }`}
          >
            <Activity className="h-3.5 w-3.5" /> {wsConnected ? "LIVE" : "RECONNECTING"}
          </span>
        </div>
      </header>

      {/* Telemetry + filters share one row */}
      <div className="flex items-stretch gap-3">
      <div className="pointer-events-auto relic-panel min-w-0 flex-1 px-4 py-2 flex items-center justify-between gap-4 text-xs">
        <span className="text-slate-300 truncate font-mono">{liveStatus}</span>
        <div className="flex gap-1.5 shrink-0">
          {["ALL", ...topics.map((t) => t.id).filter((id) => submissions.some((s) => s.domain === id))].map((tab) => (
            <button
              key={tab}
              onClick={() => setDomainFilter(tab)}
              className={`px-3 py-1 rounded-lg font-medium transition ${
                domainFilter === tab ? "bg-amber-400 text-slate-950" : "text-slate-400 hover:text-white"
              }`}
            >
              {tab === "ALL" ? "All" : topicName(topics, tab)}
            </button>
          ))}
        </div>
      </div>

      <div className="pointer-events-auto relic-panel px-3 py-2 flex flex-wrap justify-end items-center gap-3 text-xs text-slate-400">
        <button
          onClick={archiveErrors}
          className="px-2.5 py-1 rounded border border-slate-700 hover:bg-slate-800 text-slate-300"
        >
          Quarantine 429/error rows
        </button>
        <button onClick={clearTests} className="px-2.5 py-1 rounded border border-rose-500/50 text-rose-300 hover:bg-rose-500/10">
          Clear all test entries
        </button>
        <label className="flex items-center gap-1.5">
          Test entries
          <select
            value={testView}
            onChange={(e) => setTestView(e.target.value as TestView)}
            className="bg-[#0b0907] border border-slate-700 rounded px-1.5 py-0.5"
          >
            <option value="hide">Hidden</option>
            <option value="show">Shown with real runs</option>
            <option value="only">Tests only</option>
          </select>
        </label>
        <label className="flex items-center gap-1.5 cursor-pointer">
          <input type="checkbox" checked={showHud} onChange={(e) => setShowHud(e.target.checked)} />
          3D hall
        </label>
        <label className="flex items-center gap-1.5">
          Show
          <select value={place} onChange={(e) => setPlace(e.target.value as Place)} className="bg-[#0b0907] border border-slate-700 rounded px-1.5 py-0.5">
            <option value="active">Entries</option>
            <option value="archive">Archive</option>
            <option value="trash">Trash</option>
          </select>
        </label>
      </div>

      </div>

      {/* Optional Manual Drop Drawer */}
      {showManualUpload && (
        <form
          onSubmit={handleManualSubmit}
          className="pointer-events-auto relic-panel max-h-[40vh] overflow-y-auto p-4 space-y-3"
        >
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
            <select
              value={agent}
              onChange={(e) => setAgent(e.target.value)}
              className="bg-[#0b0907] border border-slate-700 rounded-xl px-3 py-2 text-sm"
            >
              <option value="USER">Source: Founder</option>
              {agents?.filter((a) => a.access !== "read" && !["USER", "GITHUB", "INBOX"].includes(a.id)).map((a) => (
                <option key={a.id} value={a.id}>{a.name}</option>
              ))}
            </select>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Title (e.g. CFD Run 14 Results)"
              className="sm:col-span-3 bg-[#0b0907] border border-slate-700 rounded-xl px-3 py-2 text-sm"
            />
          </div>
          <textarea
            value={summary}
            onChange={(e) => setSummary(e.target.value)}
            rows={2}
            placeholder="Paste summary or report notes..."
            className="w-full bg-[#0b0907] border border-slate-700 rounded-xl px-3 py-2 text-sm"
          />
          {uploadError && <p role="alert" className="text-xs text-amber-300">{uploadError}</p>}
          {askSecret && (
            <input
              type="password"
              autoComplete="off"
              aria-label="Ingest secret (MERLIN_INGEST_SECRET in .env)"
              value={secret}
              onChange={(e) => setSecret(e.target.value)}
              placeholder="Ingest secret (MERLIN_INGEST_SECRET in .env)"
              className="w-full bg-[#0b0907] border border-slate-700 rounded-xl px-3 py-2 text-sm"
            />
          )}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <input
                ref={fileInputRef}
                type="file"
                multiple
                className="hidden"
                onChange={(e) => e.target.files && setFiles(Array.from(e.target.files))}
              />
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs text-amber-300 flex items-center gap-2"
              >
                <FileArchive className="h-4 w-4" /> Drag files here or click to attach ({files.length} selected)
              </button>
              {files.length > 0 && (
                <p className="mt-1.5 text-[11px] text-slate-400">
                  {files.map((f) => f.name).join(", ")}{" "}
                  <button type="button" onClick={() => setFiles([])} className="underline hover:text-white">
                    Clear
                  </button>
                </p>
              )}
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="px-5 py-2 rounded-xl bg-amber-400 hover:bg-amber-300 text-slate-950 font-semibold text-sm disabled:opacity-50"
            >
              {submitting ? "Ingesting..." : "Submit"}
            </button>
          </div>
        </form>
      )}

      {/* Main Split Grid */}
      <main className="flex min-h-0 flex-1 justify-between gap-4">
        {/* Left: the entries */}
        {feedOpen ? (
        <section className="pointer-events-auto relic-panel w-[300px] shrink-0 p-4 flex flex-col h-full">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-300 mb-3 flex items-center gap-2">
            <Users className="h-4 w-4 text-amber-300" /> {place === "trash" ? "Trash" : place === "archive" ? "Archive" : "Entries"} ({filtered.length})
            <button onClick={() => setFeedOpen(false)} className="ml-auto normal-case tracking-normal text-slate-400 hover:text-white">
              Hide &#10005;
            </button>
          </h2>

          {filtered.length > 0 && (
            <div className="mb-3 flex flex-wrap items-center gap-2 text-xs text-slate-300">
              <label className="flex items-center gap-1.5 cursor-pointer">
                <input type="checkbox" checked={picked.length === filtered.length} onChange={(e) => setChosen(new Set(e.target.checked ? filtered.map((s) => s.id) : []))} />
                {picked.length ? `${picked.length} selected` : "Select all"}
              </label>
              {picked.length > 0 && place !== "trash" && (
                <>
                  <button onClick={() => changeMany(picked, place === "archive" ? "unarchive" : "archive")} className="px-2.5 py-1 rounded border border-slate-700 hover:bg-slate-800 text-slate-300">{place === "archive" ? "Restore" : "Archive"}</button>
                  <button onClick={() => changeMany(picked, "trash")} className="px-2.5 py-1 rounded border border-rose-500/50 text-rose-300 hover:bg-rose-500/10">Delete</button>
                </>
              )}
              {picked.length > 0 && place === "trash" && <button onClick={() => changeMany(picked, "restore")} className="px-2.5 py-1 rounded border border-slate-700 hover:bg-slate-800 text-slate-300">Restore</button>}
            </div>
          )}

          <div className="flex-1 overflow-y-auto space-y-2.5 pr-1">
            {filtered.length === 0 && place !== "active" ? <p className="py-6 text-center text-sm text-slate-400">{place === "trash" ? "The trash is empty." : "The archive is empty."}</p> : filtered.length === 0 ? (
              <div className="h-full flex flex-col items-center justify-center text-slate-500 text-sm text-center px-4 space-y-2">
                <Users className="h-8 w-8 opacity-30" />
                <p>Waiting for Claude MCP, ChatGPT Action, GitHub, or Inbox submissions.</p>
                <p className="text-xs text-slate-600">
                  Or click &ldquo;Manual Drop&rdquo; above to test with a ZIP/CSV right now.
                </p>
              </div>
            ) : (
              filtered.map((item) => (
                <div key={item.id} className="flex items-start gap-2">
                <input type="checkbox" className="mt-4" aria-label={`Select ${item.title}`} checked={chosen.has(item.id)} onChange={(e) => setChosen((was) => { const now = new Set(was); if (e.target.checked) now.add(item.id); else now.delete(item.id); return now; })} />
                <button
                  onClick={() => {
                    setSelectedId(item.id);
                    setDrawerOpen(true);
                  }}
                  className={`min-w-0 flex-1 text-left p-3.5 rounded-xl border transition space-y-1.5 ${
                    active?.id === item.id
                      ? "bg-slate-800/80 border-amber-400/60"
                      : "bg-[#0b0907] border-slate-800/80 hover:border-slate-700"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] font-semibold px-2 py-0.5 rounded border" style={agentBadge(item.source_agent)}>
                      {item.source_agent}
                    </span>
                    <span className="text-[10px] text-slate-400 flex items-center gap-1">
                      {topicName(topics, item.domain)}
                    </span>
                  </div>
                  <p className="text-sm font-medium text-slate-100 ">{item.short_title || item.title}</p>
                  <div className="flex gap-1.5">
                    {item.is_test && <span className="inline-block text-[10px] px-2 py-0.5 rounded border border-slate-600 text-slate-400">TEST</span>}
                    {item.is_baseline && <span className="inline-block text-[10px] px-2 py-0.5 rounded border border-amber-500/50 text-amber-300">BASELINE</span>}
                    {item.deleted_at && <span className="inline-block text-[10px] px-2 py-0.5 rounded border border-rose-500/50 text-rose-300">{daysLeft(item.deleted_at)} days left</span>}
                  </div>
                  <div className="flex items-center justify-between text-[11px]">
                    <span className={statusStyle(item.audit_status).text}>{item.audit_light ? "LIGHT CHECK" : statusStyle(item.audit_status).label}</span>
                    <span className="text-slate-400">{RATING_NAMES[item.rating]}{item.reply && `, reply ${item.reply.status === "picked_up" ? "picked up" : "approved"}`}</span>
                  </div>
                </button>
                </div>
              ))
            )}
          </div>
        </section>
        ) : (
          <button onClick={() => setFeedOpen(true)} className="pointer-events-auto relic-panel self-start px-3 py-2 text-xs text-amber-300">
            Show feed ({filtered.length})
          </button>
        )}

        {/* Right: M.E.R.L.I.N. Executive Counsel & Audit */}
        {drawerOpen ? (
        <section className="pointer-events-auto relic-panel w-[520px] max-w-[42vw] shrink-0 p-5 flex flex-col h-full overflow-y-auto space-y-5">
          <button onClick={() => setDrawerOpen(false)} className="self-end text-xs text-slate-400 hover:text-white">
            Close &#10005;
          </button>
          {!active ? (
            <div className="flex-1 flex flex-col items-center justify-center text-slate-500 text-sm text-center px-8">
              <ShieldCheck className="h-10 w-10 mb-3 opacity-30" />
              Select a submission on the left—or have Claude / ChatGPT push finished work—to view
              M.E.R.L.I.N.&apos;s verified numbers, consensus checks, interactive trend charts, and suggested next steps.
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
                <div>
                  <h2 className="text-base font-bold text-slate-100">{active.title}</h2>
                  <p className="text-xs text-slate-400">
                    From {active.source_agent} • Topic:{" "}
                    <select aria-label="Topic" value={active.domain} onChange={(e) => changeSubmission(active.id, "PATCH", { domain: e.target.value })} className="bg-transparent border border-slate-700 rounded px-1 text-slate-200">
                      {[...new Set([...topics.map((t) => t.id), active.domain])].map((id) => <option key={id} value={id} className="bg-slate-900">{topicName(topics, id)}</option>)}
                    </select>{" "}
                    • Rating:{" "}
                    <select aria-label="Rating" value={active.rating} onChange={(e) => changeSubmission(active.id, "PATCH", { rating: e.target.value })} className="bg-transparent border border-slate-700 rounded px-1 text-slate-200">
                      {Object.entries(RATING_NAMES).filter(([id]) => id || !active.rating).map(([id, name]) => <option key={id} value={id} disabled={!id} className="bg-slate-900">{name}</option>)}
                    </select>{" "}
                    • ID #{active.id}
                  </p>
                </div>
                <span
                  className={`text-xs font-semibold px-3 py-1 rounded-full flex items-center gap-1.5 ${statusStyle(active.audit_status).chip}`}
                >
                  {active.audit_status === "VERIFIED" ? <CheckCircle2 className="h-3.5 w-3.5" /> : <AlertTriangle className="h-3.5 w-3.5" />}
                  {active.audit_light ? "LIGHT CHECK ONLY" : statusStyle(active.audit_status).label}
                </span>
              </div>

              <div className="flex flex-wrap gap-2 text-xs">
                {(statusStyle(active.audit_status).needsAudit || active.audit_light) && active.audit_route !== "private" && !staysHere(active) && !active.archived && !active.deleted_at && (
                  <>
                    <button onClick={() => runAudit(active.id)} data-tip={auditInfo ? moneyLine(auditInfo) : "Audits this one entry"} className="px-3 py-1.5 rounded-lg border border-sky-500/50 text-sky-300 hover:bg-sky-500/10">
                      Run audit
                    </button>
                    {active.audit_route === "drone" && (
                      <button onClick={() => runAudit(active.id, { neon: true })} data-tip="The dearer model, for the entries that matter. It asks first when it could cost more than your limit." className="px-3 py-1.5 rounded-lg border border-slate-700 hover:bg-slate-800">
                        Audit with Neon
                      </button>
                    )}
                    {!!active.audit_ask_usd && (
                      <button onClick={() => runAudit(active.id, { neon: active.audit_ask_neon, approve_usd: active.audit_ask_usd })} className="px-3 py-1.5 rounded-lg border border-amber-500/50 text-amber-300 hover:bg-amber-500/10">
                        It could cost up to {dollars(active.audit_ask_usd)}. Run it anyway
                      </button>
                    )}
                  </>
                )}
                <button
                  onClick={() => changeSubmission(active.id, "PATCH", { is_baseline: !active.is_baseline })}
                  className="px-3 py-1.5 rounded-lg border border-slate-700 hover:bg-slate-800"
                >
                  {active.is_baseline ? "Clear baseline" : "Set as baseline"}
                </button>
                <button
                  onClick={() => changeSubmission(active.id, "PATCH", { is_test: !active.is_test })}
                  className="px-3 py-1.5 rounded-lg border border-slate-700 hover:bg-slate-800"
                >
                  {active.is_test ? "Remove test tag" : "Tag as test"}
                </button>
                {active.export_state !== "held" && !active.export_topic && (
                  <button aria-pressed={active.export_state === "controlled"} onClick={() => guard(setExport(active.id, active.export_state === "controlled" ? "cleared" : "controlled"))} data-tip="When on, it stays on this PC and no cloud model sees it." className={`px-3 py-1.5 rounded-lg border hover:bg-slate-800 ${active.export_state === "controlled" ? "border-amber-500/50 text-amber-300" : "border-slate-700"}`}>
                    Export controlled: {active.export_state === "controlled" ? "on" : "off"}
                  </button>
                )}
                <button aria-pressed={!!active.export_topic} onClick={() => guard(setExportTopic(active.domain, !active.export_topic))} data-tip={`When on, everything under ${topicName(topics, active.domain)} stays on this PC, also what is still to come.`} className={`px-3 py-1.5 rounded-lg border hover:bg-slate-800 ${active.export_topic ? "border-amber-500/50 text-amber-300" : "border-slate-700"}`}>
                  All of {topicName(topics, active.domain)} export controlled: {active.export_topic ? "on" : "off"}
                </button>
                {active.deleted_at ? (
                  <button onClick={() => changeMany([active.id], "restore")} className="px-3 py-1.5 rounded-lg border border-slate-700 hover:bg-slate-800">
                    Restore from the trash
                  </button>
                ) : (
                  <>
                    <button onClick={() => changeMany([active.id], active.archived ? "unarchive" : "archive")} className="px-3 py-1.5 rounded-lg border border-slate-700 hover:bg-slate-800">
                      {active.archived ? "Restore" : "Archive"}
                    </button>
                    <button onClick={() => changeMany([active.id], "trash")} className="px-3 py-1.5 rounded-lg border border-rose-500/50 text-rose-300 hover:bg-rose-500/10">
                      Delete
                    </button>
                  </>
                )}
                {active.deleted_at && forGood !== active.id && (
                  <button onClick={() => setForGood(active.id)} className="px-3 py-1.5 rounded-lg border border-rose-500/50 text-rose-300 hover:bg-rose-500/10">
                    Delete permanently
                  </button>
                )}
                {active.deleted_at && forGood === active.id && (
                  <span role="group" aria-label="Delete permanently" className="flex flex-wrap items-center gap-2 rounded-lg border border-rose-500/50 bg-rose-500/10 px-3 py-1.5 text-rose-200">
                    This removes the entry and its files for good. It can’t be undone.
                    <button autoFocus onClick={() => setForGood(null)} className="px-3 py-1 rounded border border-slate-600 text-slate-200 hover:bg-slate-800">Keep it</button>
                    <button onClick={() => { setForGood(null); changeSubmission(active.id, "DELETE"); }} className="px-3 py-1 rounded border border-rose-400 bg-rose-900/60 text-rose-50 hover:bg-rose-800">Delete for good</button>
                  </span>
                )}
              </div>

              {(active.asks || active.why) && (
                <div className="border border-slate-800 rounded-xl p-4 text-sm text-slate-200">
                  <h3 className="text-xs uppercase tracking-wider text-amber-300 mb-2">What you need to do</h3>
                  <p>{active.asks || "Nothing."}</p>
                  {active.why && active.rated_by !== "you" && <p className="mt-1 text-slate-400">{active.why}</p>}
                  {active.export_state === "held" && (
                    <div className="mt-3 flex flex-wrap gap-2 text-xs">
                      <button onClick={() => guard(setExport(active.id, "cleared"))} className="px-3 py-1.5 rounded-lg border border-sky-500/50 text-sky-300 hover:bg-sky-500/10">{ASK_EXPORT.no}</button>
                      <button onClick={() => guard(setExport(active.id, "controlled"))} className="px-3 py-1.5 rounded-lg border border-slate-700 hover:bg-slate-800">{ASK_EXPORT.yes}</button>
                    </div>
                  )}
                </div>
              )}
              <ReplyPanel key={active.id} entry={active} agents={agents} onApproved={() => void refreshSubmissions()} />

              {/* Executive Counsel */}
              <div className="bg-[#0b0907] border border-slate-800 rounded-xl p-4">
                <h3 className="text-xs uppercase tracking-wider text-amber-300 mb-2">M.E.R.L.I.N. Executive Counsel</h3>
                {active.source_notice && <p className="mb-2 text-sm text-amber-300"><strong>Unverified source.</strong> {active.source_notice}</p>}
                {active.triage_warning && <p className="mb-2 text-sm text-amber-300">{active.triage_warning}</p>}
                <p className="text-sm leading-relaxed text-slate-200 whitespace-pre-wrap">{active.executive_summary}</p>
                {auditedBy(active).map((line) => <p key={line} className="mt-2 text-xs text-slate-400">{line}</p>)}
                {!!active.unconfirmed?.length && (
                  <div className="mt-3 text-sm text-amber-200">
                    <strong>Not confirmed:</strong>
                    <ul className="list-disc list-inside space-y-1">{active.unconfirmed.map((o, i) => <li key={i}>{o}</li>)}</ul>
                  </div>
                )}
              </div>

              {/* Discrepancies & cross-checks */}
              {active.discrepancies && active.discrepancies.length > 0 && (
                <div className="bg-amber-500/10 border border-amber-500/30 rounded-xl p-4">
                  <h3 className="text-xs uppercase tracking-wider text-amber-300 mb-2 flex items-center gap-1.5">
                    <AlertTriangle className="h-3.5 w-3.5" /> Conflicts &amp; Discrepancies
                  </h3>
                  <ul className="list-disc list-inside space-y-1 text-sm text-amber-100">
                    {active.discrepancies.map((d, i) => (
                      <li key={i}>{d}</li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Interactive Chart */}
              {active.plotly_chart && (
                <div>
                  <h3 className="text-xs uppercase tracking-wider text-slate-400 mb-2">Interactive Audit &amp; Trend Chart</h3>
                  <MerlinChart spec={active.plotly_chart} />
                </div>
              )}

              {/* Trends & Human-in-the-Loop Next Steps */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {active.trends && active.trends.length > 0 && (
                  <div className="bg-[#0b0907] border border-slate-800 rounded-xl p-4">
                    <h3 className="text-xs uppercase tracking-wider text-cyan-300 mb-2 flex items-center gap-1.5">
                      <TrendingUp className="h-3.5 w-3.5" /> Trends Across Runs
                    </h3>
                    <ul className="space-y-1.5 text-sm text-slate-300">
                      {active.trends.map((t, i) => (
                        <li key={i}>• {t}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {active.next_steps && active.next_steps.length > 0 && (
                  <div className="bg-[#0b0907] border border-slate-800 rounded-xl p-4">
                    <h3 className="text-xs uppercase tracking-wider text-emerald-300 mb-2 flex items-center gap-1.5">
                      <ArrowRight className="h-3.5 w-3.5" /> Suggested Next Steps (Your Call)
                    </h3>
                    <ul className="space-y-1.5 text-sm text-slate-300">
                      {active.next_steps.map((s, i) => (
                        <li key={i}>{i + 1}. {s}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>

              {!!active.large_files?.length && (
                <div className="bg-[#0b0907] border border-slate-800 rounded-xl p-4">
                  <h3 className="text-xs uppercase tracking-wider text-slate-400 mb-2">Large Files ({active.large_files.length})</h3>
                  <ul className="space-y-2 text-sm text-slate-300">
                    {active.large_files.map((f) => (
                      <li key={f.id} className="flex items-center justify-between gap-3">
                        <span className="min-w-0 break-words">{f.name} <span className="text-slate-400">({sizeOf(f.size_bytes)}, not audited)</span></span>
                        <a href={`${API_URL}/api/uploads/${f.id}/file`} aria-label={`Download ${f.name}`} className="shrink-0 rounded-lg border border-slate-700 px-3 py-1.5 text-cyan-300 hover:border-cyan-400">Download</a>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Unpacked Visuals */}
              {active.images && active.images.length > 0 && (
                <div className="bg-[#0b0907] border border-slate-800 rounded-xl p-4">
                  <h3 className="text-xs uppercase tracking-wider text-slate-400 mb-3">
                    Unpacked Visual Artifacts ({active.images.length})
                  </h3>
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                    {active.images.map((img) => (
                      <a
                        key={img.id}
                        href={`${API_URL}${img.url}`}
                        target="_blank"
                        rel="noreferrer"
                        className="rounded-xl overflow-hidden border border-slate-800 hover:border-amber-400 transition bg-slate-950"
                      >
                        <img
                          src={`${API_URL}${img.url}`}
                          alt={img.filename}
                          className="w-full h-32 object-contain bg-slate-950"
                        />
                        <div className="px-2 py-1.5 text-[10px] text-slate-400 truncate border-t border-slate-800">
                          {img.filename}
                        </div>
                      </a>
                    ))}
                  </div>
                </div>
              )}

              {/* Python Sandbox Math Verification */}
              {active.python_verification_output && (
                <div className="bg-[#0b0907] border border-slate-800 rounded-xl p-4">
                  <h3 className="text-xs uppercase tracking-wider text-slate-400 mb-2">Python Sandbox Verification</h3>
                  <pre className="text-xs font-mono text-emerald-300 whitespace-pre-wrap overflow-x-auto">
                    {active.python_verification_output}
                  </pre>
                </div>
              )}
            </>
          )}
        </section>
        ) : (
          <button onClick={() => setDrawerOpen(true)} className="pointer-events-auto relic-panel self-start px-3 py-2 text-xs text-amber-300">
            Open details
          </button>
        )}
      </main>
      </div>
      <Undo note={note} onGone={() => setNote(null)} />
    </div>
  );
}
