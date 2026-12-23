"use client";

import { useMemo, useRef } from "react";
import * as THREE from "three";
import { useFrame } from "./frame";
import { LAMP } from "./Lights";
import { now, type Live } from "./live";
import Shader from "./Shader";
import { STAGE } from "./stage";
import { ORB } from "./view";

/**
 * Sparks from real work: they fly, fall, bounce once on the table and go out. All of them are one draw call, and nothing at all is drawn when nobody works.
 * `send` is the other kind: a mote of light that carries what someone has finished up to the orb.
 */
const MANY = 360, MOTES = 10, FLIGHT = 1.25;
const at = new Float32Array(MANY * 3), go = new Float32Array(MANY * 3), look = new Float32Array(MANY * 4), age = new Float32Array(MANY).fill(9), life = new Float32Array(MANY).fill(1), size = new Float32Array(MANY), fall = new Float32Array(MANY), rgb = new Float32Array(MANY * 3);
const motes = Array.from({ length: MOTES }, () => ({ t: 9, from: new THREE.Vector3(), hue: "#ffffff", side: 0 })), hue = new THREE.Color(), p = new THREE.Vector3(), q = new THREE.Vector3(), way = new THREE.Vector3();
let next = 0, alive = false;
const glow = { at: new THREE.Vector3(), hue: new THREE.Color(), power: 0, fade: 9 };
export interface Spray { hue: string; n?: number; speed?: number; wide?: number; life?: number; size?: number; /** How hard they fall, m/s²; below 0 they rise. */ fall?: number; to?: THREE.Vector3 }
export function spray(from: THREE.Vector3, { hue: h, n = 6, speed = 1.4, wide = 0.6, life: l = 0.6, size: s = 0.006, fall: f = 7, to }: Spray) {
  hue.set(h); alive = true;
  for (let k = 0; k < n; k++) {
    const i = next; next = (next + 1) % MANY; const a = Math.random() * 6.283, r = wide * Math.sqrt(Math.random()), v = speed * (0.45 + 0.75 * Math.random());
    way.copy(to ?? UP).normalize(); q.set(Math.cos(a) * r, (Math.random() - 0.3) * r, Math.sin(a) * r).add(way).normalize().multiplyScalar(v);
    from.toArray(at, i * 3); q.toArray(go, i * 3); hue.toArray(rgb, i * 3); age[i] = 0; life[i] = l * (0.5 + 0.8 * Math.random()); size[i] = s * (0.6 + 0.8 * Math.random()); fall[i] = f;
  }
}
const UP = new THREE.Vector3(0, 1, 0);
/** A short light where the work is, borrowed from the lamp that clicks use. */
export function glare(from: THREE.Vector3, h: string, power: number, fade = 9) { if (power < glow.power * 0.7) return; glow.at.copy(from); glow.hue.set(h); glow.power = power; glow.fade = fade; }
export function send(from: THREE.Vector3, h: string) { const m = motes.reduce((a, b) => (a.t > b.t ? a : b)); m.t = 0; m.from.copy(from); m.hue = h; m.side = Math.random() - 0.5; alive = true; }
/** Who is at work, where their hands are, and how far into it they are (0 to 1). Written by each of them every frame, read by Streams. */
export const WORK = new Map<string, { at: THREE.Vector3; hue: string; on: number }>();
export function atWork(id: string, from: THREE.Vector3, h: string, on: number) { let w = WORK.get(id); if (!w) WORK.set(id, (w = { at: new THREE.Vector3(), hue: h, on: 0 })); w.at.copy(from); w.hue = h; w.on = on; }
/** The bend in the way from a pair of hands to the orb: inwards first and then up, so it never crosses a board. */
export const bend = (from: THREE.Vector3, out: THREE.Vector3) => out.set(from.x * 0.42, from.y + 0.55, ORB.z + (from.z - ORB.z) * 0.42 + 0.35);
/** For the tests: how many are in the air. */
export const flying = () => age.reduce((n, a, i) => n + +(a < life[i]), 0) + motes.filter((m) => m.t < FLIGHT).length;

const VERT = /* glsl */ `attribute vec3 aAt, aGo; attribute vec4 aLook; varying vec2 vUv; varying vec4 vC;
  void main(){ vUv=position.xy; vC=aLook; vec4 a=viewMatrix*vec4(aAt,1.0); vec3 g=(viewMatrix*vec4(aGo,0.0)).xyz; float s=length(aLook.rgb)>0.0?length(aGo.xy)+abs(aGo.z):0.0; vec2 d=length(g.xy)>0.05?normalize(g.xy):vec2(0.0,1.0);
    float w=aLook.a, l=w+min(s*0.016,0.075); a.xy+=d*position.y*l+vec2(d.y,-d.x)*position.x*w; gl_Position=projectionMatrix*a; }`;
const FRAG = /* glsl */ `varying vec2 vUv; varying vec4 vC; void main(){ float r=length(vUv), k=exp(-r*r*5.0)*smoothstep(1.0,0.6,r); gl_FragColor=vec4(vC.rgb*k*2.6+vec3(1.0)*pow(k,5.0)*max(vC.r,max(vC.g,vC.b)),1.0); }`;

export default function Sparks({ live, still }: { live: React.RefObject<Live>; still: boolean }) {
  const mesh = useRef<THREE.Mesh>(null);
  const geo = useMemo(() => {
    const g = new THREE.InstancedBufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute([-1, -1, 0, 1, -1, 0, -1, 1, 0, 1, 1, 0], 3)); g.setIndex([0, 1, 2, 2, 1, 3]);
    for (const [n, a, k] of [["aAt", at, 3], ["aGo", go, 3], ["aLook", look, 4]] as const) { const b = new THREE.InstancedBufferAttribute(a, k); b.setUsage(THREE.DynamicDrawUsage); g.setAttribute(n, b); }
    g.instanceCount = MANY; return g;
  }, []);
  useFrame((_, delta) => {
    const dt = Math.min(delta, 0.05), m = mesh.current!, L = live.current; m.visible = alive && !still && STAGE.reading < 0.5;
    if (glow.power > 0) { const free = !L.burns.length && !(L.spark && now() - L.spark.at < 1.7); glow.power = glow.power < 0.02 ? 0 : glow.power * Math.exp(-dt * glow.fade); if (free && LAMP.spark) { LAMP.spark.color.copy(glow.hue); LAMP.spark.position.copy(glow.at); LAMP.spark.intensity = still ? 0 : glow.power; } }
    if (!alive) return;
    for (const o of motes) if (o.t < FLIGHT) { // a bow up into the orb, with a tail
      o.t += dt; const k = Math.min(1, o.t / FLIGHT), e = k * k * (1.6 - 0.6 * k); bend(o.from, q); q.x += o.side * 0.3; p.copy(o.from).multiplyScalar((1 - e) ** 2).addScaledVector(q, 2 * e * (1 - e)).addScaledVector(ORB, e * e);
      spray(p, { hue: o.hue, n: 2, speed: 0.12, wide: 1, life: 0.42, size: 0.016 * (1 - 0.35 * k), fall: 0.3 }); }
    let any = false;
    for (let i = 0; i < MANY; i++) {
      const k = age[i] / life[i], j = i * 3, c = i * 4; if (k >= 1) { if (look[c + 3]) look[c] = look[c + 1] = look[c + 2] = look[c + 3] = 0; continue; }
      any = true; age[i] += dt; go[j + 1] -= fall[i] * dt; const drag = Math.exp(-dt * 1.1); go[j] *= drag; go[j + 2] *= drag; at[j] += go[j] * dt; at[j + 1] += go[j + 1] * dt; at[j + 2] += go[j + 2] * dt;
      if (at[j + 1] < 0.808 && go[j + 1] < 0 && at[j + 1] > 0.7 && Math.hypot(at[j] - ORB.x, at[j + 2] - ORB.z) < 1.75) { at[j + 1] = 0.808; go[j + 1] *= -0.38; } // the table
      const b = (1 - k) * (1 - k) * (0.8 + 0.2 * Math.sin(age[i] * 60 + i)); look[c] = rgb[j] * b; look[c + 1] = rgb[j + 1] * b * (1 - 0.35 * k); look[c + 2] = rgb[j + 2] * b * (1 - 0.5 * k); look[c + 3] = size[i] * (1 - 0.4 * k);
    }
    alive = any || motes.some((o) => o.t < FLIGHT); for (const n of ["aAt", "aGo", "aLook"]) geo.getAttribute(n).needsUpdate = true;
  });
  return <mesh ref={mesh} visible={false} geometry={geo} frustumCulled={false} renderOrder={8} raycast={() => {}}><Shader vertexShader={VERT} fragmentShader={FRAG} uniforms={{}} transparent blending={THREE.AdditiveBlending} depthWrite={false} side={THREE.DoubleSide} /></mesh>;
}
