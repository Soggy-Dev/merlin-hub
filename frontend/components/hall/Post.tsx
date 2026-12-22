"use client";

import { useFrame, useLoader, useThree } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { LAMP } from "./Lights";
import { now, type Live } from "./live";
import Shader from "./Shader";
import { BLOOM_FRAG, BLOOM_VERT, GLASS_VERT, HAZE_FRAG, HAZE_VERT, SHADE_FRAG, SHOCK_FRAG, SPILL_FRAG, TRAIL_FRAG, TRAIL_VERT, WHITE_FRAG } from "./shaders";
import { chime, knock, shimmer, slam, slap, whoosh } from "./sound";
import { mirrors, withDraco } from "./stage";
import { HALL, ORB } from "./view";

/** The doorway, in the middle of the wall's thickness, and the leaf, which hangs on the hall's side of the wall: an arched door cannot turn inside its own arch. */
const X = -(HALL.halfWidth + 0.35), Z = -(HALL.firstPier + HALL.bay * (HALL.doorBay + 0.5)), LEAF = -(HALL.halfWidth - 0.1);
/** The order of events, in seconds: knock, fling open, toss, slam; the letter hits the floor, flips, flops and slides; a moment later it is picked up and taken to the orb. */
const KNOCKS = [0.1, 0.42, 0.74], OPEN = 1.1, OPENED = 1.42, TOSS = 1.62, LAND = 2.34, SLAM = 2.12, SLAMMED = 2.46, FLIP = 2.76, FLAT = 3.0, REST = 3.35, LIFT = 4.15, AWAY = 5.35, HIT = 7.5, END = 9.4;
const HALF_W = 0.28, HALF_H = 0.19, FLOOR = 0.022;
const span = (t: number, a: number, b: number) => THREE.MathUtils.clamp((t - a) / (b - a), 0, 1);
const soft = (t: number) => t * t * (3 - 2 * t);
/** Drawn off the floor gently, unhurried round the orb, then pulled in. */
const along = (f: number) => 0.5 * f ** 1.5 + 0.5 * f ** 2.4;
const SEGMENTS = 220, SLICES = 16, MOTES = 110;
const additive = { transparent: true, blending: THREE.AdditiveBlending, depthWrite: false } as const;
const FROM = new THREE.Vector3(X + 0.02, 1.22, Z + 0.05), FIRST = new THREE.Vector3(-5.0, 0, -7.85), SECOND = new THREE.Vector3(-4.72, 0, -7.45), STOP = new THREE.Vector3(-4.42, 0, -7.02), HELD = new THREE.Vector3(-4.3, 1.25, -6.85);

export default function Post({ door, live, still }: { door: THREE.Object3D; live: React.RefObject<Live>; still: boolean }) {
  const gltf = useLoader(GLTFLoader, "/models/letter.glb", withDraco);
  const { gl, camera } = useThree();
  const leaf = useRef<THREE.Group>(null), letter = useRef<THREE.Group>(null), shade = useRef<THREE.Mesh>(null);
  const outside = useRef<THREE.Group>(null), wake = useRef<THREE.Mesh>(null), bloom = useRef<THREE.Mesh>(null), shock = useRef<THREE.Mesh>(null), motes = useRef<THREE.Points>(null);
  const run = useRef({ t: -1, step: 0, from: null as string | null });
  const v = useMemo(() => ({ gaze: new THREE.Vector3(), q: new THREE.Quaternion(), q2: new THREE.Quaternion(), e: new THREE.Euler(), a: new THREE.Vector3(), b: new THREE.Vector3() }), []);
  const paper = useMemo(() => {
    const own: THREE.MeshStandardMaterial[] = [];
    gltf.scene.traverse((o) => { const m = (o as THREE.Mesh).material as THREE.MeshStandardMaterial | undefined; if (m) { mirrors(m, 2.1); own.push(m); } });
    return own;
  }, [gltf]);

  // over the council's heads, in front of whatever they hold, round the orb and in
  const path = useMemo(() => new THREE.CatmullRomCurve3([
    HELD.clone(), new THREE.Vector3(-4.25, 2.35, -6.35), new THREE.Vector3(-3.2, 3.7, -5.2), new THREE.Vector3(-1.5, 4.35, -4.25),
    new THREE.Vector3(0.35, 4.3, -3.95), new THREE.Vector3(1.6, 3.9, -4.5), new THREE.Vector3(1.75, 3.4, -5.35), new THREE.Vector3(0.95, 3.45, -5.75), ORB.clone(),
  ], false, "centripetal"), []);

  const ribbon = useMemo(() => {
    const g = new THREE.BufferGeometry(), p: number[] = [], next: number[] = [], info: number[] = [], index: number[] = [], a = new THREE.Vector3(), b = new THREE.Vector3();
    for (let i = 0; i <= SEGMENTS; i++) {
      const u = i / SEGMENTS;
      path.getPoint(Math.min(u, 0.999), a); path.getPoint(Math.min(u, 0.999) + 0.001, b);
      for (const side of [-1, 1]) { p.push(a.x, a.y, a.z); next.push(b.x, b.y, b.z); info.push(u, side); }
      if (i < SEGMENTS) index.push(i * 2, i * 2 + 1, i * 2 + 2, i * 2 + 2, i * 2 + 1, i * 2 + 3);
    }
    g.setAttribute("position", new THREE.Float32BufferAttribute(p, 3));
    g.setAttribute("aNext", new THREE.Float32BufferAttribute(next, 3));
    g.setAttribute("aInfo", new THREE.Float32BufferAttribute(info, 2));
    g.setIndex(index);
    return g;
  }, [path]);

  const haze = useMemo(() => { // slices of light standing one behind the other, from the doorway into the hall
    const g = new THREE.BufferGeometry(), p: number[] = [], uv: number[] = [], k: number[] = [], index: number[] = [];
    for (let i = 0; i < SLICES; i++) {
      const f = i / (SLICES - 1), x = X + 0.25 + f * 5.2, w = 0.98 + f * 1.7, h = 3.05 + f * 1.1, z = Z + f * 0.5;
      for (const [a, b] of [[0, 0], [1, 0], [0, 1], [1, 1]]) { p.push(x, 0.05 + b * h, z + (0.5 - a) * 2 * w); uv.push(a, b); k.push(f); }
      index.push(i * 4, i * 4 + 1, i * 4 + 2, i * 4 + 2, i * 4 + 1, i * 4 + 3);
    }
    g.setAttribute("position", new THREE.Float32BufferAttribute(p, 3));
    g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
    g.setAttribute("aK", new THREE.Float32BufferAttribute(k, 1));
    g.setIndex(index);
    return g;
  }, []);

  const dust = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(MOTES * 3).fill(-50), 3));
    return g;
  }, []);
  const u = useMemo(() => ({ uOpen: { value: 0 }, uTime: { value: 0 }, uHead: { value: 0 }, uLen: { value: 0.5 }, uFade: { value: 1 }, uRes: { value: new THREE.Vector2(1, 1) }, uAge: { value: 9 } }), []);
  const halo = useMemo(() => ({ uPower: { value: 0 }, uSize: { value: 4.6 }, uColor: { value: new THREE.Color(0.86, 0.93, 1) } }), []);
  const spot = useMemo(() => ({ uPower: { value: 0 }, uSize: { value: 0.8 }, uColor: { value: new THREE.Color(1, 0.74, 0.4) } }), []);
  const ring = useMemo(() => ({ uAge: u.uAge, uSize: { value: 3.6 } }), [u]);
  const dark = useMemo(() => ({ uPower: { value: 0 } }), []);

  useFrame((s, dt) => {
    const r = run.current, L = live.current, d = leaf.current!;
    if (still) { while (L.letters.length) { const who = L.letters.shift()!; L.thanks[who] = now(); } return; } // reduced motion: the written line says it
    if (r.t < 0) {
      if (!L.letters.length) return;
      r.from = L.letters.shift()!;
      r.t = 0; r.step = 0;
      knock(KNOCKS);
    } else r.t += Math.min(dt, 0.05);
    const t = r.t, mail = letter.current!;
    const cue = (n: number, at: number, act: () => void) => { if (r.step === n && t >= at) { r.step++; act(); } };
    cue(0, TOSS - 0.05, () => whoosh(0.7));
    cue(1, LAND, () => slap(0.5));
    cue(2, SLAMMED - 0.02, slam);
    cue(3, FLAT, () => slap(1));
    cue(4, LIFT, () => { shimmer(); if (r.from) L.thanks[r.from] = now(); }); // whoever sent it raises a hand, and up it goes
    cue(5, AWAY, () => whoosh(1.9));
    cue(6, HIT, () => { L.burstAt = L.gulpAt = now(); chime(); });

    /* the door */
    let shake = 0;
    for (const k of KNOCKS) if (t > k) shake += Math.exp(-(t - k) * 16) * Math.sin((t - k) * 70);
    if (t > SLAMMED) shake += 2.6 * Math.exp(-(t - SLAMMED) * 11) * Math.sin((t - SLAMMED) * 62);
    const swing = span(t, OPEN, OPENED), over = 1 + 0.07 * Math.sin(swing * Math.PI) * swing;
    const open = t < SLAM ? (1 - (1 - swing) ** 2.6) * over : 1 - span(t, SLAM, SLAMMED) ** 2.4; // flung open; slammed, faster and faster
    d.rotation.y = Math.PI / 2 + Math.max(0, open * 1.46 + shake * 0.010 * (open > 0.02 ? 1 : 0));
    d.position.x = LEAF + Math.abs(shake) * 0.007;
    const lit = soft(Math.min(open * 1.25, 1)), surge = 1 + 0.45 * Math.exp(-Math.abs(t - TOSS) * 5);
    u.uOpen.value = lit * surge;
    u.uTime.value = s.clock.elapsedTime;
    halo.uPower.value = lit * surge * 0.46;
    LAMP.day!.intensity = lit * surge * 30;
    outside.current!.visible = open > 0.002;

    /* the letter */
    const f = span(t, AWAY, HIT), e = along(f), flying = t >= AWAY && t < HIT;
    mail.visible = t > TOSS && t < HIT;
    let height = 0;
    if (t < AWAY) {
      // Lying flat it faces up with its top away from the viewer. tip turns it about its own long edge, roll about the short one.
      let tip = 0, roll = 0, turn = 0;
      if (t < LAND) { const k = span(t, TOSS, LAND); mail.position.lerpVectors(FROM, FIRST, k); height = FROM.y * (1 - k * k) + 0.55 * 4 * k * (1 - k) * 0.5; tip = 0.95 + (1 - k) * 6.6; roll = 0.5 * (1 - k); turn = -2.6 + 1.9 * k; }
      else if (t < FLIP) { const k = span(t, LAND, FLIP); mail.position.lerpVectors(FIRST, SECOND, k); height = 0.30 * 4 * k * (1 - k); tip = 0.95 - 1.75 * k; roll = 0.35 * Math.sin(k * Math.PI); turn = -0.7 + 0.75 * k; }
      else { // stands on its edge for a blink, then flops over flat and skids to a stop
        const k = span(t, FLIP, FLAT), slide = 1 - (1 - span(t, FLIP, REST)) ** 2.4; mail.position.lerpVectors(SECOND, STOP, slide);
        tip = -0.80 * (1 - k ** 2.2) - 0.10 * Math.sin(span(t, FLAT, FLAT + 0.16) * Math.PI); turn = 0.05 + 0.33 * slide;
      }
      v.q.setFromEuler(v.e.set(-Math.PI / 2 + tip, 0, 0)).premultiply(v.q2.setFromAxisAngle(UP, turn));
      v.q.multiply(v.q2.setFromAxisAngle(LONG, roll));
      const up = span(t, LIFT, AWAY), rise = soft(up);
      if (up > 0) { // the light takes hold: it trembles, comes loose, and turns to show its seal
        const grip = 1 - span(up, 0.25, 0.6);
        v.q2.copy(camera.quaternion); mail.quaternion.slerpQuaternions(v.q, v.q2, soft(span(up, 0.12, 0.95)));
        mail.rotateZ(Math.sin(t * 41) * 0.035 * grip * span(up, 0, 0.1));
        mail.position.lerpVectors(STOP, HELD, rise); height = HELD.y * rise;
      } else mail.quaternion.copy(v.q);
      // However it is turned, its lowest corner stays above the floor.
      v.a.set(HALF_W, 0, 0).applyQuaternion(mail.quaternion); v.b.set(0, HALF_H, 0).applyQuaternion(mail.quaternion);
      mail.position.y = Math.max(height, FLOOR + Math.abs(v.a.y) + Math.abs(v.b.y));
      mail.scale.setScalar(1);
    } else if (flying) {
      path.getPoint(e, mail.position);
      const near = span(e, 0.86, 1);
      mail.quaternion.copy(camera.quaternion); // its seal stays towards the viewer while it banks and flutters
      const ease = Math.min(1, f * 5);
      mail.rotateZ(Math.sin(f * 8.5) * 0.32 * ease + near * near * 5);
      mail.rotateY(Math.sin(f * 11) * 0.45 * ease);
      mail.rotateX(Math.sin(f * 9.2) * 0.2 * ease);
      mail.scale.setScalar(1 - 0.84 * near ** 1.6);
    }
    const low = t > TOSS && t < AWAY ? mail.position.y : 9;
    dark.uPower.value = 0.62 * Math.max(0, 1 - low / 0.9);
    shade.current!.visible = dark.uPower.value > 0.01;
    if (shade.current!.visible) { shade.current!.position.set(mail.position.x, 0.012, mail.position.z); shade.current!.scale.setScalar(1 + low * 1.3); }

    const held = soft(span(t, LIFT, LIFT + 0.6)), hot = t < HIT ? held * (0.55 + 0.45 * span(e, 0.6, 1)) : 0;
    bloom.current!.visible = hot > 0;
    if (hot > 0) bloom.current!.position.copy(mail.position);
    spot.uPower.value = hot * 0.8;
    LAMP.letter!.position.copy(t < HIT ? mail.position : ORB); LAMP.letter!.position.y += t < HIT ? 0.12 : 0;
    LAMP.letter!.intensity = t < HIT ? hot * 12 : 34 * Math.exp(-(t - HIT) * 3.4); // the orb answers with a flash of its own
    for (const m of paper) { m.emissive.copy(m.color); m.emissiveIntensity = 0.13 + 0.2 * held + 0.5 * span(e, 0.7, 1); }

    gl.getDrawingBufferSize(u.uRes.value);
    wake.current!.visible = t > AWAY && t < HIT + 0.9;
    u.uHead.value = e + Math.max(0, t - HIT) * 0.5; // the ribbon keeps running into the orb after the letter has gone in

    /* motes: thrown up where it lands, spiralling round it as it is lifted, strewn behind it on the way */
    const p = dust.getAttribute("position") as THREE.BufferAttribute, mat = motes.current!.material as THREE.PointsMaterial;
    motes.current!.visible = t > LAND && t < HIT + 0.7;
    if (motes.current!.visible) {
      const puff = t < LIFT;
      for (let i = 0; i < MOTES; i++) {
        const a = i * 2.39996, w = (i * 0.618) % 1;
        if (puff) { const age = t - (i % 2 ? FLAT : LAND), at = i % 2 ? STOP : FIRST; if (age < 0) p.setXYZ(i, 0, -50, 0); else { const out = 0.26 + (0.18 + 0.5 * w) * (1 - Math.exp(-age * 2.6)); p.setXYZ(i, at.x + Math.cos(a) * out, 0.03 + (0.05 + 0.16 * w) * (1 - Math.exp(-age * 3)), at.z + Math.sin(a) * out); } }
        else if (t < AWAY) { const k = (w + (t - LIFT) * 0.62) % 1, out = 0.52 * (1 - 0.55 * k); p.setXYZ(i, STOP.x + (mail.position.x - STOP.x) * k + Math.cos(a + t * 3.4) * out, 0.02 + (mail.position.y + 0.35) * k, STOP.z + (mail.position.z - STOP.z) * k + Math.sin(a + t * 3.4) * out); }
        else {
          const lag = (i / MOTES) * 0.55, back = u.uHead.value - lag;
          if (back <= 0.0 || back >= 1) { p.setXYZ(i, 0, -50, 0); continue; }
          path.getPoint(back, v.a);
          const w2 = 0.03 + lag * 0.5;
          p.setXYZ(i, v.a.x + Math.sin(i * 12.9 + t) * w2, v.a.y + Math.sin(i * 78.2) * w2 - lag * 0.35, v.a.z + Math.cos(i * 37.7) * w2);
        }
      }
      p.needsUpdate = true;
      mat.color.set(puff ? "#c9a883" : "#ffb765"); mat.size = puff ? 0.03 : 0.045;
      mat.opacity = puff ? 0.42 * Math.exp(-Math.max(0, t - FLAT) * 1.9) : t < HIT ? 0.9 * Math.min(1, (t - LIFT) * 3) : Math.max(0, 0.9 - (t - HIT) * 1.6);
    }

    u.uAge.value = t >= HIT ? t - HIT : 9;
    shock.current!.visible = t >= HIT && t < HIT + 1.9;
    // The council hears the knock, looks to the door, and follows the letter: to the floor, and into the orb.
    if (t < TOSS + 0.1) v.gaze.set(X + 0.4, 1.6, Z);
    else if (t < HIT) v.gaze.copy(mail.position);
    else v.gaze.copy(ORB);
    L.gaze = t > 0.25 && t < HIT + 0.9 ? v.gaze : null;
    if (t >= END) { r.t = -1; L.gaze = null; }
  });

  return (
    <>
      <group ref={leaf} position={[LEAF, 0, Z - 0.93]} rotation={[0, Math.PI / 2, 0]}>
        <primitive object={door} />
      </group>
      <group ref={outside} visible={false}>
        <mesh position={[X - 0.18, 1.62, Z]} rotation={[0, Math.PI / 2, 0]}>
          <planeGeometry args={[2.3, 3.22]} />
          <Shader vertexShader={GLASS_VERT} fragmentShader={WHITE_FRAG} uniforms={u} />
        </mesh>
        <mesh position={[X + 0.3 + 4.3, 0.14, Z]} rotation={[-Math.PI / 2, 0, 0]} renderOrder={1}>
          <planeGeometry args={[8.6, 9]} />
          <Shader vertexShader={GLASS_VERT} fragmentShader={SPILL_FRAG} uniforms={u} {...additive} />
        </mesh>
        <mesh geometry={haze} frustumCulled={false} renderOrder={2}>
          <Shader vertexShader={HAZE_VERT} fragmentShader={HAZE_FRAG} uniforms={u} {...additive} side={THREE.DoubleSide} />
        </mesh>
        <mesh position={[X + 0.55, 1.6, Z]} renderOrder={3} frustumCulled={false}>
          <planeGeometry args={[2, 2]} />
          <Shader vertexShader={BLOOM_VERT} fragmentShader={BLOOM_FRAG} uniforms={halo} {...additive} />
        </mesh>
      </group>
      <mesh ref={shade} visible={false} rotation={[-Math.PI / 2, 0, 0.38]} renderOrder={1}>
        <planeGeometry args={[0.95, 0.72]} />
        <Shader vertexShader={GLASS_VERT} fragmentShader={SHADE_FRAG} uniforms={dark} transparent depthWrite={false} />
      </mesh>
      <group ref={letter} visible={false}>
        <primitive object={gltf.scene} />
      </group>
      <mesh ref={bloom} visible={false} renderOrder={6} frustumCulled={false}>
        <planeGeometry args={[2, 2]} />
        <Shader vertexShader={BLOOM_VERT} fragmentShader={BLOOM_FRAG} uniforms={spot} {...additive} />
      </mesh>
      <mesh ref={wake} visible={false} geometry={ribbon} frustumCulled={false} renderOrder={7}>
        <Shader vertexShader={TRAIL_VERT} fragmentShader={TRAIL_FRAG} uniforms={u} {...additive} side={THREE.DoubleSide} />
      </mesh>
      <points ref={motes} visible={false} geometry={dust} frustumCulled={false} renderOrder={7}>
        <pointsMaterial color="#ffb765" size={0.045} transparent opacity={0} blending={THREE.AdditiveBlending} depthWrite={false} />
      </points>
      <mesh ref={shock} position={ORB} visible={false} renderOrder={8} frustumCulled={false}>
        <planeGeometry args={[2, 2]} />
        <Shader vertexShader={BLOOM_VERT} fragmentShader={SHOCK_FRAG} uniforms={ring} {...additive} depthTest={false} />
      </mesh>
    </>
  );
}
const UP = new THREE.Vector3(0, 1, 0), LONG = new THREE.Vector3(0, 1, 0);
