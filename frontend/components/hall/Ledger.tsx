"use client";

import { useLoader } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { useFrame } from "./frame";
import type { AgentInfo } from "../agents";
import { now, type Live } from "./live";
import { slap } from "./sound";
import { LAMP } from "./Lights";
import { awakeOf, fireMean, mirrors, placeTag, withDraco } from "./stage";
import { LEDGER } from "./view";

/** GitHub's place: an iron-bound book on the table. Its cover lifts and light comes out while a push is written into it. */
export default function Ledger({ who, hot, still, live, onHover, onPick }: { who: AgentInfo; hot: boolean; still: boolean; live: React.RefObject<Live>; onHover: (id: string, over: boolean) => void; onPick: (id: string) => void }) {
  const gltf = useLoader(GLTFLoader, who.look.url, withDraco);
  const open = useRef(0), body = useRef<THREE.Group>(null), awake = awakeOf(who.id), tmp = useMemo(() => new THREE.Vector3(), []);
  const { root, cover, glow, mats } = useMemo(() => {
    const root = gltf.scene, mats = new Set<THREE.MeshStandardMaterial>();
    root.traverse((o) => { const m = o as THREE.Mesh; if (m.isMesh) { m.castShadow = m.receiveShadow = true; mirrors(m.material as THREE.Material, 1.9); mats.add(m.material as THREE.MeshStandardMaterial); } });
    return { root, cover: root.getObjectByName("Cover"), glow: [...mats].find((m) => m.name === "glow"), mats };
  }, [gltf]);

  const poked = useRef<number | undefined>(undefined);
  useFrame((s, dt) => {
    const L = live.current, since = now() - (L.thanks[who.id] ?? -99), writing = since < 5 || now() - (L.poke[who.id] ?? -99) < 2.6 || L.worker === who.id;
    const poke = L.poke[who.id]; if (poke !== undefined && poke !== poked.current) { poked.current = poke; if (!still) { slap(0.6); L.spark = { at: now() + 0.15, pos: new THREE.Vector3(LEDGER.x + 0.1, LEDGER.y + 0.2, LEDGER.z), hue: who.color, wide: 1, kind: 8 }; } } // a few leaves fly up
    const goal = writing ? 0.62 + (still ? 0 : 0.05 * Math.sin(s.clock.elapsedTime * 2.6)) : hot ? 0.16 : 0;
    open.current += (goal - open.current) * (still ? 1 : 1 - Math.exp(-Math.min(dt, 0.05) * (writing ? 3.2 : 5)));
    if (cover) cover.rotation.z = open.current;
    for (const m of mats) m.envMapIntensity = 1.9 * fireMean();
    if (glow) { glow.emissive.set("#ff9a3c"); glow.emissiveIntensity = Math.min(open.current * 5, 2.4); }
    if (LAMP.book) LAMP.book.intensity = open.current * 2.6;
    body.current!.visible = awake.value > 0.01; body.current!.position.y = LEDGER.y + 0.5 * (1 - awake.value) ** 2;
    tmp.set(LEDGER.x, LEDGER.y + 0.34 + open.current * 0.5, LEDGER.z);
    if (hot) placeTag("name", tmp, s.camera, s.size);
    placeTag(`card-${who.id}`, tmp, s.camera, s.size);
  });

  return (
    <group ref={body} position={LEDGER} onClick={(e) => { e.stopPropagation(); onPick(who.id); }} rotation={[0, 0.34, 0]} onPointerOver={(e) => { e.stopPropagation(); onHover(who.id, true); }} onPointerOut={() => onHover(who.id, false)}>
      <primitive object={root} />
    </group>
  );
}
