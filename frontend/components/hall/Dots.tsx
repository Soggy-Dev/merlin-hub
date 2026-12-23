"use client";

import { useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { useFrame } from "./frame";
import Shader from "./Shader";
import { DOT_FRAG, DOT_VERT, TWIG_FRAG, TWIG_VERT } from "./shaders";
import { placeTag, TAGS } from "./stage";
import type { Dot } from "./useNodes";
import { HALL } from "./view";

const R = HALL.orbRadius, REACH = 20; // how near the pointer has to come, in pixels

/** The entries inside the open orb, one point of light each. The one under the pointer is told to the page, which names it and opens it. */
export default function Dots({ dots, still, turn, onHot }: { dots: Dot[]; still: boolean; turn: React.RefObject<{ yaw: number; pitch: number }>; onHot?: (id: string | null) => void }) {
  const gl = useThree((s) => s.gl), group = useRef<THREE.Group>(null), born = useRef<number | null>(null), hot = useRef(-1), mouse = useRef({ x: 0, y: 0, on: false });
  const { points, twigs, places } = useMemo(() => {
    const places = dots.map((d) => new THREE.Vector3(...d.at).multiplyScalar(R)), a = (v: number[]) => new THREE.InstancedBufferAttribute(new Float32Array(v), 3);
    const each = { aAt: a(places.flatMap((p) => p.toArray())), aFrom: a(dots.flatMap((d) => d.from.map((x) => x * R))), aTone: a(dots.flatMap((d) => d.tone)), aInfo: a(dots.flatMap((d, i) => [i, d.needs ? 1 : 0, d.seed])) };
    const make = (corners: number[], index: number[] | null) => { const g = new THREE.InstancedBufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(corners, 3)); if (index) g.setIndex(index); for (const [k, v] of Object.entries(each)) g.setAttribute(k, v); g.instanceCount = dots.length; return g; };
    return { places, points: make([-1, -1, 0, 1, -1, 0, -1, 1, 0, 1, 1, 0], [0, 1, 2, 2, 1, 3]), twigs: make([0, 0, 0, 1, 0, 0], null) };
  }, [dots]);
  useEffect(() => () => { points.dispose(); twigs.dispose(); }, [points, twigs]);
  const u = useMemo(() => ({ uTime: { value: 0 }, uIn: { value: 0 }, uHot: { value: -1 }, uHotAmt: { value: 0 }, uPxAt: { value: 900 } }), []), v = useMemo(() => new THREE.Vector3(), []);

  useEffect(() => { // only over the scene itself: whatever lies on top of it has its own say
    const move = (e: PointerEvent) => { const box = gl.domElement.getBoundingClientRect(); mouse.current = { x: e.clientX - box.left, y: e.clientY - box.top, on: e.target === gl.domElement }; };
    window.addEventListener("pointermove", move); window.addEventListener("pointerdown", move, true);
    return () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerdown", move, true); };
  }, [gl]);
  useEffect(() => { hot.current = -1; onHot?.(null); return () => onHot?.(null); }, [dots, onHot]);

  useFrame(({ camera, clock, size }, dt) => {
    born.current ??= clock.elapsedTime;
    const x = THREE.MathUtils.clamp((clock.elapsedTime - born.current - 0.55) / 0.9, 0, 1), g = group.current!, m = mouse.current;
    u.uIn.value = still ? 1 : 1 - (1 - x) ** 3; if (!still) u.uTime.value = clock.elapsedTime;
    gl.getDrawingBufferSize(v as unknown as THREE.Vector2); u.uPxAt.value = v.y;
    g.rotation.set(turn.current.pitch * 0.7, turn.current.yaw * 0.7, 0); g.updateMatrixWorld();
    let best = -1, near = REACH;
    if (m.on && x > 0.8) places.forEach((p, i) => { v.copy(p).applyMatrix4(g.matrixWorld).project(camera); const d = Math.hypot((v.x * 0.5 + 0.5) * size.width - m.x, (0.5 - v.y * 0.5) * size.height - m.y) - (i === hot.current ? 4 : 0); if (d < near) { near = d; best = i; } });
    if (best !== hot.current) { hot.current = best; onHot?.(best < 0 ? null : dots[best].id); }
    if (best >= 0) { u.uHot.value = best; placeTag("entry", v.copy(places[best]).applyMatrix4(g.matrixWorld), camera, size); const el = TAGS.get("entry"); if (el) el.dataset.below = String(v.project(camera).y > 0.45); }
    u.uHotAmt.value += ((best >= 0 ? 1 : 0) - u.uHotAmt.value) * (still ? 1 : 1 - Math.exp(-dt * 14));
  });

  return (
    <group ref={group}>
      <lineSegments geometry={twigs} frustumCulled={false} renderOrder={7}><Shader vertexShader={TWIG_VERT} fragmentShader={TWIG_FRAG} uniforms={u} transparent blending={THREE.AdditiveBlending} depthWrite={false} depthTest={false} /></lineSegments>
      <mesh geometry={points} frustumCulled={false} renderOrder={7.5}><Shader vertexShader={DOT_VERT} fragmentShader={DOT_FRAG} uniforms={u} transparent blending={THREE.AdditiveBlending} depthWrite={false} depthTest={false} /></mesh>
    </group>
  );
}
