"use client";

import { useFrame, useLoader, useThree } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { DRACOLoader } from "three/examples/jsm/loaders/DRACOLoader.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import type { AgentInfo } from "../agents";
import { now, type Live } from "./live";
import { LEDGER } from "./view";

const draco = new DRACOLoader().setDecoderPath("/draco/");

/** GitHub's place: an iron-bound book on the table. Its cover lifts and light comes out while a push is written into it. */
export default function Ledger({ who, hot, still, live, onHover, labels }: { who: AgentInfo; hot: boolean; still: boolean; live: React.RefObject<Live>; onHover: (id: string, over: boolean) => void; labels: React.RefObject<HTMLElement | null> }) {
  const gltf = useLoader(GLTFLoader, `/models/${who.model}.glb`, (l) => l.setDRACOLoader(draco));
  const { scene, camera, size } = useThree();
  const open = useRef(0), light = useRef<THREE.PointLight>(null), tmp = useMemo(() => new THREE.Vector3(), []);
  const { root, cover, glow, mats } = useMemo(() => {
    const root = gltf.scene, mats = new Set<THREE.MeshStandardMaterial>();
    root.traverse((o) => { const m = o as THREE.Mesh; if (m.isMesh) { m.castShadow = m.receiveShadow = true; mats.add(m.material as THREE.MeshStandardMaterial); } });
    return { root, cover: root.getObjectByName("Cover"), glow: [...mats].find((m) => m.name === "glow"), mats };
  }, [gltf]);

  useFrame((s, dt) => {
    const L = live.current, since = now() - (L.thanks[who.id] ?? -99), writing = since < 5 || L.worker === who.id;
    const goal = writing ? 0.62 + (still ? 0 : 0.05 * Math.sin(s.clock.elapsedTime * 2.6)) : hot ? 0.16 : 0;
    open.current += (goal - open.current) * (still ? 1 : 1 - Math.exp(-Math.min(dt, 0.05) * (writing ? 3.2 : 5)));
    if (cover) cover.rotation.z = open.current;
    for (const m of mats) if (scene.environment && m.envMap !== scene.environment) { m.envMap = scene.environment; m.envMapIntensity = 1.9; m.needsUpdate = true; }
    if (glow) { glow.emissive.set("#ff9a3c"); glow.emissiveIntensity = Math.min(open.current * 5, 2.4); }
    if (light.current) light.current.intensity = open.current * 2.6;
    if (hot && labels.current) {
      tmp.set(LEDGER.x, LEDGER.y + 0.34 + open.current * 0.5, LEDGER.z).project(camera);
      labels.current.style.setProperty("--agent", `${((tmp.x * 0.5 + 0.5) * size.width).toFixed(1)}px, ${((0.5 - tmp.y * 0.5) * size.height).toFixed(1)}px`);
    }
  });

  return (
    <group position={LEDGER} rotation={[0, 0.34, 0]} onPointerOver={(e) => { e.stopPropagation(); onHover(who.id, true); }} onPointerOut={() => onHover(who.id, false)}>
      <primitive object={root} />
      <pointLight ref={light} position={[0.2, 0.28, 0]} color="#ffa04a" intensity={0} distance={2.4} decay={2} />
    </group>
  );
}
