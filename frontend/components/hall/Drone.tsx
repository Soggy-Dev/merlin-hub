"use client";

import { useFrame, useLoader } from "@react-three/fiber";
import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import type { Live } from "./live";
import Shader from "./Shader";
import { GLASS_VERT, PAD_FRAG } from "./shaders";
import { mirrors, placeTag, STAGE, withDraco } from "./stage";
import { HALL, type Pose } from "./view";

export interface DroneInfo { file: string; saved: number; size_mm: number[]; parts: { name: string; size_mm: number[] }[] }
/** The owner's newest aircraft, if tools/drone/update.py has made one. undefined while asking, null when there is none. */
export function useDrone() {
  const [drone, set] = useState<DroneInfo | null | undefined>(undefined);
  useEffect(() => {
    let gone = false;
    const ask = async () => { try { const r = await fetch("/hall/drone", { cache: "no-store" }); const d = r.status === 200 ? ((await r.json()) as DroneInfo) : null; if (!gone) set((was) => (was && d && was.saved === d.saved && was.file === d.file ? was : d)); } catch { if (!gone) set((was) => was ?? null); } };
    void ask();
    const again = setInterval(ask, 60_000); // a newer file is picked up while the hall is open
    return () => { gone = true; clearInterval(again); };
  }, []);
  return drone;
}

const LONG = 1.3, AT = new THREE.Vector3(0.12, HALL.tableTop + 0.44, -HALL.tableDistance + 0.62);
export const DRONE_POSE: Pose = { pos: new THREE.Vector3(0.12, 2.35, -HALL.tableDistance + 3.0), at: new THREE.Vector3(0.12, HALL.tableTop + 0.5, -HALL.tableDistance + 0.6) };

/** It hovers over the middle of the table and turns slowly. Opened, its components move apart and are named. */
export default function Drone({ info, open, hot, still, live, onHover, onPick }: { info: DroneInfo; open: boolean; hot: boolean; still: boolean; live: React.RefObject<Live>; onHover: (id: string, over: boolean) => void; onPick: () => void }) {
  const gltf = useLoader(GLTFLoader, `/hall/drone?model&v=${info.saved}`, withDraco);
  const { root, parts, mats } = useMemo(() => {
    const root = new THREE.Group(), mats: THREE.MeshStandardMaterial[] = [];
    const parts = info.parts.flatMap((p, i) => {
      const src = gltf.scene.getObjectByName(THREE.PropertyBinding.sanitizeNodeName(p.name)) ?? gltf.scene.children[i];
      const mesh = (src as THREE.Mesh)?.isMesh ? (src as THREE.Mesh) : (src?.getObjectByProperty("isMesh", true) as THREE.Mesh | undefined);
      if (!mesh) return [];
      const body = i === 0, camera = /camera|gimbal|pod/i.test(p.name);
      const m = new THREE.MeshStandardMaterial({ color: body ? "#cfc9bf" : camera ? "#3a3f46" : "#b9b3a8", roughness: 0.42, metalness: camera ? 0.5 : 0.12, side: THREE.DoubleSide, emissive: "#ff9a3c", emissiveIntensity: 0 });
      mirrors(m, 1.7); mats.push(m);
      const o = new THREE.Mesh(mesh.geometry, m);
      mesh.geometry.computeBoundingBox();
      const mid = mesh.geometry.boundingBox!.getCenter(new THREE.Vector3()), way = mid.clone();
      if (body) way.set(0, 0, 0); else way.normalize().multiplyScalar(0.17).add(mid.clone().multiplyScalar(0.28)).add(new THREE.Vector3(0, mid.y < -0.03 ? -0.05 : 0.03, 0));
      const small = mesh.geometry.boundingBox!.getSize(new THREE.Vector3()).length() < 0.2; // little ones go further, so that their names stay apart
      if (small && Math.abs(mid.z) > 0.01) way.add(new THREE.Vector3(mid.y < 0 ? 0.1 : -0.02, mid.y < 0 ? -0.02 : 0.08, Math.sign(mid.z) * 0.12));
      root.add(o);
      return [{ o, mid, way, name: p.name }];
    });
    return { root, parts, mats };
  }, [gltf, info]);
  const ship = useRef<THREE.Group>(null), pad = useMemo(() => ({ uTime: { value: 0 }, uPower: { value: 0 } }), []), st = useRef({ apart: 0, turn: 0.55, hot: 0 }), v = useMemo(() => new THREE.Vector3(), []);
  useFrame((s, dt) => {
    const g = ship.current!, q = st.current, step = Math.min(dt, 0.05), ease = (k: number) => (still ? 1 : 1 - Math.exp(-step * k)), t = still ? 0 : s.clock.elapsedTime;
    q.apart += ((open ? 1 : 0) - q.apart) * ease(3.2); q.hot += ((hot || open ? 1 : 0) - q.hot) * ease(7);
    if (!still) q.turn += step * (open ? 0.10 : 0.26 + 0.9 * (live.current.busy ? 0.3 : 0));
    const wake = STAGE.boards.value;
    g.visible = wake > 0.01; g.rotation.set(Math.sin(t * 0.7) * 0.03 + 0.10, q.turn, Math.sin(t * 0.9) * 0.04 * (1 - q.apart));
    g.position.set(AT.x, AT.y + Math.sin(t * 1.2) * 0.022 + 0.10 * q.apart - 0.3 * (1 - wake), AT.z); g.scale.setScalar(LONG * (0.6 + 0.4 * wake) * (1 + 0.04 * q.hot));
    for (const p of parts) p.o.position.copy(p.way).multiplyScalar(q.apart);
    for (const m of mats) { m.emissiveIntensity = 0.035 + 0.05 * q.hot + (1 - wake) * 1.5; m.envMapIntensity = m.userData.mirror * wake; }
    if (!still) pad.uTime.value = t; pad.uPower.value = wake * (0.75 + 0.5 * q.hot);
    if (open) { g.updateMatrixWorld(); for (const p of parts) placeTag(`part-${p.name}`, v.copy(p.mid).multiplyScalar(1.12).add(p.o.position).applyMatrix4(g.matrixWorld), s.camera, s.size); }
    if (hot) placeTag("name", v.copy(AT).setY(AT.y + 0.34), s.camera, s.size);
  });
  return (
    <>
      <mesh position={[AT.x, HALL.tableTop + 0.014, AT.z]} rotation={[-Math.PI / 2, 0, 0]} renderOrder={2}>
        <planeGeometry args={[1.9, 1.9]} />
        <Shader vertexShader={GLASS_VERT} fragmentShader={PAD_FRAG} uniforms={pad} transparent blending={THREE.AdditiveBlending} depthWrite={false} />
      </mesh>
      <group ref={ship} onPointerOver={(e) => { e.stopPropagation(); onHover("DRONE", true); }} onPointerOut={() => onHover("DRONE", false)} onClick={(e) => { e.stopPropagation(); onPick(); }}>
        <primitive object={root} />
      </group>
    </>
  );
}
