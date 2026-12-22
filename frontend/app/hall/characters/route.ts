import { readdir, readFile, stat } from "fs/promises";
import path from "path";
import { onlyHere } from "../here";

export const dynamic = "force-dynamic";
const DIR = path.join(process.cwd(), "public", "models", "mine");

/** The owner's own characters, public/models/mine/<agent>.glb with an optional <agent>.json. Without parameters: which there are. ?of=<agent> gives the model. */
export async function GET(req: Request) {
  const no = onlyHere(req);
  if (no) return no;
  const of = new URL(req.url).searchParams.get("of");
  if (of !== null) {
    if (!/^[a-z0-9_]{1,32}$/.test(of)) return new Response(null, { status: 404 });
    try { return new Response(new Uint8Array(await readFile(path.join(/* turbopackIgnore: true */ DIR, `${of}.glb`))), { headers: { "Content-Type": "model/gltf-binary", "Cache-Control": "private, max-age=31536000, immutable" } }); }
    catch { return new Response(null, { status: 404 }); }
  }
  const out: Record<string, object> = {};
  for (const f of await readdir(DIR).catch(() => [] as string[])) {
    const name = /^([a-z0-9_]{1,32})\.glb$/.exec(f)?.[1];
    if (!name) continue;
    let look = {};
    try { look = JSON.parse(await readFile(path.join(/* turbopackIgnore: true */ DIR, `${name}.json`), "utf8")); } catch { /* it has none, or one that cannot be read: the usual behaviour */ }
    out[name] = { ...look, url: `/hall/characters?of=${name}&v=${Math.round((await stat(path.join(/* turbopackIgnore: true */ DIR, f))).mtimeMs)}` };
  }
  return Response.json(out, { headers: { "Cache-Control": "no-store" } });
}
