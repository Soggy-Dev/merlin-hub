"use client";

import { useMemo, useRef } from "react";
import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { useFrame } from "./frame";
import { glowing } from "./Hearth";
import Shader from "./Shader";
import { SPARK_FRAG, SPARK_VERT, SPILL_LIGHT_FRAG, WINDOW_PLAIN_VERT } from "./vault/glow";
import { fireMean, mirrors, placeTag } from "./stage";
import { slam, thump, tick, whoosh } from "./sound";
import { boltAt, DOOR, glowAt, SAFE, swingAt, wheelAt } from "./vault/safe";

const { hole: R, ring: OUT, thick: T } = DOOR, BOLTS = 8, HINGE = -R - 0.05;
/** The niche of the wall behind it, as in tools/blender/hall.py. Its point shows over the ring and is closed with a steel plate. */
const WIDE = 1.9, SIDE = 1.75, ARC = 1.52;
const at = (g: THREE.BufferGeometry, x: number, y: number, z: number) => g.translate(x, y, z), disc = (r: number, long: number, n = 64) => new THREE.CylinderGeometry(r, r, long, n).rotateX(Math.PI / 2);
const one = (all: THREE.BufferGeometry[]) => { const flat = all.map((g) => (g.index ? g.toNonIndexed() : g)); flat.forEach((g) => g.deleteAttribute("uv")); const m = mergeGeometries(flat)!; all.forEach((g) => g.dispose()); return m; };
/** Turned about the middle. The outline is given from the back outwards to the front, or, for what lies on a face, from the middle outwards. */
const turned = (outline: [number, number][], n = 72): THREE.BufferGeometry => { const p = outline[0][0] < outline[outline.length - 1][0] ? [...outline].reverse() : outline; return new THREE.LatheGeometry(p.map(([r, z]) => new THREE.Vector2(r, z)), n).rotateX(Math.PI / 2); };
const round = (n: number, r: number, does: (x: number, y: number, a: number) => void, from = 0) => { for (let i = 0; i < n; i++) { const a = from + (i / n) * Math.PI * 2; does(Math.cos(a) * r, Math.sin(a) * r, a); } };

/** In the leaf's own metres: its middle at 0, its face at z 0, and the hall in front of it. */
function make() {
  const frame: THREE.BufferGeometry[] = [turned([[R, -0.3], [R, 0.1], [R + 0.03, 0.13], [R + 0.09, 0.13], [R + 0.1, 0.17], [R + 0.13, 0.2], [OUT - 0.09, 0.2], [OUT - 0.06, 0.17], [OUT - 0.05, 0.11], [OUT, 0.08], [OUT, -0.05]])];
  // what shows of the old niche over the ring: the arch's outline above, the ring's below
  const w = WIDE / 2 + 0.02, r = ARC + 0.02, c = w - r, top = Math.acos(-c / r), over: THREE.Vector2[] = [];
  for (let i = 0; i <= 40; i++) { const a = (i / 40) * top; over.push(new THREE.Vector2(c + r * Math.cos(a), SIDE - DOOR.at.y + r * Math.sin(a))); }
  const half = over.filter((p) => p.length() > R + 0.12), end = Math.atan2(half[0].y, half[0].x), tip = new THREE.Shape([...half, ...[...half].reverse().slice(1).map((p) => new THREE.Vector2(-p.x, p.y)), ...Array.from({ length: 15 }, (_, i) => { const a = Math.PI - end + (i / 14) * (2 * end - Math.PI); return new THREE.Vector2((R + 0.12) * Math.cos(a), (R + 0.12) * Math.sin(a)); })]);
  frame.push(at(new THREE.ExtrudeGeometry(tip, { depth: 0.05, bevelEnabled: false }), 0, 0, -0.02));
  for (const y of [-0.62, 0.62]) frame.push(at(new THREE.CylinderGeometry(0.085, 0.085, 0.42, 18), HINGE - 0.12, y, 0.16), at(new THREE.BoxGeometry(0.34, 0.2, 0.07), HINGE + 0.06, y, 0.15));
  const trim: THREE.BufferGeometry[] = [turned([[R + 0.13, 0.19], [R + 0.145, 0.212], [R + 0.16, 0.19]]), turned([[OUT - 0.11, 0.19], [OUT - 0.095, 0.212], [OUT - 0.08, 0.19]])];
  round(24, (R + OUT) / 2 + 0.01, (x, y) => trim.push(at(new THREE.SphereGeometry(0.026, 9, 6), x, y, 0.2)), Math.PI / 24);
  for (let i = -2; i <= 2; i++) { const a = Math.PI / 2 + i * 0.17; trim.push(new THREE.BoxGeometry(0.02, 0.3 - 0.03 * Math.abs(i), 0.02).translate(0, 1.7, 0.04).rotateZ(a - Math.PI / 2)); } // rays over the ring

  const leaf: THREE.BufferGeometry[] = [turned([[0, -T], [R - 0.05, -T], [R - 0.02, -T + 0.03], [R - 0.02, -0.03], [R - 0.05, 0], [1.02, 0], [1, -0.035], [0.5, -0.035], [0.48, 0.02], [0.4, 0.045], [0, 0.045]])];
  round(BOLTS, 0.83, (x, y, a) => leaf.push(new THREE.BoxGeometry(0.2, 0.19, 0.1).rotateZ(a).translate(x, y, 0.01))); // each bolt runs through a block
  const brass: THREE.BufferGeometry[] = [turned([[1.0, -0.004], [1.015, 0.014], [1.031, -0.004]]), turned([[0.485, 0.02], [0.5, 0.04], [0.515, 0.0], [0.5, -0.03]])];
  round(40, 1.09, (x, y) => brass.push(at(new THREE.SphereGeometry(0.02, 8, 5), x, y, 0.002)));
  round(BOLTS, 0.83, (x, y, a) => { for (const s of [-1, 1]) brass.push(new THREE.SphereGeometry(0.017, 7, 5).translate(0, s * 0.072, 0.062).rotateZ(a).translate(x, y, 0)); });
  const bolt = one([new THREE.CylinderGeometry(0.052, 0.052, 0.6, 20).rotateZ(Math.PI / 2).translate(0.94, 0, 0.012), new THREE.CylinderGeometry(0.066, 0.066, 0.05, 20).rotateZ(Math.PI / 2).translate(0.665, 0, 0.012)]);
  const wheel: THREE.BufferGeometry[] = [new THREE.TorusGeometry(0.33, 0.028, 12, 56), at(disc(0.095, 0.09, 32), 0, 0, 0), at(new THREE.SphereGeometry(0.06, 16, 10), 0, 0, 0.045)];
  for (let i = 0; i < 5; i++) { const a = (i / 5) * Math.PI * 2; wheel.push(new THREE.CylinderGeometry(0.018, 0.022, 0.42, 10).translate(0, 0.22, 0).rotateZ(a), at(new THREE.SphereGeometry(0.04, 12, 8), -Math.sin(a) * 0.45, Math.cos(a) * 0.45, 0)); }
  return { frame: one(frame), trim: one(trim), leaf: one(leaf), brass: one(brass), bolt, wheel: one(wheel) };
}
/** Dust shaken out of the stone all round the ring. */
function dust() {
  const n = 260, p = new Float32Array(n * 3), more = new Float32Array(n * 4), g = new THREE.BufferGeometry();
  for (let i = 0; i < n; i++) { const a = Math.random() * Math.PI * 2, r = R * (0.96 + 0.1 * Math.random()); p.set([Math.cos(a) * r, Math.sin(a) * r, 0.05], i * 3); more.set([Math.random(), Math.random(), Math.random(), Math.random()], i * 4); }
  g.setAttribute("position", new THREE.BufferAttribute(p, 3)); g.setAttribute("aMore", new THREE.BufferAttribute(more, 4)); return g;
}

/** The vault. Its wheel gives a little under the pointer; opened, it does everything SAFE.t says. */
export default function VaultDoor({ hot, still, onHover, onPick }: { hot: boolean; still: boolean; onHover: (id: string, over: boolean) => void; onPick: (id: string) => void }) {
  const g = useMemo(make, []), motes = useMemo(dust, []), leaf = useRef<THREE.Group>(null), wheel = useRef<THREE.Mesh>(null), bolts = useRef<(THREE.Mesh | null)[]>([]), light = useRef<THREE.Group>(null), give = useRef(0), heard = useRef(0), tag = useMemo(() => new THREE.Vector3(DOOR.at.x - 0.3, DOOR.at.y + OUT + 0.55, DOOR.at.z), []);
  const { steel, dark, brass, uni } = useMemo(() => {
    const steel = new THREE.MeshStandardMaterial({ color: "#78838f", roughness: 0.34, metalness: 0.82 }), dark = new THREE.MeshStandardMaterial({ color: "#343a42", roughness: 0.5, metalness: 0.75 }), brass = new THREE.MeshStandardMaterial({ color: "#a87428", roughness: 0.34, metalness: 0.9, emissive: "#ff9a3c", emissiveIntensity: 0 });
    mirrors(steel, 1.7); mirrors(dark, 1); mirrors(brass, 1.2); for (const m of [steel, dark, brass]) glowing(m);
    return { steel, dark, brass, uni: { uGlow: { value: 0 }, uTime: { value: 0 }, uOpen: { value: 0 }, uPx: { value: 1 } } };
  }, []);
  useFrame((s, dt) => {
    const f = fireMean(), k = 1 - Math.exp(-Math.min(dt, 0.05) * 7), t = SAFE.t;
    for (const m of [steel, dark, brass]) m.envMapIntensity = m.userData.mirror * f;
    brass.emissiveIntensity += ((t > 0 ? 0.05 : hot ? 0.22 : 0) - brass.emissiveIntensity) * k;
    give.current += ((hot && !still && !t ? -0.7 : 0) - give.current) * k * 0.7;
    wheel.current!.rotation.z = give.current - wheelAt(t) - SAFE.waited * 5; // it goes on turning while the room loads
    bolts.current.forEach((b, i) => { if (b) { const d = -0.23 * boltAt(t, i), a = (i / BOLTS) * Math.PI * 2; b.position.set(Math.cos(a) * d, Math.sin(a) * d, 0); } });
    leaf.current!.rotation.y = swingAt(t);
    uni.uGlow.value = glowAt(t); uni.uOpen.value = swingAt(t); uni.uTime.value = s.clock.elapsedTime; uni.uPx.value = s.size.height * s.gl.getPixelRatio();
    light.current!.visible = uni.uGlow.value > 0.001;
    // What it sounds like, at the moments it happens: the wheel's clicks, the bolts, the leaf, and the door falling shut.
    const h = heard.current, past = (at: number) => h < at && t >= at, back = (at: number) => h > at && t <= at;
    if (t !== h && !still) {
      if (t > 0 && t < 0.3 && Math.floor(wheelAt(t) * 1.9) !== Math.floor(wheelAt(h) * 1.9)) tick();
      if (past(0.27) || back(0.33)) thump(); if (past(0.31) || back(0.28)) thump(); if (past(0.42)) whoosh(1.1); if (back(0.42)) slam();
    } heard.current = t;
    if (hot) placeTag("name", tag, s.camera, s.size);
  });
  return (
    <group position={DOOR.at} rotation={[0, -Math.PI / 2, 0]}>
      <mesh geometry={g.frame} material={dark} /><mesh geometry={g.trim} material={brass} />
      <group position={[HINGE, 0, -T]} ref={leaf}><group position={[-HINGE, 0, T]}>
        <mesh geometry={g.leaf} material={steel} /><mesh geometry={g.brass} material={brass} />
        {Array.from({ length: BOLTS }, (_, i) => <mesh key={i} ref={(m) => { bolts.current[i] = m; }} geometry={g.bolt} material={brass} rotation={[0, 0, (i / BOLTS) * Math.PI * 2]} />)}
        <mesh ref={wheel} geometry={g.wheel} material={brass} position={[0, 0, 0.14]} />
      </group></group>
      <group ref={light} visible={false}>
        <mesh position={[0, 0, 0.12]} renderOrder={6}><planeGeometry args={[5.4, 5.4]} /><Shader vertexShader={WINDOW_PLAIN_VERT} fragmentShader={SPILL_LIGHT_FRAG} uniforms={uni} transparent blending={THREE.AdditiveBlending} depthWrite={false} side={THREE.DoubleSide} /></mesh>
        <points geometry={motes} frustumCulled={false} renderOrder={7}><Shader vertexShader={SPARK_VERT} fragmentShader={SPARK_FRAG} uniforms={uni} transparent blending={THREE.AdditiveBlending} depthWrite={false} /></points>
      </group>
      <mesh visible={false} position={[0, 0, 0.15]} onPointerOver={(e) => { e.stopPropagation(); onHover("VAULT", true); }} onPointerOut={() => onHover("VAULT", false)} onClick={(e) => { e.stopPropagation(); if (e.delta < 6) onPick("VAULT"); }}><cylinderGeometry args={[OUT, OUT, 0.3, 24]} /></mesh>
    </group>
  );
}
