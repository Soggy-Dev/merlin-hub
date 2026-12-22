import { readFile } from "fs/promises";
import { onlyHere } from "../here";

export const dynamic = "force-dynamic";
/** What the desktop launcher is doing right now (tools/launcher), for the opening to show. Empty when the hall was started another way. */
export async function GET(req: Request) {
  const no = onlyHere(req);
  if (no) return no;
  const file = process.env.MERLIN_BOOT_FILE;
  try {
    const s = JSON.parse((await readFile(/* turbopackIgnore: true */ file!, "utf8")).replace(/^\uFEFF/, ""));
    return Response.json({ step: String(s.step ?? ""), error: s.error ? String(s.error) : null }, { headers: { "Cache-Control": "no-store" } });
  } catch { return Response.json({}, { headers: { "Cache-Control": "no-store" } }); }
}
