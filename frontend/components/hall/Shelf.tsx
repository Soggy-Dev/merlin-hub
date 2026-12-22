"use client";

import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { LAMP } from "./Lights";
import type { Live } from "./live";
import Shader from "./Shader";
import { BLAZE_FRAG, BLAZE_VERT, FIRE_FRAG, FIRE_VERT } from "./shaders";
import { blaze, chime, whoosh } from "./sound";
import { fireMean, mirrors, STAGE } from "./stage";

const AT = new THREE.Vector3(5.5, 0, -8.9), TURN = -0.72, WIDE = 2.1, TALL = 1.24, DEEP = 0.42;
const PULL = 0.35, FLY = 1.15, FIRE = 1.35, GONE = 3.5, EMBERS = 90;
const span = (t: number, a: number, b: number) => THREE.MathUtils.clamp((t - a) / (b - a), 0, 1), soft = (x: number) => x * x * (3 - 2 * x);
const rnd = (n: number) => { const s = Math.sin(n * 127.1 + 9.2) * 43758.5453; return s - Math.floor(s); };

/** The scroll shelf by the wall. An archived entry's scroll flies off it and goes up in flames; one that is restored comes back out of the fire. */
export default function Shelf({ live, still }: { live: React.RefObject<Live>; still: boolean }) {
  const { boards, rolls, wood, paper } = useMemo(() => {
    const wood = new THREE.MeshStandardMaterial({ color: "#4a2f18", roughness: 0.8, envMapIntensity: 0.2 }), paper = new THREE.MeshStandardMaterial({ color: "#cbb084", roughness: 0.85 });
    mirrors(wood, 0.25); mirrors(paper, 0.3);
    const boxes: [number, number, number, number, number, number][] = [[0, TALL, 0, WIDE + 0.12, 0.06, DEEP + 0.06], [0, 0.05, 0, WIDE + 0.08, 0.1, DEEP], [0, TALL / 2, -DEEP / 2, WIDE, TALL, 0.03]];
    for (const s of [-1, 1]) boxes.push([(s * WIDE) / 2, TALL / 2, 0, 0.06, TALL, DEEP]);
    for (let i = 1; i < 4; i++) boxes.push([-WIDE / 2 + (WIDE * i) / 4, TALL / 2, 0, 0.035, TALL, DEEP - 0.04]);
    for (let i = 1; i < 3; i++) boxes.push([0, 0.08 + ((TALL - 0.1) * i) / 3, 0, WIDE, 0.035, DEEP - 0.02]);
    const boards = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), wood, boxes.length), m = new THREE.Matrix4(), q = new THREE.Quaternion();
    boxes.forEach(([x, y, z, a, b, c], i) => boards.setMatrixAt(i, m.compose(new THREE.Vector3(x, y, z), q, new THREE.Vector3(a, b, c))));
    const spots: [number, number, number][] = [];
    for (let c = 0; c < 4; c++) for (let r = 0; r < 3; r++) for (let k = 0; k < 5; k++) if (rnd(c * 40 + r * 9 + k) < 0.82) spots.push([-WIDE / 2 + (WIDE * (c + 0.5)) / 4 + ((k % 3) - 1) * 0.125 + (k > 2 ? 0.062 : 0), 0.155 + ((TALL - 0.1) * r) / 3 + (k > 2 ? 0.105 : 0), 0.02 + rnd(c + r * 7 + k * 3) * 0.05]);
    const rolls = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.054, 0.054, 0.36, 14), paper, spots.length); q.setFromEuler(new THREE.Euler(Math.PI / 2, 0, 0));
    spots.forEach(([x, y, z], i) => { rolls.setMatrixAt(i, m.compose(new THREE.Vector3(x, y, z), q, new THREE.Vector3(1, 1, 1))); rolls.setColorAt(i, new THREE.Color().setScalar(0.72 + 0.4 * rnd(i * 5))); });
    boards.receiveShadow = rolls.receiveShadow = false;
    return { boards, rolls, wood, paper };
  }, []);
  const scroll = useRef<THREE.Group>(null), fire = useRef<THREE.Mesh>(null), sparks = useRef<THREE.Points>(null), run = useRef({ t: -1, back: false, step: 0, from: new THREE.Vector3(), to: new THREE.Vector3() });
  const paperU = useMemo(() => ({ uBurn: { value: 0 }, uTime: { value: 0 }, uHue: { value: new THREE.Color(0.86, 0.72, 0.50) } }), []), waxU = useMemo(() => ({ uBurn: paperU.uBurn, uTime: paperU.uTime, uHue: { value: new THREE.Color(0.55, 0.05, 0.04) } }), [paperU]), blazeU = useMemo(() => ({ uTime: paperU.uTime, uPower: { value: 0 }, uSize: { value: 0.62 } }), [paperU]);
  const dust = useMemo(() => { const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(EMBERS * 3).fill(-50), 3)); return g; }, []);
  const v = useMemo(() => ({ a: new THREE.Vector3(), b: new THREE.Vector3() }), []);

  useFrame((s, dt) => {
    const L = live.current, r = run.current;
    wood.emissive.setRGB(0.05, 0.022, 0.008).multiplyScalar(fireMean() * STAGE.hall.value); paper.emissive.setRGB(0.16, 0.09, 0.035).multiplyScalar(fireMean() * STAGE.hall.value);
    if (still) { L.burns.length = 0; return; }
    if (r.t < 0) {
      if (!L.burns.length) { if (scroll.current!.visible) { scroll.current!.visible = fire.current!.visible = sparks.current!.visible = false; if (LAMP.spark) LAMP.spark.intensity = 0; } return; }
      r.back = L.burns.shift() === "back"; r.t = 0; r.step = 0; r.from.set(-0.26, 0.93, 0.2).applyAxisAngle(UP, TURN).add(AT);
    } else r.t += Math.min(dt, 0.05);
    // Wherever the viewer is, it burns in front of them.
    v.a.set(0, 0, -1).applyQuaternion(s.camera.quaternion); v.b.set(0, 1, 0).applyQuaternion(s.camera.quaternion);
    r.to.copy(s.camera.position).addScaledVector(v.a, 2.7).addScaledVector(v.b, -0.42);
    const t = r.back ? GONE - r.t : r.t, cue = (n: number, at: number, act: () => void) => { if (r.step === n && r.t >= at) { r.step++; act(); } };
    if (r.back) { cue(0, 0.05, () => blaze(1.2)); cue(1, GONE - FLY, () => whoosh(0.9)); cue(2, GONE - 0.1, chime); }
    else { cue(0, 0.1, () => whoosh(1)); cue(1, FIRE - 0.15, () => blaze(1.8)); }
    const g = scroll.current!, k = soft(span(t, PULL * 0.4, FLY)), burn = span(t, FIRE, GONE - 0.25);
    g.visible = t < GONE - 0.2; g.position.lerpVectors(r.from, r.to, k); g.position.y += Math.sin(k * Math.PI) * 0.75 + Math.sin(t * 3) * 0.02;
    g.rotation.set(k * 6.7 + t * 0.35, TURN * (1 - k) + 0.4 * k, k * (Math.PI / 2 + 6) + Math.sin(t * 2) * 0.1); g.scale.setScalar(1 + 0.75 * k);
    paperU.uBurn.value = burn; paperU.uTime.value = s.clock.elapsedTime;
    const heat = soft(span(t, FIRE - 0.2, FIRE + 0.25)) * (1 - soft(span(t, GONE - 0.75, GONE - 0.1)));
    fire.current!.visible = heat > 0; fire.current!.position.copy(g.position); fire.current!.position.y -= 0.16; blazeU.uPower.value = heat; blazeU.uSize.value = 0.42 + 0.26 * heat;
    if (LAMP.spark) { LAMP.spark.color.set("#ff8a35"); LAMP.spark.position.copy(g.position).addScaledVector(v.a, -0.5); LAMP.spark.intensity = heat * (7 + 2 * Math.sin(t * 23) * Math.sin(t * 13)); }
    const p = dust.getAttribute("position") as THREE.BufferAttribute; sparks.current!.visible = t > FIRE - 0.1;
    if (sparks.current!.visible) {
      for (let i = 0; i < EMBERS; i++) { const born = FIRE + rnd(i) * (GONE - FIRE - 0.5), age = t - born; if (age < 0) p.setXYZ(i, 0, -50, 0); else { const a = rnd(i + 200) * 6.28, o = 0.1 + age * (0.12 + 0.3 * rnd(i + 90)); p.setXYZ(i, r.to.x + Math.cos(a) * o + Math.sin(age * 5 + i) * 0.03, r.to.y + age * (0.35 + 0.6 * rnd(i + 50)), r.to.z + Math.sin(a) * o); } }
      p.needsUpdate = true; (sparks.current!.material as THREE.PointsMaterial).opacity = Math.max(0, 1 - span(t, GONE - 0.5, GONE + 0.35));
    }
    if (r.t > GONE + (r.back ? 0 : 0.4)) r.t = -1;
  });
  return (
    <>
      <group position={AT} rotation={[0, TURN, 0]}><primitive object={boards} /><primitive object={rolls} /></group>
      <group ref={scroll} visible={false}>
        <mesh renderOrder={10}><cylinderGeometry args={[0.054, 0.054, 0.36, 28, 24]} /><Shader vertexShader={FIRE_VERT} fragmentShader={FIRE_FRAG} uniforms={paperU} side={THREE.DoubleSide} transparent depthTest={false} /></mesh>
        <mesh renderOrder={10.1}><cylinderGeometry args={[0.058, 0.058, 0.05, 28, 4]} /><Shader vertexShader={FIRE_VERT} fragmentShader={FIRE_FRAG} uniforms={waxU} transparent depthTest={false} /></mesh>
      </group>
      <mesh ref={fire} visible={false} renderOrder={9} frustumCulled={false}><planeGeometry args={[2, 2]} /><Shader vertexShader={BLAZE_VERT} fragmentShader={BLAZE_FRAG} uniforms={blazeU} transparent blending={THREE.AdditiveBlending} depthWrite={false} depthTest={false} /></mesh>
      <points ref={sparks} visible={false} geometry={dust} frustumCulled={false} renderOrder={9}><pointsMaterial color="#ff9a45" size={0.028} transparent opacity={0} blending={THREE.AdditiveBlending} depthWrite={false} /></points>
    </>
  );
}
const UP = new THREE.Vector3(0, 1, 0);
