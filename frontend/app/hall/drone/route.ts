import { readFile } from "fs/promises";
import path from "path";
import { onlyHere } from "../here";

export const dynamic = "force-dynamic";
/** The owner's own aircraft for the table, made by tools/drone/update.py and kept out of Git. ?model gives the shape, otherwise its description. */
export async function GET(req: Request) {
  const no = onlyHere(req);
  if (no) return no;
  const model = new URL(req.url).searchParams.has("model"), dir = process.env.MERLIN_DRONE_DIR || path.join(process.cwd(), "..", "local", "drone");
  try {
    const file = await readFile(path.join(/* turbopackIgnore: true */ dir, model ? "drone.glb" : "drone.json"));
    return new Response(new Uint8Array(file), { headers: { "Content-Type": model ? "model/gltf-binary" : "application/json", "Cache-Control": model ? "private, max-age=31536000, immutable" : "no-store" } });
  } catch { return new Response(null, { status: 204 }); } // none made yet: the table stays clear
}
