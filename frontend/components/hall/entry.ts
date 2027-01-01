import { staysHere, type Guarded } from "../guard";
import type { Reply } from "../reply";

/** Turns a stored entry into what the results view shows. Everything here is picked or trimmed from the record; nothing is worked out or invented. */
export interface Metric { label: string; value: number; unit?: string }
export type Rating = "needs_you" | "result" | "noise";
export const RATINGS: { id: Rating; name: string }[] = [{ id: "needs_you", name: "Needs you" }, { id: "result", name: "Result" }, { id: "noise", name: "Noise" }];
export interface Series { name: string; x: number[]; y: number[]; x_label?: string; y_label?: string; x_unit?: string; y_unit?: string; kind?: "measured" | "computed" | "projected" }
export interface Equation { formula: string; inputs?: Record<string, number>; units?: Record<string, string>; result?: number; unit?: string }
export interface Cfd { solver?: string; setup?: string; quantity?: string; unit?: string; meshes?: { name?: string; cells: number; value: number }[]; residuals?: Record<string, number>; y_plus?: number; mass_in?: number; mass_out?: number; hand_calculation?: number; test_value?: number; test_source?: string }
/** The optional parts the sender gave, and what the hub worked out from them (backend/details.py). */
export interface Details { confidence?: "high" | "medium" | "low"; assumptions?: string[]; next_steps?: string[]; series?: Series[]; equations?: Equation[]; cfd?: Cfd }
export interface WorkedOut {
  fits?: ({ slope: number; start: number; r2: number } | null)[];
  equations?: { value: number | null; agrees: boolean | null }[];
  cfd?: { finest: number | null; mesh_change_percent: number | null; mass_imbalance_percent: number | null; from_hand_percent: number | null; from_test_percent: number | null; validated: boolean };
}
/** A file that came in chunks (backend/big_files.py). It is kept with the entry and never audited. */
export interface LargeFile { id: string; name: string; size_bytes: number }
/** Any file of an entry, however it came (backend/stored.py). `here`: it is on the hub's disk, so it can be downloaded. */
export interface StoredFile { id: string; name: string; size_bytes: number; here: boolean }
export const sizeOf = (bytes: number) => { const [n, unit] = bytes >= 1024 ** 3 ? [bytes / 1024 ** 3, "GB"] : bytes >= 1024 ** 2 ? [bytes / 1024 ** 2, "MB"] : [Math.max(1, bytes / 1024), "KB"]; return `${n < 10 ? Math.round(n * 10) / 10 : Math.round(n)} ${unit}`; };
export interface Entry extends Guarded {
  rating: Rating | ""; rated_by: string; short_title: string; preview: string; asks: string; why: string; details: Details; worked_out: WorkedOut; on_board: boolean; doubts: { assumption: string; intentional: boolean }[];
  id: string; created_at: string | null; source_agent: string; domain: string; title: string; summary: string; audit_status: string; audit_model?: string; audit_tries?: { model: string; problem: string }[]; executive_summary: string;
  audit_light?: boolean; audit_route?: "" | "private" | "drone" | "general"; audit_note?: string; audit_ask_usd?: number; audit_ask_neon?: boolean; audit_cost_usd?: number; unconfirmed?: string[];
  opinions?: { by: Asked; model: string; seconds: number; text: string; at: string }[];
  metrics: Metric[]; discrepancies: string[]; trends: string[]; next_steps: string[]; python_verification_output: string; plotly_chart: unknown; files: string[];
  large_files?: LargeFile[]; stored?: StoredFile[]; files_missing?: string[]; reply?: Reply | null; triage_warning?: string; source_notice?: string; archived: boolean; is_test: boolean; is_baseline: boolean;
}

export type Tone = "green" | "red" | "amber" | "grey";
const NOT_YET = { say: "Not audited yet", tone: "grey", audited: false } as const;
export const verdictOf = (status: string): { say: string; tone: Tone; audited: boolean } =>
  status === "VERIFIED" ? { say: "Verified", tone: "green", audited: true }
  : status === "DISCREPANCY_FOUND" ? { say: "Discrepancy found", tone: "red", audited: true }
  : status === "MISMATCH_DETECTED" ? { say: "Mismatch found", tone: "red", audited: true }
  : status === "UNVERIFIED" ? { say: "Not confirmed", tone: "amber", audited: true }
  : NOT_YET;

/** The verdict as the owner should read it: a mismatch that may well be meant that way asks for a look, it does not accuse. */
export function toneOf(e: Pick<Entry, "audit_status" | "doubts" | "audit_light">): { say: string; tone: Tone; audited: boolean } {
  const v = verdictOf(e.audit_status);
  if (e.audit_light && v.tone === "green") return { say: "Light check only", tone: "amber", audited: true };
  return v.tone === "red" && e.doubts?.length > 0 && e.doubts.every((d) => d.intentional) ? { say: "Check this", tone: "amber", audited: true } : v;
}
/** Can it be audited (again)? What one good audit has settled needs no other, and private finances never go out. */
/** What is export controlled, or may be, doesn’t either. */
export const canAudit = (e: Entry) => !staysHere(e) && e.audit_route !== "private" && (!verdictOf(e.audit_status).audited || e.audit_status === "UNVERIFIED" || !!e.audit_light);
export type Asked = "claude" | "codex" | "gemini" | "grok";
export const ASKED: Record<Asked, string> = { claude: "Claude", codex: "Codex", gemini: "Gemini", grok: "Grok" };
/** Who may give a second opinion on it: nobody on what stays here, and Grok never on drone work, engineering or code. The hub and the router check it again. */
export const canAsk = (e: Pick<Entry, "audit_route" | "domain" | "export_state">): Asked[] =>
  staysHere(e as Entry) || e.audit_route === "private" ? [] : e.audit_route === "drone" || ["ENGINEERING", "SOFTWARE"].includes(e.domain) ? ["claude", "codex", "gemini"] : ["claude", "codex", "gemini", "grok"];
/** What the owner should do, in the auditor's or the sender's own words; nothing is made up here. */
export function stepsOf(e: Entry): string[] {
  if (verdictOf(e.audit_status).audited && e.next_steps.length) return e.next_steps;
  return e.details?.next_steps ?? [];
}
export const askOf = (e: Entry): string => { const s = stepsOf(e); return e.asks ? `Waits for you: ${e.asks}` : s.length ? `Next: ${s[0]}` : ""; };
/** Entries that need room: a simulation, data, equations, a chart or many figures. They go on the Great Board. */
export const isHeavy = (e: Entry) => !!(e.details?.cfd || e.details?.series?.length || e.details?.equations?.length || e.plotly_chart || e.metrics.length > 6);
export function ago(at: string | null): string {
  if (!at) return "";
  const d = new Date(at), m = (Date.now() - d.getTime()) / 60000;
  return m < 1 ? "just now" : m < 60 ? `${Math.floor(m)} min ago` : m < 1440 ? `${Math.floor(m / 60)} h ago` : d.toLocaleDateString(undefined, { day: "numeric", month: "short" });
}
