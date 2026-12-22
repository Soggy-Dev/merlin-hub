"use client";

import { useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { glowing } from "./Hearth";
import { fireMean, mirrors, placeTag } from "./stage";
import { HALL } from "./view";

/** The empty arch across from the mail door. The numbers are those of the niche in tools/blender/hall.py: 1.9 wide, a sill at 0.55, sides up to 1.75, arcs of 1.52. */
const AT = new THREE.Vector3(HALL.halfWidth + 0.23, 0, -(HALL.firstPier + HALL.bay * (HALL.doorBay + 0.5)));
const WIDE = 1.9, SILL = 0.55, SIDE = 1.75, ARC = 1.52, WHEEL = 1.86;

/** The arch, `d` inside the stone all round. */
function arch<T extends THREE.Path>(p: T, d: number): T {
  const w = WIDE / 2 - d, r = ARC - d, c = w - r, top = Math.acos(-c / r);
  p.moveTo(-w, SILL + d); p.lineTo(w, SILL + d); p.lineTo(w, SIDE); p.absarc(c, SIDE, r, 0, top, false); p.absarc(-c, SIDE, r, Math.PI - top, Math.PI, false); p.lineTo(-w, SILL + d);
  return p;
}
const at = (g: THREE.BufferGeometry, x: number, y: number, z: number) => g.translate(x, y, z), round = (r: number, long: number, n = 28) => new THREE.CylinderGeometry(r, r, long, n).rotateX(Math.PI / 2);
const one = (all: THREE.BufferGeometry[]) => { const flat = all.map((g) => (g.index ? g.toNonIndexed() : g)); flat.forEach((g) => g.deleteAttribute("uv")); const m = mergeGeometries(flat)!; all.forEach((g) => g.dispose()); return m; };

function make() {
  const rim = arch(new THREE.Shape(), 0.02); rim.holes.push(arch(new THREE.Path(), 0.17));
  const steel = [at(new THREE.ExtrudeGeometry(arch(new THREE.Shape(), 0.02), { depth: 0.06, bevelEnabled: false, curveSegments: 14 }), 0, 0, -0.06), new THREE.ExtrudeGeometry(rim, { depth: 0.035, bevelThickness: 0.012, bevelSize: 0.012, bevelSegments: 2, curveSegments: 14 })];
  for (const y of [1.12, 2.52]) steel.push(at(new THREE.BoxGeometry(y > 2 ? 1.12 : 1.56, 0.11, 0.035), 0, y, 0.012));
  const panel = arch(new THREE.Shape(), 0.27); panel.holes.push(arch(new THREE.Path(), 0.315)); steel.push(new THREE.ExtrudeGeometry(panel, { depth: 0.018, bevelThickness: 0.008, bevelSize: 0.008, bevelSegments: 1, curveSegments: 14 })); // a raised line inside the rim
  steel.push(at(round(0.42, 0.04, 40), 0, WHEEL, 0.015), at(new THREE.TorusGeometry(0.42, 0.022, 8, 44), 0, WHEEL, 0.035));
  for (const y of [0.98, 1.62]) steel.push(at(new THREE.CylinderGeometry(0.05, 0.05, 0.24, 14), -0.86, y, 0.06)); // hinges
  const brass: THREE.BufferGeometry[] = [], path = arch(new THREE.Path(), 0.095).getSpacedPoints(38);
  path.slice(1).forEach((p) => brass.push(at(new THREE.SphereGeometry(0.021, 8, 5), p.x, p.y, 0.047))); // rivets
  for (let i = 0; i < 4; i++) brass.push(at(new THREE.CylinderGeometry(0.03, 0.03, 0.22, 12).rotateZ(Math.PI / 2), 0.62, WHEEL - 0.27 + i * 0.18, 0.045)); // the bolts that go into the stone
  const wheel: THREE.BufferGeometry[] = [new THREE.TorusGeometry(0.25, 0.024, 10, 44), round(0.075, 0.07), at(new THREE.SphereGeometry(0.05, 14, 8), 0, 0, 0.035)];
  for (let i = 0; i < 5; i++) { const a = (i / 5) * Math.PI * 2; wheel.push(new THREE.CylinderGeometry(0.016, 0.016, 0.34, 8).translate(0, 0.17, 0).rotateZ(a), at(new THREE.SphereGeometry(0.034, 10, 7), -Math.sin(a) * 0.35, Math.cos(a) * 0.35, 0)); }
  return { steel: one(steel), brass: one(brass), wheel: one(wheel) };
}

/** The vault. Its wheel gives a little under the pointer. */
export default function VaultDoor({ hot, still, onHover, onPick }: { hot: boolean; still: boolean; onHover: (id: string, over: boolean) => void; onPick: (id: string) => void }) {
  const g = useMemo(make, []), wheel = useRef<THREE.Mesh>(null), tag = useMemo(() => new THREE.Vector3(AT.x - 0.3, 3.32, AT.z), []);
  const { steel, brass } = useMemo(() => {
    const steel = new THREE.MeshStandardMaterial({ color: "#3b424b", roughness: 0.5, metalness: 0.75 }), brass = new THREE.MeshStandardMaterial({ color: "#a87428", roughness: 0.34, metalness: 0.9, emissive: "#ff9a3c", emissiveIntensity: 0 });
    mirrors(steel, 1); mirrors(brass, 1.2); glowing(steel); glowing(brass); return { steel, brass };
  }, []);
  useFrame((s, dt) => {
    const f = fireMean(), w = wheel.current!, k = 1 - Math.exp(-Math.min(dt, 0.05) * 7); steel.envMapIntensity = steel.userData.mirror * f; brass.envMapIntensity = brass.userData.mirror * f;
    brass.emissiveIntensity += ((hot ? 0.22 : 0) - brass.emissiveIntensity) * k; w.rotation.z = still ? 0 : w.rotation.z + ((hot ? -0.9 : 0) - w.rotation.z) * k * 0.7;
    if (hot) placeTag("name", tag, s.camera, s.size);
  });
  return (
    <group position={AT} rotation={[0, -Math.PI / 2, 0]}>
      <mesh geometry={g.steel} material={steel} /><mesh geometry={g.brass} material={brass} /><mesh ref={wheel} geometry={g.wheel} material={brass} position={[0, WHEEL, 0.1]} />
      {/* Only what shows over the shelf can be clicked. */}
      <mesh visible={false} position={[0, 2.12, 0.05]} onPointerOver={(e) => { e.stopPropagation(); onHover("VAULT", true); }} onPointerOut={() => onHover("VAULT", false)} onClick={(e) => { e.stopPropagation(); if (e.delta < 6) onPick("VAULT"); }}><boxGeometry args={[1.8, 1.95, 0.2]} /></mesh>
    </group>
  );
}
