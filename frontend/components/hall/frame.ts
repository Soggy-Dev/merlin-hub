import { useFrame as each, type RenderCallback } from "@react-three/fiber";
import { SAFE } from "./vault/safe";

/** The hall's own frames. Nobody sees the hall from inside the vault, so everything in it stands still until the viewer is back. */
export const useFrame = (does: RenderCallback, order?: number) => each((s, dt, f) => { if (!SAFE.inside) does(s, dt, f); }, order);
