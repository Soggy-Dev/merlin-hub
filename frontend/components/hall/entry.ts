/** Turns a stored entry into what the results view shows. Everything here is picked or trimmed from the record; nothing is worked out or invented. */
export interface Metric { label: string; value: number; unit?: string }
export interface Entry {
  id: string; created_at: string | null; source_agent: string; domain: string; title: string; summary: string; audit_status: string; executive_summary: string;
  metrics: Metric[]; discrepancies: string[]; trends: string[]; next_steps: string[]; python_verification_output: string; plotly_chart: unknown; files: string[];
  triage_warning?: string; archived: boolean; is_test: boolean; is_baseline: boolean;
}

export type Tone = "green" | "red" | "amber" | "grey";
const NOT_YET = { say: "Not audited yet", tone: "grey", audited: false } as const;
export const verdictOf = (status: string): { say: string; tone: Tone; audited: boolean } =>
  status === "VERIFIED" ? { say: "Verified", tone: "green", audited: true }
  : status === "DISCREPANCY_FOUND" ? { say: "Discrepancy found", tone: "red", audited: true }
  : status === "MISMATCH_DETECTED" ? { say: "Mismatch found", tone: "red", audited: true }
  : status === "UNVERIFIED" ? { say: "Could not be verified", tone: "amber", audited: true }
  : NOT_YET;

const AGENTS: Record<string, string> = { CLAUDE: "Claude", CLAUDE_CODE: "Claude Code", CHATGPT: "ChatGPT", CODEX: "Codex", GITHUB: "GitHub", INBOX: "the inbox", USER: "you" };
export const agentName = (a: string) => AGENTS[a] ?? "an unknown sender";

const words = (s: string) => s.trim().split(/\s+/);
/** The auditor's opening sentence, cut to twelve words. The full text is in the counsel below it. */
export function headlineOf(text: string, most = 12): string {
  const first = (text.trim().match(/^[\s\S]*?[.!?](?=\s+[A-Z“"]|$)/)?.[0] ?? text.trim()).replace(/[.]$/, "");
  let w = words(first);
  if (w.length > most) w = words(first.replace(/\s*\([^()]*\)/g, "")); // asides go first
  return w.length <= most ? w.join(" ") : `${w.slice(0, most).join(" ").replace(/[,;:(–—-]+$/, "")}…`;
}

/** A verdict of "discrepancy" is headed by the discrepancy, not by the auditor's opening line, which often starts with what went right. */
export function findingOf(e: Entry): string {
  const text = verdictOf(e.audit_status).tone === "red" && e.discrepancies[0] ? e.discrepancies[0] : e.executive_summary || e.title;
  const name = text.match(/^([^:.!?]{8,90}):\s/)?.[1];
  return name && words(name).length <= 12 && text === e.discrepancies[0] ? name : headlineOf(text);
}

export interface Stat { label: string; value?: number; unit?: string; word?: string }
const GAPS: [RegExp, string][] = [
  [/\bunmeasured\b|\bnot (?:yet |been )*measured\b|\bno [^.;,]{0,40}\bmeasured\b/i, "Not measured"],
  [/\buntested\b|\bnot (?:yet |been )*tested\b|\bno [^.;,]{0,40}\btested\b/i, "Not tested"],
  [/\black(?:s|ing)\b/i, "Missing"],
];
/** What the auditor says is still missing, in the auditor's own words. */
function gapOf(e: Entry): Stat | null {
  for (const [find, word] of GAPS)
    for (const text of [e.executive_summary, ...e.discrepancies])
      for (const clause of text.split(/(?<=[.;])\s+|;\s|—|,\s(?=yet|but|with|and\s)/)) if (find.test(clause)) {
        const clean = clause.replace(/^(?:however|but|yet|and|with|additionally),?\s/i, ""), cut = clean.split(/,\s/), short = cut[0].length > 24 && find.test(cut[0]) ? cut[0] : clean;
        const w = words((short[0].toUpperCase() + short.slice(1)).replace(/[.;,]+$/, ""));
        return { word, label: w.length > 13 ? `${w.slice(0, 13).join(" ")}…` : w.join(" ") };
      }
  return null;
}
/** Up to three figures, in the order they were given. Figures the chart already draws are left to the chart when there are enough others. */
export function statsOf(e: Entry, drawn: number[]): Stat[] {
  const all = e.metrics.filter((m) => typeof m.value === "number" && Number.isFinite(m.value) && m.label);
  const gap = verdictOf(e.audit_status).audited ? gapOf(e) : null, most = gap ? 2 : 3;
  const fresh = all.filter((m) => !drawn.some((d) => Math.abs(d - m.value) < 1e-9));
  const pick = (fresh.length >= most ? fresh : [...fresh, ...all.filter((m) => !fresh.includes(m))]).slice(0, most);
  return gap ? [...pick, gap] : pick;
}
