"use client";

import { useFrame, useLoader, useThree } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import type { AgentInfo } from "../agents";
import { now, type Live } from "./live";
import { chime, clink, shimmer, thump, tick, whoosh } from "./sound";
import { awakeOf, fireMean, mirrors, placeTag, withDraco } from "./stage";
import { HALL, ORB } from "./view";

export type Agent = string; // an ID from agents.json
interface Place { who: AgentInfo; degrees: number; radius: number }

/** Who is where. Agents with a chair sit in it; the others stand behind the gaps between the chairs, from the middle outwards. The viewer has the near side of the table. */
export function placesOf(agents: AgentInfo[]): Place[] {
  const chairs = HALL.seatAngles, here = agents.filter((a) => a.model !== "none" && a.place !== "table");
  const gaps = chairs.slice(1).map((a, i) => (a + chairs[i]) / 2).sort((a, b) => Math.abs(a) - Math.abs(b));
  let next = 0;
  return here.flatMap((who): Place[] => {
    if (who.chair !== undefined && chairs[who.chair] !== undefined) return [{ who, degrees: chairs[who.chair], radius: HALL.seatRadius }];
    const n = next++;
    return [{ who, degrees: gaps[n % gaps.length], radius: HALL.seatRadius + 0.55 + 0.7 * Math.floor(n / gaps.length) }];
  });
}

const PARTS = ["Body", "Head", "Eyes", "ArmL", "ArmR", "Chest", "Mark", "ForeL", "ForeR", "HandL", "HandR", "Scythe", "Staff", "Flag"] as const;
/** Children ride on their parent's joint: shoulder > elbow > wrist, and the mark sits in the head. */
const JOINTS = [["Head", "Mark"], ["ArmL", "ForeL"], ["ArmR", "ForeR"], ["ForeL", "HandL"], ["ForeR", "HandR"]] as const;
export const REACTION = 1.9; // seconds
type Rig = Partial<Record<(typeof PARTS)[number], THREE.Object3D>>;

function Member({ place, places, index, hot, still, live, onHover, onPick }: { place: Place; places: Place[]; index: number; hot: boolean; still: boolean; live: React.RefObject<Live>; onHover: (a: Agent, over: boolean) => void; onPick: (a: Agent) => void }) {
  const who = place.who;
  const gltf = useLoader(GLTFLoader, who.look.url, withDraco);
  const { size, camera } = useThree(), awake = awakeOf(who.id), played = useRef({ at: -99, step: 0 });
  const state = useRef({ hot: 0, work: 0, look: new THREE.Vector2(), yaw: 0, pitch: 0 });
  const tmp = useMemo(() => new THREE.Vector3(), []);
  const angle = THREE.MathUtils.degToRad(place.degrees), side = angle > 0 ? -1 : 1; // the hand on the far side from the viewer is the one raised, so it never crosses the face

  const { root, rig, mats, rest } = useMemo(() => {
    const root = gltf.scene.clone(true); // several agents may share a model
    const own = new Map<THREE.Material, THREE.Material>();
    root.traverse((o) => {
      const mesh = o as THREE.Mesh;
      if (!mesh.isMesh) return;
      const from = mesh.material as THREE.MeshStandardMaterial;
      if (!own.has(from)) {
        const m = from.clone();
        // The guest wears the agent's color: dark in the cloth, clear in the trim, and glowing in the eyes.
        if (m.name === "tint") m.color.set(who.color).multiplyScalar(0.34);
        if (m.name === "tinttrim") m.color.set(who.color);
        if (m.name === "tintglow") { m.color.set(who.color); m.emissive.set(who.color); }
        own.set(from, m);
      }
      mesh.material = own.get(from)!;
    });
    const rig: Rig = {};
    for (const p of PARTS) rig[p] = root.getObjectByName(p);
    root.updateMatrixWorld(true);
    (rig.Head ?? rig.Body)!.attach(rig.Eyes ?? new THREE.Object3D()); // eyes and arms ride along
    if (!rig.Head) for (const a of [rig.ArmL, rig.ArmR]) a && rig.Body!.attach(a);
    for (const [up, down] of JOINTS) if (rig[up] && rig[down]) rig[up].attach(rig[down]);
    // the raised hand is lit on its own, so it needs its own material
    rig[side < 0 ? "HandL" : "HandR"]?.traverse((o) => { const mesh = o as THREE.Mesh; if (mesh.isMesh && (mesh.material as THREE.Material).name !== "raised") { mesh.material = (mesh.material as THREE.Material).clone(); (mesh.material as THREE.Material).name = "raised"; } });
    const mats: { m: THREE.MeshStandardMaterial; glow: THREE.Color; power: number }[] = [];
    root.traverse((o) => {
      const mesh = o as THREE.Mesh;
      if (!mesh.isMesh) return;
      mesh.castShadow = true;
      const m = mesh.material as THREE.MeshStandardMaterial;
      if (m instanceof THREE.MeshPhysicalMaterial) m.sheen = 0; // reads as a white outline in this light
      if (mats.some((x) => x.m === m)) return; // pieces that share a material share its shader too
      if (rig.Chest) clothe(m, who.look.rim ?? 0);
      if (m.name === "mark" && who.look.rainbow) starlight(m, mesh.geometry);
      mirrors(m, 2.1);
      appear(m, awake); mats.push({ m, glow: m.emissive.clone(), power: m.emissiveIntensity });
    });
    const rest = new Map(Object.values(rig).filter(Boolean).map((o) => [o!, o!.position.clone()]));
    return { root, rig, mats, rest };
  }, [gltf, who, side, awake]);

  useFrame((s, dt) => {
    const st = state.current, t = still ? 0 : s.clock.elapsedTime + index * 1.7;
    const working = live.current.worker === who.id; // their entry is on the table right now
    st.work += ((working ? 1 : 0) - st.work) * (still ? 1 : 1 - Math.exp(-dt * 4));
    st.hot += ((hot ? 1 : 0) - st.hot) * (still ? 1 : 1 - Math.exp(-dt * 9));
    const lightUp = fireMean(), poke = still ? 99 : now() - (live.current.poke[who.id] ?? -99);
    for (const { m, glow, power } of mats) {
      m.envMapIntensity = 2.1 * lightUp;
      if (power > 0 && glow.getHex()) m.emissiveIntensity = power * (0.8 + 0.12 * Math.sin(t * 1.4) + 0.5 * st.hot + st.work * (0.5 + 0.4 * Math.sin(t * 5)));
      else { m.emissive.copy(m.color).multiplyScalar((rig.Chest ? 0.08 : 0.16) * st.hot + st.work * (0.14 + 0.08 * Math.sin(t * 3))); m.emissiveIntensity = 1; }
    }
    if (rig.Chest) for (const { m } of mats) if (COOL[m.name]) { const k = COOL[m.name] * (m.name === "robe" ? 1 : who.look.accent ?? 1); m.emissive.r += m.color.r * k * 0.76; m.emissive.g += m.color.g * k; m.emissive.b += m.color.b * k * 1.16; }
    for (const { m } of mats) if (m.userData.rim) m.userData.rim.value = (who.look.rim ?? 0) * (1 + 1.1 * st.hot + 0.5 * st.work);
    // Glance at the pointer, but mostly at the orb and the viewer.
    st.look.lerp(still ? tmp2.set(0, 0) : s.pointer, 1 - Math.exp(-Math.min(dt, 0.05) * 2.6));
    // Where to look: at whatever has just come through the door, or else at each other, the orb and the viewer by turns.
    if (still) { st.yaw = angle * 0.4; st.pitch = 0; }
    else {
      const seen = live.current.gaze, to = attention(place, places, s.clock.elapsedTime, seen, s.camera.position);
      tmp.set(place.radius * Math.sin(angle), 1.5, -HALL.tableDistance - place.radius * Math.cos(angle));
      tmp.subVectors(to, tmp).applyAxisAngle(UP, angle);
      const k = 1 - Math.exp(-Math.min(dt, 0.05) * (seen ? 6.5 : 2.4));
      let goal = Math.atan2(tmp.x, tmp.z);
      if (!seen) { // at rest nobody turns their face away from the viewer altogether
        tmp3.set(place.radius * Math.sin(angle), 1.5, -HALL.tableDistance - place.radius * Math.cos(angle));
        tmp3.subVectors(s.camera.position, tmp3).applyAxisAngle(UP, angle);
        const you = Math.atan2(tmp3.x, tmp3.z);
        goal = THREE.MathUtils.clamp(goal, you - 0.62, you + 0.62);
      }
      st.yaw += (THREE.MathUtils.clamp(goal, -1.5, 1.5) - st.yaw) * k;
      st.pitch += (THREE.MathUtils.clamp(-Math.atan2(tmp.y, Math.hypot(tmp.x, tmp.z)), -0.5, 0.3) - st.pitch) * k;
    }
    if (rig.Chest) { pose(rig, rest, st, live.current.thanks[who.id], t, still, mats, side); perform(poke); placeLabel(); return; }
    const { Body, Head, Eyes, ArmL, ArmR } = rig;
    const at = (o: THREE.Object3D) => rest.get(o)!, eyeAt = Eyes ? at(Eyes) : tmp;
    const breath = Math.sin(t * 1.5);
    if (Body) {
      Body.scale.set(1 + breath * 0.007, 1 + breath * 0.014, 1 + breath * 0.010);
      if (!Head) { // Claude has no neck: the whole creature turns, sways and hops
        Body.position.y = at(Body).y + Math.abs(Math.sin(t * 2.1)) * (0.012 + 0.05 * st.hot);
        Body.rotation.set(st.pitch * 0.35 - st.look.y * 0.04, THREE.MathUtils.clamp(st.yaw * 0.6, -0.52, 0.52) + st.look.x * 0.08 + Math.sin(t * 0.43) * 0.03, Math.sin(t * 0.9) * 0.018);
        if (Eyes) { // the eyes get there first and slide a little further than the body turns
          Eyes.position.x = eyeAt.x + THREE.MathUtils.clamp(st.yaw - Body.rotation.y, -0.5, 0.5) * 0.11;
          Eyes.position.y = eyeAt.y - THREE.MathUtils.clamp(st.pitch, -0.4, 0.3) * 0.07;
        }
      }
    }
    if (Head) {
      Head.position.y = at(Head).y + breath * 0.008;
      Head.rotation.set(st.pitch * 0.5 - 0.05, THREE.MathUtils.clamp(st.yaw * 0.88 + st.look.x * 0.08, -1.1, 1.1), Math.sin(t * 0.5) * 0.035 + 0.10 * st.hot);
    }
    if (Eyes) Eyes.scale.y = still ? 1 : 1 - 0.93 * Math.max(hold(t % 4.6, 4.2, 4.26, 4.29, 4.38), Math.floor(t / 4.6) % 3 === 1 ? hold(t % 4.6, 4.42, 4.47, 4.5, 4.58) : 0);
    for (const [o, k] of [[ArmL, -1], [ArmR, 1]] as const) {
      if (!o) continue;
      o.rotation.x = Math.sin(t * 0.8 + k) * 0.02 - st.work * Math.max(0, Math.sin(t * 11 + k * 1.6)) * 0.10 - (k > 0 ? 0.55 * st.hot * (0.8 + 0.2 * Math.sin(t * 9)) : 0); // a wave
      o.rotation.z = Math.sin(t * 0.6 + k * 2) * 0.015;
    }
    perform(poke);
    placeLabel();
  });

  function placeLabel() {
    tmp.set(0, who.look.height ?? 2.12, 0).applyMatrix4(root.parent!.matrixWorld);
    if (hot) placeTag("name", tmp, camera, size);
    placeTag(`card-${who.id}`, tmp, camera, size);
  }

  /** What they do when they are clicked. */
  function perform(p: number) {
    const seat = root.parent!, seen = played.current, at = live.current.poke[who.id] ?? -99, does = moveFor(who.look.move, rig);
    if (seen.at !== at) { seen.at = at; seen.step = 0; }
    if (p > does.seconds) { if (seen.step >= 0) { seen.step = -1; for (const o of [rig.Scythe, rig.Staff, rig.Flag]) if (o) { o.position.copy(rest.get(o)!); o.rotation.set(0, 0, 0); } root.position.set(0, 0, 0); root.rotation.set(0, 0, 0); } return; }
    does.move(rig, rest, root, p, mats);
    while (seen.step < does.cues.length && p >= does.cues[seen.step][0]) {
      const [, act, from] = does.cues[seen.step++];
      act?.();
      if (from) live.current.spark = { at: now(), pos: tmp3.set(...from).applyMatrix4(seat.matrixWorld).clone(), hue: who.color, wide: does.wide ?? 1 };
    }
  }

  const r = place.radius;
  return (
    <group
      position={[r * Math.sin(angle), 0, -HALL.tableDistance - r * Math.cos(angle)]}
      rotation={[0, -angle, 0]}
      onPointerOver={(e) => { e.stopPropagation(); onHover(who.id, true); }}
      onPointerMove={(e) => { e.stopPropagation(); onHover(who.id, true); }}
      onPointerOut={() => onHover(who.id, false)}
      onClick={(e) => { e.stopPropagation(); onPick(who.id); }}
    >
      <primitive object={root} />
    </group>
  );
}
const tmp2 = new THREE.Vector2(), tmp3 = new THREE.Vector3(), UP = new THREE.Vector3(0, 1, 0), seenAt = new THREE.Vector3();

const chance = (n: number) => { const v = Math.sin(n * 127.1 + 11.7) * 43758.5453; return v - Math.floor(v); };
/** What someone at the table is looking at right now. The two who sit together choose at the same moment, so now and then they turn to each other. */
function attention(me: Place, places: Place[], t: number, event: THREE.Vector3 | null, viewer: THREE.Vector3): THREE.Vector3 {
  if (event) return event;
  const headOf = (p: Place) => { const a = THREE.MathUtils.degToRad(p.degrees); return seenAt.set(p.radius * Math.sin(a), 1.4, -HALL.tableDistance - p.radius * Math.cos(a)); };
  const chair = me.who.chair ?? places.indexOf(me), pair = Math.floor(chair / 2), turn = Math.floor((t + pair * 1.9) / 4.3);
  const partner = places.find((p) => p !== me && p.who.chair !== undefined && Math.floor(p.who.chair / 2) === pair);
  if (partner && chance(turn * 7 + pair * 13) < 0.26) return headOf(partner);
  const own = chance(turn * 3 + chair * 17), others = places.filter((p) => p !== me);
  if (own < 0.2 && others.length) return headOf(others[Math.floor(chance(turn + chair * 5) * others.length)]);
  return own < 0.72 ? ORB : viewer;
}

/** A mark that runs from blue to violet to rose. */
function starlight(m: THREE.MeshStandardMaterial, g: THREE.BufferGeometry) {
  g.computeBoundingBox();
  const c = g.boundingBox!.getCenter(new THREE.Vector3()), r = g.boundingBox!.getSize(new THREE.Vector3()).x / 2;
  m.onBeforeCompile = (sh) => {
    sh.vertexShader = "varying vec3 vStar;\n" + sh.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\n vStar = position;");
    sh.fragmentShader = "varying vec3 vStar;\n" + sh.fragmentShader.replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
      float along = clamp((vStar.x - ${c.x.toFixed(4)} + vStar.y - ${c.y.toFixed(4)}) / ${(2.2 * r).toFixed(4)} + 0.5, 0.0, 1.0);
      vec3 hue = along < 0.5 ? mix(vec3(0.06, 0.24, 1.0), vec3(0.42, 0.20, 0.95), along * 2.0) : mix(vec3(0.42, 0.20, 0.95), vec3(1.0, 0.22, 0.34), along * 2.0 - 1.0);
      totalEmissiveRadiance *= hue * 1.9; diffuseColor.rgb *= hue;`);
  };
  m.customProgramCacheKey = () => "starlight";
}

/** Parts that must stay white (or steel) under orange firelight carry a little cool light of their own. */
const COOL: Record<string, number> = { trim: 0.20, edge: 0.34, steel: 0.16, bone: 0.05, raised: 0.05, robe: 0.055, shell: 0.06, glove: 0.05 };
/** Woven cloth, painted in the shader so it stays sharp up close: a fine twill, plus the rim light. Wooden parts get the rim light only. */
function clothe(m: THREE.MeshStandardMaterial, edge: number) {
  if (m.name !== "robe" && m.name !== "wood") return;
  const rim = (m.userData.rim = { value: edge });
  m.onBeforeCompile = (sh) => {
    sh.uniforms.uRim = rim;
    sh.vertexShader = "varying vec3 vCloth;\n" + sh.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\n vCloth = position;");
    sh.fragmentShader = "varying vec3 vCloth;\nuniform float uRim;\n" + sh.fragmentShader
      .replace("#include <color_fragment>", m.name === "wood" ? "#include <color_fragment>" : `#include <color_fragment>
        float twill = sin((vCloth.x + vCloth.z) * 620.0) * sin((vCloth.y - vCloth.z) * 620.0);
        twill *= 1.0 - smoothstep(0.4, 2.2, fwidth(vCloth.x + vCloth.z) * 620.0);
        diffuseColor.rgb *= 1.0 + 0.16 * twill;`)
      .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
        float turn = 1.0 - saturate(dot(normalize(vViewPosition), normal));
        float above = smoothstep(-0.45, 0.8, normal.y + 0.35 * abs(normal.x));
        totalEmissiveRadiance += vec3(0.74, 0.80, 0.92) * (pow(turn, 6.0) + 0.018) * above * uRim;`);
  };
  m.customProgramCacheKey = () => `cloth-${m.name}`;
}

const ease = (x: number) => { const v = Math.min(1, Math.max(0, x)); return v * v * (3 - 2 * v); };
/** 0 to 1 and back to 0 between a and d, holding from b to c. */
const hold = (x: number, a: number, b: number, c: number, d: number) => ease((x - a) / (b - a)) * (1 - ease((x - c) / (d - c)));

type Mats = { m: THREE.MeshStandardMaterial; glow: THREE.Color; power: number }[];
/** Moves rigid parts about their joints. Nothing is ever scaled or bent, and the palms stay on the table unless a hand is raised. */
function pose(rig: Rig, rest: Map<THREE.Object3D, THREE.Vector3>, st: { hot: number; work: number; look: THREE.Vector2; yaw: number; pitch: number }, thanked: number | undefined, t: number, still: boolean, mats: Mats, side: 1 | -1) {
  const since = performance.now() / 1000 - (thanked ?? -99), r = still || since > REACTION ? 9 : since / REACTION;
  const raise = hold(r, 0, 0.24, 0.62, 1), nod = hold(r, 0.2, 0.34, 0.4, 0.56) + 0.55 * hold(r, 0.52, 0.62, 0.66, 0.8), flare = hold(r, 0, 0.12, 0.45, 1);
  const breath = still ? 0 : Math.sin(t * 1.25);
  const { Body, Chest, Head } = rig;
  const [Arm, Fore, Hand, Rest] = side > 0 ? [rig.ArmR!, rig.ForeR!, rig.HandR!, rig.HandL!] : [rig.ArmL!, rig.ForeL!, rig.HandL!, rig.HandR!];
  const at = (o: THREE.Object3D) => rest.get(o)!;
  Body!.rotation.z = 0;
  Chest!.position.y = at(Chest!).y + breath * 0.008;
  Chest!.rotation.set(-breath * 0.012, THREE.MathUtils.clamp(st.yaw * 0.16, -0.16, 0.16), 0); // the shoulders follow the head a little
  Head!.position.y = at(Head!).y + breath * 0.011;
  Head!.rotation.set(-0.01 + st.pitch * 0.55 - st.look.y * 0.05 - 0.05 * st.hot + 0.19 * nod + (still ? 0 : 0.018 * Math.sin(t * 0.53)), THREE.MathUtils.clamp(st.yaw * 0.88 + st.look.x * 0.05, -1.12, 1.12), 0.05 * st.hot + (still ? 0 : 0.014 * Math.sin(t * 0.41)));
  // A blink: the light in the mark closes for a moment, sometimes twice.
  const b = (t % 5.3), shut = still ? 0 : Math.max(hold(b, 4.6, 4.67, 4.70, 4.80), Math.floor(t / 5.3) % 3 === 1 ? hold(b, 4.88, 4.94, 4.97, 5.06) : 0);
  for (const { m, power } of mats) if (m.name === "mark") m.emissiveIntensity = power * (0.95 + 0.06 * Math.sin(t * 1.4) + 0.4 * st.hot + 0.9 * flare + st.work * (0.35 + 0.25 * Math.sin(t * 4))) * (1 - 0.93 * shut);
  // The raised palm faces away from the candles, so it borrows some light from the orb it is greeting.
  for (const { m } of mats) if (m.name === "raised") { m.emissive.r += 0.10 * raise; m.emissive.g += 0.062 * raise; m.emissive.b += 0.034 * raise; };
  // One hand is raised to say "that one is mine"; while the entry is read, the other taps now and then.
  Arm.rotation.set(-0.20 * raise, 0, side * 0.16 * raise);
  Fore.rotation.set(-0.58 * raise, side * 0.16 * raise, 0);
  Hand.rotation.set(-0.50 * raise, 0, still ? 0 : 0.10 * raise * Math.sin(since * 9));
  const tap = still ? 0 : Math.max(0, Math.sin(t * 8)) * ease(Math.sin(t * 0.9) * 2 - 0.6) * (0.35 * st.work);
  for (const o of side > 0 ? [rig.ArmL!, rig.ForeL!] : [rig.ArmR!, rig.ForeR!]) o.rotation.set(0, 0, 0);
  Rest.rotation.set(-0.22 * tap, 0, 0);
}

/** They come into being from the feet up, along a glowing edge. */
function appear(m: THREE.MeshStandardMaterial, awake: { value: number }) {
  const before = m.onBeforeCompile, key = m.customProgramCacheKey;
  m.onBeforeCompile = (sh, gl) => {
    before.call(m, sh, gl);
    sh.uniforms.uAwake = awake;
    sh.vertexShader = "varying vec3 vRise;\n" + sh.vertexShader.replace("#include <project_vertex>", "#include <project_vertex>\n vRise = (modelMatrix * vec4(transformed, 1.0)).xyz;");
    sh.fragmentShader = `varying vec3 vRise; uniform float uAwake;
      float riseHash(vec3 p){ return fract(sin(dot(p, vec3(127.1, 311.7, 74.7))) * 43758.5453); }
      float riseNoise(vec3 p){ vec3 i=floor(p),f=fract(p); f=f*f*(3.0-2.0*f); return mix(mix(mix(riseHash(i),riseHash(i+vec3(1,0,0)),f.x),mix(riseHash(i+vec3(0,1,0)),riseHash(i+vec3(1,1,0)),f.x),f.y),mix(mix(riseHash(i+vec3(0,0,1)),riseHash(i+vec3(1,0,1)),f.x),mix(riseHash(i+vec3(0,1,1)),riseHash(i+vec3(1,1,1)),f.x),f.y),f.z); }
    ` + sh.fragmentShader
      .replace("#include <clipping_planes_fragment>", `#include <clipping_planes_fragment>
        float left_ = 9.0;
        if (uAwake < 1.0) { left_ = uAwake * 1.34 - 0.03 - (vRise.y * 0.40 + riseNoise(vRise * 13.0) * 0.16); if (left_ < 0.0) discard; }`)
      .replace("#include <emissivemap_fragment>", "#include <emissivemap_fragment>\n totalEmissiveRadiance += vec3(1.0, 0.50, 0.16) * smoothstep(0.075, 0.0, left_) * 2.6;");
  };
  m.customProgramCacheKey = () => `${key.call(m)}-appears`;
}

type Mover = { needs: (typeof PARTS)[number][]; seconds: number; wide?: number; cues: [number, (() => void) | null, ([number, number, number])?][]; move: (rig: Rig, rest: Map<THREE.Object3D, THREE.Vector3>, root: THREE.Object3D, t: number, mats: Mats) => void };
const arc = (t: number, a: number, b: number) => (t > a && t < b ? Math.sin(((t - a) / (b - a)) * Math.PI) : 0);
const lift = (rig: Rig, side: "L" | "R", k: number, out = 0.3) => { const s = side === "R" ? 1 : -1; rig[`Arm${side}`]!.rotation.x -= 0.55 * k; rig[`Arm${side}`]!.rotation.z += s * out * k; rig[`Fore${side}`]!.rotation.x -= 0.85 * k; };
/** What a character can do when it is clicked, by the name its look gives. Added on top of whatever it is doing. */
const MOVES: Record<string, Mover> = {
  // The scythe rises, spins once and is grounded with a thump.
  scythe: { needs: ["Scythe", "ArmL", "ForeL", "Head"], seconds: 2.3, wide: 1.2, cues: [[0.15, () => whoosh(0.8)], [1.28, () => thump(), [-0.57, 0.1, 0.1]]], move: (rig, rest, _r, t) => {
    const o = rig.Scythe!, at = rest.get(o)!, up = ease(t / 0.7) * (1 - Math.min(1, Math.max(0, (t - 1.05) / 0.23)) ** 2), ring = t > 1.28 ? Math.exp(-(t - 1.28) * 6) * Math.sin((t - 1.28) * 40) : 0;
    o.position.set(at.x - 0.06 * up, at.y + 0.52 * up, at.z + 0.1 * up); o.rotation.set(0, ease((t - 0.3) / 0.85) * Math.PI * 2, ring * 0.035 + 0.12 * up);
    lift(rig, "L", 0.75 * up, 0.5); rig.Head!.rotation.x += -0.16 * up + 0.22 * arc(t, 1.24, 1.9); } },
  // A burst of typing on the table, and the prompt on the face blinks.
  typing: { needs: ["ArmR", "ForeL", "ForeR", "HandL", "HandR", "Head"], seconds: 2.2, cues: [[0.1, tick], [0.24, tick], [0.35, tick], [0.5, tick], [0.62, tick], [0.74, tick], [0.9, tick], [1.02, tick], [1.14, tick], [1.55, () => { thump(); chime(); }, [0, 1.0, 0.75]]], move: (rig, _s, _r, t, mats) => {
    const on = 1 - ease((t - 1.15) / 0.12); for (const [s, k] of [["L", 0], ["R", 1.9]] as const) { rig[`Hand${s}`]!.rotation.x -= on * 0.30 * Math.max(0, Math.sin(t * 27 + k)); rig[`Fore${s}`]!.rotation.x -= on * 0.06 * Math.max(0, Math.sin(t * 27 + k)); }
    lift(rig, "R", 0.8 * arc(t, 1.18, 1.62), 0.1); rig.Head!.rotation.x += 0.12 * on + 0.1 * arc(t, 1.5, 2.1);
    for (const { m } of mats) if (m.name === "mark" && t < 1.5) m.emissiveIntensity *= Math.sin(t * 20) > -0.2 ? 1.5 : 0.15; } },
  // Two happy hops with a spin, and both arms up.
  hops: { needs: ["Body", "ArmL", "ArmR"], seconds: 1.9, cues: [[0.02, () => whoosh(0.4)], [0.5, () => thump()], [1.22, () => { thump(); shimmer(); }, [0, 0.95, 0.5]]], move: (rig, rest, _r, t) => {
    const b = rig.Body!, hop = arc(t, 0.05, 0.5) * 0.2 + arc(t, 0.58, 1.22) * 0.42, land = Math.exp(-Math.max(0, t - 0.5) * 14) * (t > 0.5 && t < 0.58 ? 1 : 0) + (t > 1.22 ? Math.exp(-(t - 1.22) * 9) : 0);
    b.position.y = rest.get(b)!.y + hop; b.rotation.y += ease((t - 0.58) / 0.62) * Math.PI * 2; b.scale.y *= 1 - 0.13 * land; b.scale.x *= 1 + 0.07 * land;
    for (const [o, k] of [[rig.ArmL!, -1], [rig.ArmR!, 1]] as const) o.rotation.z += k * (1.0 * arc(t, 0.05, 1.3) + 0.25 * arc(t, 0, 1.9) * Math.sin(t * 22)); } },
  // Three blows of the hammer, each with a spark.
  hammer: { needs: ["Body", "ArmL", "ArmR"], seconds: 2.1, wide: 0.7, cues: [[0.38, clink, [0.5, 0.95, 0.45]], [0.86, clink, [0.5, 0.95, 0.45]], [1.40, () => { clink(); thump(); }, [0.5, 0.95, 0.45]]], move: (rig, rest, _r, t) => {
    const blow = (at: number, big: number) => (t < at ? ease((t - at + 0.36) / 0.24) * (1 - Math.min(1, Math.max(0, (t - at + 0.09) / 0.09)) ** 2) : 0) * big, up = blow(0.38, 0.9) + blow(0.86, 0.9) + blow(1.4, 1.35), hit = [0.38, 0.86, 1.4].reduce((a, k) => a + (t > k ? Math.exp(-(t - k) * 13) : 0), 0);
    rig.ArmR!.rotation.x -= 1.25 * up - 0.28 * hit; rig.Body!.rotation.x -= 0.10 * up - 0.10 * hit; rig.Body!.position.y = rest.get(rig.Body!)!.y - 0.02 * hit; rig.ArmL!.rotation.z -= 0.25 * up; } },
  // The staff is raised and its star flares.
  staff: { needs: ["Staff", "ArmR", "ForeR", "Head"], seconds: 2.4, wide: 1.1, cues: [[0.1, shimmer], [0.75, chime, [0.62, 2.35, 0.12]]], move: (rig, rest, _r, t, mats) => {
    const o = rig.Staff!, at = rest.get(o)!, up = ease(t / 0.6) * (1 - ease((t - 1.6) / 0.6)); o.position.set(at.x, at.y + 0.26 * up, at.z + 0.06 * up); o.rotation.set(0.05 * up, ease((t - 0.2) / 1.5) * Math.PI * 2, 0);
    lift(rig, "R", 0.75 * up, 0.5); rig.Head!.rotation.x -= 0.2 * up; for (const { m } of mats) if (m.name === "star" || m.name === "mark") m.emissiveIntensity *= 1 + 2.4 * arc(t, 0.5, 1.9); } },
  // Low gravity: up from the chair, a slow roll of the shoulders, and down again.
  float: { needs: ["ArmL", "ForeL", "ArmR", "ForeR", "Head"], seconds: 3.6, wide: 0.8, cues: [[0.05, () => whoosh(1.4), [0, 0.6, 0.1]], [3.05, () => thump()]], move: (rig, rest, root, t) => {
    const up = ease(t / 1.3) * (1 - ease((t - 2.1) / 1.0)); root.position.y = 0.46 * up; root.rotation.set(-0.09 * up, 0.18 * Math.sin(t * 1.7) * up, 0.10 * Math.sin(t * 2.1) * up);
    lift(rig, "L", 0.55 * up + 0.10 * up * Math.sin(t * 2.4), 0.9); lift(rig, "R", 0.55 * up + 0.10 * up * Math.sin(t * 2.4 + 1.4), 0.9); rig.Head!.rotation.x -= 0.14 * up;
    const o = rig.Flag; if (o) { o.position.y = rest.get(o)!.y - 0.46 * up; o.rotation.z = 0.05 * Math.sin(t * 5) * up; } } },
  nod: { needs: [], seconds: 1.8, cues: [[0.3, chime, [0, 1.5, 0.35]]], move: (rig, _s, _r, t, mats) => { const k = arc(t, 0, 1.8); if (rig.ArmR) rig.ArmR.rotation.x -= 1.0 * k; if (rig.Head) rig.Head.rotation.x += 0.3 * arc(t, 0.3, 1.2); for (const { m } of mats) if (m.name === "tintglow") m.emissiveIntensity *= 1 + 2 * k; } },
};

/** A move whose parts the model does not have becomes a nod. */
const moveFor = (name: string | undefined, rig: Rig) => { const m = MOVES[name ?? "nod"]; return m && m.needs.every((p) => rig[p]) ? m : MOVES.nod; };

export default function HallCharacters({ agents, hot, still, live, onHover, onPick }: { agents: AgentInfo[]; hot: Agent | null; still: boolean; live: React.RefObject<Live>; onHover: (a: Agent, over: boolean) => void; onPick: (a: Agent) => void }) {
  const places = useMemo(() => placesOf(agents), [agents]);
  return <>{places.map((p, i) => <Member key={p.who.id} place={p} places={places} index={i} hot={hot === p.who.id} still={still} live={live} onHover={onHover} onPick={onPick} />)}</>;
}
