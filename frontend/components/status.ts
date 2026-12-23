import { dollars } from "./audit";

// One place for how each audit_status looks. A deferred or skipped audit is NOT a finding about the work.
export interface StatusStyle {
  label: string;
  text: string; // text colour for list rows
  chip: string; // pill classes for the detail header
  dot: string; // HUD node colour
  needsAudit: boolean; // offer "Run audit"
}

const STYLES: Record<string, StatusStyle> = {
  VERIFIED: {
    label: "VERIFIED",
    text: "text-emerald-400",
    chip: "bg-emerald-500/15 text-emerald-300 border border-emerald-500/40",
    dot: "#10b981",
    needsAudit: false,
  },
  DISCREPANCY_FOUND: {
    label: "DISCREPANCY_FOUND",
    text: "text-rose-400",
    chip: "bg-rose-500/15 text-rose-300 border border-rose-500/40",
    dot: "#f43f5e",
    needsAudit: false,
  },
  MISMATCH_DETECTED: {
    label: "MISMATCH_DETECTED",
    text: "text-rose-400",
    chip: "bg-rose-500/15 text-rose-300 border border-rose-500/40",
    dot: "#f43f5e",
    needsAudit: false,
  },
  AUDIT_DEFERRED: {
    label: "AUDIT_DEFERRED",
    text: "text-sky-400",
    chip: "bg-sky-500/15 text-sky-300 border border-sky-500/40",
    dot: "#38bdf8",
    needsAudit: true,
  },
  AUDIT_SKIPPED: {
    label: "AUDIT_SKIPPED",
    text: "text-slate-400",
    chip: "bg-slate-600/20 text-slate-300 border border-slate-500/40",
    dot: "#64748b",
    needsAudit: true,
  },
  UNVERIFIED: {
    label: "NOT CONFIRMED",
    text: "text-amber-400",
    chip: "bg-amber-500/15 text-amber-300 border border-amber-500/40",
    dot: "#f59e0b",
    needsAudit: true,
  },
};

export function statusStyle(status: string): StatusStyle {
  return STYLES[status] ?? { ...STYLES.UNVERIFIED, label: status };
}

/** "gemini-4-hydrogen" reads as Gemini 4 Hydrogen; other names stay as they are. */
export const modelName = (id: string) => (id.startsWith("gemini-") ? id.split("-").map((w) => w[0].toUpperCase() + w.slice(1)).join(" ") : id);
/** Who audited an entry, and what each model that didn't answer said, one line each. Empty when no audit was tried. */
export function auditedBy(e: { audit_status: string; audit_model?: string; audit_light?: boolean; audit_cost_usd?: number; audit_note?: string; audit_tries?: { model: string; problem: string }[] }): string[] {
  const done = !["AUDIT_DEFERRED", "AUDIT_SKIPPED", "PENDING"].includes(e.audit_status), tries = e.audit_tries ?? [];
  const cost = e.audit_cost_usd ? ` on the paid key, for ${dollars(e.audit_cost_usd)}` : "";
  const who = e.audit_model ? `${e.audit_light ? "Checked by" : "Audited by"} ${modelName(e.audit_model)}${e.audit_light ? ", a lighter model that no longer does audits" : cost}.` : done ? (tries.length ? "No model finished this audit." : "Which model audited this wasn’t kept at the time.") : tries.length ? "No model could audit it yet." : "";
  return [who, ...tries.map((t) => `${modelName(t.model)} didn’t answer: ${t.problem.replace(/[.…]?$/, (x) => x || ".")}`), e.audit_note ?? ""].filter(Boolean);
}
