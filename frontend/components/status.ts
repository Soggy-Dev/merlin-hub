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
    label: "UNVERIFIED",
    text: "text-amber-400",
    chip: "bg-amber-500/15 text-amber-300 border border-amber-500/40",
    dot: "#f59e0b",
    needsAudit: true,
  },
};

export function statusStyle(status: string): StatusStyle {
  return STYLES[status] ?? { ...STYLES.UNVERIFIED, label: status };
}
