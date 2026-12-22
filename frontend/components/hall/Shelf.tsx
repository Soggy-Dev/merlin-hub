"use client";

import { useFrame, useLoader } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { useStones } from "./HallModel";
import { glowing } from "./Hearth";
import { LAMP } from "./Lights";
import type { Live } from "./live";
import Shader from "./Shader";
import { BLAZE_FRAG, BLAZE_VERT, FIRE_FRAG, FIRE_VERT } from "./shaders";
import { blaze, chime, whoosh } from "./sound";
import { fireMean, mirrors, STAGE, withDraco } from "./stage";

export const AT = new THREE.Vector3(5.5, 0, -8.9), TURN = -0.72;
const TOP = 1.283;
const PULL = 0.35, FLY = 1.15, FIRE = 1.35, GONE = 3.5, EMBERS = 90;
const span = (t: number, a: number, b: number) => THREE.MathUtils.clamp((t - a) / (b - a), 0, 1), soft = (x: number) => x * x * (3 - 2 * x);
const rnd = (n: number) => { const s = Math.sin(n * 127.1 + 9.2) * 43758.5453; return s - Math.floor(s); };

/** Threads in the corners where nobody dusts: spokes, and rings that sag between them. */
function cobwebs() {
  const at: number[] = [], p = new THREE.Vector3(), web = (x: number, y: number, z: number, sx: number, sy: number, size: number, seed: number) => {
    const spoke = (i: number, r: number) => { const a = (i / 5) * Math.PI * 0.5, l = size * (0.75 + 0.45 * rnd(seed + i)); return p.set(x + sx * Math.cos(a) * l * r, y + sy * Math.sin(a) * l * r, z + 0.018 * Math.sin(r * 3 + i)).toArray(); };
    for (let i = 0; i <= 5; i++) at.push(...spoke(i, 0), ...spoke(i, 1));
    for (let r = 1; r < 7; r++) for (let i = 0; i < 5; i++) { const f = r / 7 + 0.03 * rnd(seed + r * 7 + i), a = spoke(i, f), b = spoke(i + 1, f), m = a.map((v, k) => (v + b[k]) / 2 + (k === 0 ? (x - (a[0] + b[0]) / 2) * 0.13 : k === 1 ? (y - (a[1] + b[1]) / 2) * 0.13 : 0)); if (rnd(seed * 3 + r * 5 + i) > 0.12) at.push(...a, ...m, ...m, ...b); }
  };
  web(-0.03, 1.17, 0.17, -1, -1, 0.17, 3); web(1.015, 0.86, 0.19, -1, -1, 0.19, 11); web(-1.015, 0.86, 0.19, 1, -1, 0.13, 23); web(0.905, TOP, 0.06, 1, 1, 0.13, 31); web(0.02, 0.47, 0.19, 1, -1, 0.11, 47);
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(at, 3));
  return new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: "#d8b890", transparent: true, opacity: 0.085, depthWrite: false }));
}

/** The open book on top reads itself: every ten seconds or so a page lifts, bends and falls to the other side. */
function leaf() {
  const N = 10, W = 0.172, H = 0.236, g = new THREE.PlaneGeometry(W, H, N, 1).rotateX(-Math.PI / 2), m = new THREE.MeshStandardMaterial({ color: "#a88f62", roughness: 0.85, side: THREE.DoubleSide }), mesh = new THREE.Mesh(g, m), p = g.getAttribute("position");
  mirrors(m, 0.3); glowing(m); mesh.position.set(-0.12, TOP + 0.036, 0.03);
  return { mesh, turn: (t: number) => {
    const n = Math.floor(t / 9.7), u = span(t / 9.7 - n, 0.55 + 0.25 * rnd(n), 0.75 + 0.25 * rnd(n)), k = soft(u); mesh.visible = u > 0 && u < 1; if (!mesh.visible) return;
    let x = 0, y = 0; for (let i = 0; i <= N; i++) { const s = i / N, a = Math.PI * k - 1.15 * Math.sin(Math.PI * k) * (s - 0.25) + 0.05 * Math.sin(t * 9) * s; if (i) { x += (Math.cos(a) * W) / N; y += (Math.max(Math.sin(a), -0.3) * W) / N; } for (const r of [0, 1]) p.setXYZ(i + r * (N + 1), x, Math.max(0, y), (r - 0.5) * H); }
    p.needsUpdate = true; g.computeVertexNormals();
  } };
}

/** The scroll shelf by the wall. An archived entry's scroll flies off it and goes up in flames; one that is restored comes back out of the fire. */
export default function Shelf({ live, still }: { live: React.RefObject<Live>; still: boolean }) {
  const gltf = useLoader(GLTFLoader, "/models/nook.glb", withDraco), stones = useStones();
  const { wood, things } = useMemo(() => {
    const wood = new THREE.MeshStandardMaterial({ ...stones("oak", 1.1), color: "#b9bb94", roughness: 0.85, vertexColors: true }), things = new THREE.MeshStandardMaterial({ roughness: 0.72, vertexColors: true });
    mirrors(wood, 0.3); mirrors(things, 0.35); glowing(wood); glowing(things);
    gltf.scene.traverse((o) => {
      const m = o as THREE.Mesh; if (!m.isMesh) return;
      m.material = m.name === "Things" ? things : wood; if (m.name === "Things") return;
      const p = m.geometry.getAttribute("position"), n = m.geometry.getAttribute("normal"), uv = new Float32Array(p.count * 2), up = m.name === "Posts"; // the grain runs along each board
      for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i), ax = Math.abs(n.getX(i)), ay = Math.abs(n.getY(i)), az = Math.abs(n.getZ(i)); if (up) uv.set([y, ax > az ? z : x], i * 2); else uv.set([ax > 0.8 ? z : x, ay > az ? z : y * 1.02 + 0.37], i * 2); }
      m.geometry.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
    });
    return { wood, things };
  }, [gltf, stones]);
  const webs = useMemo(cobwebs, []), page = useMemo(leaf, []);
  const scroll = useRef<THREE.Group>(null), fire = useRef<THREE.Mesh>(null), sparks = useRef<THREE.Points>(null), run = useRef({ t: -1, back: false, step: 0, from: new THREE.Vector3(), to: new THREE.Vector3() });
  const paperU = useMemo(() => ({ uBurn: { value: 0 }, uTime: { value: 0 }, uHue: { value: new THREE.Color(0.86, 0.72, 0.50) } }), []), waxU = useMemo(() => ({ uBurn: paperU.uBurn, uTime: paperU.uTime, uHue: { value: new THREE.Color(0.55, 0.05, 0.04) } }), [paperU]), blazeU = useMemo(() => ({ uTime: paperU.uTime, uPower: { value: 0 }, uSize: { value: 0.62 } }), [paperU]);
  const dust = useMemo(() => { const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(EMBERS * 3).fill(-50), 3)); return g; }, []);
  const v = useMemo(() => ({ a: new THREE.Vector3(), b: new THREE.Vector3() }), []);

  useFrame((s, dt) => {
    const L = live.current, r = run.current;
    const f = fireMean(); wood.envMapIntensity = wood.userData.mirror * f; things.envMapIntensity = things.userData.mirror * f; webs.material.opacity = 0.085 * STAGE.hall.value;
    page.turn(still ? 0 : s.clock.elapsedTime);
    if (still) { L.burns.length = 0; return; }
    if (r.t < 0) {
      if (!L.burns.length) { if (scroll.current!.visible) { scroll.current!.visible = fire.current!.visible = sparks.current!.visible = false; if (LAMP.spark) LAMP.spark.intensity = 0; } return; }
      r.back = L.burns.shift() === "back"; r.t = 0; r.step = 0; r.from.set(-0.26, 0.93, 0.2).applyAxisAngle(UP, TURN).add(AT);
    } else r.t += Math.min(dt, 0.05);
    if (!r.back && L.burns[0] === "back") { L.burns.shift(); r.back = true; r.t = GONE - Math.min(r.t, GONE); r.step = r.t > GONE - FLY ? 2 : 1; } // undone while it still burns: it comes back from there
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
      <group position={AT} rotation={[0, TURN, 0]}><primitive object={gltf.scene} /><primitive object={webs} /><primitive object={page.mesh} /></group>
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
