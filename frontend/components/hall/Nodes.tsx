"use client";

import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import Dots from "./Dots";
import type { Dot, OrbNode } from "./useNodes";
import Shader from "./Shader";
import { EYE_FRAG, EYE_VERT, GLYPH_FRAG, GLYPH_VERT, THREAD_FRAG, THREAD_VERT } from "./shaders";
import { HALL, ORB } from "./view";

const R = HALL.orbRadius;
const UP = new THREE.Vector3(0, 1, 0);

function Node({ node, index, hot, still, turn, button, eye }: { node: OrbNode; index: number; hot: boolean; still: boolean; turn: React.RefObject<{ yaw: number; pitch: number }>; button: (id: string) => HTMLElement | null | undefined; eye: React.RefObject<THREE.Vector3> }) {
  const group = useRef<THREE.Group>(null), thread = useRef<THREE.Mesh>(null), globe = useRef<THREE.Mesh>(null);
  const u = useMemo(() => ({ uTime: { value: 0 }, uIn: { value: 0 }, uHot: { value: 0 }, uSeed: { value: index * 0.37 }, uTone: { value: new THREE.Vector3(...node.tone) }, uBig: { value: node.kind === "topic" ? 1 : 0 }, uNeed: { value: 0 } }), [node.id, index]); // eslint-disable-line react-hooks/exhaustive-deps
  const home = useMemo(() => new THREE.Vector3(...node.at).multiplyScalar(R), [node]);
  const v = useMemo(() => ({ p: new THREE.Vector3(), e: new THREE.Euler(), q: new THREE.Quaternion() }), []);
  const born = useRef<number | null>(null);
  const isEye = node.kind === "eye";

  useFrame(({ camera, clock, size }, dt) => {
    born.current ??= clock.elapsedTime;
    const t = clock.elapsedTime, age = t - born.current - 0.25 - index * 0.12;
    const x = THREE.MathUtils.clamp(age / 0.7, 0, 1);
    u.uIn.value = still ? 1 : 1 - (1 - x) ** 3;
    u.uHot.value += ((hot ? 1 : 0) - u.uHot.value) * (still ? 1 : 1 - Math.exp(-dt * 10));
    if (!still) u.uTime.value = t;
    u.uNeed.value = node.waiting ? 1 : 0;
    // It grows out of the core, turns with the orb, and breathes a little.
    v.e.set(turn.current.pitch * 0.7, turn.current.yaw * 0.7, 0);
    v.p.copy(home).applyEuler(v.e).multiplyScalar(0.2 + 0.8 * u.uIn.value);
    if (!still && isEye) v.p.y += Math.sin(t * 0.7 + index * 1.9) * 0.012;
    const g = group.current!, s = node.size * (0.25 + 0.75 * u.uIn.value) * (1 + 0.14 * u.uHot.value);
    g.position.copy(v.p);
    g.scale.setScalar(s);
    g.quaternion.copy(camera.quaternion);
    if (globe.current) globe.current.rotation.set(0.35, u.uTime.value * 0.25, 0);
    const l = thread.current!, len = v.p.length();
    l.position.copy(v.p).multiplyScalar(0.5);
    l.scale.set(1, len, 1);
    l.quaternion.copy(v.q.setFromUnitVectors(UP, v.p.clone().normalize()));

    v.p.add(ORB);
    if (isEye) eye.current.copy(v.p);
    const b = button(node.id);
    if (b) {
      const far = v.p.distanceTo(camera.position), px = (node.size / far / Math.tan(((camera as THREE.PerspectiveCamera).fov * Math.PI) / 360)) * size.height * 0.5;
      v.p.project(camera);
      b.style.setProperty("--r", `${Math.max(px * 1.05, 14).toFixed(1)}px`);
      b.style.transform = `translate(${((v.p.x * 0.5 + 0.5) * size.width).toFixed(1)}px, ${((0.5 - v.p.y * 0.5) * size.height).toFixed(1)}px)`;
      b.style.opacity = u.uIn.value > 0.6 ? "1" : "0";
    }
  });

  return (
    <>
      <mesh ref={thread} renderOrder={7}>
        <cylinderGeometry args={[0.0045, 0.0045, 1, 6, 1, true]} />
        <Shader vertexShader={THREAD_VERT} fragmentShader={THREAD_FRAG} uniforms={u} transparent blending={THREE.AdditiveBlending} depthWrite={false} />
      </mesh>
      <group ref={group}>
        <mesh renderOrder={8}>
          <planeGeometry args={[4, 4]} />
          <Shader vertexShader={GLYPH_VERT} fragmentShader={GLYPH_FRAG} uniforms={u} defines={isEye ? { EYE: "" } : {}} transparent blending={THREE.CustomBlending} blendSrc={THREE.OneFactor} blendDst={THREE.OneMinusSrcAlphaFactor} depthWrite={false} depthTest={false} />
        </mesh>
        {isEye && (
          <mesh ref={globe} renderOrder={9}>
            <sphereGeometry args={[0.8, 48, 32]} />
            <Shader vertexShader={EYE_VERT} fragmentShader={EYE_FRAG} uniforms={u} transparent depthTest={false} depthWrite={false} />
          </mesh>
        )}
      </group>
    </>
  );
}

/** The named nodes inside the orb. The clickable part of each is a real button laid over it, placed from here. */
export default function Nodes({ nodes, dots, onDot, hot, ...rest }: { nodes: OrbNode[]; dots?: Dot[]; onDot?: (id: string | null) => void; hot: string | null; still: boolean; turn: React.RefObject<{ yaw: number; pitch: number }>; button: (id: string) => HTMLElement | null | undefined; eye: React.RefObject<THREE.Vector3> }) {
  return <group position={ORB}>{nodes.map((n, i) => <Node key={n.id} node={n} index={i} hot={hot === n.id} {...rest} />)}{dots && dots.length > 0 && <Dots dots={dots} still={rest.still} turn={rest.turn} onHot={onDot} />}</group>;
}
