"use client";

import { Canvas, useFrame } from "@react-three/fiber";
import { OrbitControls, Sparkles } from "@react-three/drei";
import { Bloom, EffectComposer, Vignette } from "@react-three/postprocessing";
import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { statusStyle } from "../status";
import type { HudItem } from "../RoundTableHud";

// Read-only scene: it renders the items it is given and reports clicks. It never fetches or audits,
// and animation runs in useFrame on refs, so React does not re-render per frame.

const SEATS = ["CLAUDE", "CHATGPT", "CODEX", "GITHUB", "INBOX", "USER"] as const;
const TABLE_R = 4.2;
const BRASS = "#b98a4e";
const ROSE = "#c98f6b";
const ORB_CYAN = "#5ee6ff";
const NODES_PER_SEAT = 4;

function seatFor(agent: string): (typeof SEATS)[number] {
  return (SEATS as readonly string[]).includes(agent) ? (agent as (typeof SEATS)[number]) : "USER";
}

/** Seat nameplate: text drawn once onto a canvas texture and shown as a sprite (no DOM, no extra React roots). */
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
    g.font = "600 46px Cinzel, Georgia, serif";
    (g as CanvasRenderingContext2D & { letterSpacing: string }).letterSpacing = "6px";
    g.fillStyle = "#e3bb86";
    const label = name;
    const w1 = g.measureText(label).width;
    g.font = "700 46px Cinzel, Georgia, serif";
    const w2 = g.measureText(String(count)).width;
    const x0 = (512 - (w1 + 28 + w2)) / 2;
    g.font = "600 46px Cinzel, Georgia, serif";
    g.fillText(label, x0, 66);
    g.font = "700 46px Cinzel, Georgia, serif";
    g.fillStyle = "#5ee6ff";
    g.fillText(String(count), x0 + w1 + 28, 66);
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    return t;
  }, [name, count]);
  useEffect(() => () => tex.dispose(), [tex]);
  return (
    <sprite scale={[2.4, 0.6, 1]}>
      <spriteMaterial map={tex} transparent toneMapped={false} depthWrite={false} />
    </sprite>
  );
}

/** Hex-tile table top, echoing a watch dial: instanced prisms with varied height and a brass/charcoal mix. */
function HexTop() {
  const ref = useRef<THREE.InstancedMesh>(null);
  const cells = useMemo(() => {
    const size = 0.34; // hex circumradius
    const out: { x: number; z: number; h: number; c: THREE.Color }[] = [];
    const w = Math.sqrt(3) * size;
    const palette = ["#17130f", "#1d1812", "#241d15", ROSE, BRASS].map((c) => new THREE.Color(c));
    let seed = 7;
    const rand = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
    for (let r = -14; r <= 14; r++) {
      for (let q = -14; q <= 14; q++) {
        const x = w * (q + r / 2);
        const z = 1.5 * size * r;
        const d = Math.hypot(x, z);
        if (d > TABLE_R - 0.25 || d < 1.15) continue;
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
    <instancedMesh ref={ref} args={[undefined, undefined, cells.out.length]} position={[0, 0.5, 0]}>
      <cylinderGeometry args={[cells.size * 0.94, cells.size * 0.94, 1, 6]} />
      <meshStandardMaterial metalness={0.35} roughness={0.5} />
    </instancedMesh>
  );
}

function Table() {
  return (
    <group>
      {/* base column and slab */}
      <mesh position={[0, 0.25, 0]}>
        <cylinderGeometry args={[TABLE_R, TABLE_R + 0.15, 0.5, 64]} />
        <meshStandardMaterial color="#14100c" metalness={0.5} roughness={0.55} />
      </mesh>
      {/* rose-gold rim */}
      <mesh position={[0, 0.52, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[TABLE_R - 0.05, 0.11, 24, 128]} />
        <meshStandardMaterial color={ROSE} metalness={0.7} roughness={0.35} emissive="#3a1f0e" emissiveIntensity={0.6} />
      </mesh>
      {/* inner brass ring around the orb well */}
      <mesh position={[0, 0.6, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[1.1, 0.05, 16, 96]} />
        <meshStandardMaterial color={BRASS} metalness={1} roughness={0.3} emissive={ORB_CYAN} emissiveIntensity={0.15} />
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
  void main(){
    float fres = pow(1.0 - max(dot(vN, vV), 0.0), 2.4);
    float flow = n(vP*3.0 + vec3(0.0, uTime*0.35, 0.0)) * 0.6 + n(vP*7.0 - uTime*0.5) * 0.4;
    float lines = smoothstep(0.46, 0.5, abs(fract(vP.y*6.0 + flow*1.5 - uTime*0.2) - 0.5)); // thin energy bands
    vec3 core = uColor * (0.55 + flow * 0.9);
    vec3 col = core + uColor * fres * 2.2 + vec3(0.8,1.0,1.0) * (1.0-lines) * 0.25;
    gl_FragColor = vec4(col, 1.0);
  }`;

function Orb() {
  const mat = useRef<THREE.ShaderMaterial>(null);
  const group = useRef<THREE.Group>(null);
  const ringA = useRef<THREE.Mesh>(null);
  const ringB = useRef<THREE.Mesh>(null);
  const ringC = useRef<THREE.Mesh>(null);
  const uniforms = useMemo(() => ({ uTime: { value: 0 }, uColor: { value: new THREE.Color(ORB_CYAN) } }), []);

  useFrame(({ clock }) => {
    const t = clock.elapsedTime;
    uniforms.uTime.value = t;
    if (group.current) group.current.position.y = 2.15 + Math.sin(t * 0.9) * 0.12;
    if (ringA.current) ringA.current.rotation.set(Math.PI / 2 + Math.sin(t * 0.3) * 0.4, t * 0.5, 0);
    if (ringB.current) ringB.current.rotation.set(t * 0.35, 0.6, Math.PI / 3);
    if (ringC.current) ringC.current.rotation.set(-t * 0.25, t * 0.2, Math.PI / 5);
  });

  return (
    <group ref={group} position={[0, 2.15, 0]}>
      <mesh>
        <sphereGeometry args={[0.62, 64, 64]} />
        <shaderMaterial ref={mat} uniforms={uniforms} vertexShader={ORB_VERT} fragmentShader={ORB_FRAG} toneMapped={false} />
      </mesh>
      {[
        { ref: ringA, r: 0.95, w: 0.018 },
        { ref: ringB, r: 1.15, w: 0.012 },
        { ref: ringC, r: 1.35, w: 0.01 },
      ].map(({ ref, r, w }, i) => (
        <mesh key={i} ref={ref}>
          <torusGeometry args={[r, w, 12, 160]} />
          <meshBasicMaterial color={i === 0 ? BRASS : ORB_CYAN} toneMapped={false} />
        </mesh>
      ))}
      <pointLight color={ORB_CYAN} intensity={26} distance={14} decay={1.6} />
      <Sparkles count={60} scale={[3.2, 3.2, 3.2]} size={2.2} speed={0.35} color={ORB_CYAN} />
    </group>
  );
}

function Column({ angle }: { angle: number }) {
  const R = 11;
  return (
    <group position={[Math.cos(angle) * R, 0, Math.sin(angle) * R]}>
      <mesh position={[0, 3.2, 0]}>
        <cylinderGeometry args={[0.62, 0.72, 6.4, 20]} />
        <meshStandardMaterial color="#1b1712" roughness={0.9} metalness={0.1} />
      </mesh>
      <mesh position={[0, 0.2, 0]}>
        <boxGeometry args={[1.8, 0.4, 1.8]} />
        <meshStandardMaterial color="#14110d" roughness={0.9} />
      </mesh>
      <mesh position={[0, 6.5, 0]}>
        <boxGeometry args={[1.9, 0.45, 1.9]} />
        <meshStandardMaterial color="#14110d" roughness={0.9} />
      </mesh>
      <Torch />
    </group>
  );
}

function Torch() {
  const light = useRef<THREE.PointLight>(null);
  const flame = useRef<THREE.Mesh>(null);
  const phase = useMemo(() => Math.random() * 10, []);
  useFrame(({ clock }) => {
    const t = clock.elapsedTime + phase;
    const f = 0.8 + Math.sin(t * 9) * 0.1 + Math.sin(t * 23) * 0.07;
    if (light.current) light.current.intensity = 7 * f;
    if (flame.current) flame.current.scale.set(1, 0.9 + f * 0.5, 1);
  });
  return (
    <group position={[-0.95, 3.1, 0]}>
      <mesh>
        <cylinderGeometry args={[0.05, 0.08, 0.5, 8]} />
        <meshStandardMaterial color={BRASS} metalness={1} roughness={0.4} />
      </mesh>
      <mesh ref={flame} position={[0, 0.38, 0]}>
        <coneGeometry args={[0.12, 0.36, 10]} />
        <meshBasicMaterial color="#ffb25a" toneMapped={false} />
      </mesh>
      <pointLight ref={light} position={[0, 0.5, 0]} color="#ff9a4a" intensity={7} distance={9} decay={1.8} />
    </group>
  );
}

function Gem({
  item,
  position,
  selected,
  onSelect,
}: {
  item: HudItem;
  position: [number, number, number];
  selected: boolean;
  onSelect: (id: string) => void;
}) {
  const ref = useRef<THREE.Mesh>(null);
  const color = statusStyle(item.audit_status).dot;
  const phase = useMemo(() => Math.random() * 6, []);
  useFrame(({ clock }) => {
    const m = ref.current;
    if (!m) return;
    m.position.y = position[1] + Math.sin(clock.elapsedTime * 1.4 + phase) * 0.06;
    m.rotation.y = clock.elapsedTime * 0.8 + phase;
    const target = selected ? 1.5 : 1;
    m.scale.setScalar(THREE.MathUtils.lerp(m.scale.x, target, 0.15));
  });
  return (
    <mesh
      ref={ref}
      position={position}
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
      <octahedronGeometry args={[0.27, 0]} />
      <meshStandardMaterial
        color={color}
        emissive={color}
        emissiveIntensity={selected ? 2.2 : 1.1}
        metalness={0.3}
        roughness={0.25}
        transparent={item.is_test}
        opacity={item.is_test ? 0.5 : 1}
      />
    </mesh>
  );
}

function Seat({
  name,
  angle,
  items,
  activeId,
  onSelect,
  total,
}: {
  name: string;
  angle: number;
  items: HudItem[];
  activeId: string | null;
  onSelect: (id: string) => void;
  total: number;
}) {
  const dir = new THREE.Vector3(Math.cos(angle), 0, Math.sin(angle));
  const seatPos = dir.clone().multiplyScalar(TABLE_R + 1.35);
  return (
    <group>
      {/* high-backed chair: seat block, tall back, brass cap */}
      <group position={seatPos.toArray()} rotation={[0, -angle + Math.PI / 2, 0]}>
        <mesh position={[0, 0.45, 0]}>
          <boxGeometry args={[1.1, 0.9, 1.0]} />
          <meshStandardMaterial color="#17130e" roughness={0.8} metalness={0.2} />
        </mesh>
        <mesh position={[0, 1.2, 0.5]}>
          <boxGeometry args={[1.1, 1.5, 0.22]} />
          <meshStandardMaterial color="#1c1710" roughness={0.75} metalness={0.25} />
        </mesh>
        <mesh position={[0, 2.2, 0.5]} rotation={[0, 0, Math.PI / 4]}>
          <boxGeometry args={[0.5, 0.5, 0.26]} />
          <meshStandardMaterial color={BRASS} metalness={1} roughness={0.3} />
        </mesh>
        <group position={[0, 2.95, 0.5]}>
          <Nameplate name={name} count={total} />
        </group>
      </group>
      {items.map((item, i) => {
        const r = TABLE_R - 0.9 - i * 0.62;
        return (
          <Gem
            key={item.id}
            item={item}
            selected={item.id === activeId}
            onSelect={onSelect}
            position={[dir.x * r, 1.05, dir.z * r]}
          />
        );
      })}
    </group>
  );
}

function Hall() {
  const angles = useMemo(() => Array.from({ length: 8 }, (_, i) => (i / 8) * Math.PI * 2 + Math.PI / 8), []);
  return (
    <group>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, 0]}>
        <circleGeometry args={[18, 96]} />
        <meshStandardMaterial color="#0e0c09" roughness={0.6} metalness={0.45} />
      </mesh>
      {/* floor rune rings */}
      {[7.2, 9.4].map((r, i) => (
        <mesh key={r} rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.012, 0]}>
          <ringGeometry args={[r, r + (i ? 0.05 : 0.09), 128]} />
          <meshBasicMaterial color={BRASS} transparent opacity={0.45} />
        </mesh>
      ))}
      {angles.map((a) => (
        <Column key={a} angle={a} />
      ))}
      <Sparkles count={120} scale={[22, 7, 22]} position={[0, 3.5, 0]} size={1.6} speed={0.15} color="#e8c48a" opacity={0.5} />
    </group>
  );
}

export default function RoundTableScene({
  items,
  activeId,
  onSelect,
}: {
  items: HudItem[];
  activeId: string | null;
  onSelect: (id: string) => void;
}) {
  const [visible, setVisible] = useState(true);
  const wrap = useRef<HTMLDivElement>(null);

  // Stop rendering while scrolled out of view or the tab is hidden (this effect only toggles a flag).
  useEffect(() => {
    const el = wrap.current;
    if (!el) return;
    const io = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting && !document.hidden), { threshold: 0.01 });
    io.observe(el);
    const onVis = () => setVisible(!document.hidden);
    document.addEventListener("visibilitychange", onVis);
    return () => {
      io.disconnect();
      document.removeEventListener("visibilitychange", onVis);
    };
  }, []);

  const seats = useMemo(
    () =>
      SEATS.map((name, i) => {
        const mine = items.filter((it) => seatFor(it.source_agent) === name);
        return { name, angle: (i / SEATS.length) * Math.PI * 2 - Math.PI / 2, total: mine.length, shown: mine.slice(0, NODES_PER_SEAT) };
      }),
    [items]
  );

  return (
    <div ref={wrap} className="absolute inset-0">
      <Canvas
        frameloop={visible ? "always" : "never"}
        dpr={[1, 2]}
        camera={{ position: [0, 10, 12.5], fov: 40 }}
        gl={{ antialias: true, powerPreference: "high-performance" }}
        onCreated={({ gl }) => {
          gl.toneMapping = THREE.ACESFilmicToneMapping;
          gl.toneMappingExposure = 1.05;
        }}
      >
        <color attach="background" args={["#050403"]} />
        <fog attach="fog" args={["#050403", 14, 30]} />
        <ambientLight intensity={0.35} color="#8a7a66" />
        <pointLight position={[0, 6.5, 0]} color="#ffcf9a" intensity={70} distance={22} decay={1.5} />
        <Hall />
        <Table />
        <Orb />
        {seats.map((s) => (
          <Seat key={s.name} name={s.name} angle={s.angle} items={s.shown} total={s.total} activeId={activeId} onSelect={onSelect} />
        ))}
        <OrbitControls
          enablePan={false}
          enableZoom={false}
          autoRotate
          autoRotateSpeed={0.35}
          minPolarAngle={Math.PI / 4.5}
          maxPolarAngle={Math.PI / 2.25}
          target={[0, 1.2, 0]}
        />
        <EffectComposer multisampling={0}>
          <Bloom intensity={1.1} luminanceThreshold={0.55} luminanceSmoothing={0.3} mipmapBlur />
          <Vignette eskil={false} offset={0.2} darkness={0.85} />
        </EffectComposer>
      </Canvas>
    </div>
  );
}
