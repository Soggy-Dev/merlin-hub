"use client";

import { useLoader } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { useFrame } from "./frame";
import { glowing } from "./Hearth";
import Shader from "./Shader";
import { SPARK_FRAG, SPARK_VERT, SPILL_LIGHT_FRAG, WINDOW_PLAIN_VERT } from "./vault/glow";
import { fireMean, LightMapLoader, mirrors, placeTag, withDraco } from "./stage";
import { slam, thump, tick, whoosh } from "./sound";
import { boltAt, DOOR, glowAt, SAFE, swingAt, wheelAt } from "./vault/safe";

const R = DOOR.hole, OUT = DOOR.ring;
/** As in tools/blender/vault_door.py: where the hinge stands, how far a bolt slides, and the gears behind the wheel: the sun on its shaft, three planets round it, and the crown that they turn. */
const HINGE = new THREE.Vector3(-1.36, 0, -0.12), DRAWN = 0.13, TAU = Math.PI * 2, SUN = 24, PLANET = 15, CROWN = 54, FAR = (0.0205 * (SUN + PLANET)) / 2;
const ANGLES = Array.from({ length: 8 }, (_, k) => ((k + 0.5) * Math.PI) / 4), ROUND = [0, 1, 2].map((k) => (k * TAU) / 3 + Math.PI / 2);
/** How far a planet, and the crown, are turned when the wheel is turned by `turn`: every tooth stands in a gap, always. */
const planetAt = (f: number, turn: number) => f + Math.PI - ((0.5 - ((f - turn) * SUN) / TAU) * TAU) / PLANET;
const crownAt = (turn: number) => ROUND[0] - ((((ROUND[0] - planetAt(ROUND[0], turn)) * PLANET) / TAU - 0.5) * TAU) / CROWN;

/** Metal that was turned on a lathe and used for a long time: fine rings round the door's middle, bright where it is touched and at its edges, dark where parts meet. `cool`: how much of the fire's orange it leaves out, so that steel stays steel. */
function forged(p: THREE.MeshStandardMaterialParameters, mirror: number, worn: number, seen: THREE.Texture | null, cool = 0.62) {
  const m = new THREE.MeshStandardMaterial(p); mirrors(m, mirror); glowing(m); const warm = m.onBeforeCompile;
  m.onBeforeCompile = (sh, gl) => {
    warm(sh, gl); sh.uniforms.uSeen = { value: seen };
    sh.vertexShader = "varying vec3 vOwn, vFlat; varying vec2 vSeen; attribute vec2 uv1;\n" + sh.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\n vOwn=position; vFlat=normal; vSeen=uv1;");
    sh.fragmentShader = `varying vec3 vOwn, vFlat; varying vec2 vSeen; uniform sampler2D uSeen;
      float h1(vec2 p){ p=fract(p*vec2(123.34,456.21)); p+=dot(p,p+45.32); return fract(p.x*p.y); }
      float n1(vec2 p){ vec2 i=floor(p),f=fract(p); f=f*f*(3.0-2.0*f); return mix(mix(h1(i),h1(i+vec2(1,0)),f.x),mix(h1(i+vec2(0,1)),h1(i+vec2(1,1)),f.x),f.y); }
      vec3 seen; float ring, blot;\n` + sh.fragmentShader
      .replace("#include <roughnessmap_fragment>", `#include <roughnessmap_fragment>
        { float r=length(vOwn.xy), a=abs(atan(vOwn.y,vOwn.x)), face=smoothstep(0.6,0.85,abs(normalize(vFlat).z)); seen=${seen ? "texture2D(uSeen,vSeen).rgb" : "vec3(1.0,0.5,1.0)"};
          float fine=clamp(1.6-fwidth(r)*260.0,0.0,1.0);
          ring=mix(n1(vec2(vOwn.z*340.0,a*9.0)),0.6*n1(vec2(r*310.0,a*5.0))+0.4*n1(vec2(r*90.0,a*11.0+3.0)),face)-0.5; ring*=mix(0.35,1.0,fine)*mix(0.22,1.0,face)*${seen ? "(1.0-0.86*smoothstep(0.164,0.172,vOwn.z))" : "0.5"}; // only what was turned shows rings: blocks, hinges and teeth were milled smooth

          blot=0.6*n1(vOwn.xy*7.0+vOwn.z*3.0)+0.4*n1(vOwn.xy*23.0);
          float edge=smoothstep(0.56,0.86,seen.g)*seen.b, dirt=smoothstep(0.75,0.25,seen.b)*0.75+smoothstep(0.62,0.95,blot)*0.35, scratch=0.5*smoothstep(0.95,1.0,n1(vec2(dot(vOwn.xy,vec2(0.8,0.6))*170.0,dot(vOwn.xy,vec2(-0.6,0.8))*7.0)))*fine;
          diffuseColor.rgb*=(1.0+0.26*ring)*mix(0.88,1.05,blot); diffuseColor.rgb=mix(diffuseColor.rgb,diffuseColor.rgb*vec3(0.42,0.36,0.30),dirt*${worn.toFixed(2)});
          diffuseColor.rgb=mix(diffuseColor.rgb,min(diffuseColor.rgb*1.7+0.06,vec3(1.0)),edge*0.65); diffuseColor.rgb*=1.0-0.35*scratch*${worn.toFixed(2)};
          roughnessFactor=clamp(roughnessFactor+0.20*ring+0.16*(blot-0.5)+0.22*dirt-0.10*edge,0.16,0.95); }`)
      .replace("#include <normal_fragment_maps>", `#include <normal_fragment_maps>
        { vec2 q=vOwn.xy/max(length(vOwn.xy),0.02); normal=normalize(normal+normalize((viewMatrix*vec4(-0.0,q.y,q.x,0.0)).xyz)*ring*0.055); }`)
      .replace("#include <opaque_fragment>", `outgoingLight=mix(outgoingLight,dot(outgoingLight,vec3(0.30,0.59,0.11))*vec3(1.03,1.0,0.97),${cool.toFixed(2)}); outgoingLight*=mix(0.10,1.0,pow(seen.r,1.35))*mix(0.55,1.0,smoothstep(0.1,0.7,seen.b));
        #include <opaque_fragment>`);
  };
  m.customProgramCacheKey = () => `forged-${worn}-${!!seen}-${cool}`; return m;
}
/** The band round the wheel, with his name in one word at the top and two fine lines, cut into the steel. */
function engraving() {
  const c = document.createElement("canvas"), W = 4096, H = 160; c.width = W; c.height = H; const g = c.getContext("2d")!, font = getComputedStyle(document.querySelector("main") ?? document.body).getPropertyValue("--font-display").trim() || "Georgia, serif";
  g.fillStyle = "#fff"; g.fillRect(0, 0, W, H); g.textAlign = "center"; g.textBaseline = "middle"; g.lineCap = "round";
  const carve = (draw: (dx: number, dy: number) => void) => { g.fillStyle = g.strokeStyle = "rgb(255 255 255)"; draw(1.6, 2.2); g.fillStyle = g.strokeStyle = "#17130f"; draw(0, 0); };
  g.font = `700 112px ${font}`; const word = "MERLIN", gap = 46, wide = [...word].map((l) => g.measureText(l).width), all = wide.reduce((a, b) => a + b, gap * (word.length - 1));
  let x = W / 4 - all / 2; [...word].forEach((l, i) => { const at = x + wide[i] / 2; x += wide[i] + gap; carve((dx, dy) => g.fillText(l, at + dx, H / 2 + 6 + dy)); });
  g.lineWidth = 3; for (const y of [9, H - 9]) carve((dx, dy) => { g.beginPath(); g.moveTo(0, y + dy); g.lineTo(W, y + dy); g.stroke(); });
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.wrapS = THREE.RepeatWrapping; t.anisotropy = 8; return t;
}
function band() { // the word stands upright at the top, read from outside
  const n = 128, r0 = 0.704, r1 = 0.896, p: number[] = [], uv: number[] = [], ix: number[] = [];
  for (let i = 0; i <= n; i++) {
    const a = Math.PI - (i / n) * TAU, b = p.length / 3;
    for (const [r, v] of [[r0, 0], [r1, 1]]) { p.push(Math.cos(a) * r, Math.sin(a) * r, 0.1592); uv.push(i / n, v); }
    if (i < n) ix.push(b, b + 2, b + 1, b + 1, b + 2, b + 3);
  }
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(p, 3)); g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(ix); g.computeVertexNormals(); return g;
}
/** Dust shaken out of the stone all round the ring. */
function dust() {
  const n = 260, p = new Float32Array(n * 3), more = new Float32Array(n * 4), g = new THREE.BufferGeometry();
  for (let i = 0; i < n; i++) { const a = Math.random() * Math.PI * 2, r = R * (0.96 + 0.1 * Math.random()); p.set([Math.cos(a) * r, Math.sin(a) * r, 0.05], i * 3); more.set([Math.random(), Math.random(), Math.random(), Math.random()], i * 4); }
  g.setAttribute("position", new THREE.BufferAttribute(p, 3)); g.setAttribute("aMore", new THREE.BufferAttribute(more, 4)); return g;
}

type Metal = "steel" | "dark" | "gold";
const NO = new THREE.Matrix4();

/** The vault. Its wheel gives a little under the pointer; opened, it does everything SAFE.t says. */
export default function VaultDoor({ hot, still, onHover, onPick }: { hot: boolean; still: boolean; onHover: (id: string, over: boolean) => void; onPick: (id: string) => void }) {
  const model = useLoader(GLTFLoader, "/models/door.glb", withDraco), seen = useLoader(LightMapLoader, "/hall/door_wear.webp");
  const motes = useMemo(dust, []), leaf = useRef<THREE.Group>(null), wheel = useRef<THREE.Group>(null), sun = useRef<THREE.Group>(null), crown = useRef<THREE.Group>(null), light = useRef<THREE.Group>(null), give = useRef(0), heard = useRef(0), drawn = useRef(-1), turned = useRef(NaN), tag = useMemo(() => new THREE.Vector3(DOOR.at.x - 0.3, DOOR.at.y + OUT + 0.45, DOOR.at.z), []);
  const { brass, uni, all, parts, bolts, small, letters } = useMemo(() => {
    seen.anisotropy = 4; seen.needsUpdate = true;
    const kinds = (t: THREE.Texture | null) => ({ steel: forged({ color: "#8b929a", roughness: 0.36, metalness: 0.92 }, 2.3, 0.9, t), dark: forged({ color: "#3b3f45", roughness: 0.5, metalness: 0.85 }, 1.7, 0.8, t), gold: forged({ color: "#c9a045", roughness: 0.34, metalness: 0.95, emissive: "#ff9a3c", emissiveIntensity: 0 }, 1.9, 0.9, t, 0.18) });
    const fixed = kinds(seen), loose = kinds(null), all = [...Object.values(fixed), ...Object.values(loose)];
    const dress = (name: string, m: Record<Metal, THREE.Material>) => { const kept = (model.userData.kept ??= {}) as Record<string, THREE.Object3D>, o = (kept[name] ??= model.scene.getObjectByName(name)!); o.traverse((c) => { const mesh = c as THREE.Mesh; if (mesh.isMesh) { const was = mesh.userData.metal ??= (mesh.material as THREE.Material).name; mesh.material = m[was as Metal] ?? m.dark; } }); return o; };
    const many = (name: string, n: number) => { const out: THREE.InstancedMesh[] = []; dress(name, loose).traverse((c) => { const m = c as THREE.Mesh; if (m.isMesh) { const i = new THREE.InstancedMesh(m.geometry, m.material, n); i.frustumCulled = false; for (let k = 0; k < n; k++) i.setMatrixAt(k, NO); out.push(i); } }); return out; };
    const parts = { Frame: dress("Frame", fixed), Leaf: dress("Leaf", fixed), Sun: dress("Sun", loose), Crown: dress("Crown", loose), Wheel: dress("Wheel", loose) }, ink = engraving(), cutIn = forged({ color: "#99a0a7", roughness: 0.36, metalness: 0.92, map: ink, bumpMap: ink, bumpScale: 2.4 }, 2.3, 0.6, null); all.push(cutIn);
    return { brass: [fixed.gold, loose.gold], all, parts, bolts: many("Bolt", 8), small: many("Planet", 3), letters: { geo: band(), mat: cutIn, ink }, uni: { uGlow: { value: 0 }, uTime: { value: 0 }, uOpen: { value: 0 }, uPx: { value: 1 } } };
  }, [model, seen]);
  useEffect(() => () => { all.forEach((m) => m.dispose()); letters.geo.dispose(); letters.ink.dispose(); [...bolts, ...small].forEach((i) => i.dispose()); motes.dispose(); }, [all, letters, bolts, small, motes]);
  const tmp = useMemo(() => ({ m: new THREE.Matrix4(), t: new THREE.Matrix4(), r: new THREE.Matrix4() }), []);
  useFrame((s, dt) => {
    const f = fireMean(), k = 1 - Math.exp(-Math.min(dt, 0.05) * 7), t = SAFE.t;
    for (const m of all) m.envMapIntensity = m.userData.mirror * f;
    for (const b of brass) b.emissiveIntensity += ((t > 0 ? 0.04 : hot ? 0.16 : 0) - b.emissiveIntensity) * k;
    give.current += ((hot && !still && !t ? -0.7 : 0) - give.current) * k * 0.7;
    const turn = give.current - wheelAt(t) - SAFE.waited * 5, back = DRAWN * boltAt(t); // it goes on turning while the room loads
    if (turn !== turned.current || back !== drawn.current) {
      turned.current = turn; drawn.current = back; wheel.current!.rotation.z = sun.current!.rotation.z = turn; crown.current!.rotation.z = crownAt(turn);
      ROUND.forEach((f, i) => { tmp.m.makeTranslation(Math.cos(f) * FAR, Math.sin(f) * FAR, 0).multiply(tmp.r.makeRotationZ(planetAt(f, turn))); small.forEach((b) => b.setMatrixAt(i, tmp.m)); });
      ANGLES.forEach((a, i) => { tmp.m.makeRotationZ(a).multiply(tmp.t.makeTranslation(-back, 0, 0)); bolts.forEach((b) => b.setMatrixAt(i, tmp.m)); });
      for (const b of [...bolts, ...small]) b.instanceMatrix.needsUpdate = true;
    }
    leaf.current!.rotation.y = swingAt(t);
    uni.uGlow.value = glowAt(t); uni.uOpen.value = swingAt(t); uni.uTime.value = s.clock.elapsedTime; uni.uPx.value = s.size.height * s.gl.getPixelRatio();
    light.current!.visible = uni.uGlow.value > 0.001;
    // What it sounds like, at the moments it happens: the wheel's clicks, the bolts, the leaf, and the door falling shut.
    const h = heard.current, past = (at: number) => h < at && t >= at, again = (at: number) => h > at && t <= at;
    if (t !== h && !still) {
      if (t > 0 && t < 0.3 && Math.floor(wheelAt(t) * 1.9) !== Math.floor(wheelAt(h) * 1.9)) tick();
      if (past(0.27) || again(0.33)) thump(); if (past(0.36) || again(0.22)) thump(); if (past(0.42)) whoosh(1.1); if (again(0.42)) slam();
    } heard.current = t;
    if (hot) placeTag("name", tag, s.camera, s.size);
  });
  return (
    <group position={DOOR.at} rotation={[0, -Math.PI / 2, 0]}>
      <primitive object={parts.Frame} />
      <group position={HINGE} ref={leaf}><group position={[-HINGE.x, 0, -HINGE.z]}>
        <primitive object={parts.Leaf} /><mesh geometry={letters.geo} material={letters.mat} />
        {[...bolts, ...small].map((b) => <primitive key={b.uuid} object={b} />)}
        <group ref={sun}><primitive object={parts.Sun} /></group><group ref={crown}><primitive object={parts.Crown} /></group><group ref={wheel} position={[0, 0, 0.3]}><primitive object={parts.Wheel} /></group>
      </group></group>
      <group ref={light} visible={false}>
        <mesh position={[0, 0, 0.18]} renderOrder={6}><planeGeometry args={[5.4, 5.4]} /><Shader vertexShader={WINDOW_PLAIN_VERT} fragmentShader={SPILL_LIGHT_FRAG} uniforms={uni} transparent blending={THREE.AdditiveBlending} depthWrite={false} side={THREE.DoubleSide} /></mesh>
        <points geometry={motes} frustumCulled={false} renderOrder={7}><Shader vertexShader={SPARK_VERT} fragmentShader={SPARK_FRAG} uniforms={uni} transparent blending={THREE.AdditiveBlending} depthWrite={false} /></points>
      </group>
      <mesh visible={false} position={[0, 0, 0.18]} onPointerOver={(e) => { e.stopPropagation(); onHover("VAULT", true); }} onPointerOut={() => onHover("VAULT", false)} onClick={(e) => { e.stopPropagation(); if (e.delta < 6) onPick("VAULT"); }}><cylinderGeometry args={[OUT, OUT, 0.3, 24]} /></mesh>
    </group>
  );
}
