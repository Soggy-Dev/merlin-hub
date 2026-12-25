const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const at = (iso: string) => new Date(iso).toLocaleString(undefined, { weekday: "long", hour: "numeric", minute: "2-digit" });

/** neon: with the dearer model. approve_usd: the owner saw that it can cost this much, and said yes. */
export interface AuditWish { neon?: boolean; approve_usd?: number }
/** Asks for one audit. `started` is false when none runs; `say` tells of a daily cap that is reached, or why nothing started. */
export async function startAudit(id: string, wish: AuditWish = {}): Promise<{ started: boolean; say: string }> {
  try {
    const r = await fetch(`${API_URL}/api/submissions/${id}/audit`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(wish) }), out = await r.json().catch(() => null);
    if (r.ok) return { started: true, say: out?.notice ? `${out.notice} The caps start again ${at(out.resets_at)}.` : "" };
    if (r.status === 409 && /already running/.test(out?.detail)) return { started: true, say: "" };
    if (r.status === 429 && out?.detail?.message) return { started: false, say: `The audit didn’t start. ${out.detail.message} You can try again ${at(out.detail.again_at)}.` };
    return { started: false, say: typeof out?.detail === "string" ? `${out.detail}.` : `The audit didn’t start (error ${r.status}).` };
  } catch {
    return { started: false, say: "The audit didn’t start: can’t reach the hub." };
  }
}

/** Asks one of the owner's plans for a second opinion. Empty when it is in, otherwise why not. */
export async function askOpinion(id: string, by: string): Promise<string> {
  try {
    const r = await fetch(`${API_URL}/api/submissions/${id}/opinion`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ by }) });
    return r.ok ? "" : String((await r.json().catch(() => null))?.detail ?? `No answer (error ${r.status}).`);
  } catch { return "Can’t reach the hub."; }
}

/** Has Grok look something up on the web. The hub files the answer as an entry; `why` says why there is none, `notice` that Gemini did it because Grok's free week is full. */
export async function askGrok(question: string): Promise<{ id: string; why: string; notice: string }> {
  try {
    const r = await fetch(`${API_URL}/api/research`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question }) }), out = await r.json().catch(() => null);
    return r.ok ? { id: String(out?.submission_id ?? ""), why: "", notice: String(out?.notice ?? "") } : { id: "", notice: "", why: typeof out?.detail === "string" ? out.detail : `The hub said no (error ${r.status}).` };
  } catch { return { id: "", notice: "", why: "Can’t reach the hub." }; }
}

/** How full a plan is, in percent, as the provider's own program says. `estimate`: worked out here, because Grok's couldn't be read. `stopped`: whose limit is reached, and until when. */
export interface PlanUse { state: "known" | "estimate" | "unknown" | "reading"; read_at: string; stopped: string; windows: { kind: "5HR" | "WEEKLY"; used: number; left: number; resets_at: string }[] }
/** What today has used of the owner's allowances. Of the free key Google doesn't say how full it is: `per_day` is what M.E.R.L.I.N. allows itself. */
export interface Usage {
  google_plan?: PlanUse;
  grok?: Partial<PlanUse> & { runs: number; new: number; cached: number; max_steps: number }; // tokens since midnight, tests left out
  free_key?: { used: number; left: number; per_day: number; kept_for_spoken: number; left_for_audits: number; spoken: number; used_up: boolean; resets_at: string };
}
export const usageToday = async (): Promise<Usage> => { try { const r = await fetch(`${API_URL}/api/usage`); return r.ok ? await r.json() : {}; } catch { return {}; } };

/** What /api/audit/status says. */
export interface AuditInfo {
  auto_audit_enabled: boolean; gemini_configured: boolean; resets_at: string; audits_in_flight: string[]; left_today: { free: number; paid: number };
  paid: { ready: boolean; problem: string; spent_usd: number; estimated_usd?: number; cap_usd: number; stop_usd: number; stopped: boolean; requests: number };
  models: { model: string; paid: boolean; calls_today: number; failed_today: number; daily_cap: number | null; cooldown_seconds: number; available: boolean }[];
}
export const auditInfo = async (): Promise<AuditInfo | null> => { try { const r = await fetch(`${API_URL}/api/audit/status`); return r.ok ? await r.json() : null; } catch { return null; } };
export const dollars = (n: number) => (n > 0 && n < 0.995 ? `${(n * 100).toFixed(n < 0.1 ? 1 : 0).replace(/\.0$/, "")} cents` : `$${n.toFixed(2)}`);
/** This month's money and what is left today, in one or two short sentences. */
export function moneyLine(i: AuditInfo): string {
  const free = i.gemini_configured ? `${i.left_today.free} on the free key` : "", spent = `$${i.paid.spent_usd.toFixed(2)} of $${i.paid.cap_usd.toFixed(2)}${i.paid.estimated_usd ? `, ${dollars(i.paid.estimated_usd)} of it estimated` : ""}`;
  if (!i.paid.ready) return `Audits left today: ${free || "none"}. No paid key yet, so drone work waits.`;
  return `Audits this month: ${spent}. ${i.paid.stopped ? `The paid ones are stopped until next month. Left today: ${free || "none"}.` : `Left today: ${[`${i.left_today.paid} paid`, free].filter(Boolean).join(", ")}.`}`;
}
