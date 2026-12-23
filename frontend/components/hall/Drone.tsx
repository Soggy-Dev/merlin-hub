"use client";

import { useLoader } from "@react-three/fiber";
import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { useFrame } from "./frame";
import type { Live } from "./live";
import Shader from "./Shader";
import { GLASS_VERT, PAD_FRAG } from "./shaders";
import { mirrors, placeTag, STAGE, withDraco } from "./stage";
import { HALL, ORB, type Pose } from "./view";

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

/** Matte white paint that stays white in firelight, or woven carbon. */
function paint(m: THREE.MeshStandardMaterial, carbon: boolean) {
  m.onBeforeCompile = (sh) => {
    sh.vertexShader = "varying vec3 vSkin;\n" + sh.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\n vSkin=position;");
    sh.fragmentShader = "varying vec3 vSkin;\n" + sh.fragmentShader;
    if (carbon) sh.fragmentShader = sh.fragmentShader.replace("#include <color_fragment>", `#include <color_fragment>
      { vec2 w=vec2(vSkin.x+vSkin.y*0.6,vSkin.z+vSkin.y*0.8)*150.0; vec2 c=floor(w), f=fract(w)-0.5; float over=step(1.5,mod(c.x+c.y,4.0)); // two over, two under
        float thread=0.55+0.9*(over>0.5?1.0-4.0*f.x*f.x:1.0-4.0*f.y*f.y)*mix(0.6,1.0,over); diffuseColor.rgb*=mix(1.0,thread*1.5,1.0-smoothstep(0.25,1.1,max(fwidth(w.x),fwidth(w.y)))); }`);
    sh.fragmentShader = sh.fragmentShader.replace("#include <opaque_fragment>", `{ float l=dot(outgoingLight,vec3(0.36,0.52,0.12)); outgoingLight=mix(outgoingLight,l*vec3(0.95,1.0,1.08)*${carbon ? "1.0" : "1.38"},${carbon ? "0.55" : "0.74"}); }
      #include <opaque_fragment>`);
  };
  m.customProgramCacheKey = () => `drone-${carbon}`;
}
/** Its outline seen from above, blurred: the soft shadow it throws on the table. */
function shade(all: THREE.BufferGeometry[]) {
  const box = new THREE.Box3(); for (const g of all) { g.computeBoundingBox(); box.union(g.boundingBox!); }
  const mid = box.getCenter(new THREE.Vector3()), size = box.getSize(new THREE.Vector3()), wide = Math.max(size.x, size.z) * 1.35, N = 256, sharp = document.createElement("canvas"), c = document.createElement("canvas"); sharp.width = sharp.height = c.width = c.height = N;
  const g = sharp.getContext("2d")!, X = (x: number) => ((x - mid.x) / wide + 0.5) * N, Z = (z: number) => ((z - mid.z) / wide + 0.5) * N;
  g.beginPath();
  for (const geo of all) {
    const p = geo.getAttribute("position"), ix = geo.index, n = ix ? ix.count : p.count, at = (i: number) => (ix ? ix.getX(i) : i);
    for (let i = 0; i < n; i += 3) { const [a, b, d] = [at(i), at(i + 1), at(i + 2)], ax = X(p.getX(a)), az = Z(p.getZ(a)), bx = X(p.getX(b)), bz = Z(p.getZ(b)), dx = X(p.getX(d)), dz = Z(p.getZ(d)); if ((bx - ax) * (dz - az) - (bz - az) * (dx - ax) <= 0.02) continue; g.moveTo(ax, az); g.lineTo(bx, bz); g.lineTo(dx, dz); }
  }
  g.fill(); g.lineWidth = 1.5; g.stroke();
  const to = c.getContext("2d")!; to.filter = "blur(7px)"; to.drawImage(sharp, 0, 0);
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace; return { tex, wide, mid };
}

/** It hovers over the middle of the table and turns slowly. Opened, its components move apart and are named. */
export default function Drone({ info, open, hot, still, live, onHover, onPick }: { info: DroneInfo; open: boolean; hot: boolean; still: boolean; live: React.RefObject<Live>; onHover: (id: string, over: boolean) => void; onPick: () => void }) {
  const gltf = useLoader(GLTFLoader, `/hall/drone?model&v=${info.saved}`, withDraco);
  const { root, parts, mats, tex, wide, mid } = useMemo(() => {
    const root = new THREE.Group(), mats: THREE.MeshStandardMaterial[] = [];
    const parts = info.parts.flatMap((p, i) => {
      const src = gltf.scene.getObjectByName(THREE.PropertyBinding.sanitizeNodeName(p.name)) ?? gltf.scene.children[i];
      const mesh = (src as THREE.Mesh)?.isMesh ? (src as THREE.Mesh) : (src?.getObjectByProperty("isMesh", true) as THREE.Mesh | undefined);
      if (!mesh) return [];
      const body = i === 0, carbon = /camera|gimbal|pod|fin/i.test(p.name);
      const m = new THREE.MeshStandardMaterial({ color: carbon ? "#17191c" : "#eceef0", roughness: carbon ? 0.40 : 0.86, metalness: carbon ? 0.25 : 0, side: THREE.DoubleSide, emissive: "#ff9a3c", emissiveIntensity: 0 });
      mirrors(m, carbon ? 1.5 : 0.35); paint(m, carbon); mats.push(m);
      const o = new THREE.Mesh(mesh.geometry, m);
      mesh.geometry.computeBoundingBox();
      const mid = mesh.geometry.boundingBox!.getCenter(new THREE.Vector3()), way = mid.clone();
      if (body) way.set(0, 0, 0); else way.normalize().multiplyScalar(0.17).add(mid.clone().multiplyScalar(0.28)).add(new THREE.Vector3(0, mid.y < -0.03 ? -0.05 : 0.03, 0));
      const small = mesh.geometry.boundingBox!.getSize(new THREE.Vector3()).length() < 0.2; // little ones go further, so that their names stay apart
      if (small && Math.abs(mid.z) > 0.01) way.add(new THREE.Vector3(mid.y < 0 ? 0.1 : -0.02, mid.y < 0 ? -0.02 : 0.08, Math.sign(mid.z) * 0.12));
      root.add(o);
      return [{ o, mid, way, name: p.name }];
    });
    return { root, parts, mats, ...shade(parts.map((p) => p.o.geometry)) };
  }, [gltf, info]);
  useEffect(() => () => tex.dispose(), [tex]);
  const under = useRef<THREE.Group>(null), ship = useRef<THREE.Group>(null), pad = useMemo(() => ({ uTime: { value: 0 }, uPower: { value: 0 } }), []), st = useRef({ apart: 0, turn: 0.55, hot: 0 }), v = useMemo(() => new THREE.Vector3(), []);
  useFrame((s, dt) => {
    const g = ship.current!, q = st.current, step = Math.min(dt, 0.05), ease = (k: number) => (still ? 1 : 1 - Math.exp(-step * k)), t = still ? 0 : s.clock.elapsedTime;
    q.apart += ((open ? 1 : 0) - q.apart) * ease(3.2); q.hot += ((hot || open ? 1 : 0) - q.hot) * ease(7);
    if (!still) q.turn += step * (open ? 0.10 : 0.26 + 0.9 * (live.current.busy ? 0.3 : 0));
    const wake = STAGE.boards.value;
    g.visible = wake > 0.01; g.rotation.set(Math.sin(t * 0.7) * 0.03 + 0.10, q.turn, Math.sin(t * 0.9) * 0.04 * (1 - q.apart));
    g.position.set(AT.x, AT.y + Math.sin(t * 1.2) * 0.022 + 0.10 * q.apart - 0.3 * (1 - wake), AT.z); g.scale.setScalar(LONG * (0.6 + 0.4 * wake) * (1 + 0.04 * q.hot));
    for (const p of parts) p.o.position.copy(p.way).multiplyScalar(q.apart);
    for (const m of mats) { m.emissiveIntensity = 0.03 * q.hot + (1 - wake) * 1.5; m.envMapIntensity = m.userData.mirror * wake; }
    const dark = under.current!, high = g.position.y - HALL.tableTop; dark.visible = g.visible; dark.rotation.y = q.turn; dark.scale.setScalar(g.scale.x * (1 + 0.16 * high)); (dark.children[0] as THREE.Mesh<THREE.BufferGeometry, THREE.MeshBasicMaterial>).material.opacity = 0.80 * wake * (1 - 0.75 * q.apart);
    if (!still) pad.uTime.value = t; pad.uPower.value = wake * (0.75 + 0.5 * q.hot);
    if (open) { g.updateMatrixWorld(); for (const p of parts) placeTag(`part-${p.name}`, v.copy(p.mid).multiplyScalar(1.12).add(p.o.position).applyMatrix4(g.matrixWorld), s.camera, s.size); }
    if (hot) placeTag("name", v.copy(AT).setY(AT.y + 0.34), s.camera, s.size);
  });
  return (
    <>
      <group ref={under} position={[AT.x + (AT.x - ORB.x) * 0.18, HALL.tableTop + 0.012, AT.z + (AT.z - ORB.z) * 0.18]}>
        <mesh position={[mid.x, 0, mid.z]} rotation={[-Math.PI / 2, 0, 0]} renderOrder={1.8}><planeGeometry args={[wide, wide]} /><meshBasicMaterial map={tex} color="#000000" transparent opacity={0} depthWrite={false} toneMapped={false} /></mesh>
      </group>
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
