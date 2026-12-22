import { onlyHere } from "../here";

export const dynamic = "force-dynamic";
let last: { at: number; state: Promise<"online" | "offline"> } | null = null;
/** Knocks at the public address without a token. The gateway refuses that with 401, and only it does: anything else means that no agent gets through. */
async function knock(host: string): Promise<"online" | "offline"> {
  try { return (await fetch(`https://${host}/mcp`, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}", cache: "no-store", redirect: "manual", signal: AbortSignal.timeout(8000) })).status === 401 ? "online" : "offline"; } catch { return "offline"; }
}
/** Whether agents outside this computer can reach the hub. "none": no public address is set up (MERLIN_MCP_HOST, passed on by tools/launcher). */
export async function GET(req: Request) {
  const no = onlyHere(req);
  if (no) return no;
  const host = (process.env.MERLIN_MCP_HOST ?? "").trim().replace(/^https?:\/\//, "").replace(/\/.*$/, "");
  if (host && (!last || Date.now() - last.at > 10_000)) last = { at: Date.now(), state: knock(host) };
  return Response.json({ state: host ? await last!.state : "none" }, { headers: { "Cache-Control": "no-store" } });
}
