import { HERE } from "./voice";

/** Tells the briefing program that something broke in the hall. It writes that down with this computer's memory, and answers whether the hall may load itself anew: once, until it is opened again. */
export async function broke(what: "error" | "picture", error: string): Promise<boolean> {
  try {
    const r = await fetch(`${HERE}/crash`, { method: "POST", cache: "no-store", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ what, error: error.slice(0, 1500) }), signal: AbortSignal.timeout(8000) });
    return r.ok && !!(await r.json()).again;
  } catch { return false; } // not running: then the owner decides
}
