"use client";

import { useLoader } from "@react-three/fiber";
import { useMemo } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { useFrame } from "./frame";
import { chance, hold } from "./acts";
import { Flames } from "./HallModel";
import TORCHES from "./flames.json";
import { flicker } from "./Lights";
import { LAMP_AT, STEAM } from "./pools";
import Shader from "./Shader";
import { GLOW_FRAG, GLOW_VERT, SMOKE_FRAG, SMOKE_VERT } from "./shaders";
import { fireMean, mirrors, STAGE, withDraco } from "./stage";
import { HALL, SHELF } from "./view";

const FIRE = new THREE.Vector3(5.3, 0, -6.85), RUG = new THREE.Vector3(4.52, 0, -7.42), CANDLE = new THREE.Vector3(-0.78, 1.283 + 0.225, 0.02).applyAxisAngle(new THREE.Vector3(0, 1, 0), SHELF.turn).add(SHELF.at); // it stands on the scroll shelf
const HEAT = { uHeat: { value: 0 }, uRoom: { value: 0 }, uFrom: { value: FIRE.clone().setY(0.42) } };

/** Lets the fire in the stone ring shine on a material, without another lamp that every surface in the hall would have to count. */
export function glowing(m: THREE.MeshStandardMaterial) {
  m.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, HEAT);
    sh.vertexShader = "varying vec3 vWarm;\n" + sh.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\n vWarm=(modelMatrix*vec4(position,1.0)).xyz;");
    sh.fragmentShader = "varying vec3 vWarm; uniform float uHeat, uRoom; uniform vec3 uFrom;\n" + sh.fragmentShader.replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
      { vec3 to=uFrom-vWarm; float d=dot(to,to); totalEmissiveRadiance+=diffuseColor.rgb*vec3(0.30,0.185,0.115)*uRoom; totalEmissiveRadiance+=diffuseColor.rgb*vec3(1.0,0.43,0.13)*uHeat*max(dot(inverseTransformDirection(normal,viewMatrix),normalize(to))*0.85+0.15,0.0)/(0.12+d); }`);
  };
  m.customProgramCacheKey = () => "glowing";
}

const FLAMES = [CANDLE, ...[[0, 0, 0.36], [0.13, 0.07, 0.25], [-0.12, 0.09, 0.27], [0.02, -0.14, 0.22]].map(([x, z]) => new THREE.Vector3(FIRE.x + x, 0.2, FIRE.z + z))].map((p, i) => ({ p: p.toArray() as [number, number, number], size: [0.1, 0.42, 0.28, 0.3, 0.24][i] }));

/** A thread of smoke over every candle, and a wider one over the fire. All in one draw. */
function Smoke({ still }: { still: boolean }) {
  const u = useMemo(() => ({ uTime: { value: 5 }, uHall: STAGE.hall }), []);
  const geo = useMemo(() => {
    const at: number[] = [], more: number[] = [], add = (x: number, y: number, z: number, w: number, h: number, a: number) => { more.push(w, h, a, chance(at.length)); at.push(x, y, z); };
    [...HALL.chandeliers, LAMP_AT].forEach(([x, y, z]) => { for (let i = 0; i < 8; i++) add(x + 0.85 * Math.cos((Math.PI / 4) * i), y + 0.44, -z + 0.85 * Math.sin((Math.PI / 4) * i), 0.24, 0.85, 0.62); });
    add(CANDLE.x, CANDLE.y + 0.12, CANDLE.z, 0.24, 0.8, 0.75); add(FIRE.x, 0.5, FIRE.z, 1.1, 2.8, 0.42); for (const [x, y, z, w, h, a] of STEAM) add(x, y, z, w, h, a);
    const quad = new THREE.PlaneGeometry(1, 1, 1, 1).translate(0, 0.5, 0), g = new THREE.InstancedBufferGeometry(); g.index = quad.index; g.setAttribute("position", quad.getAttribute("position"));
    g.setAttribute("aAt", new THREE.InstancedBufferAttribute(new Float32Array(at), 3)); g.setAttribute("aMore", new THREE.InstancedBufferAttribute(new Float32Array(more), 4)); g.instanceCount = at.length / 3; return g;
  }, []);
  useFrame((s) => { if (!still) u.uTime.value = s.clock.elapsedTime; });
  return <mesh geometry={geo} frustumCulled={false} renderOrder={3}><Shader vertexShader={SMOKE_VERT} fragmentShader={SMOKE_FRAG} uniforms={u} transparent depthWrite={false} /></mesh>;
}

/** The iron plates the torches are fixed to. */
export function Plaques() {
  const gltf = useLoader(GLTFLoader, "/models/plaque.glb", withDraco);
  const { all, iron } = useMemo(() => {
    const iron = new THREE.MeshStandardMaterial({ metalness: 0.55, roughness: 0.5, vertexColors: true, emissive: "#2a1408" }), one = gltf.scene.getObjectByName("Plaque") as THREE.Mesh, all = new THREE.InstancedMesh(one.geometry, iron, TORCHES.length), m = new THREE.Matrix4(); mirrors(iron, 1.5);
    TORCHES.forEach(([x, y, z], i) => all.setMatrixAt(i, m.makeRotationY((-Math.sign(x) * Math.PI) / 2).setPosition(Math.sign(x) * (HALL.halfWidth - 0.6), y - 0.57, z))); all.frustumCulled = false;
    return { all, iron };
  }, [gltf]);
  useFrame(() => { const f = fireMean(); iron.envMapIntensity = 1.5 * f; iron.emissiveIntensity = 0.5 * f; });
  return <primitive object={all} />;
}

/** The corner by the scroll shelf: a fire in a ring of stones, and a cat asleep in front of it. */
export default function Hearth({ still }: { still: boolean }) {
  const [ring, cat] = useLoader(GLTFLoader, ["/models/hearth.glb", "/models/cat.glb"], withDraco);
  const { mats, ember, part, glow } = useMemo(() => {
    const paint = new THREE.MeshStandardMaterial({ roughness: 0.88, vertexColors: true }), ember = new THREE.MeshStandardMaterial({ color: "#1a0602", emissive: "#ff4a10", emissiveIntensity: 1.6, roughness: 1 }); mirrors(paint, 0.3); glowing(paint);
    for (const g of [ring, cat]) g.scene.traverse((o) => { const m = o as THREE.Mesh; if (m.isMesh) m.material = m.name === "Embers" ? ember : paint; });
    const part = Object.fromEntries(["Body", "Head", "EarL", "EarR", "Tail"].map((n) => [n, cat.scene.getObjectByName(n)!])); cat.scene.updateMatrixWorld(true); part.Head.attach(part.EarL); part.Head.attach(part.EarR);
    return { mats: [paint], ember, part, glow: { uHeat: HEAT.uHeat } };
  }, [ring, cat]);
  const rest = useMemo(() => ({ head: part.Head.position.y, ear: part.EarR.rotation.z }), [part]);
  useFrame((s) => {
    const t = still ? 0 : s.clock.elapsedTime, f = fireMean(), heat = (flicker(t * 1.3, 7) + 0.12 * Math.sin(t * 13) * Math.sin(t * 5.1)) * Math.min(STAGE.candles.value[1], 1);
    HEAT.uHeat.value = 0.8 * heat; HEAT.uRoom.value = f * STAGE.hall.value; ember.emissiveIntensity = 1.5 * heat; for (const m of mats) m.envMapIntensity = m.userData.mirror * f;
    // Breathing in is quicker than breathing out. Now and then an ear or the tip of the tail twitches; about once a minute there is a deep sigh.
    const b = (t / 3.9) % 1, breath = b < 0.4 ? 0.5 - 0.5 * Math.cos((b / 0.4) * Math.PI) : 0.5 + 0.5 * Math.cos(((b - 0.4) / 0.6) * Math.PI), sigh = still ? 0 : hold(t % 58, 40, 41.2, 41.6, 43.6);
    part.Body.scale.set(1 + 0.008 * breath, 1 + 0.03 * breath + 0.05 * sigh, 1 + 0.008 * breath); part.Head.position.y = rest.head + 0.0022 * breath + 0.006 * sigh;
    const n = Math.floor(t / 6.3), u = t - n * 6.3; part.EarR.rotation.z = rest.ear - (still || chance(n) > 0.55 ? 0 : 0.45 * hold(u, 2, 2.06, 2.1, 2.3) + 0.3 * hold(u, 2.4, 2.46, 2.5, 2.7));
    part.Tail.rotation.y = still || chance(n + 40) > 0.4 ? 0 : 0.1 * hold(u, 3.2, 3.6, 3.8, 4.8);
  });
  return (
    <>
      <primitive object={ring.scene} position={FIRE} />
      <primitive object={cat.scene} position={RUG} rotation={[0, 0.5, 0]} scale={1.3} />
      <mesh position={[FIRE.x, 0.012, FIRE.z]} rotation={[-Math.PI / 2, 0, 0]} renderOrder={2}><circleGeometry args={[2.3, 40]} /><Shader vertexShader={GLOW_VERT} fragmentShader={GLOW_FRAG} uniforms={glow} transparent blending={THREE.AdditiveBlending} depthWrite={false} /></mesh>
      <Flames at={FLAMES} lit={STAGE.candles} still={still} />
      <Smoke still={still} />
    </>
  );
}
