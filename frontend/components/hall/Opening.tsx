"use client";

import { useRef } from "react";
import { useFrame } from "./frame";
import { chime } from "./sound";
import { allReady, showAll, STAGE } from "./stage";

/** Shared with the page: whether everything outside the scene is ready. */
export interface Door { hub: boolean }
export type Act = "loading" | "open";
const LONGEST = 8; // seconds the boards may take before the hall opens without them

/** The hall loads behind a plain dark page. When it can be drawn without a pause and the boards are written, all of it is there at once and the page fades. */
export default function Opening({ door, onAct }: { door: React.RefObject<Door>; onAct: (a: Act) => void }) {
  const st = useRef({ waited: 0, drawn: 0 });
  useFrame((_, dt) => {
    const q = st.current;
    if (q.drawn > 4 || !allReady() || !door.current.hub) return;
    if (!STAGE.open) { STAGE.boards.value = 1; q.waited += Math.min(dt, 0.1); if (!STAGE.written && q.waited < LONGEST) return; showAll(); } // the boards are only written once they may be seen
    if (++q.drawn === 5) { chime(); onAct("open"); } // a few whole frames first, so the fade itself never stutters
  }, -2);
  return null;
}
