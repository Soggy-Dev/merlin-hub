"use client";

import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { memo, Suspense, useMemo, useRef } from "react";
import * as THREE from "three";
import type { AgentInfo } from "../agents";
import Orb from "./Orb";
import HallCharacters, { type Agent } from "./HallCharacters";
import HallModel from "./HallModel";
import type { Live } from "./live";
import Streams from "./Streams";
import Shader from "./Shader";
import { DUST_FRAG, DUST_VERT } from "./shaders";
import Nodes from "./Nodes";
import type { OrbNode } from "./useNodes";
import Ledger from "./Ledger";
import Runes from "./Runes";
import Portal, { diveOf, type Gate, type Passage } from "./Portal";
import { FOV, fovFor, HALL, HOME, ORB, ORB_POSE } from "./view";

/** Moves the viewer: a slow breath and a lean towards the pointer at rest, and a glide in when something is opened. */
function Viewer({ focus, still, passage, eye, labels }: { focus: boolean; still: boolean; passage: React.RefObject<Passage>; eye: React.RefObject<THREE.Vector3>; labels: React.RefObject<HTMLElement | null> }) {
  const { camera, size } = useThree();
  const now = useRef({ pos: HOME.pos.clone(), at: HOME.at.clone(), lean: new THREE.Vector2() });
  const tmp = useMemo(() => new THREE.Vector3(), []), look = useMemo(() => new THREE.Vector3(), []);
  useFrame((state, dt) => {
    const goal = focus ? ORB_POSE : HOME;
    const k = still ? 1 : 1 - Math.exp(-Math.min(dt, 0.05) * 3.6);
    const n = now.current;
    n.pos.lerp(goal.pos, k);
    n.at.lerp(goal.at, k);
    const cam = camera as THREE.PerspectiveCamera;
    cam.position.copy(n.pos);
    if (!still) {
      const t = state.clock.elapsedTime, reach = focus ? 0.1 : 1;
      n.lean.lerp(state.pointer, 1 - Math.exp(-Math.min(dt, 0.05) * 2.2));
      cam.position.x += (n.lean.x * 0.42 + Math.sin(t * 0.23) * 0.05) * reach;
      cam.position.y += (n.lean.y * 0.2 + Math.sin(t * 0.31) * 0.03) * reach;
    }
    // Through the God's Eye node: fall towards the little globe until it fills the view.
    const d = diveOf(passage.current.t);
    if (d > 0) {
      tmp.copy(eye.current).sub(cam.position).normalize().multiplyScalar(-0.27).add(eye.current);
      cam.position.lerp(tmp, d);
      look.copy(n.at).lerp(eye.current, Math.min(d * 2.2, 1));
      cam.lookAt(look);
      if (!still) cam.rotateZ(d * d * 0.5);
    } else cam.lookAt(n.at);
    const fov = fovFor(size.width / size.height);
    if (cam.fov !== fov) { cam.fov = fov; cam.updateProjectionMatrix(); }
    cam.updateMatrixWorld();
    // The orb's name sits just under it.
    tmp.set(ORB.x, ORB.y - HALL.orbRadius * 1.16, ORB.z).project(cam);
    labels.current?.style.setProperty("--orb", `${((tmp.x * 0.5 + 0.5) * size.width).toFixed(1)}px, ${Math.min((0.5 - tmp.y * 0.5) * size.height, size.height - 40).toFixed(1)}px`);
  }, -1);
  return null;
}

function Dust({ still }: { still: boolean }) {
  const { size, gl } = useThree();
  const [pos, seed] = useMemo(() => {
    const n = 420, p = new Float32Array(n * 3), s = new Float32Array(n * 4);
    for (let i = 0; i < n; i++) {
      p.set([(Math.random() - 0.5) * 11, 0.9 + Math.random() * 5.2, -2.2 - Math.random() * 9], i * 3);
      s.set([Math.random(), Math.random(), Math.random(), Math.random()], i * 4);
    }
    return [p, s];
  }, []);
  const uniforms = useMemo(() => ({ uTime: { value: 0 }, uPx: { value: 1 } }), []);
  useFrame((state) => {
    if (!still) uniforms.uTime.value = state.clock.elapsedTime;
    uniforms.uPx.value = size.height * gl.getPixelRatio() * 1.07;
  });
  return (
    <points frustumCulled={false} renderOrder={5}>
      <bufferGeometry>
        <bufferAttribute attach="attributes-position" args={[pos, 3]} />
        <bufferAttribute attach="attributes-aSeed" args={[seed, 4]} />
      </bufferGeometry>
      <Shader vertexShader={DUST_VERT} fragmentShader={DUST_FRAG} uniforms={uniforms} transparent blending={THREE.AdditiveBlending} depthWrite={false} />
    </points>
  );
}

/** Keeps the picture smooth on a slower graphics chip: when frames take too long for a second or two, it draws fewer pixels. */
function Pace() {
  const { setDpr, gl } = useThree(), seen = useRef({ n: 0, sum: 0, skip: 120 });
  useFrame((_, dt) => {
    const s = seen.current;
    if (dt > 0.2 || s.skip-- > 0) return; // starting up, or coming back from another tab
    s.n++; s.sum += dt;
    if (s.n < 90) return;
    if (s.sum / s.n > 0.0185 && gl.getPixelRatio() > 0.72) { setDpr(Math.max(0.7, gl.getPixelRatio() * 0.86)); s.skip = 30; }
    s.n = s.sum = 0;
  });
  return null;
}

function HallScene(props: {
  hover: boolean;
  focus: boolean;
  turn: React.MutableRefObject<{ yaw: number; pitch: number }>;
  still: boolean;
  agents: AgentInfo[] | null;
  agent: Agent | null;
  live: React.RefObject<Live>;
  onAgent: (a: Agent, over: boolean) => void;
  onHover: (d: boolean) => void;
  onPick: () => void;
  onAway: () => void;
  onReady: () => void;
  nodes: OrbNode[];
  hotNode: string | null;
  nodeButton: (id: string) => HTMLElement | null | undefined;
  gate: Gate;
  onThrough: () => void;
  onBack: () => void;
  /** Element that carries the label positions as CSS variables. */
  labels: React.RefObject<HTMLElement | null>;
}) {
  const passage = useRef<Passage>({ t: 0 }), eye = useRef(ORB.clone());
  return (
    <Canvas
      shadows="soft"
      dpr={[1, 1.75]}
      gl={{ antialias: true, alpha: true, powerPreference: "high-performance", toneMapping: THREE.ACESFilmicToneMapping, toneMappingExposure: 1.15 }}
      camera={{ fov: FOV, near: 0.1, far: 60, position: HOME.pos.toArray(), rotation: [0, 0, 0] }}
      onPointerMissed={props.onAway}
      aria-hidden
    >
      <color attach="background" args={["#060404"]} />
      <fogExp2 attach="fog" args={["#1c100a", 0.016]} />
      <Suspense fallback={null}>
        <Viewer focus={props.focus} still={props.still} passage={passage} eye={eye} labels={props.labels} />
        {props.agents && <HallCharacters agents={props.agents} hot={props.agent} still={props.still} live={props.live} onHover={props.onAgent} labels={props.labels} />}
        {props.agents?.filter((a) => a.place === "table").map((a) => <Ledger key={a.id} who={a} hot={props.agent === a.id} still={props.still} live={props.live} onHover={props.onAgent} labels={props.labels} />)}
        <Runes agents={props.agents} live={props.live} still={props.still} />
        <HallModel still={props.still} live={props.live} onReady={props.onReady} />
        <Orb hover={props.hover} focus={props.focus} turn={props.turn} still={props.still} live={props.live} onHover={props.onHover} onPick={props.onPick} />
        <Streams agents={props.agents} live={props.live} still={props.still} />
        <Pace />
        <Dust still={props.still} />
        <Nodes nodes={props.nodes} hot={props.hotNode} still={props.still} turn={props.turn} button={props.nodeButton} eye={eye} />
        <Portal gate={props.gate} passage={passage} eye={eye} still={props.still} onThrough={props.onThrough} onBack={props.onBack} />
      </Suspense>
    </Canvas>
  );
}

/** A line of text changing on the page must not make the scene go through all its parts again. */
export default memo(HallScene);
