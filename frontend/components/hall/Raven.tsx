"use client";

import { useLoader } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { useFrame } from "./frame";
import { chance, hold } from "./acts";
import type { Live } from "./live";
import { ARM, PERCH, ravenAt, span, WING } from "./mail";
import { fireMean, mirrors, SEATS, STAGE, withDraco } from "./stage";

const SIZE = 1.35, HOME_YAW = -0.75;
/** The raven: up on a pier it looks about and shakes its feathers; when a letter of its own comes, it brings it down to whoever sent it. */
export default function Raven({ live, still }: { live: React.RefObject<Live>; still: boolean }) {
  const gltf = useLoader(GLTFLoader, "/models/raven.glb", withDraco), body = useRef<THREE.Group>(null);
  const part = useMemo(() => {
    const o: Record<string, THREE.Object3D> = {}, mats: THREE.MeshStandardMaterial[] = [];
    for (const n of ["Body", "Head", "Folded", "WingL", "WingR", "TipL", "TipR"]) o[n] = gltf.scene.getObjectByName(n)!;
    gltf.scene.updateMatrixWorld(true); o.WingL.attach(o.TipL); o.WingR.attach(o.TipR); o.Body.attach(o.Head);
    gltf.scene.traverse((m) => { const x = (m as THREE.Mesh).material as THREE.MeshStandardMaterial | undefined; if (x) { mirrors(x, 0.8); mats.push(x); } });
    return { o, mats, plume: mats.filter((m) => m.name.startsWith("plume")) };
  }, [gltf]);
  const v = useMemo(() => ({ a: new THREE.Vector3(), b: new THREE.Vector3(), yaw: HOME_YAW, pitch: 0, look: 0, beat: 0 }), []);
  useFrame((s, dt) => {
    const g = body.current!, t = still ? 3 : s.clock.elapsedTime, w = live.current.wing, seat = w && SEATS.get(w.who), k = 1 - Math.exp(-Math.min(dt, 0.05) * 9), { Body, Head, Folded, WingL, WingR, TipL, TipR } = part.o;
    g.visible = STAGE.hall.value > 0.3;
    let fly = 0, yaw = HOME_YAW, pitch = 0, tight = 0; // tight: close to something, so the wings go up instead of out
    if (w && seat && w.t < WING.back) {
      ravenAt(w.t, seat, v.a); ravenAt(w.t + 0.04, seat, v.b).sub(v.a);
      g.position.copy(v.a); const speed = v.b.length() / 0.04; fly = Math.max(hold(w.t, 0, 0.12, WING.land - 0.15, WING.land + 0.05), hold(w.t, WING.home, WING.home + 0.1, WING.back - 0.12, WING.back));
      if (speed > 0.25 && fly > 0.3) { yaw = Math.atan2(v.b.x, v.b.z); pitch = THREE.MathUtils.clamp(-Math.atan2(v.b.y, Math.hypot(v.b.x, v.b.z)), -0.6, 0.7) * 0.7 - 0.7 * hold(w.t, WING.land - 0.5, WING.land - 0.2, WING.land - 0.1, WING.land + 0.1); }
      else if (w.t > WING.read) yaw = Math.atan2(seat.localToWorld(v.b.set(ARM.x, ARM.y, 3)).x - v.a.x, v.b.z - v.a.z); // turns round on the arm before it spreads its wings
      else yaw = Math.atan2(seat.getWorldPosition(v.b).x - v.a.x, v.b.z - v.a.z);
      tight = 1 - THREE.MathUtils.smoothstep(Math.min(v.a.distanceTo(PERCH), v.a.distanceTo(seat.localToWorld(v.b.copy(ARM)))), 0.35, 1.25);
    } else g.position.copy(PERCH);
    v.yaw += Math.atan2(Math.sin(yaw - v.yaw), Math.cos(yaw - v.yaw)) * k; v.pitch += (pitch - v.pitch) * k;
    g.rotation.set(v.pitch + 0.25 * fly, v.yaw, 0, "YXZ");
    // Beats hard when it starts and when it lands, and glides between.
    const hard = w ? Math.max(1 - span(w.t, 0.3, 0.9), hold(w.t, WING.land - 0.7, WING.land - 0.4, WING.land, WING.land + 0.2), w.t > WING.home ? 1 : 0) : 0; v.beat += dt * (6 + 13 * hard);
    const flap = Math.sin(v.beat) * (0.10 + 0.72 * hard), late = Math.sin(v.beat - 0.9) * (0.08 + 0.62 * hard);
    Folded.visible = fly < 0.5; WingL.visible = WingR.visible = fly >= 0.02 && !Folded.visible;
    WingR.rotation.z = THREE.MathUtils.lerp(0.10 + flap, 1.22 + 0.16 * Math.sin(v.beat), tight); WingL.rotation.z = -WingR.rotation.z; TipR.rotation.z = THREE.MathUtils.lerp(late, 0.22, tight); TipL.rotation.z = -TipR.rotation.z;
    // Birds turn their heads in jerks.
    const n = Math.floor(t / 1.7), u = t / 1.7 - n; v.look += (((chance(n * 3 + 1) - 0.5) * 2.2) * (fly > 0.3 ? 0.1 : 1) - v.look) * Math.min(1, dt * 16);
    Head.rotation.set(chance(n * 5) < 0.22 && fly < 0.3 ? 0.7 * hold(u, 0.1, 0.25, 0.6, 0.8) : 0, v.look, (chance(n * 11) - 0.5) * 0.5 * (fly > 0.3 ? 0 : 1));
    const shake = still || fly > 0.02 ? 0 : hold(t % 23, 20, 20.15, 20.9, 21.2); Body.rotation.z = shake * 0.10 * Math.sin(t * 44); Folded.rotation.z = Body.rotation.z * 1.6; Folded.scale.setScalar(1 + 0.10 * shake);
    const f = fireMean(); for (const m of part.mats) m.envMapIntensity = m.userData.mirror * f; for (const m of part.plume) m.emissive.setRGB(0.006, 0.007, 0.011).multiplyScalar(f);
  });
  return <group ref={body} name="raven" position={PERCH} scale={SIZE}><primitive object={gltf.scene} /></group>;
}
