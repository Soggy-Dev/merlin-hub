"use client";

import { useLoader, useThree } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { useFrame } from "./frame";
import { MOON_GLSL } from "./moon";
import Shader from "./Shader";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import FLAMES from "./flames.json";
import { FLAME_FRAG, FLAME_VERT, GLASS_FRAG, SHAFT_FRAG, SHAFT_VERT, WINDOW_VERT } from "./shaders";
import { LAMP_AT, POOL_GLSL, POOLS } from "./pools";
import Post from "./Post";
import { flicker } from "./Lights";
import { fireMean, LightMapLoader, STAGE, StoneLoader, withDraco, withGl } from "./stage";
import { now, type Live } from "./live";
import { DOOR } from "./vault/safe";
import { HALL } from "./view";

const LIGHT_SCALE = 2; // same as tools/blender/hall.py
const TEX = "/hall/tex/";
const SETS = { wall: "medieval_blocks_03", floor: "monastery_stone_floor", trim: "concrete_floor_worn_001", oak: "wood_table_worn" } as const;
type SetName = keyof typeof SETS;


const NAMES = Object.keys(SETS) as SetName[], KINDS = ["Diffuse", "nor_gl", "Rough"], STONE = NAMES.filter((n) => n !== "oak"), PICTURES = STONE.flatMap((n) => KINDS.map((k) => `${TEX}${SETS[n]}_${k}.ktx2`));
/** The wood is read once, for the hall and for the frames of the boards. */
export const OAK = KINDS.map((k) => `${TEX}${SETS.oak}_${k}.ktx2`);
/** One surface's colour, relief and roughness, repeating every so many metres. */
export function useStones() {
  withGl(useThree((s) => s.gl));
  const stone = useLoader(StoneLoader, PICTURES), wood = useLoader(StoneLoader, OAK), aniso = useThree((s) => s.gl.capabilities.getMaxAnisotropy());
  return useMemo(() => (n: SetName, metres: number) => {
    const maps = n === "oak" ? wood : stone, i = n === "oak" ? 0 : STONE.indexOf(n) * 3;
    const [map, normalMap, roughnessMap] = [0, 1, 2].map((k) => {
      const t = maps[i + k].clone();
      t.wrapS = t.wrapT = THREE.RepeatWrapping;
      t.repeat.setScalar(1 / metres);
      t.anisotropy = Math.min(aniso, 8);
      t.colorSpace = k === 0 ? THREE.SRGBColorSpace : THREE.NoColorSpace;
      t.needsUpdate = true;
      return t;
    });
    return { map, normalMap, roughnessMap };
  }, [stone, wood, aniso]);
}

/** The same pictures for the vault's room, which are on the graphics chip already. They repeat as they do here. */
export const STONES: Partial<Record<"wall" | "vault" | "trim" | "floor" | "oak", { map: THREE.Texture | null; normalMap: THREE.Texture | null; roughnessMap: THREE.Texture | null }>> = {};

function useMaterials() {
  const set = useStones();
  const [hallLight, furnitureLight, doorLight] = useLoader(LightMapLoader, ["/hall/light_hall.webp", "/hall/light_furniture.webp", "/hall/light_door.webp"]);

  return useMemo(() => {
    for (const t of [hallLight, furnitureLight, doorLight]) {
      t.channel = 1;
      t.colorSpace = THREE.SRGBColorSpace;
      t.anisotropy = 4;
      t.needsUpdate = true;
    }
    const make = (light: THREE.Texture, p: THREE.MeshStandardMaterialParameters) =>
      new THREE.MeshStandardMaterial({ vertexColors: true, lightMap: light, lightMapIntensity: LIGHT_SCALE * Math.PI, envMapIntensity: 0, ...p });
    const n = (v: number) => new THREE.Vector2(v, v);
    const forObject = (light: THREE.Texture): Record<string, THREE.MeshStandardMaterial> => ({
      wall: make(light, { ...set("wall", 2.6), color: "#cbb9a2", normalScale: n(1.3) }),
      vault: make(light, { ...set("wall", 2.2), color: "#a8937c", normalScale: n(1.1) }),
      trim: make(light, { ...set("trim", 1.7), color: "#b09a7f", normalScale: n(1.2) }),
      floor: make(light, { ...set("floor", 3.4), color: "#c4b39d", roughness: 0.82, normalScale: n(1.2) }),
      oak_top: make(light, { ...set("oak", 1.5), color: "#a3a184", roughness: 0.78, envMapIntensity: 0.35, normalScale: n(0.9) }),
      oak_chair: make(light, { ...set("oak", 1.1), color: "#7f7860", roughness: 0.85, envMapIntensity: 0.2 }),
      iron: make(light, { color: "#4b4744", metalness: 0.9, roughness: 0.52, envMapIntensity: 1.3 }),
      brass: make(light, { color: "#d0a050", metalness: 0.7, roughness: 0.34, envMapIntensity: 1.8 }),
      leather: make(light, { color: "#4a1410", roughness: 0.62, envMapIntensity: 0.25 }),
    });
    const hall = forObject(hallLight), furniture = forObject(furnitureLight), { wall, trim } = hall, surround = { wall: make(doorLight, { map: wall.map, normalMap: wall.normalMap, roughnessMap: wall.roughnessMap, color: wall.color, normalScale: wall.normalScale }), trim: make(doorLight, { map: trim.map, normalMap: trim.normalMap, roughnessMap: trim.roughnessMap, color: trim.color, normalScale: trim.normalScale }) } as Record<string, THREE.MeshStandardMaterial>;
    for (const [to, m] of [["wall", hall.wall], ["vault", hall.vault], ["trim", hall.trim], ["floor", hall.floor], ["oak", furniture.oak_top]] as const) STONES[to] = { map: m.map, normalMap: m.normalMap, roughnessMap: m.roughnessMap };
    for (const set of [hall, furniture, surround]) for (const [name, m] of Object.entries(set)) warm(m, name === "oak_top", set === hall && (name === "wall" || name === "trim"));
    const hanging = {
      iron: new THREE.MeshStandardMaterial({ color: "#3a3532", metalness: 0.85, roughness: 0.5, envMapIntensity: 1.5 }),
      wax: new THREE.MeshStandardMaterial({ color: "#d9bf8c", roughness: 0.6, emissive: "#8a4a16", emissiveIntensity: 0.55 }),
    } as Record<string, THREE.MeshStandardMaterial>;
    const door = {
      iron: new THREE.MeshStandardMaterial({ color: "#3d3936", metalness: 0.8, roughness: 0.5 }),
      oak_chair: new THREE.MeshStandardMaterial({ ...set("oak", 1.1), color: "#8a7355", roughness: 0.85, vertexColors: true }),
    } as Record<string, THREE.MeshStandardMaterial>;
    return { Hall: hall, Furniture: furniture, Chandelier: hanging, Door: door, Surround: surround };
  }, [set, hallLight, furnitureLight, doorLight]);
}

/** Shared by every surface the hall's fire falls on. */
const FIRE = { uFire: { value: 0 }, uOrbGlow: { value: 1 }, uLit: STAGE.lit, uHall: STAGE.hall };
/** Each torch wavers in its own time, and the wall around it with it. Only the warm part of the baked light moves: moonlight stands still. */
const FIRELIGHT = /* glsl */ `
  varying vec3 vHall; uniform float uFire; uniform float uLit[12]; uniform float uHall;
  float fh(float n){ return fract(sin(n*12.9898)*43758.5453); }
  float fn(float t,float s){ float i=floor(t),f=fract(t); f=f*f*(3.0-2.0*f); return mix(fh(i+s*31.7),fh(i+1.0+s*31.7),f); }
  float lit(float s){ return min(uLit[int(min(s,11.0))],1.2); }
  float torch(float s){ return 0.70+0.38*fn(uFire*3.3,s)+0.22*fn(uFire*8.1,s+40.0); }
  vec3 firelight(vec3 c){ float b=clamp((-vHall.z-(${HALL.firstPier.toFixed(1)}))/${HALL.bay.toFixed(1)},1.0,${HALL.bays.toFixed(1)}), i=floor(b), f=smoothstep(0.2,0.8,fract(b));
    float l=mix(torch(i*2.0),torch(i*2.0+2.0),f), r=mix(torch(i*2.0+1.0),torch(i*2.0+3.0),f);
    float v=mix(l,r,smoothstep(-2.5,2.5,vHall.x)); float warm=clamp((c.r-c.b)/max(c.r,0.001),0.0,1.0)*(0.35+0.65*smoothstep(1.0,5.0,abs(vHall.x)));
    float have=mix(mix(lit(i*2.0),lit(i*2.0+2.0),f),mix(lit(i*2.0+1.0),lit(i*2.0+3.0),f),smoothstep(-2.5,2.5,vHall.x)); // before its torches are lit, a bay has only the moon
    c=mix(c,vec3(dot(c,vec3(0.30,0.50,0.20))),0.20*clamp((c.r-c.b)/max(c.r,0.001),0.0,1.0)); // a little less orange than it was baked
    return c*mix(1.0,v,warm)*mix(1.0,have,clamp((c.r-c.b)/max(c.r,0.001)*1.8+0.15,0.0,1.0))*uHall; }`;
/** Where the vault's door is, the wall, its arch, its bench and its beam give way to those of door.glb, between the piers and up to the window. Done here, so that the baked hall stays as it is. */
const DOORWAY = `if(vHall.x>6.02&&vHall.x<7.4&&abs(vHall.z-(${DOOR.at.z.toFixed(2)}))<1.9&&vHall.y>0.004&&vHall.y<3.12) discard;`;
function warm(m: THREE.MeshStandardMaterial, polished: boolean, cut: boolean) {
  m.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, FIRE, POOLS);
    sh.vertexShader = "varying vec3 vHall;\n" + sh.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\n vHall=(modelMatrix*vec4(position,1.0)).xyz;");
    sh.fragmentShader = `${FIRELIGHT}\n${MOON_GLSL}\n${POOL_GLSL}\nuniform float uOrbGlow;\n` + sh.fragmentShader
      .replace("#include <lights_fragment_maps>", THREE.ShaderChunk.lights_fragment_maps.replace("irradiance += lightMapIrradiance;", "irradiance += firelight(lightMapIrradiance); { vec3 up=inverseTransformDirection(normal,viewMatrix); irradiance += uHall*(vec3(0.24,0.52,1.30)*74.0*moonAt(vHall)*max(dot(up,TO_MOON),0.0)+vec3(0.42,0.64,1.25)*(0.6+0.4*up.y)); } if(vHall.z<-14.0){ vec3 none; irradiance += 4.6*uHall*pools(vHall,inverseTransformDirection(normal,viewMatrix),vec3(0.0),0.0,none); }"));
    if (cut) sh.fragmentShader = sh.fragmentShader.replace("void main() {", `void main() { ${DOORWAY}`);
    if (polished) sh.fragmentShader = sh.fragmentShader.replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
      { // the orb mirrored in the waxed top, drawn out towards the viewer as a glossy surface does
        vec3 up=normalize(mix(vec3(0.0,1.0,0.0),inverseTransformDirection(normal,viewMatrix),0.42)), eye=normalize(vHall-cameraPosition), ray=reflect(eye,up);
        vec3 to=vec3(0.0,${HALL.orbHeight.toFixed(2)},${(-HALL.tableDistance).toFixed(2)})-vHall, off=to-ray*dot(to,ray); off.y*=0.50; off.z*=0.60;
        float d=length(off), shine=0.10+0.9*pow(1.0-max(dot(-eye,up),0.0),3.0);
        totalEmissiveRadiance+=vec3(1.0,0.46,0.13)*(exp(-d*d*0.8)*1.25+exp(-d*d*5.0)*1.2)*shine*(1.25-roughnessFactor)*uOrbGlow*step(0.7,up.y);
      }`);
  };
  m.customProgramCacheKey = () => `hall-${polished}-${cut}`;
}

/** Many flames in one draw call. */
export function Flames({ at, lit, still }: { at: { p: [number, number, number]; size: number }[]; lit: { value: Float32Array }; still: boolean }) {
  const uniforms = useMemo(() => ({ uTime: { value: 3 }, uLit: lit }), [lit]);
  const geo = useMemo(() => {
    const quad = new THREE.PlaneGeometry(6, 6);
    const g = new THREE.InstancedBufferGeometry();
    g.index = quad.index;
    g.setAttribute("position", quad.getAttribute("position"));
    g.setAttribute("aPos", new THREE.InstancedBufferAttribute(new Float32Array(at.flatMap((f) => f.p)), 3));
    g.setAttribute("aInfo", new THREE.InstancedBufferAttribute(new Float32Array(at.flatMap((f, i) => [f.size, (i * 0.618) % 1])), 2));
    g.instanceCount = at.length;
    return g;
  }, [at]);
  useFrame((s) => { if (!still) uniforms.uTime.value = s.clock.elapsedTime; });
  return (
    <mesh geometry={geo} frustumCulled={false} renderOrder={2}>
      <Shader vertexShader={FLAME_VERT} fragmentShader={FLAME_FRAG} uniforms={uniforms} transparent blending={THREE.AdditiveBlending} depthWrite={false} />
    </mesh>
  );
}

function Chandelier({ node, at, seed, still }: { node: THREE.Object3D; at: number[]; seed: number; still: boolean }) {
  const ref = useRef<THREE.Group>(null);
  const copy = useMemo(() => node.clone(), [node]);
  const candles = useMemo(
    () => Array.from({ length: 8 }, (_, i) => ({ p: [0.85 * Math.cos((Math.PI / 4) * i), 0.3, 0.85 * Math.sin((Math.PI / 4) * i)] as [number, number, number], size: 0.1 })),
    [],
  );
  useFrame((s) => {
    if (still || !ref.current) return;
    const t = s.clock.elapsedTime;
    ref.current.rotation.set(Math.sin(t * 0.62 + seed) * 0.022, Math.sin(t * 0.21 + seed) * 0.12, Math.cos(t * 0.55 + seed * 2) * 0.02);
  });
  // hangs from the vault: the pivot is high above the ring
  return (
    <group position={[at[0], at[1] + 6, -at[2]]} ref={ref}>
      <group position={[0, -6, 0]}>
        <primitive object={copy} />
        <Flames at={candles} lit={STAGE.candles} still={still} />
      </group>
    </group>
  );
}

/** Heraldry drawn here: a tower under an orb for one house, a needle and thread for the other. */
function bannerTexture(kind: "AEROSPACE" | "APPAREL") {
  const c = document.createElement("canvas");
  c.width = 512; c.height = 1152;
  const g = c.getContext("2d")!;
  g.fillStyle = kind === "AEROSPACE" ? "#1d3158" : "#571313";
  g.fillRect(0, 0, 512, 1152);
  for (let i = 0; i < 5200; i++) { // weave
    g.fillStyle = `rgba(${i % 2 ? "255,230,190" : "0,0,0"},${0.02 + Math.random() * 0.035})`;
    i % 3 ? g.fillRect(Math.random() * 512, Math.random() * 1152, 1.5, 26 + Math.random() * 60) : g.fillRect(Math.random() * 512, Math.random() * 1152, 26 + Math.random() * 60, 1.5);
  }
  const gold = "#b98b45";
  g.strokeStyle = g.fillStyle = gold;
  g.lineWidth = 12; g.strokeRect(30, 30, 452, 1092);
  g.lineWidth = 4; g.strokeRect(50, 50, 412, 1052);
  g.save(); g.translate(256, 480); g.lineJoin = g.lineCap = "round";
  if (kind === "AEROSPACE") {
    // a rocket climbing past a star
    g.beginPath(); g.moveTo(0, -210); g.bezierCurveTo(62, -130, 58, -20, 46, 110); g.lineTo(-46, 110); g.bezierCurveTo(-58, -20, -62, -130, 0, -210); g.fill();
    for (const s of [-1, 1]) { g.beginPath(); g.moveTo(s * 54, 10); g.lineTo(s * 124, 120); g.lineTo(s * 118, 176); g.lineTo(s * 50, 118); g.closePath(); g.fill(); }
    g.fillStyle = "#1d3158"; g.beginPath(); g.arc(0, -62, 21, 0, 7); g.fill();
    g.lineWidth = 11; for (const [x, l] of [[-28, 60], [0, 104], [28, 60]]) { g.beginPath(); g.moveTo(x, 142); g.lineTo(x, 142 + l); g.stroke(); }
    g.fillStyle = gold; g.beginPath(); for (let i = 0; i < 8; i++) { const r = i % 2 ? 11 : 42, q = (i * Math.PI) / 4; g.lineTo(130 + r * Math.sin(q), -170 - r * Math.cos(q)); } g.closePath(); g.fill();
  } else {
    g.rotate(0.35); g.lineWidth = 17; g.beginPath(); g.moveTo(0, -210); g.lineTo(0, 235); g.stroke();
    g.fillStyle = "#571313"; g.beginPath(); g.ellipse(0, -170, 7, 26, 0, 0, 7); g.fill();
    g.beginPath(); g.moveTo(-12, 225); g.lineTo(12, 225); g.lineTo(0, 275); g.closePath(); g.fillStyle = gold; g.fill();
    g.lineWidth = 8; g.beginPath(); g.moveTo(0, -170); g.bezierCurveTo(190, -230, 170, -20, 0, -20); g.bezierCurveTo(-190, -20, -170, 150, 0, 150); g.bezierCurveTo(120, 150, 130, 80, 90, 60); g.stroke();
  }
  g.restore();
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 8;
  return t;
}

function Banners({ still }: { still: boolean }) {
  const time = useMemo(() => ({ value: 2 }), []);
  const { mats, geo } = useMemo(() => {
    const geo = new THREE.PlaneGeometry(1.25, 2.9, 14, 34);
    const p = geo.getAttribute("position");
    for (let i = 0; i < p.count; i++) { // swallow-tail hem
      const v = (1.45 - p.getY(i)) / 2.9;
      if (v > 0.8) p.setY(i, p.getY(i) + ((v - 0.8) / 0.2) * 0.42 * (1 - Math.abs(p.getX(i)) / 0.625));
    }
    const mats = (["AEROSPACE", "APPAREL"] as const).map((k) => {
      const map = bannerTexture(k);
      const m = new THREE.MeshStandardMaterial({ map, emissiveMap: map, emissive: "#ffb27a", emissiveIntensity: 0.3, roughness: 0.92, side: THREE.DoubleSide });
      m.onBeforeCompile = (sh) => {
        sh.uniforms.uTime = time;
        const wave = `float drop=(1.45-position.y)/2.9; float ph=modelMatrix[3].z*1.7+modelMatrix[3].x;
          float a=position.x*4.2+position.y*1.6+uTime*1.05+ph, b=position.y*2.7-uTime*0.8+ph*1.3;`;
        sh.vertexShader = "uniform float uTime;\n" + sh.vertexShader
          .replace("#include <beginnormal_vertex>", `${wave} vec3 objectNormal=normalize(vec3(-cos(a)*4.2*0.10*drop-cos(position.x*13.0)*0.22,-cos(b)*2.7*0.15*drop,1.0));`)
          .replace("#include <begin_vertex>", `vec3 transformed=position; transformed.z+=(sin(a)*0.10+sin(b)*0.15)*drop+sin(position.x*13.0)*0.018;`);
      };
      return m;
    });
    return { mats, geo };
  }, [time]);
  useFrame((s) => { if (!still) time.value = s.clock.elapsedTime; for (const m of mats) m.emissiveIntensity = 0.3 * fireMean(); });
  const { halfWidth, firstPier, bay } = HALL;
  return (
    <>
      {[2, 3, 4].flatMap((i) => [-1, 1].map((s) => (
        <group key={`${i}${s}`} position={[s * (halfWidth - 1.35), 7.35, -(firstPier + bay * i) + 0.1]}>
          <mesh geometry={geo} material={mats[s < 0 ? 0 : 1]} />
          <mesh position={[s * 0.18, 1.47, 0]} rotation={[0, 0, Math.PI / 2]}>
            <cylinderGeometry args={[0.028, 0.028, 1.75, 12]} />
            <meshStandardMaterial color="#4a3a22" metalness={0.8} roughness={0.45} />
          </mesh>
        </group>
      )))}
    </>
  );
}

function Windows({ still }: { still: boolean }) {
  const time = useMemo(() => ({ value: 0 }), []);
  useFrame((s) => { if (!still) time.value = s.clock.elapsedTime; });
  const { halfWidth, firstPier, bay, bays } = HALL;
  const end = -(firstPier + bay * bays) - 0.42;
  const { glass, shafts, noise } = useMemo(() => {
    const each = (g: THREE.BufferGeometry, n: number, more: Record<string, [number[], number]>) => {
      const o = new THREE.InstancedBufferGeometry();
      o.index = g.index; for (const k of ["position", "uv"]) o.setAttribute(k, g.getAttribute(k));
      for (const k in more) o.setAttribute(k, new THREE.InstancedBufferAttribute(new Float32Array(more[k][0]), more[k][1]));
      o.instanceCount = n;
      return o;
    };
    // parallelogram in x-y: leaves the window and falls towards the middle of the floor
    const sheet = new THREE.PlaneGeometry(1, 1, 12, 1), p = sheet.getAttribute("position");
    for (let i = 0; i < p.count; i++) { const u = p.getX(i) + 0.5, v = p.getY(i) + 0.5; p.setXYZ(i, -u * 8.2, v * 3.3 - u * 5.2, 0); }
    const at: number[] = [], pane: number[] = [], from: number[] = [], seed: number[] = [];
    for (let i = 0; i < bays; i++) for (const s of [-1, 1]) {
      const z = -(firstPier + bay * (i + 0.5)), x = s * (halfWidth + 0.42);
      at.push(x, 5.2, z, (-s * Math.PI) / 2); pane.push(1.8, 4.1, i * 3 + s);
      for (const o of [-0.6, -0.3, 0, 0.3, 0.6]) { from.push(x, 3.6, z + o, s); seed.push(i + o * 7 + s * 3); }
    }
    ([[0, 1.6, 5.1], [-2.5, 1.4, 4], [2.5, 1.4, 4]] as const).forEach(([x, w, h], i) => { at.push(x, 3.3 + h / 2, end, 0); pane.push(w, h, 40 + i); });
    const noise = new THREE.DataTexture(Uint8Array.from({ length: 64 * 64 }, () => Math.random() * 256), 64, 64, THREE.RedFormat);
    noise.wrapS = noise.wrapT = THREE.RepeatWrapping; noise.magFilter = noise.minFilter = THREE.LinearFilter; noise.needsUpdate = true;
    return { glass: each(new THREE.PlaneGeometry(1, 1), at.length / 4, { aAt: [at, 4], aPane: [pane, 3] }), shafts: each(sheet, seed.length, { aAt: [from, 4], aSeed: [seed, 1] }), noise };
  }, [bay, bays, end, firstPier, halfWidth]);
  const pale = useMemo(() => ({ uHall: STAGE.hall }), []), beams = useMemo(() => ({ uTime: time, uHall: STAGE.hall, uNoise: { value: noise } }), [time, noise]);
  return (
    <>
      <mesh geometry={glass} frustumCulled={false}>
        <Shader vertexShader={WINDOW_VERT} fragmentShader={GLASS_FRAG} uniforms={pale} />
      </mesh>
      <mesh geometry={shafts} frustumCulled={false} renderOrder={1}>
        <Shader vertexShader={SHAFT_VERT} fragmentShader={SHAFT_FRAG} uniforms={beams} transparent blending={THREE.AdditiveBlending} depthWrite={false} side={THREE.DoubleSide} />
      </mesh>
    </>
  );
}

useLoader.preload(GLTFLoader, "/models/door.glb", withDraco);
export default function HallModel({ still, live }: { still: boolean; live: React.RefObject<Live> }) {
  const gltf = useLoader(GLTFLoader, "/models/hall.glb", withDraco), vault = useLoader(GLTFLoader, "/models/door.glb", withDraco); // the vault's door reads the same one
  const mats = useMaterials();

  const { hall, furniture, chandelier, door, surround } = useMemo(() => {
    const out: Record<string, THREE.Object3D> = {};
    for (const root of ["Hall", "Furniture", "Chandelier", "Door", "Surround"] as const) {
      const node = (root === "Surround" ? vault : gltf).scene.getObjectByName(root)!;
      node.traverse((o) => {
        const m = o as THREE.Mesh;
        if (!m.isMesh) return;
        const was = m.material as THREE.Material;
        const next = (mats[root] as Record<string, THREE.Material>)[was.name];
        if (next) m.material = next;
        m.renderOrder = root === "Hall" ? 1 : 0; // walls and floor last: what stands in front of them is then never painted twice
        m.receiveShadow = root === "Hall" || root === "Furniture" || root === "Surround";
        m.castShadow = root === "Furniture";
        const tint = m.geometry.getAttribute("color");
        if (tint && !m.geometry.userData.tinted) { // one random grey per part -> gentle variation between boards and stones
          const strong = was.name.startsWith("oak");
          const a = new Float32Array(tint.count * 3);
          for (let i = 0; i < tint.count; i++) a.fill(strong ? 0.62 + 0.62 * tint.getX(i) : 0.86 + 0.24 * tint.getX(i), i * 3, i * 3 + 3);
          m.geometry.setAttribute("color", new THREE.BufferAttribute(a, 3));
          m.geometry.userData.tinted = true;
        }
      });
      out[root.toLowerCase()] = node;
    }
    return out as { hall: THREE.Object3D; furniture: THREE.Object3D; chandelier: THREE.Object3D; door: THREE.Object3D; surround: THREE.Object3D };
  }, [gltf, vault, mats]);

  const lit = useMemo(() => [...Object.values(mats.Hall), ...Object.values(mats.Furniture), ...Object.values(mats.Surround)], [mats]);
  useFrame((s) => {
    const mean = fireMean();
    s.scene.environmentIntensity = mean; // metal has nothing to mirror in the dark
    mats.Chandelier.wax.emissiveIntensity = 0.55 * STAGE.candles.value[0];
    FIRE.uOrbGlow.value = STAGE.orb.value;
    if (still) return;
    const t = s.clock.elapsedTime;
    const all = LIGHT_SCALE * Math.PI * (0.97 + 0.06 * (flicker(t * 0.6, 1) - 0.86) / 0.28);
    for (const m of lit) m.lightMapIntensity = all;
    FIRE.uFire.value = t;
    FIRE.uOrbGlow.value *= 1 + 0.1 * Math.sin(t * 0.8) + 0.5 * Math.min(1, live.current.busy ? 1 : 0) + 2.6 * Math.exp(-Math.max(0, now() - live.current.gulpAt) * 1.8);
  });

  return (
    <>
      <primitive object={hall} />
      <primitive object={surround} />
      <primitive object={furniture} />
      {[...HALL.chandeliers, LAMP_AT].map((c, i) => <Chandelier key={i} node={chandelier} at={c} seed={i * 2.4} still={still} />)}
      <Banners still={still} />
      <Post door={door} live={live} still={still} />
      <Windows still={still} />
    </>
  );
}

const TORCHES = FLAMES.map((p) => ({ p: [p[0], p[1] - 0.1, p[2]] as [number, number, number], size: 0.36 }));
/** The torches burn before anything else is there: they are the first thing the opening shows. */
export const Torches = ({ still }: { still: boolean }) => <Flames at={TORCHES} lit={STAGE.lit} still={still} />;
