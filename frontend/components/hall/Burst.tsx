"use client";

import { useThree } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { useFrame } from "./frame";
import { LAMP } from "./Lights";
import { now, type Live } from "./live";
import Shader from "./Shader";
import { BURST_FRAG, BURST_VERT } from "./shaders";

const COUNT = 150;
/** What flies when someone is clicked, and a short light in their colour, wherever live.spark says. Everyone has a kind of their own. */
export default function Burst({ live, still }: { live: React.RefObject<Live>; still: boolean }) {
  const gl = useThree((s) => s.gl), mesh = useRef<THREE.Points>(null);
  const u = useMemo(() => ({ uAge: { value: 9 }, uPx: { value: 1000 }, uFrom: { value: new THREE.Vector3() }, uWide: { value: 1 }, uKind: { value: 0 }, uHue: { value: new THREE.Color("#ffb060") } }), []);
  const geo = useMemo(() => {
    const g = new THREE.BufferGeometry(), a = new Float32Array(COUNT * 4); for (let i = 0; i < a.length; i++) { const s = Math.sin(i * 91.7 + 4.1) * 43758.5453; a[i] = s - Math.floor(s); }
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(COUNT * 3), 3)); g.setAttribute("aSeed", new THREE.BufferAttribute(a, 4)); return g;
  }, []);
  useFrame(() => {
    const k = live.current.spark, age = k && !still ? now() - k.at : 9;
    mesh.current!.visible = age >= 0 && age < 2.6;
    if (!mesh.current!.visible || !k) return;
    u.uAge.value = age; u.uFrom.value.copy(k.pos); u.uHue.value.set(k.hue); u.uWide.value = k.wide; u.uKind.value = k.kind; u.uPx.value = gl.domElement.height;
    if (LAMP.spark && !live.current.burns.length) { LAMP.spark.color.set(k.hue); LAMP.spark.position.copy(k.pos); LAMP.spark.position.y += 0.25; LAMP.spark.intensity = age < 1.7 ? 7 * Math.exp(-age * 3.2) : 0; }
  });
  return <points ref={mesh} visible={false} geometry={geo} frustumCulled={false} renderOrder={8}><Shader vertexShader={BURST_VERT} fragmentShader={BURST_FRAG} uniforms={u} transparent blending={THREE.AdditiveBlending} depthWrite={false} /></points>;
}
