"use client";

import { useLoader } from "@react-three/fiber";
import { useMemo } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { useFrame } from "./frame";
import { Flames } from "./HallModel";
import { flicker } from "./Lights";
import { BENCH, HEARTH, LEDGES, on, ORRERY, POOL_GLSL, POOLS, setPools, TABLE, type Spot } from "./pools";
import Shader from "./Shader";
import { BREW_FRAG, BREW_VERT, GLASS_WARE_FRAG } from "./shaders";
import { STAGE, withDraco } from "./stage";

const rnd = (n: number) => { const s = Math.sin(n * 91.7 + 4.1) * 43758.5453; return s - Math.floor(s); };
const HALF = Math.PI / 2;
/** Everything that stands still and is there once: joined into a single piece, drawn in one go. */
const ONCE: [string, Spot][] = [["Chimney", HEARTH], ["Bench", BENCH], ["MapTable", TABLE], ["Orrery", ORRERY], ["Ladder", [5.12, 0, -25.35, -HALF, -0.225]], ["Logs", [-5.45, 0, -24.35, HALF]]];
/** Everything there are several of, drawn from one copy. */
const MANY: [string, Spot[]][] = [
  ["Case", [[4.75, 0, -27.98, 0], [6.58, 0, -24.48, -HALF], [6.58, 0, -26.3, -HALF], [-6.58, 0, -19.3, HALF], [-6.58, 0, -21.12, HALF]]],
  ["Armour", [[5.18, 0, -22.75, -0.3], [-5.18, 0, -22.75, 0.3]]],
  ["Barrel", [[-5.42, 0, -25.1, 0.4], [-5.4, 0, -25.8, 1.9], [-5.42, 0.8, -25.45, 1.2], [5.45, 0, -18.1, 2.6], [5.42, 0, -17.4 - 0.05, 0.9]]],
  ["Candle", LEDGES.map(([x, y, z]): Spot => [x, y - 0.18, z, 0])],
  ["Herbs", Array.from({ length: 10 }, (_, i): Spot => [...on(BENCH, -0.92 + i * 0.205, 0.44 + (i % 2 ? 0.05 : -0.05), 2.42), i * 2.1, 0, 0.82 + 0.3 * rnd(i)])],
];
const CANDLES = [
  ...([[-0.88, -0.8, 2.13], [-0.72, -0.92, 2.06], [0.86, -0.84, 2.15]] as const).map(([a, b, c]) => on(HEARTH, a, b, c)),
  ...([[-0.6, 0.18, 1.19], [0.95, -0.25, 1.12]] as const).map(([a, b, c]) => on(BENCH, a, b, c)),
  ...([[-1.02, 0.5, 1.0], [1.02, 0.46, 0.97], [0.92, 0.54, 1.01]] as const).map(([a, b, c]) => on(TABLE, a, b, c)),
  ...LEDGES,
].map((p) => ({ p, size: 0.1 }));
const FIRES = [...([[0, -0.52, 0.44, 0.62], [-0.24, -0.5, 0.4, 0.46], [0.25, -0.48, 0.4, 0.5], [0.1, -0.66, 0.34, 0.34], [-0.12, -0.64, 0.34, 0.3]] as const).map(([a, b, c, size]) => ({ p: on(HEARTH, a, b, c - 0.14), size })), ...([[-0.42, -0.06], [0.1, -0.02]] as const).map(([a, b]) => ({ p: on(BENCH, a, b, 0.985), size: 0.055 })), ...CANDLES];

/** One paint for all of it. The colours and the shading in the corners come with the model; what a thing is made of, and the light of the pools, are worked out here. No lamp of the hall is asked. */
function painted(turning = false, map?: THREE.Texture) {
  const m = new THREE.MeshBasicMaterial({ vertexColors: !map, map: map ?? null }), more = { ...POOLS, uHall: STAGE.hall, uTime: TIME, uAxis: { value: new THREE.Vector2(ORRERY[0], ORRERY[2]) } };
  m.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, more);
    sh.vertexShader = `varying vec3 vAt, vOwn, vFace; varying vec2 vKind; ${turning ? "attribute float aTurn; uniform float uTime; uniform vec2 uAxis;" : ""}\n` + sh.vertexShader.replace("#include <begin_vertex>", `#include <begin_vertex>
      vOwn=position; vKind=${map ? "vec2(0.0)" : "vec2(uv.x,1.0-uv.y)"}; /* the exporter turns the second one over */ vec3 face=normal; vec4 at=vec4(transformed,1.0);
      ${turning ? "{ float a=uTime*aTurn, c=cos(a), s=sin(a); mat2 r=mat2(c,-s,s,c); at.xz=r*(at.xz-uAxis)+uAxis; face.xz=r*face.xz; transformed=at.xyz; }" : ""}
      #ifdef USE_INSTANCING
        at=instanceMatrix*at; face=mat3(instanceMatrix)*face;
      #endif
      vAt=(modelMatrix*at).xyz; vFace=mat3(modelMatrix)*face;`);
    sh.fragmentShader = `varying vec3 vAt, vOwn, vFace; varying vec2 vKind; uniform float uHall;\n${POOL_GLSL}
      float h3(vec3 p){ return fract(sin(dot(p,vec3(127.1,311.7,74.7)))*43758.5453); }
      float n3(vec3 p){ vec3 i=floor(p),f=fract(p); f=f*f*(3.0-2.0*f); vec2 e=vec2(0.0,1.0); return mix(mix(mix(h3(i),h3(i+e.yxx),f.x),mix(h3(i+e.xyx),h3(i+e.yyx),f.x),f.y),mix(mix(h3(i+e.xxy),h3(i+e.yxy),f.x),mix(h3(i+e.xyy),h3(i+1.0),f.x),f.y),f.z); }\n` + sh.fragmentShader.replace("#include <color_fragment>", `#include <color_fragment>
      vec3 N=normalize(vFace), E=normalize(cameraPosition-vAt); float gloss=clamp(vKind.x,0.0,1.0), kind=floor(vKind.y+0.5), metal=step(0.5,kind)*step(kind,1.5);
      if(kind>1.5&&kind<4.5){ vec3 q=vOwn*(kind<2.5?vec3(2.2,46.0,46.0):kind<3.5?vec3(46.0,2.2,46.0):vec3(46.0,46.0,2.2)); float g=n3(q+n3(vOwn*5.0)*3.0); diffuseColor.rgb*=0.62+0.62*g; }
      else if(kind>4.5&&kind<5.5) diffuseColor.rgb*=0.72+0.36*n3(vOwn*9.0)+0.22*n3(vOwn*41.0);
      else if(kind>5.5){ float a=atan(vOwn.z,vOwn.x)*18.0/6.28318; diffuseColor.rgb*=(0.7+0.45*h3(vec3(floor(a))))*(1.0-0.75*smoothstep(0.42,0.5,abs(fract(a)-0.5)))*(0.72+0.5*n3(vOwn*vec3(40.0,3.0,40.0))); }
      vec3 shine, lit=pools(vAt,N,E,gloss>0.2?mix(5.0,120.0,gloss*gloss):0.0,shine);
      vec3 soft=vec3(0.115,0.082,0.066)*(0.75+0.25*N.y)+vec3(0.030,0.050,0.095)*max(-0.25+N.y*0.4+abs(N.x)*0.45,0.0); // what the walls and the moonlit windows send back
      vec3 R=reflect(-E,N); vec3 room=mix(vec3(0.05,0.026,0.014),vec3(0.30,0.16,0.075),smoothstep(-0.5,0.7,R.y))+vec3(0.10,0.17,0.32)*smoothstep(0.72,0.95,abs(R.x))*smoothstep(-0.1,0.3,R.y);
      float rim=pow(1.0-max(dot(N,E),0.0),4.0);
      diffuseColor.rgb=mix(diffuseColor.rgb*(lit+soft)*1.25+shine*gloss*0.10*(1.0+4.0*rim), diffuseColor.rgb*(lit*0.16+soft*0.35+room*(0.75+0.6*gloss)+min(shine,vec3(1.6))*1.5), metal)*uHall;`);
  };
  m.customProgramCacheKey = () => `workshop-${turning}-${!!map}`;
  return m;
}
const TIME = { value: 0 };

const place = ([x, y, z, turn, lean = 0, size = 1]: Spot) => new THREE.Matrix4().compose(new THREE.Vector3(x, y, z), new THREE.Quaternion().setFromEuler(new THREE.Euler(lean, turn, 0, "YXZ")), new THREE.Vector3(size, size, size));

/* ---------- a map and a carpet, drawn here ---------- */
function canvas(w: number, h: number, draw: (g: CanvasRenderingContext2D) => void) {
  const c = document.createElement("canvas"); c.width = w; c.height = h; draw(c.getContext("2d")!);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t;
}
const chart = () => canvas(1024, 576, (g) => {
  g.fillStyle = "#c9a970"; g.fillRect(0, 0, 1024, 576);
  for (let i = 0; i < 260; i++) { g.fillStyle = `rgba(${i % 3 ? "90,50,16" : "255,236,190"},${0.02 + 0.05 * rnd(i)})`; g.beginPath(); g.ellipse(rnd(i + 1) * 1024, rnd(i + 2) * 576, 20 + 80 * rnd(i + 3), 12 + 40 * rnd(i + 4), rnd(i) * 3, 0, 7); g.fill(); }
  const land = (cx: number, cy: number, r: number, seed: number) => { g.beginPath(); for (let i = 0; i <= 60; i++) { const a = (i / 60) * Math.PI * 2, k = r * (0.72 + 0.2 * Math.sin(a * 3 + seed) + 0.13 * Math.sin(a * 7 + seed * 2) + 0.06 * Math.sin(a * 17 + seed)); g.lineTo(cx + 1.5 * k * Math.cos(a), cy + k * Math.sin(a)); } g.closePath(); };
  for (const [x, y, r, s] of [[300, 260, 150, 1], [720, 330, 170, 4], [560, 110, 60, 2], [130, 470, 50, 5], [900, 100, 52, 3]]) { for (const [w, c] of [[26, "#7f9a8a33"], [12, "#5f8a8a55"]] as const) { land(x, y, r, s); g.strokeStyle = c; g.lineWidth = w; g.stroke(); } land(x, y, r, s); g.fillStyle = "#b98f4f"; g.fill(); g.strokeStyle = "#3a1d0a"; g.lineWidth = 3; g.stroke(); }
  g.strokeStyle = "#4a270f55"; g.lineWidth = 1; for (let i = 0; i < 16; i++) { const a = (i * Math.PI) / 8; g.beginPath(); g.moveTo(520, 420); g.lineTo(520 + 1200 * Math.cos(a), 420 + 1200 * Math.sin(a)); g.stroke(); }
  g.strokeStyle = "#3a1d0a"; g.lineWidth = 3; for (let i = 0; i < 22; i++) { const x = 210 + (i % 7) * 27 + 9 * rnd(i), y = 220 + Math.floor(i / 7) * 26; g.beginPath(); g.moveTo(x - 11, y + 9); g.lineTo(x, y - 10); g.lineTo(x + 11, y + 9); g.stroke(); }
  for (let i = 0; i < 26; i++) { const x = 640 + rnd(i) * 200, y = 260 + rnd(i + 50) * 130; g.beginPath(); g.arc(x, y, 6, Math.PI, 0); g.moveTo(x, y); g.lineTo(x, y + 6); g.stroke(); }
  g.strokeStyle = "#8d1c14"; g.lineWidth = 5; g.setLineDash([16, 11]); g.beginPath(); g.moveTo(250, 330); g.bezierCurveTo(420, 480, 480, 250, 610, 330); g.stroke(); g.setLineDash([]); g.lineWidth = 7; g.beginPath(); g.moveTo(598, 318); g.lineTo(624, 344); g.moveTo(624, 318); g.lineTo(598, 344); g.stroke();
  g.save(); g.translate(470, 480); for (let i = 0; i < 8; i++) { g.rotate(Math.PI / 4); g.fillStyle = i % 2 ? "#8d1c14" : "#3a1d0a"; g.beginPath(); g.moveTo(0, i % 2 ? -62 : -42); g.lineTo(9, -9); g.lineTo(-9, -9); g.fill(); } g.restore();
  g.strokeStyle = "#3a1d0a"; g.lineWidth = 4; g.strokeRect(16, 16, 992, 544); g.lineWidth = 2; g.strokeRect(27, 27, 970, 522);
});
const carpet = () => canvas(512, 768, (g) => {
  const W = 512, H = 768, frame = (d: number, c: string) => { g.fillStyle = c; g.fillRect(d, d, W - 2 * d, H - 2 * d); };
  frame(0, "#c9a970"); g.fillStyle = "#6a1512"; g.fillRect(0, 14, W, H - 28); frame(22, "#b98a3e"); frame(28, "#14203a"); frame(78, "#b98a3e"); frame(84, "#5c100e");
  const star = (x: number, y: number, r: number, c: string, n = 8) => { g.fillStyle = c; g.beginPath(); for (let i = 0; i < n * 2; i++) { const a = (i * Math.PI) / n, k = i % 2 ? r * 0.52 : r; g.lineTo(x + k * Math.sin(a), y - k * Math.cos(a)); } g.closePath(); g.fill(); };
  for (let i = 0; i < 8; i++) for (const y of [54, H - 54]) star(54 + i * 57.7, y, 17, i % 2 ? "#b98a3e" : "#8d2a1c");
  for (let i = 1; i < 12; i++) for (const x of [54, W - 54]) star(x, 54 + i * 55, 17, i % 2 ? "#8d2a1c" : "#b98a3e");
  for (const [r, c] of [[150, "#b98a3e"], [140, "#14203a"], [104, "#b98a3e"], [96, "#7a1a14"], [60, "#d8b065"], [34, "#14203a"]] as const) star(W / 2, H / 2, r, c, 12);
  for (const sx of [-1, 1]) for (const sy of [-1, 1]) { star(W / 2 + sx * 118, H / 2 + sy * 226, 44, "#b98a3e"); star(W / 2 + sx * 118, H / 2 + sy * 226, 34, "#14203a"); star(W / 2 + sx * 118, H / 2 + sy * 226, 14, "#d8b065"); }
  for (let i = 0; i < 9000; i++) { g.fillStyle = i % 2 ? "rgba(255,225,180,.05)" : "rgba(0,0,0,.09)"; g.fillRect(rnd(i) * W, rnd(i + 0.5) * H, 1.5, 5); }
  for (let x = 1; x < W; x += 5) { g.fillStyle = x % 2 ? "#8a6d3f" : "#d9bd85"; g.fillRect(x, 0, 3, 14); g.fillRect(x, H - 14, 3, 14); }
});

/** Merlin's workshop, on both sides of the Great Board and in front of it, always below or beside the way one looks at the board. */
export default function Workshop({ still }: { still: boolean }) {
  const gltf = useLoader(GLTFLoader, "/models/workshop.glb", withDraco);
  const { all, ember } = useMemo(() => {
    const shape = (n: string) => (gltf.scene.getObjectByName(n) as THREE.Mesh).geometry, paint = painted(), all: THREE.Object3D[] = [];
    const joined = (list: [string, Spot][]) => mergeGeometries(list.map(([n, at]) => shape(n).clone().applyMatrix4(place(at))))!;
    all.push(new THREE.Mesh(joined(ONCE), paint));
    for (const [n, at] of MANY) { const m = new THREE.InstancedMesh(shape(n), paint, at.length); at.forEach((p, i) => m.setMatrixAt(i, place(p))); all.push(m); }
    const planets = joined(Array.from({ length: 6 }, (_, i) => [`Planet${i}`, ORRERY])), speeds = [0.62, 0.41, 0.27, 0.2, 0.11, 0.075], turn = new Float32Array(planets.getAttribute("position").count);
    let from = 0; for (let i = 0; i < 6; i++) { const n = shape(`Planet${i}`).getAttribute("position").count; turn.fill(speeds[i], from, from + n); from += n; }
    planets.setAttribute("aTurn", new THREE.BufferAttribute(turn, 1)); const orbits = new THREE.Mesh(planets, painted(true)); orbits.frustumCulled = false; all.push(orbits);
    const ember = new THREE.MeshBasicMaterial({ color: "#ff4a10" }), coals = new THREE.Mesh(shape("Embers"), ember); coals.applyMatrix4(place(HEARTH)); all.push(coals);
    const flat = new THREE.PlaneGeometry(1, 1).rotateX(-HALF), map = new THREE.Mesh(flat, painted(false, chart())); map.position.set(-0.02, 0.803, -24.52); map.rotation.y = 0.05; map.scale.set(1.62, 1, 0.92); all.push(map);
    const rugs = new THREE.InstancedMesh(flat, painted(false, carpet()), 3), q = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0);
    ([[0, -24.45, HALF, 2.9, 4.5], [-4.55, -25.55, HALF, 1.25, 1.9], [3.75, -20.75, -1.1 + 0, 2.2, 1.25]] as const).forEach(([x, z, a, w, l], i) => rugs.setMatrixAt(i, new THREE.Matrix4().compose(new THREE.Vector3(x, 0.014, z), q.setFromAxisAngle(up, a), new THREE.Vector3(w, 1, l)))); all.push(rugs);
    return { all, ember };
  }, [gltf]);
  const ware = useMemo(() => ({ glass: (gltf.scene.getObjectByName("Glass") as THREE.Mesh).geometry, brew: (gltf.scene.getObjectByName("Liquid") as THREE.Mesh).geometry, at: place(BENCH), u: { uTime: TIME, uHall: STAGE.hall } }), [gltf]);
  useFrame((s) => {
    const t = still ? 0 : s.clock.elapsedTime, C = STAGE.candles.value; TIME.value = t;
    setPools((i) => (i === 0 ? flicker(t * 1.25, 21) + 0.1 * Math.sin(t * 11) * Math.sin(t * 4.3) : i === 1 ? 0.95 + 0.06 * Math.sin(t * 2.1) : i === 4 ? 0.8 + 0.25 * Math.sin(t * 1.6) : 0.7 + 0.35 * flicker(t, 30 + i)) * Math.min(C[(i * 5) % C.length], 1));
    ember.color.setRGB(0.8, 0.09, 0.01).multiplyScalar((0.75 + 0.3 * flicker(t * 0.7, 3)) * Math.min(C[0], 1));
  });
  return (
    <>
      {all.map((o, i) => <primitive key={i} object={o} />)}
      <group matrixAutoUpdate={false} matrix={ware.at}>
        <mesh geometry={ware.brew}><Shader vertexShader={BREW_VERT} fragmentShader={BREW_FRAG} uniforms={ware.u} vertexColors /></mesh>
        <mesh geometry={ware.glass} renderOrder={2}><Shader vertexShader={BREW_VERT} fragmentShader={GLASS_WARE_FRAG} uniforms={ware.u} vertexColors transparent blending={THREE.AdditiveBlending} depthWrite={false} /></mesh>
      </group>
      <Flames at={FIRES} lit={STAGE.candles} still={still} />
    </>
  );
}
