"use client";

import { useFrame, useLoader, useThree } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { DRACOLoader } from "three/examples/jsm/loaders/DRACOLoader.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { now, type Live } from "./live";
import Shader from "./Shader";
import { BLOOM_FRAG, BLOOM_VERT, GLASS_VERT, HAZE_FRAG, HAZE_VERT, SHOCK_FRAG, SPILL_FRAG, TRAIL_FRAG, TRAIL_VERT, WHITE_FRAG } from "./shaders";
import { chime, knock, thud, whoosh } from "./sound";
import { HALL, ORB } from "./view";

const draco = new DRACOLoader().setDecoderPath("/draco/");
/** The doorway, in the middle of the wall's thickness. */
const X = -(HALL.halfWidth + 0.35), Z = -(HALL.firstPier + HALL.bay * (HALL.doorBay + 0.5));
/** The order of events, in seconds. */
const KNOCKS = [0.1, 0.42, 0.74], OPEN = 1.15, OPENED = 2.0, SHOOT = 1.95, HIT = 4.85, SHUT = 5.35, SHUT_AT = 6.25, END = 7.2;
const span = (t: number, a: number, b: number) => THREE.MathUtils.clamp((t - a) / (b - a), 0, 1);
const soft = (t: number) => t * t * (3 - 2 * t);
/** Shot out fast, unhurried round the orb, then drawn in. */
const along = (f: number) => 0.5 * (1 - (1 - f) ** 2.4) + 0.5 * f ** 1.9;
const SEGMENTS = 220, SLICES = 16;
const additive = { transparent: true, blending: THREE.AdditiveBlending, depthWrite: false } as const;

/** The side door and the post. A knock; the door opens onto pure light; a sealed letter shoots out, circles the orb and is taken in; the door falls shut. */
export default function Post({ door, live, still }: { door: THREE.Object3D; live: React.RefObject<Live>; still: boolean }) {
  const gltf = useLoader(GLTFLoader, "/models/letter.glb", (l) => l.setDRACOLoader(draco));
  const { scene, gl, camera } = useThree();
  const leaf = useRef<THREE.Group>(null), letter = useRef<THREE.Group>(null), day = useRef<THREE.PointLight>(null), glow = useRef<THREE.PointLight>(null);
  const outside = useRef<THREE.Group>(null), wake = useRef<THREE.Group>(null), bloom = useRef<THREE.Mesh>(null), shock = useRef<THREE.Mesh>(null), sparks = useRef<THREE.Points>(null);
  const run = useRef({ t: -1, step: 0, warm: 0 });
  const gaze = useMemo(() => new THREE.Vector3(), []);

  const path = useMemo(() => new THREE.CatmullRomCurve3([
    new THREE.Vector3(X - 0.25, 1.45, Z), new THREE.Vector3(X + 1.5, 1.75, Z + 1.0), new THREE.Vector3(-3.7, 3.0, -6.9), new THREE.Vector3(-2.35, 4.05, -5.0),
    new THREE.Vector3(-0.5, 4.25, -3.95), new THREE.Vector3(1.35, 3.95, -4.1), new THREE.Vector3(1.95, 3.35, -5.2), new THREE.Vector3(1.0, 3.45, -5.75), ORB.clone(),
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
      for (const [u, v] of [[0, 0], [1, 0], [0, 1], [1, 1]]) { p.push(x, 0.05 + v * h, z + (0.5 - u) * 2 * w); uv.push(u, v); k.push(f); }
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
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(90 * 3).fill(-50), 3));
    return g;
  }, []);
  const u = useMemo(() => ({ uOpen: { value: 0 }, uTime: { value: 0 }, uHead: { value: 0 }, uLen: { value: 0.55 }, uFade: { value: 1 }, uRes: { value: new THREE.Vector2(1, 1) }, uAge: { value: 9 } }), []);
  const halo = useMemo(() => ({ uPower: { value: 0 }, uSize: { value: 4.6 }, uColor: { value: new THREE.Color(0.86, 0.93, 1) } }), []);
  const spot = useMemo(() => ({ uPower: { value: 0 }, uSize: { value: 0.8 }, uColor: { value: new THREE.Color(1, 0.74, 0.4) } }), []);
  const ring = useMemo(() => ({ uAge: u.uAge, uSize: { value: 3.6 } }), [u]);

  useFrame((s, dt) => {
    const r = run.current, L = live.current;
    if (still) { L.letters = 0; return; } // reduced motion: the written line says it
    if (r.t < 0) {
      // Drawn dark for its first frames, while the hall is still fading in, so nothing has to be prepared when a letter comes.
      if (r.warm < 4) { const on = ++r.warm < 4; for (const o of [outside, wake, shock, bloom, letter]) o.current!.visible = on; letter.current!.position.set(0, -5, 0); return; }
      if (!L.letters) return;
      L.letters--;
      r.t = 0; r.step = 0;
      knock(KNOCKS);
    } else r.t += Math.min(dt, 0.1);
    const t = r.t, mail = letter.current!, d = leaf.current!;
    if (r.step === 0 && t >= SHOOT - 0.12) { r.step = 1; whoosh(2.6); }
    if (r.step === 1 && t >= HIT) { r.step = 2; L.burstAt = now(); L.gulpAt = now(); chime(); }
    if (r.step === 2 && t >= SHUT_AT - 0.04) { r.step = 3; thud(); }

    let shake = 0;
    for (const k of KNOCKS) if (t > k) shake += Math.exp(-(t - k) * 16) * Math.sin((t - k) * 70);
    if (t > SHUT_AT) shake += 1.4 * Math.exp(-(t - SHUT_AT) * 13) * Math.sin((t - SHUT_AT) * 60);
    // flung open a little too far, settles; then falls shut, faster towards the end
    const swing = span(t, OPEN, OPENED), over = 1 + 0.10 * Math.sin(swing * Math.PI) * swing;
    const open = (1 - (1 - swing) ** 3) * over * (1 - span(t, SHUT, SHUT_AT) ** 2.2);
    d.rotation.y = Math.PI / 2 + open * 1.42 + shake * 0.012;
    d.position.x = X + shake * 0.006;

    const lit = soft(Math.min(open * 1.25, 1)), surge = 1 + 0.55 * Math.exp(-Math.abs(t - SHOOT) * 3.2); // it flares as the letter leaves
    u.uOpen.value = lit * surge;
    u.uTime.value = s.clock.elapsedTime;
    halo.uPower.value = lit * surge * 0.46;
    day.current!.intensity = lit * surge * 30;
    outside.current!.visible = open > 0.002;

    const f = span(t, SHOOT, HIT), e = along(f), flying = t > SHOOT && t < HIT;
    mail.visible = flying;
    if (flying) {
      path.getPoint(e, mail.position);
      const near = span(e, 0.86, 1), out = span(f, 0, 0.1);
      mail.quaternion.copy(camera.quaternion); // its seal stays towards the viewer while it banks and flutters
      mail.rotateZ(Math.sin(f * 8.5) * 0.34 + (1 - out) * 2.4 + near * near * 5);
      mail.rotateY(Math.sin(f * 11 + 0.6) * 0.5 + (1 - out) * 2.2);
      mail.rotateX(Math.sin(f * 9.2) * 0.22);
      mail.scale.setScalar((0.5 + 0.55 * soft(out)) * (1 - 0.84 * near ** 1.6));
    }
    const hot = flying ? 0.6 + 0.4 * span(e, 0.6, 1) : 0;
    bloom.current!.visible = flying;
    if (flying) bloom.current!.position.copy(mail.position);
    spot.uPower.value = hot * 0.8;
    glow.current!.position.copy(flying ? mail.position : ORB);
    glow.current!.intensity = flying ? hot * 13 : t >= HIT ? 34 * Math.exp(-(t - HIT) * 3.4) : 0; // the orb answers with a flash of its own
    mail.traverse((o) => {
      const m = (o as THREE.Mesh).material as THREE.MeshStandardMaterial | undefined;
      if (!m) return;
      if (scene.environment && m.envMap !== scene.environment) { m.envMap = scene.environment; m.envMapIntensity = 2.1; m.needsUpdate = true; }
      m.emissive.copy(m.color);
      m.emissiveIntensity = 0.32 + 0.5 * span(e, 0.7, 1);
    });

    gl.getDrawingBufferSize(u.uRes.value);
    wake.current!.visible = t > SHOOT && t < HIT + 0.9;
    u.uHead.value = e + Math.max(0, t - HIT) * 0.5; // the ribbon keeps running into the orb after the letter has gone in
    u.uFade.value = 1;
    const p = dust.getAttribute("position") as THREE.BufferAttribute;
    if (wake.current!.visible) {
      for (let i = 0; i < p.count; i++) {
        const lag = (i / p.count) * 0.6, back = u.uHead.value - lag;
        if (back <= 0.02 || back >= 1) { p.setXYZ(i, 0, -50, 0); continue; }
        path.getPoint(back, tmp);
        const w = 0.03 + lag * 0.5;
        p.setXYZ(i, tmp.x + Math.sin(i * 12.9 + t) * w, tmp.y + Math.sin(i * 78.2) * w - lag * 0.35, tmp.z + Math.cos(i * 37.7) * w);
      }
      p.needsUpdate = true;
    }
    (sparks.current!.material as THREE.PointsMaterial).opacity = t < HIT ? 0.9 : Math.max(0, 0.9 - (t - HIT) * 1.6);

    u.uAge.value = t >= HIT ? t - HIT : 9;
    shock.current!.visible = t >= HIT && t < HIT + 1.9;
    // The council hears the knock, looks to the door, and follows the letter into the orb.
    if (t < SHOOT) gaze.set(X + 0.4, 1.6, Z);
    else if (t < HIT) gaze.copy(mail.position);
    else gaze.copy(ORB);
    L.gaze = t > 0.25 && t < HIT + 0.9 ? gaze : null;
    if (t >= END) { r.t = -1; L.gaze = null; }
  });

  return (
    <>
      <group ref={leaf} position={[X, 0, Z - 0.93]} rotation={[0, Math.PI / 2, 0]}>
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
      {/* The lights always exist, dark when idle: adding one would rebuild every material in the hall. */}
      <pointLight ref={day} position={[X + 1.9, 1.55, Z + 0.3]} color="#e6f0ff" intensity={0} distance={15} decay={1.7} />
      <pointLight ref={glow} color="#ffb060" intensity={0} distance={7} decay={2} />
      <group ref={letter} visible={false}>
        <primitive object={gltf.scene} />
      </group>
      <mesh ref={bloom} visible={false} renderOrder={6} frustumCulled={false}>
        <planeGeometry args={[2, 2]} />
        <Shader vertexShader={BLOOM_VERT} fragmentShader={BLOOM_FRAG} uniforms={spot} {...additive} />
      </mesh>
      <group ref={wake} visible={false}>
        <mesh geometry={ribbon} frustumCulled={false} renderOrder={7}>
          <Shader vertexShader={TRAIL_VERT} fragmentShader={TRAIL_FRAG} uniforms={u} {...additive} side={THREE.DoubleSide} />
        </mesh>
        <points ref={sparks} geometry={dust} frustumCulled={false} renderOrder={7}>
          <pointsMaterial color="#ffb765" size={0.045} transparent opacity={0} blending={THREE.AdditiveBlending} depthWrite={false} />
        </points>
      </group>
      <mesh ref={shock} position={ORB} visible={false} renderOrder={8} frustumCulled={false}>
        <planeGeometry args={[2, 2]} />
        <Shader vertexShader={BLOOM_VERT} fragmentShader={SHOCK_FRAG} uniforms={ring} {...additive} depthTest={false} />
      </mesh>
    </>
  );
}
const tmp = new THREE.Vector3();
