"use client";

import { useLoader, useThree } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { useFrame } from "./frame";
import type { AgentInfo } from "../agents";
import { now, type Live } from "./live";
import { apply, armsOf, chance, hold, JOBS, moveOf, MOVES, PARTS, pastime, pose, receive, settle, spring, type Act, type Mats, type Rig } from "./acts";
import { articulate } from "./hands";
import { fly, flutter, screen } from "./Astronaut";
import { WING } from "./mail";
import { dutyOf, LATE, SATELLITE } from "./duty";
import { atWork } from "./Sparks";
import { propOf } from "./Props";
import { awakeOf, fireMean, mirrors, placeTag, SEATS, withDraco } from "./stage";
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

useLoader.preload(GLTFLoader, SATELLITE, withDraco);
/** Children ride on their parent's joint: shoulder > elbow > wrist, and the mark sits in the head. */
export const JOINTS = [["Head", "Mark"], ["ArmL", "ForeL"], ["ArmR", "ForeR"], ["ForeL", "HandL"], ["ForeR", "HandR"]] as const;
function Member({ place, places, index, hot, still, live, onHover, onPick }: { place: Place; places: Place[]; index: number; hot: boolean; still: boolean; live: React.RefObject<Live>; onHover: (a: Agent, over: boolean) => void; onPick: (a: Agent) => void }) {
  const who = place.who;
  const gltf = useLoader(GLTFLoader, who.look.url, withDraco), satellite = useLoader(GLTFLoader, SATELLITE, withDraco); // each on its own: a list is remembered as a list, and everybody would read a satellite of their own
  const { size, camera } = useThree(), awake = awakeOf(who.id), played = useRef({ at: -99, step: 0 });
  const own = useRef({ missed: -1, poked: -99, asked: -99, left: { x: 1, v: 0 }, yaw: { x: 0, v: 0 }, pitch: { x: 0, v: 0 }, hot: { x: 0, v: 0 }, job: { x: 0, v: 0 }, duty: { x: 0, v: 0 }, on: false, u: 0, since: -1, over: 0, used: true });
  const state = useRef({ hot: 0, work: 0, job: 0, look: new THREE.Vector2(), yaw: 0, pitch: 0 });
  const tmp = useMemo(() => new THREE.Vector3(), []);
  const angle = THREE.MathUtils.degToRad(place.degrees), side = angle > 0 ? -1 : 1; // the hand on the far side from the viewer is the one raised, so it never crosses the face

  const { root, rig, mats, rest, arms, prop, does, duty } = useMemo(() => {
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
    const left = articulate(rig.HandL), right = articulate(rig.HandR);
    (rig.Head ?? rig.Body)!.attach(rig.Eyes ?? new THREE.Object3D()); // eyes and arms ride along
    if (!rig.Head) for (const a of [rig.ArmL, rig.ArmR]) a && rig.Body!.attach(a);
    for (const [up, down] of JOINTS) if (rig[up] && rig[down]) rig[up].attach(rig[down]);
    // the raised hand is lit on its own, so it needs its own material
    rig[side < 0 ? "HandL" : "HandR"]?.traverse((o) => { const mesh = o as THREE.Mesh; if (mesh.isMesh && (mesh.material as THREE.Material).name !== "raised") { mesh.material = (mesh.material as THREE.Material).clone(); (mesh.material as THREE.Material).name = "raised"; } });
    const mats: Mats = [];
    root.traverse((o) => {
      const mesh = o as THREE.Mesh;
      if (!mesh.isMesh) return;
      mesh.castShadow = true;
      const m = mesh.material as THREE.MeshStandardMaterial;
      if (m instanceof THREE.MeshPhysicalMaterial) m.sheen = 0; // reads as a white outline in this light
      if (mats.some((x) => x.m === m)) return; // pieces that share a material share its shader too
      if (rig.Chest) clothe(m, who.look.rim ?? 0);
      if (m.name === "mark" && who.look.rainbow) starlight(m, mesh.geometry);
      if (m.name === "visor") screen(m);
      if (m.name === "banner" && rig.Flag?.userData.cloth) fly(m, mesh, JSON.parse(rig.Flag.userData.cloth));
      mirrors(m, 2.1);
      appear(m, awake); mats.push({ m, glow: m.emissive.clone(), power: m.emissiveIntensity });
    });
    const rest = new Map(Object.values(rig).filter(Boolean).map((o) => [o!, o!.position.clone()]));
    const does = moveOf(who.look.move, rig), prop = who.chair === undefined ? null : propOf(does);
    const both = armsOf(rig, rest, left, right); if (both) both.seed = place.degrees;
    const duty = who.chair === undefined ? null : dutyOf(does, rig, both, { L: left, R: right }, who.color, satellite.scene);
    return { root, rig, mats, rest, arms: both, prop, does, duty };
  }, [gltf, satellite, who, side, awake, place.degrees]);

  useFrame((s, dt) => {
    const st = state.current, o = own.current, t = still ? 0 : s.clock.elapsedTime + index * 1.7;
    const working = live.current.worker === who.id; // their entry is on the table right now
    st.work += ((working ? 1 : 0) - st.work) * (still ? 1 : 1 - Math.exp(-dt * 4));
    st.hot = still ? (hot ? 1 : 0) : THREE.MathUtils.clamp(spring(o.hot, hot ? 1 : 0, dt, 9), 0, 1);
    const asked = live.current.poke[who.id] ?? -99;
    const L = live.current, clicked = asked !== o.asked && now() - o.poked > MOVES[does].seconds; // clicked again while still at it: they finish first
    if (clicked && o.duty.x < 0.03) { o.asked = asked; o.poked = o.duty.v ? now() : asked; } // busy with an audit: the tools are put down first
    // While Merlin audits, everyone works. They begin one after the other, and when it is over they finish what is in their hands.
    if (!L.busy) o.since = -1; else if (o.since < 0) o.since = now();
    const called = !still && !!duty && L.busy && now() - o.since > LATE[index % LATE.length];
    if (called) { o.on = true; o.over = 0; } else if (o.on) { o.over += dt; if (!duty || still || o.over > 4 || Math.floor((o.u + dt) / duty.beat) !== Math.floor(o.u / duty.beat)) o.on = false; }
    const away = clicked || now() - o.poked < MOVES[does].seconds || L.wing?.who === who.id, k = still || !duty ? 0 : THREE.MathUtils.clamp(spring(o.duty, o.on && !away ? 1 : 0, dt, away ? 11 : duty.pace), 0, 1);
    if (k < 0.002 && !(o.on && !away)) { o.u = 0; o.duty.x = o.duty.v = 0; } else o.u += Math.min(dt, 0.05);
    { const e = duty?.eyes ?? AHEAD; atWork(who.id, root.parent!.localToWorld(tmp.set(e[0], e[1], e[2])), who.color, duty ? k : !still && L.busy && now() - o.since > LATE[index % LATE.length] ? 1 : 0); }
    const lightUp = fireMean(), poke = still ? 99 : now() - o.poked;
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
    if (still) { st.yaw = o.yaw.x = angle * 0.4; st.pitch = 0; }
    else {
      const seen = live.current.gaze, to = attention(place, places, s.clock.elapsedTime, seen, s.camera.position);
      tmp.set(place.radius * Math.sin(angle), 1.5, -HALL.tableDistance - place.radius * Math.cos(angle));
      tmp.subVectors(to, tmp).applyAxisAngle(UP, angle);
      const pace = seen ? 9 : 4.6; // a head sets off gently, turns, and settles
      if (duty && o.on && !away && !seen && chance(Math.floor(t / 3.1) * 5.3 + index) > 0.22) tmp.set(duty.eyes[0], duty.eyes[1] - 1.5, duty.eyes[2]); // at the work, with a look up now and then
      let goal = Math.atan2(tmp.x, tmp.z);
      if (!seen && !(o.on && !away)) { // at rest nobody turns their face away from the viewer altogether
        tmp3.set(place.radius * Math.sin(angle), 1.5, -HALL.tableDistance - place.radius * Math.cos(angle));
        tmp3.subVectors(s.camera.position, tmp3).applyAxisAngle(UP, angle);
        const you = Math.atan2(tmp3.x, tmp3.z);
        goal = THREE.MathUtils.clamp(goal, you - 0.62, you + 0.62);
      }
      st.yaw = spring(o.yaw, THREE.MathUtils.clamp(goal, -1.5, 1.5), dt, pace, 0.88);
      st.pitch = spring(o.pitch, THREE.MathUtils.clamp(-Math.atan2(tmp.y, Math.hypot(tmp.x, tmp.z)), -0.5, 0.3), dt, pace, 0.88);
    }
    // Their job while an entry of theirs is on the table, and now and then without one; in between, a small thing or nothing.
    const wing = still ? null : live.current.wing?.who === who.id ? live.current.wing : null, idle = still ? null : pastime(does, index, s.clock.elapsedTime);
    // The mouse disturbs nobody. A click, a letter or something to look at does: what they were doing dies away, and they take up something new later instead of jumping back into the middle of it.
    if (idle && (wing || poke < Math.max(5, MOVES[does].seconds + 0.6) || live.current.gaze || o.on || k > 0)) o.missed = idle.n;
    const free = idle && idle.n !== o.missed ? 1 : 0, g = still ? 0 : THREE.MathUtils.clamp(spring(o.left, free, dt, free ? 12 : 8), 0, 1);
    const job = still ? st.work : wing || o.on || k > 0 ? 0 : Math.max(st.work, (idle?.job ?? 0) * g); st.job = still ? job : THREE.MathUtils.clamp(spring(o.job, job, dt, 11), 0, 1);
    const act: Act = { rig, rest, root, mats, arms, t, dt: still ? 0 : dt, g };
    if (rig.Flag) flutter.value = t;
    if (prop) { prop.group.visible = true; prop.tick(Math.max(st.job, k), poke, s.clock.elapsedTime); prop.group.visible &&= awake.value > 0.6; }
    if (arms) settle(arms, t);
    for (const o of [rig.Scythe, rig.Staff, rig.Flag]) if (o) { o.position.copy(rest.get(o)!); o.quaternion.identity(); }
    if (rig.Chest) {
      pose(act, k > 0 ? { ...st, work: Math.max(st.work, 0.3 * k) } : st, now() - (live.current.thanks[who.id] ?? -99), still, side);
      if (st.job > 0.002) JOBS[does](act, st.job, s.clock.elapsedTime);
      if (idle?.idle && g > 0.001) idle.idle(act, idle.u, t);
      if (duty) { duty.group.visible = k > 0; if (k > 0) duty.act(act, k, o.u, s.clock.elapsedTime); else if (o.used) duty.act({ ...act, dt: 0 }, 0, 0, 0); o.used = k > 0; }
      if (wing && wing.t < WING.end) receive(act, wing.t);
      perform(act, poke); if (arms) apply(arms, act); placeLabel(); return;
    }
    const { Body, Head, Eyes, ArmL, ArmR } = rig;
    const at = (o: THREE.Object3D) => rest.get(o)!, eyeAt = Eyes ? at(Eyes) : tmp;
    const breath = Math.sin(t * 1.5);
    if (Body) {
      Body.scale.set(1 + breath * 0.007, 1 + breath * 0.014, 1 + breath * 0.010);
      if (!Head) { // Claude has no neck: the whole creature turns, sways and hops
        const up = 0.5 - 0.5 * Math.cos(t * 4.2), fall = Math.max(0, Math.cos(t * 4.2)) ** 2 * st.hot; // it springs from soft legs: a little flatter on the ground, a little longer in the air
        Body.position.y = at(Body).y + up * (0.012 + 0.05 * st.hot); Body.scale.y *= 1 - 0.035 * fall + 0.02 * st.hot * up; Body.scale.x *= 1 + 0.02 * fall;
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
      o.rotation.x = Math.sin(t * 1.5 + k * 0.5 - 0.7) * 0.045 - (k > 0 ? 0.55 * st.hot * (0.8 + 0.2 * Math.sin(t * 9)) : 0); // a wave
      o.rotation.z = k * (0.02 + 0.03 * Math.sin(t * 1.5 - 0.9)) + Math.sin(t * 0.6 + k * 2) * 0.015; o.rotation.y = 0;
    }
    if (st.job > 0.002) JOBS[does](act, st.job, s.clock.elapsedTime);
    if (idle?.idle && g > 0.001) idle.idle(act, idle.u, t);
    if (duty) { if (k > 0) duty.act(act, k, o.u, s.clock.elapsedTime); else if (o.used !== false) duty.act({ ...act, dt: 0 }, 0, 0, 0); o.used = k > 0; }
    perform(act, poke);
    placeLabel();
  });

  function placeLabel() {
    tmp.set(0, who.look.height ?? 2.12, 0).applyMatrix4(root.parent!.matrixWorld);
    if (hot) placeTag("name", tmp, camera, size);
    placeTag(`card-${who.id}`, tmp, camera, size);
  }

  /** What they do when they are clicked. */
  function perform(act: Act, p: number) {
    const seat = root.parent!, seen = played.current, at = own.current.poked, move = MOVES[does];
    if (seen.at !== at) { seen.at = at; seen.step = 0; }
    if (p > move.seconds) { if (seen.step >= 0) { seen.step = -1; root.position.set(0, 0, 0); root.rotation.set(0, 0, 0); } return; }
    move.move(act, p);
    while (seen.step < move.cues.length && p >= move.cues[seen.step][0]) {
      const [, sound, from] = move.cues[seen.step++];
      sound?.();
      if (from) live.current.spark = { at: now(), pos: tmp3.set(...from).applyMatrix4(seat.matrixWorld).clone(), hue: who.color, wide: move.wide ?? 1, kind: KINDS[does] ?? 0 };
    }
  }

  const r = place.radius;
  return (
    <group
      ref={(o) => { if (o) SEATS.set(who.id, o); else SEATS.delete(who.id); }}
      position={[r * Math.sin(angle), 0, -HALL.tableDistance - r * Math.cos(angle)]}
      rotation={[0, -angle, 0]}
      onPointerOver={(e) => { e.stopPropagation(); onHover(who.id, true); }}
      onPointerMove={(e) => { e.stopPropagation(); onHover(who.id, true); }}
      onPointerOut={() => onHover(who.id, false)}
      onClick={(e) => { e.stopPropagation(); onPick(who.id); }}
    >
      <primitive object={root} />
      {prop && <primitive object={prop.group} />}
      {duty && <primitive object={duty.group} />}
    </group>
  );
}
/** Everyone's sparks are their own; the numbers are the branches of BURST_VERT. */
const KINDS: Record<string, number> = { nod: 0, scythe: 1, typing: 2, hops: 3, hammer: 4, staff: 5, float: 6 };
const AHEAD = [0, 1.05, 0.7]; // where the blank figure's work would be
const tmp2 = new THREE.Vector2(), tmp3 = new THREE.Vector3(), UP = new THREE.Vector3(0, 1, 0), seenAt = new THREE.Vector3();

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
const COOL: Record<string, number> = { trim: 0.20, edge: 0.34, steel: 0.16, bone: 0.05, raised: 0.05, robe: 0.055, shell: 0.06, glove: 0.05, banner: 0.09 };
/** Woven cloth, painted in the shader so it stays sharp up close: a fine twill, plus the rim light. Wooden parts get the rim light only. */
export function clothe(m: THREE.MeshStandardMaterial, edge: number) {
  if (m.name !== "robe" && m.name !== "wood" && m.name !== "vest") return;
  const rim = (m.userData.rim = { value: edge });
  m.onBeforeCompile = (sh) => {
    sh.uniforms.uRim = rim;
    sh.vertexShader = "varying vec3 vCloth;\n" + sh.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\n vCloth = position;");
    sh.fragmentShader = "varying vec3 vCloth;\nuniform float uRim;\n" + sh.fragmentShader
      .replace("#include <color_fragment>", m.name === "wood" ? "#include <color_fragment>" : m.name === "vest" ? `#include <color_fragment>
        { vec2 w_ = vec2(vCloth.x + vCloth.y, vCloth.x - vCloth.y) * 27.0, f_ = abs(fract(w_) - 0.5), c_ = floor(w_); float over_ = mod(c_.x + c_.y, 2.0), far_ = 1.0 - smoothstep(0.25, 0.9, fwidth(w_.x)); // broad ribbons, over and under each other
          float a_ = smoothstep(0.34, 0.28, f_.x), b_ = smoothstep(0.34, 0.28, f_.y), rib = max(a_ * (over_ > 0.5 ? 1.0 : 0.62), b_ * (over_ > 0.5 ? 0.62 : 1.0)); diffuseColor.rgb *= mix(1.7, 0.55 + 2.6 * rib, far_); }` : `#include <color_fragment>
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
      .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
        totalEmissiveRadiance += vec3(1.0, 0.50, 0.16) * smoothstep(0.075, 0.0, left_) * 2.6;
        { vec3 out_ = inverseTransformDirection(normal, viewMatrix); float edge_ = 1.0 - saturate(dot(normalize(vViewPosition), normal)); // the moon from the left, and a soft rim from behind
          totalEmissiveRadiance += vec3(0.42, 0.60, 1.0) * (diffuseColor.rgb * 0.20 * max(dot(out_, vec3(-0.838, 0.525, 0.150)), 0.0) + 0.16 * edge_ * edge_ * edge_ * smoothstep(-0.1, 0.9, dot(out_, vec3(-0.62, 0.55, -0.56)))) * min(uAwake, 1.0); }`);
  };
  m.customProgramCacheKey = () => `${key.call(m)}-appears`;
}

export default function HallCharacters({ agents, hot, still, live, onHover, onPick }: { agents: AgentInfo[]; hot: Agent | null; still: boolean; live: React.RefObject<Live>; onHover: (a: Agent, over: boolean) => void; onPick: (a: Agent) => void }) {
  const places = useMemo(() => placesOf(agents), [agents]);
  return <>{places.map((p, i) => <Member key={p.who.id} place={p} places={places} index={i} hot={hot === p.who.id} still={still} live={live} onHover={onHover} onPick={onPick} />)}</>;
}
