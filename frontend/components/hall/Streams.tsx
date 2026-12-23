"use client";

import { useThree } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { useFrame } from "./frame";
import Shader from "./Shader";
import { placesOf } from "./HallCharacters";
import type { AgentInfo } from "../agents";
import type { Live } from "./live";
import { RING_FRAG, RING_VERT, STREAM_FRAG, STREAM_VERT } from "./shaders";
import { HALL, LEDGER, ORB } from "./view";

const COUNT = 420, RINGS = [1.12, 1.2, 1.29];

/** Merlin at work: rings turn around the orb, data climbs from the table, and light flows in from whoever wrote the entry. */
export default function Streams({ agents, live, still }: { agents: AgentInfo[] | null; live: React.RefObject<Live>; still: boolean }) {
  const gl = useThree((s) => s.gl);
  const places = useMemo(() => placesOf(agents ?? []), [agents]);
  const warm = useRef(0);
  const rings = useRef<(THREE.Mesh | null)[]>([]);
  const uniforms = useMemo(() => ({ uTime: { value: 0 }, uBusy: { value: 0 }, uWork: { value: 0 }, uPx: { value: 1000 }, uFrom: { value: new THREE.Vector3() }, uOrb: { value: ORB.clone() }, uTop: { value: HALL.tableTop }, uR: { value: HALL.orbRadius } }), []);
  // Kept, as <Shader> makes a new material for a new uniforms object: made in place, all three were rebuilt with every redraw of the hall.
  const turning = useMemo(() => RINGS.map((r, i) => ({ uTime: uniforms.uTime, uBusy: uniforms.uBusy, uMid: { value: HALL.orbRadius * r }, uHalf: { value: HALL.orbRadius * 0.03 }, uSeed: { value: i } })), [uniforms]);
  const seeds = useMemo(() => {
    const g = new THREE.BufferGeometry(), a = new Float32Array(COUNT * 4), rnd = (i: number, k: number) => { const s = Math.sin(i * 127.1 + k * 311.7) * 43758.5453; return s - Math.floor(s); };
    for (let i = 0; i < COUNT; i++) a.set([rnd(i, 1), rnd(i, 2), rnd(i, 3), i < COUNT * 0.55 ? 0 : 1], i * 4);
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(COUNT * 3), 3));
    g.setAttribute("aSeed", new THREE.BufferAttribute(a, 4));
    return g;
  }, []);

  useFrame((s, dt) => {
    const L = live.current, u = uniforms, k = still ? 1 : 1 - Math.exp(-Math.min(dt, 0.05) * 2.4);
    u.uBusy.value += ((L.busy ? 1 : L.fetching ? 0.7 : 0) - u.uBusy.value) * k;
    u.uWork.value += ((L.worker ? 1 : 0) - u.uWork.value) * k;
    if (!still) u.uTime.value = s.clock.elapsedTime;
    u.uPx.value = gl.domElement.height;
    const from = L.worker && places.find((p) => p.who.id === L.worker);
    if (from) {
      const a = THREE.MathUtils.degToRad(from.degrees), r = from.radius - 0.1;
      u.uFrom.value.set(r * Math.sin(a), 1.75, -HALL.tableDistance - r * Math.cos(a));
    }
    else if (L.worker) u.uFrom.value.set(LEDGER.x, LEDGER.y + 0.2, LEDGER.z);
    warm.current++;
    const t = u.uTime.value, open = 0.9 + 0.1 * u.uBusy.value;
    rings.current.forEach((m, i) => {
      if (!m) return;
      m.visible = u.uBusy.value > 0.01 || warm.current < 4; // drawn dark for the first frames, so it is ready when it is needed
      m.scale.setScalar(open);
      m.rotation.set(1.25 + i * 0.75 + Math.sin(t * (0.5 + i * 0.13)) * 0.35, t * (0.55 - i * 0.42), i * 0.6);
    });
  });

  return (
    <>
      <points geometry={seeds} frustumCulled={false} renderOrder={7}>
        <Shader vertexShader={STREAM_VERT} fragmentShader={STREAM_FRAG} uniforms={uniforms} transparent blending={THREE.AdditiveBlending} depthWrite={false} />
      </points>
      <group position={ORB}>
        {RINGS.map((r, i) => (
          <mesh key={r} ref={(m) => { rings.current[i] = m; }} visible={false} renderOrder={7}>
            <ringGeometry args={[HALL.orbRadius * (r - 0.03), HALL.orbRadius * (r + 0.03), 160, 1]} />
            <Shader vertexShader={RING_VERT} fragmentShader={RING_FRAG} uniforms={turning[i]} transparent blending={THREE.AdditiveBlending} depthWrite={false} side={THREE.DoubleSide} />
          </mesh>
        ))}
      </group>
    </>
  );
}
