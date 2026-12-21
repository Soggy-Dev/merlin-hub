"use client";

import { useFrame, useLoader, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { DRACOLoader } from "three/examples/jsm/loaders/DRACOLoader.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { now, type Live } from "./live";
import { HALL, ORB } from "./view";

const draco = new DRACOLoader().setDecoderPath("/draco/");
const X = -(HALL.halfWidth + 0.35), Z = -(HALL.firstPier + HALL.bay * (HALL.doorBay + 0.5));
const KNOCKS = [0.15, 0.5, 0.85];
const OPEN = 1.5, SLIDE = 2.0, REST = 3.5, FLY = 4.0, HIT = 5.6, SHUT = 4.7, END = 6.5;
const span = (t: number, a: number, b: number) => THREE.MathUtils.clamp((t - a) / (b - a), 0, 1);
const out3 = (t: number) => 1 - (1 - t) ** 3;
const soft = (t: number) => t * t * (3 - 2 * t);

/** Three knuckles on oak. Browsers only allow sound after the first click on the page; until then it is silent. */
function useKnock() {
  const ctx = useRef<AudioContext | null>(null);
  useEffect(() => {
    const wake = () => { ctx.current ??= new AudioContext(); void ctx.current.resume(); };
    window.addEventListener("pointerdown", wake);
    window.addEventListener("keydown", wake);
    return () => { window.removeEventListener("pointerdown", wake); window.removeEventListener("keydown", wake); void ctx.current?.close(); ctx.current = null; };
  }, []);
  return () => {
    const c = ctx.current;
    if (!c || c.state !== "running") return;
    for (const k of KNOCKS) for (const [f, g, d] of [[96, 0.3, 0.16], [173, 0.16, 0.09], [410, 0.05, 0.03]]) {
      const o = c.createOscillator(), v = c.createGain(), t = c.currentTime + k;
      o.frequency.setValueAtTime(f * 1.25, t);
      o.frequency.exponentialRampToValueAtTime(f, t + 0.03);
      v.gain.setValueAtTime(0.0001, t);
      v.gain.exponentialRampToValueAtTime(g, t + 0.004);
      v.gain.exponentialRampToValueAtTime(0.0001, t + d);
      o.connect(v).connect(c.destination);
      o.start(t);
      o.stop(t + d + 0.02);
    }
  };
}

/** The side door and the post: a knock, the door swings in, a letter skids over the flagstones and flies into the orb. */
export default function Post({ door, live, still }: { door: THREE.Object3D; live: React.RefObject<Live>; still: boolean }) {
  const gltf = useLoader(GLTFLoader, "/models/letter.glb", (l) => l.setDRACOLoader(draco));
  const scene = useThree((s) => s.scene);
  const leaf = useRef<THREE.Group>(null), letter = useRef<THREE.Group>(null), night = useRef<THREE.PointLight>(null), glow = useRef<THREE.PointLight>(null), trail = useRef<THREE.Points>(null);
  const run = useRef({ t: -1, hit: false });
  const knock = useKnock();

  const path = useMemo(() => {
    const floor = new THREE.Vector3(X + 1.75, 0.06, Z + 1.15);
    return { from: new THREE.Vector3(X - 0.5, 0.1, Z), floor, fly: new THREE.CatmullRomCurve3([floor, new THREE.Vector3(-4.3, 1.9, -7.4), new THREE.Vector3(-2.7, 3.6, -4.6), new THREE.Vector3(-1.0, 4.3, -4.5), ORB.clone()], false, "centripetal") };
  }, []);
  const sparks = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(70 * 3).fill(-50), 3));
    return g;
  }, []);
  const sky = useMemo(() => new THREE.ShaderMaterial({
    vertexShader: "varying vec2 vUv; void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }",
    fragmentShader: "varying vec2 vUv; void main(){ vec3 c=mix(vec3(0.16,0.24,0.42),vec3(0.42,0.58,0.88),smoothstep(0.1,0.9,vUv.y)); float d=length((vUv-vec2(0.5,0.62))*vec2(1.0,1.2)); gl_FragColor=vec4(c*(0.55+0.7*exp(-d*d*9.0)),1.0); }",
  }), []);

  useFrame((_, dt) => {
    const r = run.current, L = live.current;
    if (still) { L.letters = 0; return; } // reduced motion: the written line says it
    if (r.t < 0) {
      if (!L.letters) return;
      L.letters--;
      r.t = 0;
      r.hit = false;
      knock();
    } else r.t += Math.min(dt, 0.12);
    const t = r.t, mail = letter.current!, d = leaf.current!;

    let shake = 0;
    for (const k of KNOCKS) if (t > k) shake += Math.exp(-(t - k) * 16) * Math.sin((t - k) * 70);
    const open = soft(span(t, OPEN, OPEN + 0.75)) * (1 - soft(span(t, SHUT, END - 0.15)));
    d.rotation.y = Math.PI / 2 + open * 1.25 + shake * 0.022;
    d.position.x = X + shake * 0.012;
    night.current!.intensity = open * 15;

    mail.visible = t > SLIDE && t < HIT;
    if (mail.visible) {
      if (t < FLY) {
        const s = out3(span(t, SLIDE, REST));
        mail.position.lerpVectors(path.from, path.floor, s);
        mail.position.y = path.floor.y + Math.abs(Math.sin(s * 9)) * 0.10 * (1 - s) + soft(span(t, REST + 0.1, FLY)) * 0.18; // skips over the stones, then stirs
        mail.rotation.set(-Math.PI / 2 + soft(span(t, REST, FLY)) * 0.5, 0, (1 - s) * 7 + 0.5);
        mail.scale.setScalar(1.6);
      } else {
        const f = span(t, FLY, HIT), e = f * f * (1.6 - 0.6 * f);
        path.fly.getPoint(e, mail.position);
        mail.position.y += 0.18 * (1 - f);
        mail.rotation.set(-Math.PI / 2 + 0.5 + f * 9, f * 5, 0.5 + f * 4);
        mail.scale.setScalar(1.7 - 1.1 * f ** 4);
      }
      glow.current!.position.copy(mail.position);
    }
    const lit = t > REST ? span(t, REST, FLY) * (t < HIT ? 1 : Math.exp(-(t - HIT) * 7)) : 0;
    glow.current!.intensity = lit * 7;
    mail.traverse((o) => {
      const m = (o as THREE.Mesh).material as THREE.MeshStandardMaterial | undefined;
      if (!m) return;
      if (scene.environment && m.envMap !== scene.environment) { m.envMap = scene.environment; m.envMapIntensity = 2.1; m.needsUpdate = true; }
      m.emissive.set("#ff9a3c");
      m.emissiveIntensity = lit * 0.45;
    });

    // Sparks hang along the path it has flown.
    const p = sparks.getAttribute("position") as THREE.BufferAttribute, f = span(t, FLY, HIT), at = tmp;
    for (let i = 0; i < p.count; i++) {
      const back = f - (i / p.count) * 0.42;
      if (t < FLY || back <= 0) { p.setXYZ(i, 0, -50, 0); continue; }
      path.fly.getPoint(back * back * (1.6 - 0.6 * back), at);
      const w = (i / p.count) * 0.22;
      p.setXYZ(i, at.x + Math.sin(i * 12.9) * w, at.y + Math.sin(i * 78.2) * w - (i / p.count) * 0.1, at.z + Math.cos(i * 37.7) * w);
    }
    p.needsUpdate = true;
    (trail.current!.material as THREE.PointsMaterial).opacity = t < HIT ? 0.9 : Math.max(0, 0.9 - (t - HIT) * 2.2);

    if (t >= HIT && !r.hit) { r.hit = true; L.burstAt = now(); }
    if (t >= END) r.t = -1;
  });

  return (
    <>
      <mesh position={[X - 0.75, 1.6, Z]} rotation={[0, Math.PI / 2, 0]} material={sky}>
        <planeGeometry args={[3.4, 3.4]} />
      </mesh>
      <group ref={leaf} position={[X, 0, Z - 0.93]} rotation={[0, Math.PI / 2, 0]}>
        <primitive object={door} />
      </group>
      <pointLight ref={night} position={[X - 0.25, 1.7, Z + 0.5]} color="#7fa6ff" intensity={0} distance={7} decay={2} />
      <pointLight ref={glow} color="#ffa04a" intensity={0} distance={5} decay={2} />
      <group ref={letter} visible={false}>
        <primitive object={gltf.scene} />
      </group>
      <points ref={trail} geometry={sparks} frustumCulled={false} renderOrder={7}>
        <pointsMaterial color="#ffb765" size={0.05} transparent opacity={0} blending={THREE.AdditiveBlending} depthWrite={false} />
      </points>
    </>
  );
}
const tmp = new THREE.Vector3();
