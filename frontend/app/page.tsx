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
  Rocket,
  ShieldCheck,
  Shirt,
  TrendingUp,
  Upload,
  Users,
} from "lucide-react";
import MerlinChart from "@/components/MerlinChart";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const WS_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/ws";

interface Submission {
  id: string;
  created_at?: string;
  source_agent: string;
  domain: "AEROSPACE" | "APPAREL";
  title: string;
  summary: string;
  local_visual_notes?: string;
  audit_status: string;
  executive_summary: string;
  metrics: { label: string; value: number; unit?: string }[];
  discrepancies: string[];
  trends: string[];
  next_steps: string[];
  python_verification_output?: string;
  plotly_chart?: { data: any[]; layout?: Record<string, any> } | null;
  images: { id: string; filename: string; url: string; uploaded_by: string }[];
  files: string[];
}

export default function MerlinDashboard() {
  const [submissions, setSubmissions] = useState<Submission[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [domainFilter, setDomainFilter] = useState<"ALL" | "AEROSPACE" | "APPAREL">("ALL");
  const [liveStatus, setLiveStatus] = useState<string>(
    "The Round Table is listening for Claude MCP, ChatGPT Action, GitHub & Inbox pushes..."
  );
  const [wsConnected, setWsConnected] = useState(false);
  const [showManualUpload, setShowManualUpload] = useState(false);

  const [title, setTitle] = useState("");
  const [summary, setSummary] = useState("");
  const [agent, setAgent] = useState("CLAUDE");
  const [files, setFiles] = useState<File[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  async function refreshSubmissions(selectNewest = false) {
    try {
      const res = await fetch(`${API_URL}/api/submissions`);
      if (!res.ok) return;
      const data: Submission[] = await res.json();
      setSubmissions(data);
      if (data.length > 0 && (selectNewest || !selectedId)) {
        setSelectedId(data[0].id);
      }
    } catch {
      // Backend still starting up
    }
  }

  useEffect(() => {
    refreshSubmissions(true);
    let ws: WebSocket;
    const connect = () => {
      ws = new WebSocket(WS_URL);
      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => {
        setWsConnected(false);
        setTimeout(connect, 2500);
      };
      ws.onmessage = (msg) => {
        const evt = JSON.parse(msg.data);
        setLiveStatus(`[${evt.agent}] ${evt.message}`);
        if (evt.stage === "AUDIT_COMPLETE") {
          refreshSubmissions(true);
        }
      };
    };
    connect();
    return () => ws?.close();
  }, []);

  async function handleManualSubmit(e: React.FormEvent) {
    e.preventDefault();
    if ((!title.trim() && files.length === 0) || submitting) return;
    setSubmitting(true);
    try {
      const fd = new FormData();
      fd.append("source_agent", agent);
      fd.append("title", title.trim() || files[0]?.name || "Manual Upload");
      fd.append("summary", summary.trim());
      files.forEach((f) => fd.append("files", f));
      await fetch(`${API_URL}/api/ingest`, { method: "POST", body: fd });
      setTitle("");
      setSummary("");
      setFiles([]);
      setShowManualUpload(false);
    } finally {
      setSubmitting(false);
    }
  }

  const filtered = submissions.filter((s) => domainFilter === "ALL" || s.domain === domainFilter);
  const active = filtered.find((s) => s.id === selectedId) || filtered[0] || null;

  const agentBadge = (a: string) => {
    if (a === "CLAUDE") return "bg-cyan-500/15 text-cyan-300 border-cyan-500/30";
    if (a === "CHATGPT" || a === "CODEX") return "bg-emerald-500/15 text-emerald-300 border-emerald-500/30";
    if (a === "GITHUB") return "bg-purple-500/15 text-purple-300 border-purple-500/30";
    return "bg-slate-700/40 text-slate-300 border-slate-600/40";
  };

  return (
    <div className="min-h-screen bg-[#060b14] text-slate-100 p-6">
      {/* Header */}
      <header className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-4 mb-5">
        <div className="flex items-center gap-3">
          <div className="h-10 w-10 rounded-xl bg-amber-500/15 border border-amber-400/40 flex items-center justify-center">
            <Compass className="h-5 w-5 text-amber-300" />
          </div>
          <div>
            <h1 className="text-xl font-bold tracking-widest text-amber-300">M.E.R.L.I.N.</h1>
            <p className="text-xs text-slate-400">
              Multi-agent Executive Reasoning, Logistics &amp; Intelligence Network • The Round Table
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
          <span
            className={`px-3 py-1.5 rounded-full border flex items-center gap-1.5 ${
              wsConnected ? "border-emerald-500/40 text-emerald-400" : "border-rose-500/40 text-rose-400"
            }`}
          >
            <Activity className="h-3.5 w-3.5" /> {wsConnected ? "LIVE" : "RECONNECTING"}
          </span>
        </div>
      </header>

      {/* Live Telemetry Bar */}
      <div className="max-w-7xl mx-auto mb-5 px-4 py-2.5 rounded-xl bg-[#0c1424] border border-slate-800 flex items-center justify-between gap-4 text-xs">
        <span className="text-slate-300 truncate font-mono">{liveStatus}</span>
        <div className="flex gap-1.5 shrink-0">
          {(["ALL", "AEROSPACE", "APPAREL"] as const).map((tab) => (
            <button
              key={tab}
              onClick={() => setDomainFilter(tab)}
              className={`px-3 py-1 rounded-lg font-medium transition ${
                domainFilter === tab ? "bg-amber-400 text-slate-950" : "text-slate-400 hover:text-white"
              }`}
            >
              {tab}
            </button>
          ))}
        </div>
      </div>

      {/* Optional Manual Drop Drawer */}
      {showManualUpload && (
        <form
          onSubmit={handleManualSubmit}
          className="max-w-7xl mx-auto mb-6 p-4 rounded-2xl bg-[#0c1424] border border-amber-400/40 space-y-3"
        >
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
            <select
              value={agent}
              onChange={(e) => setAgent(e.target.value)}
              className="bg-[#070c17] border border-slate-700 rounded-xl px-3 py-2 text-sm"
            >
              <option value="CLAUDE">Round Table: Claude</option>
              <option value="CHATGPT">Round Table: ChatGPT</option>
              <option value="CODEX">Round Table: Codex</option>
              <option value="USER">Source: Founder</option>
            </select>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Title (e.g. CFD Run 14 Results)"
              className="sm:col-span-3 bg-[#070c17] border border-slate-700 rounded-xl px-3 py-2 text-sm"
            />
          </div>
          <textarea
            value={summary}
            onChange={(e) => setSummary(e.target.value)}
            rows={2}
            placeholder="Paste summary or report notes..."
            className="w-full bg-[#070c17] border border-slate-700 rounded-xl px-3 py-2 text-sm"
          />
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
                <FileArchive className="h-4 w-4" /> Attach ZIP / CSV / Images ({files.length} selected)
              </button>
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="px-5 py-2 rounded-xl bg-amber-400 hover:bg-amber-300 text-slate-950 font-semibold text-sm disabled:opacity-50"
            >
              {submitting ? "Ingesting..." : "Submit to Round Table"}
            </button>
          </div>
        </form>
      )}

      {/* Main Split Grid */}
      <main className="max-w-7xl mx-auto grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left: The Round Table Feed */}
        <section className="lg:col-span-4 bg-[#0c1424] border border-slate-800 rounded-2xl p-4 flex flex-col h-[760px]">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-300 mb-3 flex items-center gap-2">
            <Users className="h-4 w-4 text-amber-300" /> The Round Table ({filtered.length})
          </h2>

          <div className="flex-1 overflow-y-auto space-y-2.5 pr-1">
            {filtered.length === 0 ? (
              <div className="h-full flex flex-col items-center justify-center text-slate-500 text-sm text-center px-4 space-y-2">
                <Users className="h-8 w-8 opacity-30" />
                <p>Waiting for Claude MCP, ChatGPT Action, GitHub, or Inbox submissions.</p>
                <p className="text-xs text-slate-600">
                  Or click &ldquo;Manual Drop&rdquo; above to test with a ZIP/CSV right now.
                </p>
              </div>
            ) : (
              filtered.map((item) => (
                <button
                  key={item.id}
                  onClick={() => setSelectedId(item.id)}
                  className={`w-full text-left p-3.5 rounded-xl border transition space-y-1.5 ${
                    active?.id === item.id
                      ? "bg-slate-800/80 border-amber-400/60"
                      : "bg-[#070c17] border-slate-800/80 hover:border-slate-700"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className={`text-[10px] font-semibold px-2 py-0.5 rounded border ${agentBadge(item.source_agent)}`}>
                      {item.source_agent}
                    </span>
                    <span className="text-[10px] text-slate-400 flex items-center gap-1">
                      {item.domain === "AEROSPACE" ? <Rocket className="h-3 w-3 text-cyan-400" /> : <Shirt className="h-3 w-3 text-emerald-400" />}
                      {item.domain}
                    </span>
                  </div>
                  <p className="text-sm font-medium text-slate-100 line-clamp-1">{item.title}</p>
                  <div className="flex items-center justify-between text-[11px]">
                    <span className={item.audit_status === "VERIFIED" ? "text-emerald-400" : "text-amber-400"}>
                      {item.audit_status}
                    </span>
                    <span className="text-slate-500">{item.files.length} file(s)</span>
                  </div>
                </button>
              ))
            )}
          </div>
        </section>

        {/* Right: M.E.R.L.I.N. Executive Counsel & Audit */}
        <section className="lg:col-span-8 bg-[#0c1424] border border-slate-800 rounded-2xl p-5 flex flex-col h-[760px] overflow-y-auto space-y-5">
          {!active ? (
            <div className="flex-1 flex flex-col items-center justify-center text-slate-500 text-sm text-center px-8">
              <ShieldCheck className="h-10 w-10 mb-3 opacity-30" />
              Select a submission from The Round Table on the left—or have Claude / ChatGPT push finished work—to view
              M.E.R.L.I.N.&apos;s verified numbers, consensus checks, interactive trend charts, and suggested next steps.
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
                <div>
                  <h2 className="text-base font-bold text-slate-100">{active.title}</h2>
                  <p className="text-xs text-slate-400">
                    Round Table Member: {active.source_agent} • Division: {active.domain} • ID #{active.id}
                  </p>
                </div>
                <span
                  className={`text-xs font-semibold px-3 py-1 rounded-full flex items-center gap-1.5 ${
                    active.audit_status === "VERIFIED"
                      ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/40"
                      : "bg-amber-500/15 text-amber-300 border border-amber-500/40"
                  }`}
                >
                  {active.audit_status === "VERIFIED" ? <CheckCircle2 className="h-3.5 w-3.5" /> : <AlertTriangle className="h-3.5 w-3.5" />}
                  {active.audit_status}
                </span>
              </div>

              {/* Executive Counsel */}
              <div className="bg-[#070c17] border border-slate-800 rounded-xl p-4">
                <h3 className="text-xs uppercase tracking-wider text-amber-300 mb-2">M.E.R.L.I.N. Executive Counsel</h3>
                <p className="text-sm leading-relaxed text-slate-200 whitespace-pre-wrap">{active.executive_summary}</p>
              </div>

              {/* Discrepancies & Round Table Cross-Checks */}
              {active.discrepancies && active.discrepancies.length > 0 && (
                <div className="bg-amber-500/10 border border-amber-500/30 rounded-xl p-4">
                  <h3 className="text-xs uppercase tracking-wider text-amber-300 mb-2 flex items-center gap-1.5">
                    <AlertTriangle className="h-3.5 w-3.5" /> Round Table Conflicts &amp; Discrepancies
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
                  <div className="bg-[#070c17] border border-slate-800 rounded-xl p-4">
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
                  <div className="bg-[#070c17] border border-slate-800 rounded-xl p-4">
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

              {/* Unpacked Visuals */}
              {active.images && active.images.length > 0 && (
                <div className="bg-[#070c17] border border-slate-800 rounded-xl p-4">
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
                <div className="bg-[#070c17] border border-slate-800 rounded-xl p-4">
                  <h3 className="text-xs uppercase tracking-wider text-slate-400 mb-2">Python Sandbox Verification</h3>
                  <pre className="text-xs font-mono text-emerald-300 whitespace-pre-wrap overflow-x-auto">
                    {active.python_verification_output}
                  </pre>
                </div>
              )}
            </>
          )}
        </section>
      </main>
    </div>
  );
}
