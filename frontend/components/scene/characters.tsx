"use client";

import { useFrame, useLoader } from "@react-three/fiber";
import { Suspense, useMemo, useRef } from "react";
import * as THREE from "three";
import { DRACOLoader } from "three/examples/jsm/loaders/DRACOLoader.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

// Who sits at the Round Table: the viewer's crown, the owner's own models, and a blank figure for everyone else. All face +Z, about 1.6 units tall,
// standing on y = 0. Motion happens in useFrame on refs.

function Gloss({ color, emissive, emissiveIntensity = 0, metalness = 0.1, roughness = 0.32, clearcoat = 1 }: {
  color: string; emissive?: string; emissiveIntensity?: number; metalness?: number; roughness?: number; clearcoat?: number;
}) {
  return (
    <meshPhysicalMaterial
      color={color}
      emissive={emissive ?? "#000000"}
      emissiveIntensity={emissiveIntensity}
      metalness={metalness}
      roughness={roughness}
      clearcoat={clearcoat}
      clearcoatRoughness={0.12}
      envMapIntensity={1.2}
    />
  );
}

/** User: a gold crown with jewels. */
export function Crown() {
  const g = useRef<THREE.Group>(null);
  useFrame(({ clock }) => {
    if (g.current) g.current.position.y = 0.95 + Math.sin(clock.elapsedTime * 1.2) * 0.06;
  });
  const gold = { color: "#d9a441", metalness: 1, roughness: 0.18 };
  return (
    <group ref={g} position={[0, 0.95, 0]}>
      <mesh castShadow>
        <cylinderGeometry args={[0.62, 0.55, 0.4, 40, 1, true]} />
        <meshStandardMaterial {...gold} side={THREE.DoubleSide} envMapIntensity={1.6} />
      </mesh>
      <mesh position={[0, -0.2, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[0.585, 0.045, 14, 64]} />
        <meshStandardMaterial {...gold} envMapIntensity={1.6} />
      </mesh>
      {Array.from({ length: 5 }, (_, i) => {
        const a = (i / 5) * Math.PI * 2;
        return (
          <group key={i} position={[Math.cos(a) * 0.6, 0.2, Math.sin(a) * 0.6]}>
            <mesh position={[0, 0.2, 0]} castShadow>
              <coneGeometry args={[0.13, 0.42, 4]} />
              <meshStandardMaterial {...gold} envMapIntensity={1.6} />
            </mesh>
            <mesh position={[0, 0.44, 0]}>
              <sphereGeometry args={[0.065, 18, 14]} />
              <meshStandardMaterial color={["#5ee6ff", "#f43f5e", "#10b981", "#5ee6ff", "#f59e0b"][i]} emissive={["#5ee6ff", "#f43f5e", "#10b981", "#5ee6ff", "#f59e0b"][i]} emissiveIntensity={1.4} />
            </mesh>
          </group>
        );
      })}
      <mesh position={[0, -0.05, 0.6]}>
        <octahedronGeometry args={[0.09, 0]} />
        <meshStandardMaterial color="#5ee6ff" emissive="#5ee6ff" emissiveIntensity={1.8} />
      </mesh>
    </group>
  );
}

/** Anyone without a character of their own: a hooded figure in their color. */
export function Guest({ color }: { color: string }) {
  const g = useRef<THREE.Group>(null);
  useFrame(({ clock }) => {
    if (g.current) g.current.rotation.y = Math.sin(clock.elapsedTime * 0.5) * 0.15;
  });
  return (
    <group ref={g}>
      <mesh position={[0, 0.5, 0]} castShadow>
        <coneGeometry args={[0.55, 1.15, 40]} />
        <Gloss color={color} roughness={0.7} clearcoat={0.1} />
      </mesh>
      <mesh position={[0, 1.18, 0]} castShadow>
        <sphereGeometry args={[0.34, 36, 28]} />
        <Gloss color={color} roughness={0.7} clearcoat={0.1} />
      </mesh>
      <mesh position={[0, 1.16, 0.12]}>
        <sphereGeometry args={[0.26, 32, 24]} />
        <meshStandardMaterial color="#050506" roughness={1} />
      </mesh>
      {[-0.08, 0.08].map((x) => (
        <mesh key={x} position={[x, 1.19, 0.365]}>
          <sphereGeometry args={[0.03, 14, 10]} />
          <meshStandardMaterial color={color} emissive={color} emissiveIntensity={2.2} />
        </mesh>
      ))}
    </group>
  );
}

const draco = new DRACOLoader().setDecoderPath("/draco/");
function Loaded({ url }: { url: string }) {
  const gltf = useLoader(GLTFLoader, url, (l) => l.setDRACOLoader(draco));
  const copy = useMemo(() => gltf.scene.clone(true), [gltf]);
  return <primitive object={copy} position={[0, -0.42, 0]} scale={0.95} />;
}
/** A member as they look in the hall, from public/models/mine. */
export const Figure = ({ url }: { url: string }) => <Suspense fallback={null}><Loaded url={url} /></Suspense>;

/** Built by hand. The colors of their seats come from agents.json. */
export const CHARACTERS: Record<string, () => React.JSX.Element> = {
  USER: Crown,
};
