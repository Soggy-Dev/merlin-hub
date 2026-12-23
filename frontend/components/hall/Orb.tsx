"use client";

import { ThreeEvent } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { useFrame } from "./frame";
import Shader from "./Shader";
import { BEAM_FRAG, BEAM_VERT, CORE_FRAG, GLOBE_FRAG, GLOBE_VERT, HALO_FRAG, HALO_VERT, LINK_FRAG, LINK_VERT, NODE_FRAG, NODE_VERT } from "./shaders";
import { now, type Live } from "./live";
import { dance } from "./music";
import { STAGE } from "./stage";
import { HALL, ORB } from "./view";

export const MAX_TURN = THREE.MathUtils.degToRad(40);
const MAX_TILT = THREE.MathUtils.degToRad(18);

/** The network's layers, from the core outward: radius (of the orb), nodes, node size (m), links from each node to the layer inside it. */
const LAYERS = [
  { r: 0.27, nodes: 16, size: 0.024, links: 1 },
  { r: 0.5, nodes: 44, size: 0.022, links: 3 },
  { r: 0.75, nodes: 100, size: 0.02, links: 3 },
  { r: 0.98, nodes: 190, size: 0.021, links: 3 },
];

/** Lays the network out once, always the same way. */
function buildNetwork(R: number) {
  let n = 20261221;
  const rnd = () => { n = (n + 0x6d2b79f5) | 0; let t = Math.imul(n ^ (n >>> 15), 1 | n); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  type Node = { p: THREE.Vector3; dir: THREE.Vector3; seed: number; layer: number; size: number; id: number };
  const core: Node = { p: new THREE.Vector3(), dir: new THREE.Vector3(0, 1, 0), seed: 0, layer: 0, size: 0, id: -9 };
  const layers: Node[][] = [[core]];
  let id = 0;
  LAYERS.forEach((l, k) => {
    const spin = rnd() * 6;
    layers.push(Array.from({ length: l.nodes }, (_, i) => { // evenly spread, then nudged so it does not look like a lattice
      const y = 1 - (2 * (i + 0.5)) / l.nodes, a = i * 2.39996 + spin, c = Math.sqrt(1 - y * y), j = 0.55 / Math.sqrt(l.nodes);
      const dir = new THREE.Vector3(c * Math.cos(a) + (rnd() - 0.5) * j, y + (rnd() - 0.5) * j, c * Math.sin(a) + (rnd() - 0.5) * j).normalize();
      return { p: dir.clone().multiplyScalar(R * l.r * (0.98 + rnd() * 0.04)), dir, seed: rnd(), layer: k + 1, size: l.size * (0.75 + rnd() * rnd() * 1.1), id: id++ };
    }));
  });
  const A: number[] = [], B: number[] = [], info: number[] = [], ids: number[] = [];
  const link = (a: Node, b: Node, strength: number) => { A.push(...a.p.toArray()); B.push(...b.p.toArray()); info.push(a.seed, b.seed, a.layer, strength); ids.push(a.id, b.id); };
  const nearest = (to: Node, from: Node[], count: number) => from.filter((x) => x !== to).sort((x, y) => y.dir.dot(to.dir) - x.dir.dot(to.dir)).slice(0, count);
  LAYERS.forEach((l, k) => {
    for (const b of layers[k + 1]) {
      const near = nearest(b, layers[k], l.links + 3);
      near.slice(0, l.links).forEach((a) => link(a, b, 0.6 + rnd() * 0.4));
      if (k > 0 && rnd() < 0.35) link(near[l.links + Math.floor(rnd() * 3)], b, 0.45); // a few longer reaches
    }
  });
  const outer = layers[LAYERS.length];
  for (const a of outer) for (const b of nearest(a, outer, 3)) if (a.id < b.id) link(a, b, 0.55); // the skin that makes it a sphere
  const nodes = layers.slice(1).flat();

  const f = (v: number[], k: number) => new THREE.InstancedBufferAttribute(new Float32Array(v), k);
  const make = (corners: number[], attrs: Record<string, THREE.InstancedBufferAttribute>) => {
    const g = new THREE.InstancedBufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(corners, 3));
    g.setIndex([0, 1, 2, 2, 1, 3]);
    for (const k in attrs) g.setAttribute(k, attrs[k]);
    return g;
  };
  return {
    nodes,
    links: make([0, -1, 0, 1, -1, 0, 0, 1, 0, 1, 1, 0], { aA: f(A, 3), aB: f(B, 3), aInfo: f(info, 4), aIds: f(ids, 2) }),
    points: make([-1, -1, 0, 1, -1, 0, -1, 1, 0, 1, 1, 0], { aPos: f(nodes.flatMap((x) => x.p.toArray()), 3), aInfo: f(nodes.flatMap((x) => [x.seed, x.layer, x.size, x.id]), 4) }),
  };
}

const gulpAge = (live: React.RefObject<Live>, still: boolean) => (still ? 99 : now() - live.current.gulpAt);

export default function Orb({
  hover,
  focus,
  turn,
  still,
  live,
  onHover,
  onPick,
}: {
  hover: boolean;
  focus: boolean;
  /** Rotation the viewer asked for (radians); shared with the keyboard controls. */
  turn: React.MutableRefObject<{ yaw: number; pitch: number }>;
  still: boolean;
  live: React.RefObject<Live>;
  onHover: (over: boolean) => void;
  onPick: () => void;
}) {
  const net = useMemo(() => buildNetwork(HALL.orbRadius), []);
  const root = useRef<THREE.Group>(null);
  const body = useRef<THREE.Group>(null);
  const eased = useRef({ yaw: 0, pitch: 0 });
  const picked = useRef(-1);
  const drag = useRef<{ x: number; y: number; yaw: number; pitch: number; moved: boolean } | null>(null);
  const uniforms = useMemo(
    () => ({ uTime: { value: 4 }, uRes: { value: new THREE.Vector2(1, 1) }, uPick: { value: -1 }, uPickAmt: { value: 0 }, uFocus: { value: 0 }, uInside: { value: 0 }, uBusy: { value: 0 }, uBurst: { value: 99 }, uWake: STAGE.orb }),
    [],
  );
  const halo = useMemo(() => ({ uR: { value: HALL.orbRadius }, uPower: { value: 1 }, uWake: STAGE.orb }), []);
  const beam = useMemo(() => ({ uPower: { value: 1 }, uTime: { value: 0 }, uWake: STAGE.orb }), []);
  const globe = useMemo(() => ({ uWake: STAGE.orb }), []);

  const think = useRef(0);
  useFrame((state, dt) => {
    const k = still ? 1 : 1 - Math.exp(-dt * 7);
    if (!body.current) return;
    const e = eased.current;
    e.yaw += (turn.current.yaw - e.yaw) * k;
    e.pitch += (turn.current.pitch - e.pitch) * k;
    const b = uniforms.uBusy;
    think.current += ((live.current.busy ? 1 : 0) - think.current) * (still ? 1 : 1 - Math.exp(-dt * 2.4));
    const m = dance(Math.min(dt, 0.05)), beat = still ? 0 : m.beat; // all 0 unless the music switch is on or the butler speaks
    b.value = Math.min(1.2, think.current + 0.55 * beat + (still ? 0 : 0.12 * m.mid));
    uniforms.uBurst.value = still ? 99 : now() - live.current.burstAt;
    if (!still) uniforms.uTime.value += Math.min(dt, 0.05) * (1 + 2.4 * think.current + (still ? 0 : 0.9 * m.mid + 1.1 * beat)); // thinking runs the network faster
    if (!still) beam.uTime.value = state.clock.elapsedTime;
    beam.uPower.value = 1 + 1.6 * think.current + 0.9 * beat;
    halo.uPower.value = 1 + 0.9 * think.current + 1.5 * beat + 2.2 * Math.exp(-uniforms.uBurst.value * 2.6) + 2.4 * Math.exp(-Math.max(gulpAge(live, still), 0) * 1.8);
    const gulp = still ? 9 : now() - live.current.gulpAt; // swells as a letter goes in, then rings down
    root.current?.scale.setScalar(1 + 0.05 * Math.exp(-uniforms.uBurst.value * 5) + 0.09 * Math.exp(-gulp * 2.6) * Math.cos(gulp * 9) + 0.045 * beat + think.current * 0.012 * Math.sin(uniforms.uTime.value * 2.2));
    body.current.rotation.set(e.pitch, e.yaw + uniforms.uTime.value * 0.05, 0);
    state.gl.getDrawingBufferSize(uniforms.uRes.value);
    // Let one node fade before the next lights up.
    const want = hover && !focus ? picked.current : -1, amt = uniforms.uPickAmt;
    if (want !== uniforms.uPick.value && amt.value < 0.08) uniforms.uPick.value = want;
    const goal = want >= 0 && want === uniforms.uPick.value ? 1 : 0;
    amt.value += (goal - amt.value) * (still ? 1 : 1 - Math.exp(-dt * 16));
    uniforms.uFocus.value += ((focus || hover ? 1 : 0) - uniforms.uFocus.value) * k;
    uniforms.uInside.value += ((focus ? 1 : 0) - uniforms.uInside.value) * (still ? 1 : 1 - Math.exp(-dt * 4));
  });

  // Dragging continues outside the orb, so listen on the window.
  useEffect(() => {
    const move = (e: PointerEvent) => {
      const d = drag.current;
      if (!d) return;
      const dx = e.clientX - d.x, dy = e.clientY - d.y;
      if (Math.hypot(dx, dy) > 5) d.moved = true;
      if (!d.moved) return;
      const per = (MAX_TURN * 2) / (window.innerHeight * 0.45); // one orb-width of travel covers the full range
      turn.current.yaw = THREE.MathUtils.clamp(d.yaw + dx * per, -MAX_TURN, MAX_TURN);
      turn.current.pitch = THREE.MathUtils.clamp(d.pitch + dy * per, -MAX_TILT, MAX_TILT);
    };
    const up = () => setTimeout(() => (drag.current = null), 0); // after the click event that ends a drag
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", up);
    return () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", up);
    };
  }, [turn]);

  /** The node under the pointer, favouring the ones nearest the viewer. */
  const nodeAt = (ray: THREE.Ray) => {
    const local = ray.clone().applyMatrix4(body.current!.matrixWorld.clone().invert());
    let best = -1, score = 0.24;
    for (const node of net.nodes) {
      const s = local.distanceToPoint(node.p) + 0.06 * (1 + node.p.dot(local.direction) / HALL.orbRadius);
      if (s < score) { score = s; best = node.id; }
    }
    return best;
  };
  const gap = HALL.orbHeight - HALL.tableTop;

  return (
    <group position={ORB} ref={root}>
      <mesh position={[0, -gap / 2 - 0.2, 0]} renderOrder={1}>
        <cylinderGeometry args={[HALL.orbRadius * 0.78, 1.05, gap - 0.4, 96, 1, true]} />
        <Shader vertexShader={BEAM_VERT} fragmentShader={BEAM_FRAG} uniforms={beam} transparent blending={THREE.AdditiveBlending} depthWrite={false} side={THREE.DoubleSide} />
      </mesh>
      <mesh renderOrder={2}>
        <planeGeometry args={[HALL.orbRadius * 4, HALL.orbRadius * 4]} />
        <Shader vertexShader={HALO_VERT} fragmentShader={HALO_FRAG} uniforms={halo} transparent blending={THREE.AdditiveBlending} depthWrite={false} depthTest={false} />
      </mesh>
      <group ref={body}>
        <mesh geometry={net.links} frustumCulled={false} renderOrder={4}>
          <Shader vertexShader={LINK_VERT} fragmentShader={LINK_FRAG} uniforms={uniforms} transparent blending={THREE.AdditiveBlending} depthWrite={false} side={THREE.DoubleSide} />
        </mesh>
        <mesh geometry={net.points} frustumCulled={false} renderOrder={6}>
          <Shader vertexShader={NODE_VERT} fragmentShader={NODE_FRAG} uniforms={uniforms} transparent blending={THREE.AdditiveBlending} depthWrite={false} />
        </mesh>
      </group>
      <mesh renderOrder={5}>
        <planeGeometry args={[2, 2]} />
        <Shader vertexShader={HALO_VERT} fragmentShader={CORE_FRAG} uniforms={uniforms} transparent blending={THREE.AdditiveBlending} depthWrite={false} depthTest={false} />
      </mesh>
      <mesh
        renderOrder={3}
        onPointerMove={(e: ThreeEvent<PointerEvent>) => {
          e.stopPropagation();
          if (drag.current?.moved) return;
          picked.current = nodeAt(e.ray);
          onHover(true);
        }}
        onPointerOut={() => {
          picked.current = -1;
          onHover(false);
        }}
        onPointerDown={(e) => {
          e.stopPropagation();
          drag.current = { x: e.clientX, y: e.clientY, yaw: turn.current.yaw, pitch: turn.current.pitch, moved: false };
        }}
        onClick={(e) => {
          e.stopPropagation();
          if (!drag.current?.moved) onPick();
        }}
      >
        <sphereGeometry args={[HALL.orbRadius, 64, 48]} />
        <Shader vertexShader={GLOBE_VERT} fragmentShader={GLOBE_FRAG} uniforms={globe} transparent depthWrite={false} />
      </mesh>
    </group>
  );
}
