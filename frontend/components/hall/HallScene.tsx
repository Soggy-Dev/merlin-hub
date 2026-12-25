"use client";

import { Canvas, useFrame as useEveryFrame, useThree } from "@react-three/fiber";
import { Component, lazy, memo, Suspense, type ReactNode, useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { useLook, type AgentInfo } from "../agents";
import Orb from "./Orb";
import HallCharacters, { type Agent } from "./HallCharacters";
import { boardPose, isBoard, wayTo } from "./board";
import Boards from "./Boards";
import Burst from "./Burst";
import Sparks from "./Sparks";
import Drone, { DRONE_POSE, type DroneInfo } from "./Drone";
import type { Entry } from "./entry";
import HallModel, { Torches } from "./HallModel";
import Lights from "./Lights";
import VaultDoor from "./VaultDoor";
import Opening, { type Act, type Door } from "./Opening";
import { OWN, saveProbe } from "./probe";
import Raven from "./Raven";
import Hearth, { Plaques } from "./Hearth";
import Shelf from "./Shelf";
import Workshop from "./Workshop";
import { Stage, STAGE, Warmer } from "./stage";
import type { Live } from "./live";
import Streams from "./Streams";
import Shader from "./Shader";
import { DUST_FRAG, DUST_VERT } from "./shaders";
import Nodes from "./Nodes";
import type { Dot, OrbNode } from "./useNodes";
import Ledger from "./Ledger";
import Runes from "./Runes";
import { useFrame } from "./frame";
import { aside, flight, fovIn, HOLD, LEAST, SAFE, SECONDS, type Way } from "./vault/safe";
import Portal, { diveOf, type Gate, type Passage } from "./Portal";
import { FOV, fovFor, HALL, HOME, ORB, ORB_POSE, type Pose } from "./view";
import { broke } from "./broke";

const Treasury = lazy(() => import("./vault/room/Treasury")); // fetched when the vault's door is opened, not before

/** The vault's clock: forward while its door opens, backward while it closes, and the camera with it. */
function VaultWay({ way, still, onInside, onShut, onFail }: { way: Way; still: boolean; onInside: () => void; onShut: () => void; onFail: () => void }) {
  const was = useRef<Way>("shut"), slip = useMemo(() => ({ pos: new THREE.Vector3(), at: new THREE.Vector3() }), []), p = useMemo(() => new THREE.Vector3(), []), a = useMemo(() => new THREE.Vector3(), []);
  useEveryFrame(({ camera, size }, delta) => {
    const dt = Math.min(delta, 0.05), cam = camera as THREE.PerspectiveCamera;
    if (was.current !== way) {
      was.current = way; SAFE.skip = false;
      if (way === "leaving") SAFE.inside = false;
      flight(SAFE.t, p, a); slip.pos.copy(cam.position).sub(p); cam.getWorldDirection(slip.at).multiplyScalar(6).add(cam.position).sub(a.sub(p).setLength(6).add(p)); // from wherever the viewer is, without a jump
    }
    if (way === "opening") {
      const wait = !SAFE.ready;
      if (still) SAFE.t = wait ? 0.0001 : 1; else SAFE.t = Math.min(wait ? HOLD : 1, SAFE.t + (dt / SECONDS) * (SAFE.skip ? 7 : 1));
      if (wait && (still || SAFE.t >= HOLD)) { SAFE.waited += dt; if (SAFE.waited > LEAST) onFail(); }
      if (SAFE.t === 1) { SAFE.inside = true; onInside(); }
    } else if (way === "leaving") { SAFE.t = still ? 0 : Math.max(0, SAFE.t - (dt / (SECONDS * 0.84)) * (SAFE.skip ? 7 : 1)); if (!SAFE.t) onShut(); }
    if (process.env.NODE_ENV !== "production") { const t = (window as unknown as { __t?: number }).__t; if (t !== undefined && way !== "shut") { SAFE.t = t; slip.pos.set(0, 0, 0); slip.at.set(0, 0, 0); } } // a test holds the clock still to take a picture
    if (way !== "opening" && way !== "leaving") return;
    const k = Math.exp(-dt * (SAFE.skip ? 30 : 4.5)); slip.pos.multiplyScalar(k); slip.at.multiplyScalar(k); SAFE.part *= k;
    flight(SAFE.t, p, a); a.sub(p).setLength(6).add(p);
    const f = fovFor(size.width / size.height), fov = f + (fovIn(size.width / size.height) - f) * THREE.MathUtils.smoothstep(SAFE.t, 0.6, 1); if (cam.fov !== fov) { cam.fov = fov; cam.updateProjectionMatrix(); }
    cam.position.copy(p).add(slip.pos); cam.lookAt(a.add(slip.at)); aside(cam, SAFE.part, size.width, size.height); cam.updateMatrixWorld();
  }, -0.5);
  return null;
}

/** Moves the viewer: a slow breath and a lean towards the pointer at rest, and a glide in when something is opened. */
function Viewer({ focus, closeUp, still, passage, eye, labels, onThere }: { onThere: (id: string) => void; focus: boolean; closeUp: string | null; still: boolean; passage: React.RefObject<Passage>; eye: React.RefObject<THREE.Vector3>; labels: React.RefObject<HTMLElement | null> }) {
  const { camera, size } = useThree();
  const now = useRef({ pos: HOME.pos.clone(), at: HOME.at.clone(), lean: new THREE.Vector2(), sway: 1 });
  const tmp = useMemo(() => new THREE.Vector3(), []), look = useMemo(() => new THREE.Vector3(), []);
  const trip = useRef<{ to: string; t: number; way: THREE.Curve<THREE.Vector3>; look: THREE.Vector3; goal: Pose; long: number; back: boolean } | null>(null);
  useFrame((state, dt) => {
    if (SAFE.t > 0) return; // on the way into the vault, or back
    const board = isBoard(closeUp) ? closeUp : null, near = closeUp === "DRONE" ? DRONE_POSE : null, goal = focus ? ORB_POSE : near ?? HOME;
    let f = trip.current;
    const k = still ? 1 : 1 - Math.exp(-Math.min(dt, 0.05) * 3.6);
    const n = now.current;
    if (board || f) {
      // Along a way round the orb, and the same way back to where the viewer was.
      const want = board ?? "", shift = (f?.to ?? "") !== want;
      if (shift || (board && f && f.goal.pos.distanceTo(boardPose(board, size.width, size.height)!.pos) > 0.01)) {
        const to = board ? boardPose(board, size.width, size.height)! : goal, way = board ? wayTo(board, n.pos, to.pos) : wayTo(f!.to, to.pos, n.pos);
        f = trip.current = { to: want, t: shift ? 0 : 1, way, look: n.at.clone(), goal: { pos: to.pos.clone(), at: to.at.clone() }, long: THREE.MathUtils.clamp(way.getLength() / 8, 1.3, 2.9), back: !board };
      }
      const was = f!.t; f!.t = still ? 1 : Math.min(1, was + Math.min(dt, 0.05) / f!.long);
      const e = f!.t * f!.t * f!.t * (f!.t * (f!.t * 6 - 15) + 10);
      f!.way.getPointAt(f!.back ? 1 - e : e, n.pos); n.at.lerpVectors(f!.look, f!.goal.at, THREE.MathUtils.smoothstep(e, 0, 0.8));
      if (f!.t === 1) { if (board) { if (was < 1 || shift) onThere(board); } else trip.current = null; }
    } else { n.pos.lerp(goal.pos, k); n.at.lerp(goal.at, k); }
    const cam = camera as THREE.PerspectiveCamera;
    cam.position.copy(n.pos);
    if (!still) {
      const t = state.clock.elapsedTime, reach = board ? 0 : f ? 0 : focus ? 0.1 : near ? 0.16 : 1;
      n.sway += (reach - n.sway) * k;
      n.lean.lerp(state.pointer, 1 - Math.exp(-Math.min(dt, 0.05) * 2.2));
      cam.position.x += (n.lean.x * 0.42 + Math.sin(t * 0.23) * 0.05) * n.sway;
      cam.position.y += (n.lean.y * 0.2 + Math.sin(t * 0.31) * 0.03) * n.sway;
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
  const uniforms = useMemo(() => ({ uTime: { value: 0 }, uPx: { value: 1 }, uHall: { value: 0 } }), []);
  useFrame((state) => {
    uniforms.uHall.value = STAGE.hall.value * (1 - STAGE.reading); // no dust over words that are being read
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

/** Whether the hall is being drawn at its restful pace. */
const PULSE = { calm: false };
const CALM_AFTER = 8_000, REST_AFTER = 180_000, GAP = 1000 / 60, CALM_GAP = 1000 / 30, REST_GAP = 1000 / 20; // at most 60 pictures a second, also on a screen that shows 165: a third of the work, and nobody sees it. 30 when nothing is touched, 20 after three minutes

/** Draws the frames: every one the screen can show while somebody is here or something happens, 30 a second when nothing has for a while, none when the hall can't be seen. */
function Pulse({ asleep, live }: { asleep: boolean; live: React.RefObject<Live> }) {
  const advance = useThree((s) => s.advance), off = useRef(asleep);
  off.current = asleep;
  useEffect(() => {
    let raf = 0, begun = performance.now(), last = begun, acted = begun, slept = 0, seen = begun;
    const wake = () => { acted = performance.now(); }, on = ["pointermove", "pointerdown", "keydown", "wheel", "focus"] as const;
    const beat = (at: number) => {
      raf = requestAnimationFrame(beat);
      const gap = at - seen; seen = at;
      if (document.hidden || gap > 900) return; // out of sight: some windows go on at one picture a second when they are minimised
      if (off.current) { slept ||= at; return; }
      if (slept) { begun += at - slept; last = acted = at; slept = 0; }
      const L = live.current;
      if (!STAGE.open || (SAFE.t > 0 && !SAFE.inside) || (L.letters.length && !SAFE.inside) || L.gaze || L.busy || L.burns.length || L.sorting) acted = at;
      PULSE.calm = at - acted > CALM_AFTER;
      if (at - last < (at - acted > REST_AFTER ? REST_GAP : PULSE.calm ? CALM_GAP : GAP) - 3) return;
      last = at;
      advance((at - begun) / 1000);
    };
    raf = requestAnimationFrame(beat);
    for (const e of on) window.addEventListener(e, wake, { passive: true });
    return () => { cancelAnimationFrame(raf); for (const e of on) window.removeEventListener(e, wake); };
  }, [advance, live]);
  return null;
}

/** As sharp as the screen, up to this many pixels per point. */
const sharpest = () => Math.min(1.75, Math.max(1, window.devicePixelRatio || 1));

/** Keeps the picture smooth on a slower graphics chip by drawing fewer pixels, and goes back to all of them as soon as that works again. */
function Pace() {
  const { setDpr, gl } = useThree(), seen = useRef({ n: 0, sum: 0, skip: 120, slow: 0, good: 0, wait: 3, raised: false });
  useEveryFrame((_, dt) => {
    const s = seen.current;
    if (PULSE.calm || dt > 0.2 || !STAGE.open || s.skip-- > 0) return; // resting, starting up, or coming back from another tab
    s.n++; s.sum += dt;
    if (s.n < 90) return;
    const mean = s.sum / s.n, ratio = gl.getPixelRatio(), full = sharpest();
    s.n = s.sum = 0;
    if (mean > 0.022) { // the cap itself makes 18 ms on some screens
      s.good = 0;
      if (++s.slow < 2 && mean < 0.03) return; // one hiccup is not a slow chip
      if (ratio > 0.72) { if (s.raised) s.wait = Math.min(64, s.wait * 2); setDpr(Math.max(0.7, ratio * 0.86)); s.skip = 30; } // that was too much: try again later, and later still each time
      s.slow = 0; s.raised = false;
    } else {
      s.slow = 0; s.good++;
      if (s.raised && s.good > 5) { s.raised = false; s.wait = 3; }
      if (ratio < full - 0.01 && s.good >= s.wait) { setDpr(Math.min(full, ratio / 0.86)); s.skip = 30; s.good = 0; s.raised = true; }
    }
  });
  return null;
}

/** One node of each kind, never seen: drawn once while the hall loads, so that opening the orb has nothing left to prepare. */
const REHEARSAL: OrbNode[] = (["eye"] as const).map((kind) => ({ id: `rehearsal-${kind}`, kind, label: "", note: "", at: [0, 0, 0], size: 0, tone: [0, 0, 0] }));
const nobody = () => null, unseen = { current: new THREE.Vector3() };

function Setup() {
  const { gl, scene } = useThree();
  useEveryFrame(({ camera }) => { // for close-ups while testing: from, at, and how wide
    if (process.env.NODE_ENV === "production") return; const eye = (window as unknown as { __see?: number[] }).__see, cam = camera as THREE.PerspectiveCamera; if (!eye || SAFE.inside) return;
    cam.clearViewOffset(); cam.position.set(eye[0], eye[1], eye[2]); cam.lookAt(eye[3], eye[4], eye[5]); cam.fov = eye[6]; cam.updateProjectionMatrix(); cam.updateMatrixWorld();
  }, -0.45);
  useEffect(() => {
    gl.debug.checkShaderErrors = process.env.NODE_ENV !== "production"; // asking would wait for each shader in turn
    if (process.env.NODE_ENV !== "production") Object.assign(window, { __gl: gl, __scene: scene }); // a test counts what is on the graphics chip
    gl.shadowMap.autoUpdate = false; // nothing that casts a shadow moves far
    gl.shadowMap.needsUpdate = true;
    const again = () => location.reload(); // the graphics chip was switched or restarted, and everything on it is gone
    // The browser keeps a page that was left, for the back button, with everything it holds on the graphics chip. The hall lets go of it, and starts anew when it is come back to.
    let wait: ReturnType<typeof setTimeout>;
    const lost = () => { void broke("picture", "the graphics chip dropped the hall's picture").then((may) => { if (may) wait = setTimeout(again, 10_000); }); }; // mostly the browser brings it back before that
    const leave = () => { gl.domElement.removeEventListener("webglcontextlost", lost); gl.domElement.removeEventListener("webglcontextrestored", again); gl.forceContextLoss(); }, back = (e: PageTransitionEvent) => { if (e.persisted) again(); };
    gl.domElement.addEventListener("webglcontextlost", lost); gl.domElement.addEventListener("webglcontextrestored", again);
    window.addEventListener("pagehide", leave); window.addEventListener("pageshow", back);
    return () => { clearTimeout(wait); gl.domElement.removeEventListener("webglcontextlost", lost); gl.domElement.removeEventListener("webglcontextrestored", again); window.removeEventListener("pagehide", leave); window.removeEventListener("pageshow", back); };
  }, [gl]);
  useEffect(() => {
    if (!new URLSearchParams(location.search).has("probe")) return;
    const wait = setInterval(() => { if (STAGE.open) { clearInterval(wait); setTimeout(() => saveProbe(gl, scene), 1500); } }, 500);
    return () => clearInterval(wait);
  }, [gl, scene]);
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
  records: Entry[] | null;
  /** The hub has not answered, so there are no entries to show. */
  failed: boolean;
  drone: DroneInfo | null | undefined;
  /** A board or the drone, looked at from close by. */
  closeUp: string | null;
  door: React.RefObject<Door>;
  beyond: React.RefObject<boolean>;
  onAct: (a: Act) => void;
  onAgent: (a: Agent, over: boolean) => void;
  onMember: (a: Agent) => void;
  onBoard: (id: string) => void;
  /** The viewer has come to stand in front of a board. */
  onThere: (id: string) => void;
  onHover: (d: boolean) => void;
  onPick: () => void;
  onAway: () => void;
  nodes: OrbNode[];
  dots: Dot[];
  /** The entry under the pointer in the open orb. */
  onDot: (id: string | null) => void;
  hotNode: string | null;
  nodeButton: (id: string) => HTMLElement | null | undefined;
  gate: Gate;
  onThrough: () => void;
  onBack: () => void;
  /** Element that carries the label positions as CSS variables. */
  labels: React.RefObject<HTMLElement | null>;
  /** The way into the vault. */
  vault: Way;
  onInside: () => void;
  onShut: () => void;
  onFail: () => void;
}) {
  const gemma = useLook("gemma");
  const passage = useRef<Passage>({ t: 0 }), eye = useRef(ORB.clone()), { still, live, agents } = props;
  return (
    <Canvas
      shadows="soft"
      dpr={[1, 1.75]}
      frameloop="never" // Pulse draws the frames
      gl={{ antialias: true, alpha: true, powerPreference: "high-performance", toneMapping: THREE.ACESFilmicToneMapping, toneMappingExposure: 1.15 }}
      camera={{ fov: FOV, near: 0.1, far: 60, position: HOME.pos.toArray(), rotation: [0, 0, 0] }}
      onPointerMissed={props.onAway}
      aria-hidden
    >
      <color attach="background" args={["#060404"]} />
      <fogExp2 attach="fog" args={["#15100f", 0.016]} />
      <Viewer focus={props.focus} closeUp={props.closeUp} still={still} passage={passage} eye={eye} labels={props.labels} onThere={props.onThere} />
      <VaultWay way={props.vault} still={still} onInside={props.onInside} onShut={props.onShut} onFail={props.onFail} />
      <Setup />
      <Lights live={live} still={still} />
      <Torches still={still} />
      <Opening door={props.door} onAct={props.onAct} />
      <Pulse asleep={props.gate === "open"} live={live} />
      <Warmer />
      <Pace />
      <Suspense fallback={null}>
        <Stage name="hall">
          <HallModel still={still} live={live} />
          <VaultDoor still={still} hot={props.agent === "VAULT"} onHover={props.onAgent} onPick={props.onBoard} />
          <Shelf live={live} still={still} />
          <Hearth still={still} />
          <Plaques />
          <Workshop still={still} />
          <Dust still={still} />
          <Raven live={live} still={still} />
        </Stage>
      </Suspense>
      {agents && gemma && props.drone !== undefined && (
        <Suspense fallback={null}>
          <Stage name="council"><group name={OWN}>
            <HallCharacters agents={agents} hot={props.agent} still={still} live={live} onHover={props.onAgent} onPick={props.onMember} />
            {agents.filter((a) => a.place === "table").map((a) => <Ledger key={a.id} who={a} hot={props.agent === a.id} still={still} live={live} onHover={props.onAgent} onPick={props.onMember} />)}
            <Boards look={gemma} records={props.records} failed={props.failed} agents={agents} live={live} still={still} hot={props.agent} reading={props.closeUp} inside={props.focus && !isBoard(props.closeUp)} onHover={props.onAgent} onPick={props.onBoard} />
            <Suspense fallback={null}>{props.drone && <Drone key={props.drone.saved} info={props.drone} open={props.closeUp === "DRONE"} hot={props.agent === "DRONE"} still={still} live={live} onHover={props.onAgent} onPick={() => props.onBoard("DRONE")} />}</Suspense>
          </group></Stage>
        </Suspense>
      )}
      {agents && (
        <Suspense fallback={null}>
          <Stage name="events">
            <Runes agents={agents} live={live} still={still} />
            <Orb hover={props.hover} focus={props.focus} turn={props.turn} still={still} live={live} onHover={props.onHover} onPick={props.onPick} />
            <Streams live={live} still={still} />
            <Burst live={live} still={still} />
            <Sparks live={live} still={still} />
            <Portal gate={props.gate} passage={passage} eye={eye} still={still} beyond={props.beyond} onThrough={props.onThrough} onBack={props.onBack} />
            <Nodes nodes={REHEARSAL} hot={null} still={still} turn={props.turn} button={nobody} eye={unseen} />
          </Stage>
          <Nodes nodes={props.nodes} dots={props.dots} onDot={props.onDot} hot={props.hotNode} still={still} turn={props.turn} button={props.nodeButton} eye={eye} />
        </Suspense>
      )}
      {props.vault !== "shut" && <Safe onFail={props.onFail}><Suspense fallback={null}><Treasury still={still} way={props.vault} /></Suspense></Safe>}
    </Canvas>
  );
}

/** The vault's room may fail to load or to draw: the hall goes on, and the flat page opens instead. */
class Safe extends Component<{ children: ReactNode; onFail: () => void }, { broken: boolean }> {
  state = { broken: false };
  static getDerivedStateFromError() { return { broken: true }; }
  componentDidCatch(e: Error) { console.error("The vault's room:", e); this.props.onFail(); }
  render() { return this.state.broken ? null : this.props.children; }
}

/** A line of text changing on the page must not make the scene go through all its parts again. */
export default memo(HallScene);
