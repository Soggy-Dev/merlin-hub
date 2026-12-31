/** What stays on this PC, and who may use its graphics card. The owner's own switches: the hub takes them only from the hall and the dashboard. */
const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

/** held: it mentions export control or a military use and waits for an answer. cleared: the owner said it isn't. controlled: no cloud model sees it. */
export type ExportState = "" | "held" | "cleared" | "controlled";
export interface Guarded { export_state?: ExportState; export_topic?: boolean; export_words?: string }
/** Neither audited in the cloud nor shown to cloud agents. */
export const staysHere = (e: Guarded) => e.export_state === "held" || e.export_state === "controlled";
export const ASK_EXPORT = { no: "It isn’t", yes: "It is, keep it on this PC" };

async function ask<T>(path: string, body?: unknown, method = body ? "POST" : "GET"): Promise<T> {
  let r: Response;
  try { r = await fetch(`${API_URL}${path}`, { method, headers: body ? { "Content-Type": "application/json" } : undefined, body: body ? JSON.stringify(body) : undefined }); } catch { throw new Error("The hub can’t be reached."); }
  const out = await r.json().catch(() => null);
  if (!r.ok) throw new Error(typeof out?.detail === "string" ? `${out.detail}.` : `It didn’t work (error ${r.status}).`);
  return out as T;
}
export const setExport = (id: string, to: "cleared" | "controlled") => ask(`/api/submissions/${id}`, { export: to }, "PATCH");
/** A whole project: every entry under this topic, also the ones that are still to come. */
export const setExportTopic = (topic: string, on: boolean) => ask<{ topics: string[] }>("/api/export-topics", { topic, on });
export interface Kept { topics: string[]; hold: boolean }
export const readKept = () => ask<Kept>("/api/export-topics");
/** Whether a new entry that mentions export control or a military use waits for an answer. */
export const setHold = (on: boolean) => ask<{ hold: boolean }>("/api/export-hold", { on });

export interface Card { free: boolean; why: string; manual: "auto" | "paused"; kind: string; name: string; resumes_at: string | null }
export const readCard = () => ask<Card>("/api/gpu");
export const switchCard = (to: Card["manual"]) => ask<Card>("/api/gpu", { to });
/** Who has the graphics card, in one short sentence. */
export function cardLine(c: Card): string {
  if (c.free) return "The local models may use the graphics card.";
  const again = c.resumes_at ? ` The local models come back at ${new Date(c.resumes_at).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })}.` : "";
  return `${c.why}.${again || (c.manual === "paused" ? "" : " The local models wait.")}`;
}
