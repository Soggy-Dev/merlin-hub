"use client";

import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import type { AgentInfo } from "../agents";
import { placesOf } from "./HallCharacters";
import { now, type Live } from "./live";
import { chime, blaze, shimmer } from "./sound";
import { awakeOf, isReady, progress, showAll, STAGE } from "./stage";

/** Shared with the page: whether everything outside the scene is ready, and whether the viewer has asked to go straight in. */
export interface Door { hub: boolean; skip: boolean; again: boolean }
export type Act = "dark" | "waiting" | "title" | "open";
const N = STAGE.lit.value.length;

/**
 * The opening is the loading screen. Torches are lit as the hall really loads, one for each twelfth of it; walls, council and orb appear
 * when they can be drawn without a pause. Until everything is ready the hall stays as it is, burning quietly, for as long as it takes.
 */
export default function Opening({ agents, door, live, still, onAct }: { agents: AgentInfo[] | null; door: React.RefObject<Door>; live: React.RefObject<Live>; still: boolean; onAct: (a: Act) => void }) {
  const st = useRef({ act: "dark" as Act, lit: 0, next: 0.35, t: 0, council: -1, orb: -1, candles: -1, boards: -1, title: -1 });
  const order = useMemo(() => [...placesOf(agents ?? []).sort((a, b) => a.degrees - b.degrees).map((p) => p.who.id), ...(agents ?? []).filter((a) => a.place === "table").map((a) => a.id), "GEMMA"], [agents]);
  useFrame((_, dt) => {
    const q = st.current;
    if (q.act === "open") return;
    const D = door.current, all = isReady("hall") && isReady("council") && isReady("events") && D.hub, say = (a: Act) => { if (q.act !== a) { q.act = a; onAct(a); } };
    if (still) { if (all) { showAll(); say("open"); } return; }
    const fast = D.skip && all ? 7 : D.again ? 1.9 : 1, step = Math.min(dt, 0.05) * fast;
    q.t += step;

    // Torches, nearest first. The last pair waits for the last of the loading.
    const due = Math.min(N, Math.floor(progress() * N + 0.001) + (q.t > 0.35 ? 1 : 0));
    if (q.lit < due && q.t >= q.next) { q.lit++; q.next = q.t + (q.lit % 2 ? 0.12 : 0.30); if (q.lit % 2) blaze(0.7); }
    const lit = STAGE.lit.value;
    for (let i = 0; i < q.lit; i++) lit[i] = lit[i] === 0 ? 0.05 : lit[i] < 1.32 && lit[i] >= 0 && !caught[i] ? Math.min(1.33, lit[i] + step * 4.2) : ((caught[i] = true), lit[i] + (1 - lit[i]) * (1 - Math.exp(-step * 3.4)));

    if (isReady("hall")) STAGE.hall.value = Math.min(1, STAGE.hall.value + step / 1.9);
    if (q.t > 0.8 && q.act === "dark" && !all) say("waiting");
    if (isReady("council") && STAGE.hall.value > 0.55 && q.lit > 3) {
      if (q.council < 0) { q.council = 0; shimmer(); }
      q.council += step;
      order.forEach((id, i) => { awakeOf(id).value = THREE.MathUtils.clamp((q.council - i * 0.24) / 1.15, 0, 1); });
      STAGE.candles.value.forEach((_, i, a) => { a[i] = THREE.MathUtils.clamp((q.council - 0.3 - i * 0.1) / 0.5, 0, 1); });
    }
    // Only now, with nothing left to wait for, does the orb wake.
    if (all && q.council > (D.again ? 0.6 : 0.24 * order.length + 0.5)) { // from the second visit on it does not wait for everyone to be seated
      if (q.orb < 0) { q.orb = 0; chime(); live.current.gulpAt = now() + 0.55 / fast; say("title"); }
      q.orb += step;
      STAGE.orb.value = THREE.MathUtils.smootherstep(q.orb, 0, 1.7);
      STAGE.boards.value = THREE.MathUtils.clamp((q.orb - 1.1) / 1.5, 0, 1);
      const settle = THREE.MathUtils.clamp((q.orb - (D.again ? 1 : 2.2)) / 2.4, 0, 1);
      STAGE.cam = settle * settle * settle * (settle * (settle * 6 - 15) + 10);
      if (settle === 1) { showAll(); say("open"); }
    }
  }, -2);
  return null;
}
const caught: boolean[] = [];
