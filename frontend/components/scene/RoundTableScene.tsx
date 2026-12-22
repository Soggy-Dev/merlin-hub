"use client";

import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Environment, Lightformer, MeshReflectorMaterial, OrbitControls, Sparkles } from "@react-three/drei";
import { Bloom, ChromaticAberration, EffectComposer, Noise, SMAA, Vignette } from "@react-three/postprocessing";
import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { statusStyle } from "../status";
import { BLANK, type AgentInfo } from "../agents";
import { seatFor, seatsOf, type HudItem, type HudSeat } from "../RoundTableHud";
import { CHARACTERS, Figure, Guest } from "./characters";
import { noiseTexture, radialGlowTexture } from "./textures";

// Read-only scene: renders the items it is given and reports clicks. It never fetches or audits.
// Animation runs in useFrame on refs, so React does not re-render per frame.

const TABLE_R = 4.4;
const TABLE_TOP = 0.78;
const BRASS = "#b98a4e";
const ROSE = "#c98f6b";
const ORB_CYAN = "#5ee6ff";
const ORB_Y = 3.3;
const ORB_R = 1.15;
const NODES_PER_SEAT = 4;

/** Procedural image-based lighting: no downloads, gives metals something to reflect. */
function Lighting() {
  return (
    <Environment resolution={256} environmentIntensity={0.22}>
      <color attach="background" args={["#050403"]} />
      <Lightformer form="rect" intensity={4} color="#ffcf9a" position={[0, 9, 0]} rotation={[Math.PI / 2, 0, 0]} scale={[12, 12, 1]} />
      <Lightformer form="rect" intensity={2.2} color="#ffb070" position={[-9, 3, 0]} rotation={[0, Math.PI / 2, 0]} scale={[6, 4, 1]} />
      <Lightformer form="rect" intensity={2.2} color="#ffb070" position={[9, 3, 0]} rotation={[0, -Math.PI / 2, 0]} scale={[6, 4, 1]} />
      <Lightformer form="ring" intensity={5} color={ORB_CYAN} position={[0, 3, -8]} scale={5} />
      <Lightformer form="rect" intensity={1.4} color="#9fd8ff" position={[0, 2, 9]} rotation={[0, Math.PI, 0]} scale={[10, 3, 1]} />
    </Environment>
  );
}

/** Hex-tile table top, echoing a watch dial: instanced prisms with varied height and a brass/charcoal mix. */
function HexTop() {
  const ref = useRef<THREE.InstancedMesh>(null);
  const cells = useMemo(() => {
    const size = 0.34;
    const out: { x: number; z: number; h: number; c: THREE.Color }[] = [];
    const w = Math.sqrt(3) * size;
    const palette = ["#19140f", "#201a13", "#272017", ROSE, BRASS].map((c) => new THREE.Color(c));
    let seed = 7;
    const rand = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
    for (let r = -16; r <= 16; r++) {
      for (let q = -16; q <= 16; q++) {
        const x = w * (q + r / 2);
        const z = 1.5 * size * r;
        const d = Math.hypot(x, z);
        if (d > TABLE_R - 0.25 || d < 1.9) continue;
        const roll = rand();
        const c = roll > 0.93 ? palette[3] : roll > 0.86 ? palette[4] : palette[Math.floor(rand() * 3)];
        out.push({ x, z, h: 0.08 + rand() * 0.16 + (roll > 0.86 ? 0.06 : 0), c });
      }
    }
    return { out, size };
  }, []);

  useEffect(() => {
    const mesh = ref.current;
    if (!mesh) return;
    const m = new THREE.Object3D();
    cells.out.forEach((cell, i) => {
      m.position.set(cell.x, cell.h / 2, cell.z);
      m.scale.set(1, cell.h, 1);
      m.rotation.y = Math.PI / 6;
      m.updateMatrix();
      mesh.setMatrixAt(i, m.matrix);
      mesh.setColorAt(i, cell.c);
    });
    mesh.instanceMatrix.needsUpdate = true;
    if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
  }, [cells]);

  return (
    <instancedMesh ref={ref} args={[undefined, undefined, cells.out.length]} position={[0, 0.54, 0]} castShadow receiveShadow>
      <cylinderGeometry args={[cells.size * 0.95, cells.size * 0.95, 1, 6]} />
      <meshPhysicalMaterial metalness={0.85} roughness={0.32} clearcoat={0.6} clearcoatRoughness={0.25} envMapIntensity={1.1} />
    </instancedMesh>
  );
}

function Table() {
  const pad = useMemo(() => radialGlowTexture("rgba(94,230,255,0.9)"), []);
  const stone = useMemo(() => noiseTexture({ freq: 8, octaves: 5, seed: 3, repeat: 2, contrast: 1.6 }), []);
  return (
    <group>
      <mesh position={[0, 0.3, 0]} castShadow receiveShadow>
        <cylinderGeometry args={[TABLE_R, TABLE_R + 0.2, 0.6, 96]} />
        <meshStandardMaterial color="#1a150f" metalness={0.4} roughness={0.7} bumpMap={stone} bumpScale={2} />
      </mesh>
      <mesh position={[0, -0.1, 0]} receiveShadow>
        <cylinderGeometry args={[2.2, 3, 0.4, 48]} />
        <meshStandardMaterial color="#120e0a" roughness={0.8} bumpMap={stone} bumpScale={2} />
      </mesh>
      <mesh position={[0, 0.62, 0]} rotation={[Math.PI / 2, 0, 0]} castShadow>
        <torusGeometry args={[TABLE_R - 0.04, 0.13, 32, 160]} />
        <meshPhysicalMaterial color={ROSE} metalness={1} roughness={0.22} clearcoat={0.5} envMapIntensity={1.5} />
      </mesh>
      <mesh position={[0, 0.7, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[TABLE_R - 0.55, 0.025, 12, 160]} />
        <meshStandardMaterial color={BRASS} metalness={1} roughness={0.25} emissive={BRASS} emissiveIntensity={0.25} />
      </mesh>
      <mesh position={[0, 0.72, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[1.9, 0.06, 20, 128]} />
        <meshStandardMaterial color={BRASS} metalness={1} roughness={0.2} emissive={ORB_CYAN} emissiveIntensity={0.35} />
      </mesh>
      <mesh position={[0, TABLE_TOP + 0.01, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <circleGeometry args={[1.9, 64]} />
        <meshBasicMaterial map={pad} transparent blending={THREE.AdditiveBlending} depthWrite={false} toneMapped={false} opacity={0.85} />
      </mesh>
      <HexTop />
    </group>
  );
}

const ORB_VERT = /* glsl */ `
  varying vec3 vN; varying vec3 vV; varying vec3 vP;
  void main(){
    vec4 mv = modelViewMatrix * vec4(position,1.0);
    vN = normalize(normalMatrix * normal); vV = normalize(-mv.xyz); vP = position;
    gl_Position = projectionMatrix * mv;
  }`;
const ORB_FRAG = /* glsl */ `
  uniform float uTime; uniform vec3 uColor;
  varying vec3 vN; varying vec3 vV; varying vec3 vP;
  float h(vec3 p){ return fract(sin(dot(p, vec3(12.9898,78.233,37.719))) * 43758.5453); }
  float n(vec3 p){ vec3 i=floor(p), f=fract(p); f=f*f*(3.0-2.0*f);
    return mix(mix(mix(h(i),h(i+vec3(1,0,0)),f.x),mix(h(i+vec3(0,1,0)),h(i+vec3(1,1,0)),f.x),f.y),
               mix(mix(h(i+vec3(0,0,1)),h(i+vec3(1,0,1)),f.x),mix(h(i+vec3(0,1,1)),h(i+vec3(1,1,1)),f.x),f.y),f.z); }
  float fbm(vec3 p){ float a=0.5, s=0.0; for(int i=0;i<5;i++){ s+=a*n(p); p=p*2.03+vec3(1.7,9.2,3.1); a*=0.5; } return s; }
  void main(){
    vec3 p = normalize(vP);
    float t = uTime;
    float f = fbm(p*2.6 + vec3(0.0, t*0.12, t*0.07));
    float f2 = fbm(p*5.2 - vec3(t*0.1, 0.0, t*0.15));
    float veins = pow(1.0 - abs(f - 0.5)*2.0, 6.0) + 0.6*pow(1.0 - abs(f2 - 0.5)*2.0, 8.0);
    float fres = pow(1.0 - max(dot(vN, vV), 0.0), 2.2);
    float depthGlow = pow(max(dot(vN, vV), 0.0), 1.5);
    vec3 deep = uColor * 0.18;
    vec3 body = mix(deep, uColor * 0.9, f);
    vec3 col = body * 0.8 + vec3(0.75,1.0,1.0) * veins * 0.7 + uColor * fres * 1.5 + vec3(1.0) * depthGlow * 0.12;
    col += vec3(0.1,0.0,0.25) * fres * (0.5 + 0.5*sin(t*1.3 + p.y*8.0));
    gl_FragColor = vec4(col, 1.0);
  }`;

function Orb() {
  const group = useRef<THREE.Group>(null);
  const r0 = useRef<THREE.Mesh>(null);
  const r1 = useRef<THREE.Mesh>(null);
  const r2 = useRef<THREE.Mesh>(null);
  const r3 = useRef<THREE.Mesh>(null);
  const glow = useMemo(() => radialGlowTexture("rgba(94,230,255,0.95)"), []);
  const uniforms = useMemo(() => ({ uTime: { value: 0 }, uColor: { value: new THREE.Color(ORB_CYAN) } }), []);

  useFrame(({ clock }) => {
    const t = clock.elapsedTime;
    uniforms.uTime.value = t;
    if (group.current) group.current.position.y = ORB_Y + Math.sin(t * 0.8) * 0.14;
    r0.current?.rotation.set(Math.PI / 2 + Math.sin(t * 0.3) * 0.45, t * 0.45, 0);
    r1.current?.rotation.set(t * 0.3, 0.6, Math.PI / 3);
    r2.current?.rotation.set(-t * 0.22, t * 0.18, Math.PI / 5);
    r3.current?.rotation.set(Math.PI / 2.4, -t * 0.14, t * 0.1);
  });

  const R = ORB_R;
  const rings = [
    { ref: r0, r: R * 1.5, w: 0.03, brass: true },
    { ref: r1, r: R * 1.75, w: 0.018, brass: false },
    { ref: r2, r: R * 2.05, w: 0.014, brass: false },
    { ref: r3, r: R * 2.4, w: 0.02, brass: true },
  ];
  return (
    <group ref={group} position={[0, ORB_Y, 0]}>
      <mesh>
        <sphereGeometry args={[R, 96, 96]} />
        <shaderMaterial uniforms={uniforms} vertexShader={ORB_VERT} fragmentShader={ORB_FRAG} toneMapped={false} />
      </mesh>
      <mesh>
        <sphereGeometry args={[R * 1.06, 64, 64]} />
        <meshPhysicalMaterial color="#bdf6ff" transparent opacity={0.12} roughness={0.05} metalness={0} clearcoat={1} envMapIntensity={2.5} depthWrite={false} />
      </mesh>
      <sprite scale={[R * 7, R * 7, 1]}>
        <spriteMaterial map={glow} transparent blending={THREE.AdditiveBlending} depthWrite={false} toneMapped={false} opacity={0.28} />
      </sprite>
      {rings.map(({ ref, r, w, brass }, i) => (
        <mesh key={i} ref={ref}>
          <torusGeometry args={[r, w, 16, 220]} />
          {brass ? (
            <meshStandardMaterial color={BRASS} metalness={1} roughness={0.2} emissive={BRASS} emissiveIntensity={0.35} />
          ) : (
            <meshBasicMaterial color={ORB_CYAN} toneMapped={false} />
          )}
        </mesh>
      ))}
      <pointLight color={ORB_CYAN} intensity={38} distance={18} decay={1.7} />
      <Sparkles count={120} scale={[R * 5, R * 4, R * 5]} size={3} speed={0.4} color={ORB_CYAN} />
    </group>
  );
}

function Torch({ lit }: { lit: boolean }) {
  const light = useRef<THREE.PointLight>(null);
  const flame = useRef<THREE.Mesh>(null);
  const phase = useMemo(() => Math.random() * 10, []);
  useFrame(({ clock }) => {
    const t = clock.elapsedTime + phase;
    const f = 0.8 + Math.sin(t * 9) * 0.1 + Math.sin(t * 23) * 0.07;
    if (light.current) light.current.intensity = 14 * f;
    if (flame.current) flame.current.scale.set(1 + Math.sin(t * 17) * 0.1, 0.9 + f * 0.5, 1);
  });
  return (
    <group position={[-0.95, 3.1, 0]}>
      <mesh castShadow>
        <cylinderGeometry args={[0.05, 0.09, 0.55, 10]} />
        <meshStandardMaterial color={BRASS} metalness={1} roughness={0.35} />
      </mesh>
      <mesh position={[0, 0.3, 0]}>
        <cylinderGeometry args={[0.13, 0.06, 0.12, 12]} />
        <meshStandardMaterial color={BRASS} metalness={1} roughness={0.3} />
      </mesh>
      <mesh ref={flame} position={[0, 0.5, 0]}>
        <coneGeometry args={[0.12, 0.4, 12]} />
        <meshBasicMaterial color="#ffb25a" toneMapped={false} />
      </mesh>
      {lit && <pointLight ref={light} position={[0, 0.6, 0]} color="#ff9a4a" intensity={14} distance={12} decay={1.8} />}
    </group>
  );
}

function Column({ angle, lit, stone }: { angle: number; lit: boolean; stone: THREE.Texture }) {
  const R = 21;
  const mat = { color: "#2b241b", roughness: 0.92, metalness: 0.05, bumpMap: stone, bumpScale: 3 } as const;
  return (
    <group position={[Math.cos(angle) * R, 0, Math.sin(angle) * R]} rotation={[0, -angle + Math.PI / 2, 0]} scale={1.6}>
      <mesh position={[0, 3.4, 0]} castShadow receiveShadow>
        <cylinderGeometry args={[0.62, 0.72, 6.8, 28]} />
        <meshStandardMaterial {...mat} />
      </mesh>
      {Array.from({ length: 10 }, (_, i) => {
        const a = (i / 10) * Math.PI * 2;
        return (
          <mesh key={i} position={[Math.cos(a) * 0.66, 3.4, Math.sin(a) * 0.66]}>
            <cylinderGeometry args={[0.035, 0.035, 6.5, 6]} />
            <meshStandardMaterial color="#1a1510" roughness={0.9} />
          </mesh>
        );
      })}
      <mesh position={[0, 0.25, 0]} castShadow receiveShadow>
        <boxGeometry args={[1.9, 0.5, 1.9]} />
        <meshStandardMaterial {...mat} />
      </mesh>
      <mesh position={[0, 0.65, 0]}>
        <cylinderGeometry args={[0.9, 0.9, 0.3, 28]} />
        <meshStandardMaterial {...mat} />
      </mesh>
      <mesh position={[0, 6.75, 0]} castShadow>
        <boxGeometry args={[2.0, 0.5, 2.0]} />
        <meshStandardMaterial {...mat} />
      </mesh>
      <mesh position={[0, 7.1, 0]}>
        <cylinderGeometry args={[1.0, 0.75, 0.3, 28]} />
        <meshStandardMaterial {...mat} />
      </mesh>
      <Torch lit={lit} />
    </group>
  );
}

function Wall({ stone }: { stone: THREE.Texture }) {
  return (
    <mesh position={[0, 8, 0]}>
      <cylinderGeometry args={[26, 26, 18, 96, 1, true]} />
      <meshStandardMaterial color="#1d1812" roughness={0.95} bumpMap={stone} bumpScale={4} side={THREE.BackSide} />
    </mesh>
  );
}

/** Arched window with a cold moon-blue glow and a faint light shaft toward the table. */
function ArchWindow({ angle }: { angle: number }) {
  const shaft = useRef<THREE.Group>(null);
  const shape = useMemo(() => {
    const s = new THREE.Shape();
    s.moveTo(-0.9, 0);
    s.lineTo(0.9, 0);
    s.lineTo(0.9, 3);
    s.absarc(0, 3, 0.9, 0, Math.PI, false);
    s.lineTo(-0.9, 0);
    return new THREE.ShapeGeometry(s, 24);
  }, []);
  useEffect(() => {
    shaft.current?.lookAt(0, 0, 0);
  }, []);
  const R = 25.7;
  return (
    <group position={[Math.cos(angle) * R, 4.5, Math.sin(angle) * R]} rotation={[0, -angle - Math.PI / 2, 0]} scale={1.8}>
      <mesh geometry={shape}>
        <meshBasicMaterial color="#8fd0ff" toneMapped={false} />
      </mesh>
      <mesh position={[0, 1.6, 0.01]}>
        <boxGeometry args={[0.07, 4.6, 0.05]} />
        <meshStandardMaterial color="#14100b" />
      </mesh>
      <mesh position={[0, 1.8, 0.01]}>
        <boxGeometry args={[1.9, 0.07, 0.05]} />
        <meshStandardMaterial color="#14100b" />
      </mesh>
      <group ref={shaft} position={[0, 2, -0.2]}>
        <mesh position={[0, 0, 7]} rotation={[-Math.PI / 2, 0, 0]} scale={[1.2, 2.2, 1.2]}>
          <coneGeometry args={[2.6, 14, 24, 1, true]} />
          <meshBasicMaterial color="#8fd0ff" transparent opacity={0.012} blending={THREE.AdditiveBlending} depthWrite={false} side={THREE.DoubleSide} toneMapped={false} />
        </mesh>
      </group>
    </group>
  );
}

/** Hanging banner in an agent's colour; the cloth ripples on the CPU (a few hundred vertices). */
function Banner({ angle, color }: { angle: number; color: string }) {
  const geo = useRef<THREE.PlaneGeometry>(null);
  const base = useRef<Float32Array | null>(null);
  useFrame(({ clock }) => {
    const g = geo.current;
    if (!g) return;
    const pos = g.attributes.position as THREE.BufferAttribute;
    if (!base.current) base.current = new Float32Array(pos.array as Float32Array);
    const t = clock.elapsedTime;
    for (let i = 0; i < pos.count; i++) {
      const x = base.current[i * 3], y = base.current[i * 3 + 1];
      const hang = (1.8 - y) / 3.6;
      pos.setZ(i, Math.sin(y * 2.2 + t * 1.4 + x) * 0.09 * hang + Math.sin(x * 3 + t * 0.9) * 0.03 * hang);
    }
    pos.needsUpdate = true;
    g.computeVertexNormals();
  });
  const R = 25.5;
  return (
    <group position={[Math.cos(angle) * R, 9.5, Math.sin(angle) * R]} rotation={[0, -angle - Math.PI / 2, 0]} scale={1.8}>
      <mesh rotation={[0, 0, Math.PI / 2]} position={[0, 1.85, 0.05]}>
        <cylinderGeometry args={[0.05, 0.05, 1.8, 10]} />
        <meshStandardMaterial color={BRASS} metalness={1} roughness={0.3} />
      </mesh>
      <mesh castShadow>
        <planeGeometry ref={geo} args={[1.5, 3.6, 12, 24]} />
        <meshPhysicalMaterial color={color} side={THREE.DoubleSide} roughness={0.85} sheen={1} sheenColor="#ffffff" sheenRoughness={0.5} emissive={color} emissiveIntensity={0.12} />
      </mesh>
      <mesh position={[0, -0.05, 0.05]} rotation={[0, 0, Math.PI / 4]}>
        <boxGeometry args={[0.45, 0.45, 0.02]} />
        <meshStandardMaterial color={BRASS} metalness={1} roughness={0.3} />
      </mesh>
    </group>
  );
}

/** Software renderers (SwiftShader, llvmpipe) cannot run the planar reflection, so they get a plain floor. */
function useIsSoftwareGL() {
  const gl = useThree((s) => s.gl);
  return useMemo(() => {
    try {
      const ctx = gl.getContext();
      const ext = ctx.getExtension("WEBGL_debug_renderer_info");
      const name = ext ? String(ctx.getParameter(ext.UNMASKED_RENDERER_WEBGL)) : "";
      return /swiftshader|llvmpipe|software/i.test(name);
    } catch {
      return false;
    }
  }, [gl]);
}

function Floor() {
  const software = useIsSoftwareGL();
  const stone = useMemo(() => noiseTexture({ freq: 10, octaves: 6, seed: 11, repeat: 3, contrast: 1.7 }), []);
  const tiles = useMemo(() => {
    const c = document.createElement("canvas");
    c.width = c.height = 512;
    const g = c.getContext("2d")!;
    g.fillStyle = "#000";
    g.fillRect(0, 0, 512, 512);
    g.strokeStyle = "#fff";
    g.lineWidth = 6;
    for (let i = 0; i <= 4; i++) {
      g.beginPath(); g.moveTo(i * 128, 0); g.lineTo(i * 128, 512); g.stroke();
      g.beginPath(); g.moveTo(0, i * 128); g.lineTo(512, i * 128); g.stroke();
    }
    const t = new THREE.CanvasTexture(c);
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.repeat.set(7, 7);
    return t;
  }, []);
  return (
    <>
      <mesh rotation={[-Math.PI / 2, 0, 0]} receiveShadow>
        <circleGeometry args={[26, 96]} />
        {software ? (
          <meshStandardMaterial color="#17130d" metalness={0.5} roughness={0.55} bumpMap={stone} bumpScale={2} />
        ) : (
          <MeshReflectorMaterial
            color="#17130d"
            metalness={0.55}
            roughness={0.85}
            bumpMap={stone}
            bumpScale={2}
            blur={[260, 80]}
            resolution={768}
            mixBlur={1.4}
            mixStrength={1.1}
            mirror={0.6}
            depthScale={1.1}
            minDepthThreshold={0.4}
            maxDepthThreshold={1.5}
          />
        )}
      </mesh>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.006, 0]}>
        <circleGeometry args={[26, 96]} />
        <meshBasicMaterial map={tiles} transparent opacity={0.12} blending={THREE.AdditiveBlending} depthWrite={false} color="#b98a4e" />
      </mesh>
      {[7.4, 9.6, 12.2, 16, 21].map((r, i) => (
        <mesh key={r} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.012, 0]}>
          <ringGeometry args={[r, r + (i === 1 ? 0.09 : 0.05), 160]} />
          <meshBasicMaterial color={BRASS} transparent opacity={0.5} />
        </mesh>
      ))}
    </>
  );
}

function Hall({ seats }: { seats: HudSeat[] }) {
  const stone = useMemo(() => noiseTexture({ freq: 6, octaves: 6, seed: 5, repeat: 2, contrast: 1.8 }), []);
  const columnAngles = useMemo(() => Array.from({ length: 8 }, (_, i) => (i / 8) * Math.PI * 2 + Math.PI / 8), []);
  const windowAngles = useMemo(() => [0, 60, 120, 180, 240, 300].map((d) => (d * Math.PI) / 180), []);
  const bannerAngles = useMemo(() => seats.map((_, i) => ((360 / seats.length) * i - 90) * (Math.PI / 180)), [seats]);
  return (
    <group>
      <Floor />
      <Wall stone={stone} />
      {columnAngles.map((a, i) => (
        <Column key={a} angle={a} lit={i % 2 === 0} stone={stone} />
      ))}
      {windowAngles.map((a) => (
        <ArchWindow key={a} angle={a} />
      ))}
      {bannerAngles.map((a, i) => (
        <Banner key={a} angle={a} color={seats[i].color} />
      ))}
      <Sparkles count={320} scale={[40, 12, 40]} position={[0, 5, 0]} size={1.8} speed={0.12} color="#e8c48a" opacity={0.55} />
    </group>
  );
}

function Gem({ item, position, selected, onSelect }: { item: HudItem; position: [number, number, number]; selected: boolean; onSelect: (id: string) => void }) {
  const ref = useRef<THREE.Mesh>(null);
  const color = statusStyle(item.audit_status).dot;
  const phase = useMemo(() => Math.random() * 6, []);
  useFrame(({ clock }) => {
    const m = ref.current;
    if (!m) return;
    m.position.y = position[1] + Math.sin(clock.elapsedTime * 1.4 + phase) * 0.07;
    m.rotation.y = clock.elapsedTime * 0.8 + phase;
    m.scale.setScalar(THREE.MathUtils.lerp(m.scale.x, selected ? 1.6 : 1, 0.15));
  });
  return (
    <mesh
      ref={ref}
      position={position}
      castShadow
      onClick={(e) => {
        e.stopPropagation();
        onSelect(item.id);
      }}
      onPointerOver={() => {
        document.body.dataset.sceneHot = "1";
        document.body.classList.add("cursor-hot");
      }}
      onPointerOut={() => {
        delete document.body.dataset.sceneHot;
        document.body.classList.remove("cursor-hot");
      }}
    >
      <octahedronGeometry args={[0.3, 0]} />
      <meshPhysicalMaterial
        color={color}
        emissive={color}
        emissiveIntensity={selected ? 2.4 : 1.2}
        metalness={0.2}
        roughness={0.1}
        clearcoat={1}
        transparent={item.is_test}
        opacity={item.is_test ? 0.5 : 1}
      />
    </mesh>
  );
}

function Nameplate({ name, count }: { name: string; count: number }) {
  const tex = useMemo(() => {
    const c = document.createElement("canvas");
    c.width = 512;
    c.height = 128;
    const g = c.getContext("2d")!;
    g.fillStyle = "rgba(8,6,4,0.82)";
    g.fillRect(0, 0, 512, 128);
    g.strokeStyle = "rgba(185,138,78,0.85)";
    g.lineWidth = 4;
    g.strokeRect(6, 6, 500, 116);
    g.textBaseline = "middle";
    (g as CanvasRenderingContext2D & { letterSpacing: string }).letterSpacing = "6px";
    g.font = "600 46px Cinzel, Georgia, serif";
    const w1 = g.measureText(name).width;
    g.font = "700 46px Cinzel, Georgia, serif";
    const w2 = g.measureText(String(count)).width;
    const x0 = (512 - (w1 + 28 + w2)) / 2;
    g.font = "600 46px Cinzel, Georgia, serif";
    g.fillStyle = "#e3bb86";
    g.fillText(name, x0, 66);
    g.font = "700 46px Cinzel, Georgia, serif";
    g.fillStyle = "#5ee6ff";
    g.fillText(String(count), x0 + w1 + 28, 66);
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    return t;
  }, [name, count]);
  useEffect(() => () => tex.dispose(), [tex]);
  return (
    <sprite scale={[1.7, 0.425, 1]}>
      <spriteMaterial map={tex} transparent toneMapped={false} depthWrite={false} />
    </sprite>
  );
}

function Seat({ seat, angle, items, total, activeId, onSelect }: {
  seat: HudSeat; angle: number; items: HudItem[]; total: number; activeId: string | null; onSelect: (id: string) => void;
}) {
  const dir = new THREE.Vector3(Math.cos(angle), 0, Math.sin(angle));
  const seatPos = dir.clone().multiplyScalar(TABLE_R + 1.55);
  const { id, name, color: glow } = seat, Comp = CHARACTERS[id];
  const hover = useRef<THREE.Group>(null);
  const hovered = useRef(false);
  useFrame(() => {
    if (hover.current) hover.current.scale.setScalar(THREE.MathUtils.lerp(hover.current.scale.x, hovered.current ? 1.5 : 1.35, 0.15));
  });
  const stone = { color: "#2a231a", roughness: 0.75, metalness: 0.2 } as const;
  return (
    <group>
      <group position={seatPos.toArray()} rotation={[0, -angle + Math.PI / 2, 0]}>
        <mesh position={[0, 0.5, 0]} castShadow receiveShadow>
          <boxGeometry args={[1.5, 1.0, 1.3]} />
          <meshStandardMaterial {...stone} />
        </mesh>
        <mesh position={[0, 2.0, 0.62]} castShadow>
          <boxGeometry args={[1.5, 2.4, 0.28]} />
          <meshStandardMaterial {...stone} />
        </mesh>
        <mesh position={[0, 3.35, 0.62]} rotation={[0, 0, Math.PI / 4]} castShadow>
          <boxGeometry args={[0.7, 0.7, 0.3]} />
          <meshPhysicalMaterial color={BRASS} metalness={1} roughness={0.22} envMapIntensity={1.4} />
        </mesh>
        {[-0.73, 0.73].map((x) => (
          <mesh key={x} position={[x, 1.3, 0.1]} castShadow>
            <boxGeometry args={[0.16, 0.55, 1.2]} />
            <meshStandardMaterial {...stone} />
          </mesh>
        ))}
        <mesh position={[0, 0.98, 0]}>
          <boxGeometry args={[1.55, 0.05, 1.35]} />
          <meshPhysicalMaterial color={BRASS} metalness={1} roughness={0.3} />
        </mesh>
        <group
          ref={hover}
          position={[0, 1.0, -0.05]}
          rotation={[0, Math.PI, 0]}
          scale={1.35}
          onClick={(e) => {
            e.stopPropagation();
            if (items[0]) onSelect(items[0].id);
          }}
          onPointerOver={() => {
            hovered.current = true;
            document.body.dataset.sceneHot = "1";
            document.body.classList.add("cursor-hot");
          }}
          onPointerOut={() => {
            hovered.current = false;
            delete document.body.dataset.sceneHot;
            document.body.classList.remove("cursor-hot");
          }}
        >
          {Comp ? <Comp /> : seat.look && seat.look.url !== BLANK.url ? <Figure url={seat.look.url} /> : <Guest color={glow} />}
        </group>
        <pointLight position={[0, 2.2, -0.8]} color={glow} intensity={7} distance={5} decay={2} />
        <group position={[0, 4.6, 0.55]}>
          <Nameplate name={name} count={total} />
        </group>
      </group>
      {items.map((item, i) => {
        const r = TABLE_R - 0.75 - i * 0.6;
        return <Gem key={item.id} item={item} selected={item.id === activeId} onSelect={onSelect} position={[dir.x * r, TABLE_TOP + 0.55, dir.z * r]} />;
      })}
    </group>
  );
}

export default function RoundTableScene({ agents, items, activeId, onSelect }: { agents: AgentInfo[]; items: HudItem[]; activeId: string | null; onSelect: (id: string) => void }) {
  const [visible, setVisible] = useState(true);

  // Pause rendering while the tab is hidden (this effect only toggles a flag).
  useEffect(() => {
    const onVis = () => setVisible(!document.hidden);
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
  }, []);

  const chairs = useMemo(() => seatsOf(agents), [agents]);
  const seats = useMemo(
    () =>
      chairs.map((seat, i) => {
        const mine = items.filter((it) => seatFor(chairs, it.source_agent) === seat.id);
        return { seat, angle: (i / chairs.length) * Math.PI * 2 - Math.PI / 2, total: mine.length, shown: mine.slice(0, NODES_PER_SEAT) };
      }),
    [items, chairs]
  );

  return (
    <div className="absolute inset-0">
      <Canvas
        shadows="soft"
        frameloop={visible ? "always" : "never"}
        dpr={[1, 2]}
        camera={{ position: [7.8, 8.5, 13.4], fov: 38, near: 0.1, far: 120 }}
        gl={{ antialias: false, powerPreference: "high-performance" }}
        onCreated={({ gl }) => {
          gl.toneMapping = THREE.ACESFilmicToneMapping;
          gl.toneMappingExposure = 0.95;
        }}
      >
        <color attach="background" args={["#050403"]} />
        <fog attach="fog" args={["#050403", 26, 62]} />
        <Lighting />
        <ambientLight intensity={0.1} color="#8a7a66" />
        <spotLight
          position={[0, 14, 0]}
          angle={0.75}
          penumbra={1}
          intensity={420}
          distance={30}
          decay={2}
          color="#ffcf9a"
          castShadow
          shadow-mapSize={[2048, 2048]}
          shadow-bias={-0.0004}
          shadow-radius={6}
        />
        <Hall seats={chairs} />
        <Table />
        <Orb />
        {seats.map((s) => (
          <Seat key={s.seat.id} seat={s.seat} angle={s.angle} items={s.shown} total={s.total} activeId={activeId} onSelect={onSelect} />
        ))}
        <OrbitControls
          enablePan={false}
          enableDamping
          dampingFactor={0.06}
          autoRotate
          autoRotateSpeed={0.3}
          minDistance={8}
          maxDistance={19}
          minPolarAngle={Math.PI / 4.5}
          maxPolarAngle={Math.PI / 2.15}
          target={[0, 1.8, 0]}
        />
        <EffectComposer multisampling={0}>
          <Bloom intensity={0.85} luminanceThreshold={0.85} luminanceSmoothing={0.2} mipmapBlur />
          <ChromaticAberration offset={new THREE.Vector2(0.0005, 0.0006)} radialModulation={false} modulationOffset={0} />
          <Noise opacity={0.035} />
          <Vignette eskil={false} offset={0.15} darkness={0.9} />
          <SMAA />
        </EffectComposer>
      </Canvas>
    </div>
  );
}
