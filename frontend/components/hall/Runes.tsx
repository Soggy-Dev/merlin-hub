"use client";

import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo } from "react";
import * as THREE from "three";
import { placesOf } from "./HallCharacters";
import type { AgentInfo } from "../agents";
import { now, type Live } from "./live";
import { RUNE_FRAG, RUNE_VERT } from "./shaders";
import Shader from "./Shader";
import { STAGE } from "./stage";
import { HALL, LEDGER } from "./view";

/** The Elder Futhark as strokes: x 0 to 2, y 0 (top) to 4. */
const FUTHARK = [
  "0,0 0,4;0,1.6 1.8,0;0,2.8 1.8,1.2", "0,4 0,0 1.8,1.4 1.8,4", "0,0 0,4;0,0.9 1.6,2 0,3.1", "0,0 0,4;0,0 1.7,1.2;0,1.3 1.7,2.5", "0,4 0,0 1.7,1 0,2 1.8,4", "1.7,0.6 0.2,2 1.7,3.4",
  "0,0 2,4;2,0 0,4", "0,4 0,0 1.7,1 0,2", "0,0 0,4;2,0 2,4;0,1.4 2,2.6", "1,0 1,4;0.1,1.4 1.9,2.6", "1,0 1,4", "1.2,0 0.2,1 1.2,2;0.8,2 1.8,3 0.8,4",
  "1,0 1,4;1,0 1.9,0.9;1,4 0.1,3.1", "1.8,0.4 1.1,1 0.2,0 0.2,4 1.1,3 1.8,3.6", "1,0 1,4;0.1,0 1,1.5 1.9,0", "1.8,0 0.3,1.3 1.7,2.6 0.2,4", "1,0 1,4;0,1.2 1,0 2,1.2", "0,0 0,4;0,0 1.6,1 0,2 1.6,3 0,4",
  "0,4 0,0 1,1.3 2,0 2,4", "0,4 0,0 2,1.7;0,1.7 2,0 2,4", "0.4,0 0.4,4;0.4,0 1.7,1.3", "1,0.6 1.9,2 1,3.4 0.1,2 1,0.6", "0,0 0,4 2,0 2,4 0,0", "0.2,4 1.9,1.7 1,0.3 0.1,1.7 1.8,4",
];

/** Red holds the cut itself, green the glow around it. */
function runeTexture() {
  const w = 128, h = 160, c = document.createElement("canvas");
  c.width = w * FUTHARK.length; c.height = h;
  const g = c.getContext("2d")!;
  g.fillStyle = "#000"; g.fillRect(0, 0, c.width, h);
  g.globalCompositeOperation = "lighter"; g.lineCap = g.lineJoin = "round";
  FUTHARK.forEach((rune, i) => {
    const path = new Path2D();
    for (const s of rune.split(";")) s.split(" ").forEach((p, k) => { const [x, y] = p.split(",").map(Number), a = i * w + 38 + x * 26, b = 30 + y * 25; if (k) path.lineTo(a, b); else path.moveTo(a, b); });
    g.shadowColor = "#0f0"; g.shadowBlur = 22; g.strokeStyle = "#0c0"; g.lineWidth = 6; g.stroke(path);
    g.shadowBlur = 0; g.strokeStyle = "#f00"; g.lineWidth = 8; g.stroke(path);
  });
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.NoColorSpace;
  t.anisotropy = 16;
  t.wrapS = THREE.RepeatWrapping;
  return t;
}

const MID = (1.09 + HALL.tableRadius - 0.42) / 2 + 0.3, HALF = 0.17;

export default function Runes({ agents, live, still }: { agents: AgentInfo[] | null; live: React.RefObject<Live>; still: boolean }) {
  const places = useMemo(() => placesOf(agents ?? []), [agents]);
  const u = useMemo(() => ({ uRunes: { value: runeTexture() }, uTime: { value: 4 }, uBusy: { value: 0 }, uBurst: { value: 99 }, uWork: { value: 0 }, uAngle: { value: 0 }, uMid: { value: MID }, uHalf: { value: HALF }, uWake: STAGE.orb }), []);
  useEffect(() => () => u.uRunes.value.dispose(), [u]);
  useFrame((s, dt) => {
    const L = live.current, k = still ? 1 : 1 - Math.exp(-Math.min(dt, 0.05) * 2.4);
    if (!still) u.uTime.value = s.clock.elapsedTime;
    u.uBusy.value += ((L.busy ? 1 : 0) - u.uBusy.value) * k;
    u.uWork.value += ((L.worker ? 1 : 0) - u.uWork.value) * k;
    u.uBurst.value = still ? 99 : now() - L.burstAt;
    const from = L.worker && places.find((p) => p.who.id === L.worker);
    if (from) u.uAngle.value = THREE.MathUtils.degToRad(from.degrees);
    else if (L.worker) u.uAngle.value = Math.atan2(LEDGER.x, -(LEDGER.z + HALL.tableDistance));
  });
  return (
    <mesh position={[0, HALL.tableTop + 0.009, -HALL.tableDistance]} rotation={[-Math.PI / 2, 0, 0]} renderOrder={1}>
      <ringGeometry args={[MID - HALF, MID + HALF, 128, 1]} />
      <Shader vertexShader={RUNE_VERT} fragmentShader={RUNE_FRAG} uniforms={u} transparent premultipliedAlpha depthWrite={false} />
    </mesh>
  );
}
