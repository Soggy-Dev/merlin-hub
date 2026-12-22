import { readFile } from "fs/promises";
import { freemem, totalmem } from "os";
import { onlyHere } from "../here";

export const dynamic = "force-dynamic";
/** How full this computer's memory is, and from where on the hall gives up its 3D (MERLIN_LIGHT_AT percent, 90 unless set, 0 for never). */
export async function GET(req: Request) {
  const no = onlyHere(req);
  if (no) return no;
  const total = totalmem();
  let free = freemem();
  try { free = 1024 * Number((await readFile("/proc/meminfo", "utf8")).match(/MemAvailable:\s+(\d+)/)![1]); } catch { /* not Linux: the first figure is right */ }
  const set = Number(process.env.MERLIN_LIGHT_AT ?? 90);
  return Response.json({ used: Math.round((1 - free / total) * 100), freeGB: +(free / 2 ** 30).toFixed(1), totalGB: +(total / 2 ** 30).toFixed(1), limit: Number.isFinite(set) ? set : 90 }, { headers: { "Cache-Control": "no-store" } });
}
