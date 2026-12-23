"use client";

import { useLoader } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { useFrame } from "./frame";
import { useStones } from "./HallModel";
import { glowing } from "./Hearth";
import type { Live } from "./live";
import Scroll, { LIES } from "./Scroll";
import { fireMean, mirrors, STAGE, withDraco } from "./stage";
import { SHELF } from "./view";

/** Along the right wall past the vault's door, so that the door stands free down to the floor. */
const { at: AT, turn: TURN } = SHELF;
const TOP = 1.283;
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

/** The scroll shelf by the wall. The scroll of an entry that is archived or deleted flies off it; see Scroll.tsx. */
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
  const lies = useMemo(() => LIES(AT, TURN), []);

  useFrame((s) => {
    const f = fireMean(); wood.envMapIntensity = wood.userData.mirror * f; things.envMapIntensity = things.userData.mirror * f; webs.material.opacity = 0.085 * STAGE.hall.value;
    page.turn(still ? 0 : s.clock.elapsedTime);
  });
  return (
    <>
      <group position={AT} rotation={[0, TURN, 0]}><primitive object={gltf.scene} /><primitive object={webs} /><primitive object={page.mesh} /></group>
      <Scroll live={live} still={still} from={lies} />
    </>
  );
}
