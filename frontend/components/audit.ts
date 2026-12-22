const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const at = (iso: string) => new Date(iso).toLocaleString(undefined, { weekday: "long", hour: "numeric", minute: "2-digit" });

/** Asks for one audit. `started` is false when none runs; `say` tells of a daily cap that is reached, or why nothing started. */
export async function startAudit(id: string): Promise<{ started: boolean; say: string }> {
  try {
    const r = await fetch(`${API_URL}/api/submissions/${id}/audit`, { method: "POST" }), out = await r.json().catch(() => null);
    if (r.ok) return { started: true, say: out?.notice ? `${out.notice} The caps start again ${at(out.resets_at)}.` : "" };
    if (r.status === 409 && /already running/.test(out?.detail)) return { started: true, say: "" };
    if (r.status === 429 && out?.detail?.message) return { started: false, say: `The audit didn’t start. ${out.detail.message} You can try again ${at(out.detail.again_at)}.` };
    return { started: false, say: typeof out?.detail === "string" ? `${out.detail}.` : `The audit didn’t start (error ${r.status}).` };
  } catch {
    return { started: false, say: "The audit didn’t start: can’t reach the hub." };
  }
}
