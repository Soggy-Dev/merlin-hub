"use client";

import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import Shader from "./Shader";
import { WIPE_FRAG, WIPE_VERT } from "./shaders";

export type Gate = "shut" | "opening" | "open" | "closing";

/** How far through the portal we are (0 in the orb, 1 on the other side). The camera reads it too. */
export interface Passage { t: number }
const SECONDS = 2.6, WAIT = 0.4; // the fall stops here, just before the hall starts to burn away, until the other side can be seen
export const diveOf = (t: number) => { const x = THREE.MathUtils.clamp(t / 0.72, 0, 1); return x * x * x * (x * (6 * x - 15) + 10); };

/**
 * Burns the hall away from the node outwards. The canvas itself turns transparent where it has burnt,
 * so whatever lies behind it shows through the hole.
 */
export default function Portal({ gate, passage, eye, still, beyond, onThrough, onBack }: { gate: Gate; passage: React.RefObject<Passage>; eye: React.RefObject<THREE.Vector3>; still: boolean; beyond: React.RefObject<boolean>; onThrough: () => void; onBack: () => void }) {
  const mesh = useRef<THREE.Mesh>(null);
  const u = useMemo(() => ({ uT: { value: 0 }, uTime: { value: 0 }, uAspect: { value: 1 }, uAt: { value: new THREE.Vector2(0.5, 0.5) }, uHold: { value: 0 } }), []);
  const p = useMemo(() => new THREE.Vector3(), []);
  useFrame(({ camera, clock, size, scene }, dt) => {
    scene.visible = gate !== "open"; // nobody can see the hall from the other side
    const w = passage.current, way = gate === "opening" ? 1 : gate === "closing" ? -1 : 0;
    const wait = way > 0 && !still && !beyond.current;
    if (way) {
      const pace = wait ? THREE.MathUtils.clamp((WAIT - w.t) / 0.2, 0, 1) : 1; // it slows down rather than stopping
      w.t = still ? (way > 0 ? 1 : 0) : THREE.MathUtils.clamp(w.t + (way * pace * Math.min(dt, 0.05)) / (way > 0 ? SECONDS : SECONDS * 0.62), 0, 1);
      if (w.t === 1 && way > 0) onThrough();
      if (w.t === 0 && way < 0) onBack();
    }
    u.uT.value = THREE.MathUtils.clamp((w.t - 0.42) / 0.58, 0, 1);
    u.uHold.value += ((wait && w.t > 0.16 ? 1 : 0) - u.uHold.value) * (1 - Math.exp(-Math.min(dt, 0.05) * (wait ? 2.2 : 3.4)));
    if (u.uHold.value < 0.004) u.uHold.value = 0;
    u.uTime.value = clock.elapsedTime;
    u.uAspect.value = size.width / size.height;
    p.copy(eye.current).project(camera);
    u.uAt.value.set(THREE.MathUtils.clamp(p.x * 0.5 + 0.5, 0.1, 0.9), THREE.MathUtils.clamp(p.y * 0.5 + 0.5, 0.1, 0.9));
    mesh.current!.visible = u.uT.value > 0 || u.uHold.value > 0;
  });
  return (
    <mesh ref={mesh} frustumCulled={false} renderOrder={100} visible={false}>
      <planeGeometry args={[2, 2]} />
      <Shader
        vertexShader={WIPE_VERT} fragmentShader={WIPE_FRAG} uniforms={u} transparent depthTest={false} depthWrite={false}
        blending={THREE.CustomBlending} blendSrc={THREE.OneFactor} blendDst={THREE.SrcAlphaFactor} blendSrcAlpha={THREE.ZeroFactor} blendDstAlpha={THREE.SrcAlphaFactor}
      />
    </mesh>
  );
}
