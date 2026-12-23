"use client";

import { useThree } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import * as THREE from "three";
import { useFrame } from "./frame";
import Shader from "./Shader";
import { bend, WORK } from "./Sparks";
import { STAGE } from "./stage";
import type { Live } from "./live";
import { RING_FRAG, RING_VERT, STREAM_FRAG, STREAM_VERT } from "./shaders";
import { HALL, LEDGER, ORB } from "./view";

const CLIMB = 200, EACH = 40, MOST = 10, COUNT = CLIMB + EACH * MOST, RINGS = [1.12, 1.2, 1.29];
/** The colour as light: as bright for one as for another, whatever the shade they wear. */
const asLight = (c: THREE.Color, h: string) => { c.set(h); const most = Math.max(c.r, c.g, c.b, 1e-3), dim = 0.3 / (0.2126 * c.r / most + 0.7152 * c.g / most + 0.0722 * c.b / most + 0.05); return c.multiplyScalar(Math.min(1.5, Math.max(0.6, dim * 1.6)) / most); };

/** Merlin at work: rings turn around the orb, a little data climbs from the table, and a thin stream of light rises from the hands of everyone at work, each in their own colour. */
export default function Streams({ live, still }: { live: React.RefObject<Live>; still: boolean }) {
  const gl = useThree((s) => s.gl);
  const warm = useRef(0), slots = useRef(new Map<string, number>());
  const rings = useRef<(THREE.Mesh | null)[]>([]);
  const uniforms = useMemo(() => ({ uTime: { value: 0 }, uBusy: { value: 0 }, uPx: { value: 1000 }, uOrb: { value: ORB.clone() }, uTop: { value: HALL.tableTop }, uR: { value: HALL.orbRadius },
    uFrom: { value: Array.from({ length: MOST }, () => new THREE.Vector3()) }, uBend: { value: Array.from({ length: MOST }, () => new THREE.Vector3()) }, uHue: { value: Array.from({ length: MOST }, () => new THREE.Color()) }, uOn: { value: new Array<number>(MOST).fill(0) } }), []);
  // Kept, as <Shader> makes a new material for a new uniforms object: made in place, all three were rebuilt with every redraw of the hall.
  const turning = useMemo(() => RINGS.map((r, i) => ({ uTime: uniforms.uTime, uBusy: uniforms.uBusy, uMid: { value: HALL.orbRadius * r }, uHalf: { value: HALL.orbRadius * 0.03 }, uSeed: { value: i } })), [uniforms]);
  const seeds = useMemo(() => {
    const g = new THREE.BufferGeometry(), a = new Float32Array(COUNT * 4), rnd = (i: number, k: number) => { const s = Math.sin(i * 127.1 + k * 311.7) * 43758.5453; return s - Math.floor(s); };
    for (let i = 0; i < COUNT; i++) { const n = i - CLIMB, who = Math.floor(n / EACH); a.set([n < 0 ? rnd(i, 1) : ((n % EACH) + 0.6 * rnd(i, 1)) / EACH, rnd(i, 2), rnd(i, 3), n < 0 ? -1 : who], i * 4); } // evenly spaced along each stream, so every one of them flows alike
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(COUNT * 3), 3));
    g.setAttribute("aSeed", new THREE.BufferAttribute(a, 4));
    return g;
  }, []);

  useFrame((s, dt) => {
    const L = live.current, u = uniforms, k = still ? 1 : 1 - Math.exp(-Math.min(dt, 0.05) * 2.4), clear = 1 - STAGE.reading;
    u.uBusy.value += ((L.busy ? 1 : L.fetching ? 0.7 : 0) * clear - u.uBusy.value) * k;
    if (!still) u.uTime.value = s.clock.elapsedTime;
    u.uPx.value = gl.domElement.height;
    for (const [id, w] of WORK) {
      let n = slots.current.get(id); if (n === undefined) { if (slots.current.size >= MOST - 1) continue; slots.current.set(id, (n = slots.current.size)); }
      flow(n, w.at, w.hue, L.busy && w.on > 0.5, dt);
    }
    flow(MOST - 1, LEDGER, "#c9d1d9", L.busy && !!L.worker && !WORK.has(L.worker), dt); // an entry from the book on the table: its light rises from there
    warm.current++;
    const t = u.uTime.value, open = 0.9 + 0.1 * u.uBusy.value;
    rings.current.forEach((m, i) => {
      if (!m) return;
      m.visible = u.uBusy.value > 0.01 || warm.current < 4; // drawn dark for the first frames, so it is ready when it is needed
      m.scale.setScalar(open);
      m.rotation.set(1.25 + i * 0.75 + Math.sin(t * (0.5 + i * 0.13)) * 0.35, t * (0.55 - i * 0.42), i * 0.6);
    });
    /** Grows from the hands up to the orb as the work begins, and thins out when it ends. */
    function flow(n: number, at: THREE.Vector3, hue: string, on: boolean, dt: number) {
      const was = u.uOn.value[n]; u.uOn.value[n] = still ? +on : THREE.MathUtils.clamp(was + (on ? dt / 2.2 : -dt / 0.9), 0, 1);
      if (!on && !was) return;
      u.uFrom.value[n].copy(at); bend(at, u.uBend.value[n]); asLight(u.uHue.value[n], hue);
    }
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
