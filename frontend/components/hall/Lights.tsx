"use client";

import { useFrame } from "@react-three/fiber";
import * as THREE from "three";
import FLAMES from "./flames.json";
import { now, type Live } from "./live";
import { shown as MUSIC } from "./music";
import { STAGE } from "./stage";
import { BOARDS } from "./board";
import { HALL, LEDGER, ORB } from "./view";

const GREAT = BOARDS.find((b) => b.id === "great")!.pos;

/** Every lamp in the hall. They are all here from the first frame, dark until they are wanted: adding one later would rebuild every material. */
export const LAMP: Partial<Record<"orb" | "day" | "letter" | "book" | "spark", THREE.PointLight>> = {};
const near = FLAMES.slice(2, 6), fires: THREE.PointLight[] = [];
const keep = (k: keyof typeof LAMP) => (l: THREE.PointLight | null) => { if (l) LAMP[k] = l; };

function smoothNoise(t: number, seed: number) {
  const h = (n: number) => { const s = Math.sin(n * 127.1 + seed * 311.7) * 43758.5453; return s - Math.floor(s); };
  const i = Math.floor(t), f = t - i, u = f * f * (3 - 2 * f);
  return h(i) + (h(i + 1) - h(i)) * u;
}
/** Around 1, the way a torch wavers. */
export const flicker = (t: number, seed: number) => 0.86 + 0.18 * smoothNoise(t * 4.1, seed) + 0.1 * smoothNoise(t * 9.7, seed + 5);

export default function Lights({ live, still }: { live: React.RefObject<Live>; still: boolean }) {
  useFrame((s) => {
    const t = still ? 0 : s.clock.elapsedTime;
    const far = s.camera.position.z < -15; // near the back wall, the lamps of the front bays light the Great Board instead
    fires.forEach((l, i) => { const p = near[i], g = i % 2 ? 1 : -1; if (far) l.position.set(GREAT[0] + g * (i < 2 ? 3.9 : 1.6), GREAT[1] + (i < 2 ? 2 : 0.4), GREAT[2] + (i < 2 ? 2.2 : 4.6)); else l.position.set(p[0] * 0.94, p[1] + 0.2, p[2]); l.intensity = 9 * flicker(t, i * 3 + 2) ** 2 * STAGE.lit.value[i + 2]; });
    if (LAMP.orb) LAMP.orb.intensity = STAGE.orb.value * (19 + (still ? 0 : 12 * MUSIC.beat) + 1.6 * Math.sin(t * 0.8) + (still ? 0 : 26 * Math.exp(-Math.max(0, now() - live.current.gulpAt) * 2.2)));
  });
  return (
    <>
      <pointLight ref={keep("orb")} position={[ORB.x, ORB.y, ORB.z]} color="#ff8a35" intensity={0} distance={13} decay={2} castShadow shadow-mapSize={[1024, 1024]} shadow-bias={-0.002} shadow-normalBias={0.03} shadow-radius={5} />
      {near.map((p, i) => <pointLight key={i} ref={(l) => { if (l) fires[i] = l; }} position={[p[0] * 0.94, p[1] + 0.2, p[2]]} color="#ff9040" intensity={0} distance={9} decay={2} />)}
      <pointLight ref={keep("day")} position={[-(HALL.halfWidth - 1.55), 1.55, -(HALL.firstPier + HALL.bay * (HALL.doorBay + 0.5)) + 0.3]} color="#e6f0ff" intensity={0} distance={15} decay={1.7} />
      <pointLight ref={keep("letter")} color="#ffb060" intensity={0} distance={7} decay={2} />
      <pointLight ref={keep("spark")} color="#ffb060" intensity={0} distance={3.4} decay={2} />
      <pointLight ref={keep("book")} position={[LEDGER.x + 0.2, LEDGER.y + 0.28, LEDGER.z]} color="#ffa04a" intensity={0} distance={2.4} decay={2} />
    </>
  );
}
