"use client";

import { useFrame, useThree } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { hold } from "./acts";
import { makeLetter, type Letter } from "./Letter";
import { LAMP } from "./Lights";
import { now, type Live } from "./live";
import { CATCH, DOOR, DOORWAY, FROM, OPEN_AT, ravenAt, READ, RHYTHM, soft, span, WING, type Catch } from "./mail";
import Shader from "./Shader";
import { BLOOM_FRAG, BLOOM_VERT, GLASS_VERT, HAZE_FRAG, HAZE_VERT, SHOCK_FRAG, SPILL_FRAG, TRAIL_FRAG, TRAIL_VERT, WHITE_FRAG } from "./shaders";
import { chime, shimmer, slap, thump, whoosh } from "./sound";
import { mirrors, placeTag, SEATS } from "./stage";
import { ORB } from "./view";

/** The doorway, in the middle of the wall's thickness, and the leaf, which hangs on the hall's side of the wall: an arched door cannot turn inside its own arch. */
const X = DOORWAY.x, Z = DOORWAY.z, LEAF = DOORWAY.leaf;
const ASIDE = new THREE.Vector3(-5.3, 1.62, -6.6); // the letter is carried round in front, not through
const SEGMENTS = 160, SLICES = 16, MOTES = 90;
const additive = { transparent: true, blending: THREE.AdditiveBlending, depthWrite: false } as const;
/** Thrown: quick from the hand, slower at the top, and drawn in at the end. */
const along = (f: number) => 0.62 * f + 0.38 * f ** 3.2;
interface Run { t: number; who: string; raven: boolean; step: number; ink: Letter; path: THREE.CatmullRomCurve3 | null }

/** The post: every letter on one unbroken line, from the doorway (or the raven) by way of a hand to the orb. The times are in mail.ts. */
export default function Post({ door, live, still, hot, onHover, onPick }: { door: THREE.Object3D; live: React.RefObject<Live>; still: boolean; hot: boolean; onHover: (id: string, over: boolean) => void; onPick: (id: string) => void }) {
  const { gl, camera } = useThree();
  const leaf = useRef<THREE.Group>(null), outside = useRef<THREE.Group>(null), light = useRef<THREE.Mesh>(null), wake = useRef<THREE.Mesh>(null), bloom = useRef<THREE.Mesh>(null), shock = useRef<THREE.Mesh>(null), motes = useRef<THREE.Points>(null);
  const pool = useMemo(() => [0, 1, 2, 3].map(() => makeLetter(mirrors)), []);
  const state = useRef({ runs: [] as Run[], open: 0, speed: 0, hit: -99, was: 0 });
  const v = useMemo(() => ({ gaze: new THREE.Vector3(), q: new THREE.Quaternion(), q2: new THREE.Quaternion(), a: new THREE.Vector3(), b: new THREE.Vector3(), hands: { at: new THREE.Vector3(), face: new THREE.Quaternion(), k: 0, read: 0, toss: 0 } as Catch }), []);
  const ribbon = useMemo(() => {
    const g = new THREE.BufferGeometry(), n = (SEGMENTS + 1) * 2, info: number[] = [], index: number[] = [];
    for (let i = 0; i <= SEGMENTS; i++) { info.push(i / SEGMENTS, -1, i / SEGMENTS, 1); if (i < SEGMENTS) index.push(i * 2, i * 2 + 1, i * 2 + 2, i * 2 + 2, i * 2 + 1, i * 2 + 3); }
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(n * 3), 3)); g.setAttribute("aNext", new THREE.BufferAttribute(new Float32Array(n * 3), 3)); g.setAttribute("aInfo", new THREE.Float32BufferAttribute(info, 2)); g.setIndex(index);
    return g;
  }, []);
  /** The way from a hand to the orb, and the light it leaves behind. */
  const aim = (from: THREE.Vector3) => {
    const to = v.a.subVectors(ORB, from), path = new THREE.CatmullRomCurve3([from.clone(), from.clone().add(v.b.set(Math.sign(to.x) * 0.16, 0.85, 0.08)), from.clone().addScaledVector(to, 0.30).add(v.b.set(0, 1.55, 0.55)), from.clone().addScaledVector(to, 0.68).add(v.b.set(0, 1.05, 0.95)), ORB.clone()], false, "centripetal");
    const p = ribbon.getAttribute("position") as THREE.BufferAttribute, q = ribbon.getAttribute("aNext") as THREE.BufferAttribute;
    for (let i = 0; i <= SEGMENTS; i++) { const u = Math.min(i / SEGMENTS, 0.998); path.getPoint(u, v.a); path.getPoint(u + 0.002, v.b); for (const s of [0, 1]) { p.setXYZ(i * 2 + s, v.a.x, v.a.y, v.a.z); q.setXYZ(i * 2 + s, v.b.x, v.b.y, v.b.z); } }
    p.needsUpdate = q.needsUpdate = true; return path;
  };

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

  useFrame((s, dt) => {
    const S = state.current, L = live.current, step = Math.min(dt, 0.05);
    if (hot) placeTag("name", v.b.set(LEAF + 0.5, 2.3, Z - 0.35), s.camera, s.size);
    if (still) { while (L.letters.length) L.thanks[L.letters.shift()!.who] = now(); return; } // reduced motion: the written line says it
    // The next letter leaves the door in rhythm, while the last one is still in the air; the raven carries one at a time.
    const next = L.letters.findIndex((l) => (l.raven ? !S.runs.some((r) => r.raven) : S.runs.every((r) => r.raven || r.t >= RHYTHM)));
    if (next >= 0 && S.runs.length < pool.length) { const [l] = L.letters.splice(next, 1); S.runs.push({ t: -step, ...l, step: 0, ink: pool.find((p) => S.runs.every((r) => r.ink !== p))!, path: null }); }
    if (!S.runs.length && S.open < 0.001 && S.was <= 0) return;
    let glow = 0, want = 0, lead: Run | null = null, seen: Run | null = null, busy: Run | null = null, heat = 0, fly = 0;

    for (const r of S.runs) {
      r.t += step;
      const t = r.t, W = r.raven, T = W ? WING : DOOR, { group: g, u: ink } = r.ink, cue = (n: number, at: number, act: () => void) => { if (r.step === n && t >= at) { r.step++; act(); } };
      ink.uTime.value = s.clock.elapsedTime;
      if (W) { cue(0, 0.05, () => whoosh(1.6)); cue(1, WING.taken, () => { slap(0.4); L.thanks[r.who] = now(); }); cue(2, WING.home, () => whoosh(0.9)); cue(3, WING.toss - 0.05, () => { r.path = aim(g.position); whoosh(1.3); }); cue(4, WING.hit, () => land(r)); }
      else { cue(0, 0, shimmer); cue(1, DOOR.pop, () => whoosh(0.6)); cue(2, DOOR.caught, () => { slap(0.5); L.thanks[r.who] = now(); }); cue(3, DOOR.toss, () => { r.path = aim(g.position); whoosh(1.2); }); cue(4, DOOR.hit, () => land(r)); }
      if (!W) { glow = Math.max(glow, hold(t, 0, DOOR.open + 0.1, DOOR.caught - 0.3, DOOR.caught + 0.5)); if (t > (S.open > 0.3 ? 0 : DOOR.open) && t < DOOR.caught - 0.15) want = 1; }
      v.q2.copy(camera.quaternion);
      const flying = !!r.path && t < T.hit; g.visible = t < T.hit && t > (W ? 0.2 : DOOR.pop);
      if (flying) {
        const f = span(t, T.toss, T.hit), e = along(f), k = Math.min(1, f * 6); r.path!.getPoint(e, g.position);
        g.quaternion.slerpQuaternions(g.quaternion, v.q2, 0.2); g.rotateZ(Math.sin(f * 9) * 0.10 * k); g.rotateY(Math.sin(f * 11) * 0.12 * k); g.rotateX(Math.sin(f * 9.2) * 0.07 * k);
        ink.uFlutter.value = 0.4 + 0.6 * k; ink.uCurl.value = soft(span(e, 0.66, 0.93)); ink.uHeat.value = soft(span(e, 0.78, 0.995)); g.scale.setScalar((W ? 0.8 : 1) * (1 - 0.45 * span(e, 0.86, 1)));
        fly = Math.max(fly, 0.35 + 0.65 * span(e, 0.5, 1)); lead = r; u.uHead.value = e;
      } else if (W) {
        const seat = SEATS.get(r.who);
        if (seat && t < T.hit) { // rolled up under the bird, then in a hand, opened, and read
          const k = soft(span(t, WING.taken - 0.05, WING.read)); ravenAt(Math.min(t, WING.land), seat, v.a); v.a.y -= 0.02; seat.localToWorld(v.b.copy(OPEN_AT)); g.position.lerpVectors(v.a, v.b, k); g.position.y += 0.012 * Math.sin(t * 4) * k;
          seat.getWorldQuaternion(v.q); if (t < WING.taken) g.quaternion.slerp(v.q, 0.15); else { g.quaternion.slerpQuaternions(v.q, v.q2, 0.25); g.rotateX(-0.28 * k); }
          ink.uCurl.value = 1 - soft(span(t, WING.taken + 0.02, WING.read + 0.15)); ink.uFlutter.value = 0.15; ink.uHeat.value = 0; g.scale.setScalar((0.52 + 0.28 * k) * soft(span(t, 0.2, 0.7)));
        }
      } else if (t > DOOR.pop) {
        const k = span(t, DOOR.pop, DOOR.caught), carry = soft(span(t, DOOR.caught - 0.05, DOOR.turned)), back = hold(t, DOOR.toss - 0.30, DOOR.toss - 0.10, DOOR.toss - 0.08, DOOR.toss + 0.02);
        if (k < 1) { g.position.lerpVectors(FROM, CATCH, 1 - (1 - k) ** 1.35); g.position.y += 0.62 * 4 * k * (1 - k) * 0.6; }
        else g.position.copy(CATCH).multiplyScalar((1 - carry) ** 2).addScaledVector(ASIDE, 2 * carry * (1 - carry)).addScaledVector(READ, carry * carry).add(v.a.set(-0.16, -0.07, -0.05).multiplyScalar(back));
        // It tumbles out, and is the right way up by the time it is caught.
        const loose = (1 - k) ** 1.6; g.quaternion.copy(v.q2); g.rotateY(-0.35 * (1 - carry)); g.rotateX(-0.12 + loose * 5.2); g.rotateZ(loose * 2.4 + 0.05 * Math.sin(t * 5) * (1 - carry));
        ink.uFlutter.value = 1 - 0.8 * k; ink.uCurl.value = 0; ink.uHeat.value = 0; g.scale.setScalar(0.55 + 0.45 * soft(span(k, 0, 0.35)));
      }
      if (t < T.hit) { if (!W && t < DOOR.away && !busy) busy = r; seen = seen && !flying ? seen : r; }
      if (t >= T.hit) heat = Math.max(heat, 34 * Math.exp(-(t - T.hit) * 3.4));
    }
    S.runs = S.runs.filter((r) => r.t < (r.raven ? WING.end : DOOR.end));
    const bird = S.runs.find((r) => r.raven); L.wing = bird ? Object.assign(L.wing ?? { t: 0, who: "" }, { t: bird.t, who: bird.who }) : null;
    if (L.letters.some((l) => !l.raven)) want = 1; // more to come: the door stays open

    /* the door: one spring, so that it never jerks however the letters come */
    const w = want ? 11 : 5.5, shut = S.open; S.speed += ((want - S.open) * w * w - 2 * w * S.speed) * step; S.open += S.speed * step; if (!want && S.open < 0.0005) S.open = S.speed = 0;
    if (shut > 0.03 && S.open <= 0.03) thump();
    const open = Math.max(0, S.open); leaf.current!.rotation.y = Math.PI / 2 + open * 1.46;
    // The white light is there before the door moves: first round its edges, then into the hall.
    const surge = 1 + 0.15 * Math.sin(s.clock.elapsedTime * 7); u.uOpen.value = soft(Math.min(open * 1.2, 1)); u.uTime.value = s.clock.elapsedTime;
    halo.uPower.value = Math.max(glow, open) * surge * 0.46; LAMP.day!.intensity = Math.max(glow * 0.8, open) * surge * 30; outside.current!.visible = open > 0.002; light.current!.visible = halo.uPower.value > 0.002;

    /* what Gemma does with it */
    if (busy) { const t = busy.t, h = v.hands; h.at.copy(t < DOOR.caught ? CATCH : busy.ink.group.position); h.face.copy(t < DOOR.caught ? camera.quaternion : busy.ink.group.quaternion); h.k = soft(span(t, DOOR.pop - 0.1, DOOR.caught - 0.05)) * (1 - soft(span(t, DOOR.toss + 0.02, DOOR.away))); h.read = hold(t, DOOR.caught + 0.1, DOOR.turned, DOOR.toss - 0.25, DOOR.toss - 0.05); h.toss = hold(t, DOOR.toss - 0.1, DOOR.toss + 0.08, DOOR.away - 0.05, DOOR.away + 0.35); L.hands = h; } else L.hands = null;

    bloom.current!.visible = fly > 0; if (lead) bloom.current!.position.copy(lead.ink.group.position); spot.uPower.value = fly * 0.75;
    LAMP.letter!.position.copy(lead ? lead.ink.group.position : ORB); LAMP.letter!.position.y += lead ? 0.12 : 0; LAMP.letter!.intensity = Math.max(fly * 12, heat); // the orb answers with a flash of its own
    gl.getDrawingBufferSize(u.uRes.value);
    const since = now() - S.hit; if (!lead) u.uHead.value = 1 + since * 0.5; // the ribbon keeps running into the orb after the letter has gone in
    wake.current!.visible = !!lead || since < 0.9; S.was = 1.9 - since;
    motes.current!.visible = wake.current!.visible;
    if (motes.current!.visible) {
      const p = dust.getAttribute("position") as THREE.BufferAttribute, q = ribbon.getAttribute("position") as THREE.BufferAttribute, t = s.clock.elapsedTime;
      for (let i = 0; i < MOTES; i++) { const lag = (i / MOTES) * 0.55, back = u.uHead.value - lag; if (back <= 0 || back >= 1) { p.setXYZ(i, 0, -50, 0); continue; } const n = Math.floor(back * SEGMENTS) * 2, wide = 0.03 + lag * 0.5; p.setXYZ(i, q.getX(n) + Math.sin(i * 12.9 + t) * wide, q.getY(n) + Math.sin(i * 78.2) * wide - lag * 0.35, q.getZ(n) + Math.cos(i * 37.7) * wide); }
      p.needsUpdate = true; (motes.current!.material as THREE.PointsMaterial).opacity = lead ? 0.9 : Math.max(0, 0.9 - since * 1.6);
    }
    u.uAge.value = since < 1.9 ? since : 9; shock.current!.visible = since < 1.9;
    // The council looks to the door, follows the letter from hand to hand, and into the orb.
    if (seen) { const t = seen.t; v.gaze.lerp(!seen.raven && t < DOOR.pop ? v.a.set(X + 0.4, 1.6, Z) : seen.ink.group.position, L.gaze ? 0.25 : 1); L.gaze = v.gaze; } else L.gaze = since < 0.9 ? v.gaze.copy(ORB) : null;
  });
  function land(r: Run) { r.ink.group.visible = false; state.current.hit = now(); live.current.burstAt = live.current.gulpAt = now(); chime(); }

  return (
    <>
      <group ref={leaf} name="leaf" position={[LEAF, 0, Z - 0.93]} rotation={[0, Math.PI / 2, 0]} onPointerOver={(e) => { e.stopPropagation(); onHover("VAULT", true); }} onPointerOut={() => onHover("VAULT", false)} onClick={(e) => { e.stopPropagation(); if (e.delta < 6) onPick("VAULT"); }}>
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
      </group>
      <mesh ref={light} visible={false} position={[X + 0.55, 1.6, Z]} renderOrder={3} frustumCulled={false}>
        <planeGeometry args={[2, 2]} />
        <Shader vertexShader={BLOOM_VERT} fragmentShader={BLOOM_FRAG} uniforms={halo} {...additive} />
      </mesh>
      {pool.map((p, i) => <primitive key={i} object={p.group} name="letter" />)}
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
