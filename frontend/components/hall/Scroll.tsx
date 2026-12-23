"use client";

import { useFrame } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { LAMP } from "./Lights";
import type { Burn, Live } from "./live";
import Shader from "./Shader";
import { ASH_FRAG, ASH_VERT, DIM_FRAG, EDGE_FIRE_FRAG, EDGE_FIRE_VERT, PARCHMENT_FRAG, PARCHMENT_VERT } from "./shaders";
import { blaze, chime, whoosh } from "./sound";

/* An entry that is archived or deleted: its scroll comes off the shelf, opens in front of the viewer with the entry's own words on it, and burns from the lower edge up. Restored, it all runs the other way. */
const W = 0.34, P = 0.47, ROD = 0.0105, THICK = 0.0085, SHUT = 0.070, FLAKES = 190, PX = 768, PY = 1062; // the sheet's width and length, the rods, and how much each turn of paper adds
const FLY = 0.95, OPEN = 1.6, FIRE = 1.8, OUT = 3.7, GONE = 4.4, AWAY = 1.35; // seconds; and metres in front of the eye
const UP = new THREE.Vector3(0, 1, 0), span = (t: number, a: number, b: number) => THREE.MathUtils.clamp((t - a) / (b - a), 0, 1), soft = (x: number) => x * x * (3 - 2 * x);
const rnd = (n: number) => { const s = Math.sin(n * 127.1 + 9.2) * 43758.5453; return s - Math.floor(s); };

/** The words on an old sheet: fibres, stains, a worn edge, a ruled border and the entry in ink. */
function write(c: HTMLCanvasElement, b: Burn) {
  const g = c.getContext("2d")!, page = getComputedStyle(document.querySelector("main") ?? document.body), hand = page.getPropertyValue("--font-hand") || "cursive", book = page.getPropertyValue("--font-garamond") || "Georgia, serif", ink = "rgb(44 22 8 / 0.92)";
  g.globalAlpha = 1; g.fillStyle = "#dcc08d"; g.fillRect(0, 0, PX, PY);
  for (let i = 0; i < 60; i++) { const x = rnd(i) * PX, y = rnd(i + 60) * PY, r = 40 + rnd(i + 120) * 230, q = g.createRadialGradient(x, y, 0, x, y, r); q.addColorStop(0, rnd(i + 180) < 0.55 ? "rgb(122 78 34 / 0.12)" : "rgb(255 238 200 / 0.17)"); q.addColorStop(1, "rgb(0 0 0 / 0)"); g.fillStyle = q; g.fillRect(0, 0, PX, PY); }
  g.lineWidth = 1.2; for (let i = 0; i < 2400; i++) { const x = rnd(i * 3) * PX, y = rnd(i * 3 + 1) * PY, a = rnd(i * 3 + 2) * 6.3, l = 4 + rnd(i) * 22; g.strokeStyle = i % 3 ? "rgb(92 58 24 / 0.11)" : "rgb(255 246 220 / 0.16)"; g.beginPath(); g.moveTo(x, y); g.lineTo(x + Math.cos(a) * l, y + Math.sin(a) * l); g.stroke(); }
  for (let i = 1; i < 6; i++) { const y = (i / 6) * PY + rnd(i + 7) * 24; for (const [d, s] of [[0, "rgb(70 40 14 / 0.16)"], [3, "rgb(255 246 220 / 0.20)"]] as const) { g.strokeStyle = s; g.lineWidth = 3; g.beginPath(); g.moveTo(0, y + d); g.bezierCurveTo(PX * 0.3, y + d + 5, PX * 0.7, y + d - 5, PX, y + d); g.stroke(); } } // where it lay rolled
  for (const [w, a] of [[170, 0.05], [90, 0.09], [42, 0.14], [15, 0.30]]) { g.strokeStyle = `rgb(84 44 14 / ${a})`; g.lineWidth = w; g.strokeRect(0, 0, PX, PY); }
  g.strokeStyle = "rgb(110 28 18 / 0.62)"; g.lineWidth = 4; g.strokeRect(56, 92, PX - 112, PY - 184); g.lineWidth = 1.5; g.strokeRect(66, 102, PX - 132, PY - 204);
  for (const x of [61, PX - 61]) for (const y of [97, PY - 97]) { g.save(); g.translate(x, y); g.rotate(Math.PI / 4); g.fillStyle = "#dcc08d"; g.fillRect(-13, -13, 26, 26); g.fillStyle = "rgb(110 28 18 / 0.85)"; g.fillRect(-8, -8, 16, 16); g.restore(); }
  const lines = (text: string, font: string, wide: number, most: number) => { g.font = font; const out: string[] = []; let row = ""; for (const w of text.split(/\s+/)) { if (row && g.measureText(`${row} ${w}`).width > wide) { out.push(row); row = w; } else row = row ? `${row} ${w}` : w; } if (row) out.push(row); return out.length > most ? [...out.slice(0, most - 1), `${out[most - 1]}…`] : out; };
  g.fillStyle = ink; g.textAlign = "center"; let y = 190; for (const l of lines(b.title, `600 74px ${hand}`, PX - 200, 3)) { g.fillText(l, PX / 2, y); y += 78; }
  g.font = `italic 500 33px ${book}`; g.fillStyle = "rgb(96 48 20 / 0.95)"; g.fillText(b.by, PX / 2, y - 12); y += 16;
  g.strokeStyle = "rgb(110 28 18 / 0.7)"; g.lineWidth = 3; g.beginPath(); g.moveTo(PX * 0.30, y); g.bezierCurveTo(PX * 0.42, y - 14, PX * 0.58, y + 14, PX * 0.70, y); g.stroke(); y += 62;
  g.textAlign = "left"; g.fillStyle = ink; const room = PY - 140 - y, px = [56, 50, 44, 38].find((n) => lines(b.text, `500 ${n}px ${book}`, PX - 196, 99).length * n * 1.3 <= room) ?? 36; // as large as the sheet allows
  for (const l of lines(b.text, `500 ${px}px ${book}`, PX - 196, Math.max(1, Math.floor(room / (px * 1.3))))) { g.fillText(l, 98, y + px * 0.2); y += px * 1.3; }
}
/** A turned wooden rod with gilt ends, lying along x. */
function rod() {
  const half: [number, number, number][] = [[W / 2 + 0.002, ROD, 0], [W / 2 + 0.004, 0.0165, 1], [W / 2 + 0.010, 0.0172, 1], [W / 2 + 0.012, 0.0120, 1], [W / 2 + 0.016, 0.0105, 0], [W / 2 + 0.022, 0.0150, 0], [W / 2 + 0.030, 0.0182, 0], [W / 2 + 0.038, 0.0160, 0], [W / 2 + 0.044, 0.0098, 0], [W / 2 + 0.046, 0.0112, 1], [W / 2 + 0.051, 0.0100, 1], [W / 2 + 0.055, 0.0055, 1], [W / 2 + 0.0565, 0.0001, 1]];
  const all = [...half.map(([x, r, k]) => [-x, r, k]).reverse(), ...half], n = 22, g = new THREE.LatheGeometry(all.map(([x, r]) => new THREE.Vector2(r, x)), n), gilt = new Float32Array(g.getAttribute("position").count);
  for (let i = 0; i < gilt.length; i++) gilt[i] = all[i % all.length][2]; g.setAttribute("aGilt", new THREE.BufferAttribute(gilt, 1)); return g.rotateZ(-Math.PI / 2);
}
/** Paper wound on a rod: radius 1, so that it can be made thinner as it unwinds. */
const wound = () => { const g = new THREE.CylinderGeometry(1, 1, W, 36, 24).rotateZ(-Math.PI / 2); g.setAttribute("aGilt", new THREE.BufferAttribute(new Float32Array(g.getAttribute("position").count), 1)); return g; };
/** The wax: a poured edge, a pressed bowl, and an M standing in it. */
function wax() {
  const n = 44, rows = [[0, 0.0040], [0.0125, 0.0038], [0.0165, 0.0045], [0.0190, 0.0076], [0.0232, 0.0080], [0.0262, 0.0050], [0.0275, 0]], p: number[] = [], at: number[] = [];
  rows.forEach(([r, z], j) => { for (let i = 0; i < n; i++) { const a = (i / n) * Math.PI * 2, w = j > 3 ? 1 + 0.08 * Math.sin(a * 3 + 0.6) + 0.05 * Math.sin(a * 5 + 2) : 1; p.push(Math.cos(a) * r * w, Math.sin(a) * r * w, z); if (j < rows.length - 1) { const k = (i + 1) % n; at.push(j * n + i, (j + 1) * n + i, j * n + k, j * n + k, (j + 1) * n + i, (j + 1) * n + k); } } });
  const m = [[-8, -8], [-8, 8], [-5, 8], [0, 1.4], [5, 8], [8, 8], [8, -8], [5, -8], [5, 3], [0, -4], [-5, 3], [-5, -8]].map(([x, y]) => [x * 0.00105, y * 0.00105]), base = p.length / 3, face = THREE.ShapeUtils.triangulateShape(m.map(([x, y]) => new THREE.Vector2(x, y)), []);
  for (const z of [0.0066, 0.0036]) for (const [x, y] of m) p.push(x, y, z); for (const [a, b, c] of face) at.push(base + a, base + c, base + b, base + a, base + b, base + c); m.forEach((_, i) => { const k = (i + 1) % m.length, d = m.length; at.push(base + i, base + d + i, base + k, base + k, base + d + i, base + d + k); });
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(p, 3)); g.setIndex(at); const flat = g.toNonIndexed(); flat.computeVertexNormals(); g.computeVertexNormals(); const c = g.getAttribute("position").count; g.setAttribute("uv", new THREE.BufferAttribute(new Float32Array(c * 2), 2)); g.setAttribute("aGilt", new THREE.BufferAttribute(new Float32Array(c), 1)); flat.dispose(); return g;
}
/** The ribbon that holds it shut: a flat band round both rolls. */
function ribbon() {
  const n = 40, p: number[] = [], at: number[] = [], out: number[] = [];
  for (let i = 0; i <= n; i++) { const a = (i / n) * Math.PI * 2, y = Math.cos(a) * 0.0275 + Math.sign(Math.cos(a)) * 0.0355 * Math.min(1, Math.abs(Math.cos(a)) * 3), z = Math.sin(a) * 0.0290; for (const x of [-0.011, 0.011]) { p.push(x, y, z); out.push(0, Math.cos(a), Math.sin(a)); } if (i < n) { const k = i * 2; at.push(k, k + 1, k + 2, k + 2, k + 1, k + 3); } }
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(p, 3)); g.setAttribute("normal", new THREE.Float32BufferAttribute(out, 3)); g.setIndex(at); const c = p.length / 3; g.setAttribute("uv", new THREE.BufferAttribute(new Float32Array(c * 2), 2)); g.setAttribute("aGilt", new THREE.BufferAttribute(new Float32Array(c), 1)); return g;
}
/** Everything that comes off a burning sheet: glowing specks that rise and grey flakes that sink. aWhen: where along the burn it is born; aSeed: its luck. */
function flakes() {
  const g = new THREE.BufferGeometry(), at = new Float32Array(FLAKES * 3), more = new Float32Array(FLAKES * 3);
  for (let i = 0; i < FLAKES; i++) { at.set([(rnd(i) - 0.5) * W * 0.96, 0, (rnd(i + 300) - 0.5) * 0.02], i * 3); more.set([rnd(i + 600), rnd(i + 900), i % 5 < 2 ? 1 : 0], i * 3); }
  g.setAttribute("position", new THREE.BufferAttribute(at, 3)); g.setAttribute("aMore", new THREE.BufferAttribute(more, 3)); return g;
}

export default function Scroll({ live, still, from }: { live: React.RefObject<Live>; still: boolean; from: THREE.Vector3 }) {
  const all = useRef<THREE.Group>(null), top = useRef<THREE.Group>(null), low = useRef<THREE.Group>(null), sheet = useRef<THREE.Mesh>(null), tie = useRef<THREE.Group>(null), dim = useRef<THREE.Mesh>(null);
  const run = useRef({ t: -1, back: false, step: 0, to: new THREE.Vector3(), burn: null as Burn | null });
  const kit = useMemo(() => {
    const paper = document.createElement("canvas"); paper.width = PX; paper.height = PY; const map = new THREE.CanvasTexture(paper); map.colorSpace = THREE.SRGBColorSpace; map.anisotropy = 8;
    const u = { uMap: { value: map }, uBurn: { value: 0 }, uTime: { value: 0 }, uLong: { value: SHUT }, uFire: { value: 0 } }, of = (kind: number) => ({ ...u, uKind: { value: kind }, uAt: { value: 0 } });
    return { paper, map, u, page: of(0), rollT: of(1), rollL: of(1), rodT: of(2), rodL: of(2), wax: of(3), band: of(4), ash: { uBurn: u.uBurn, uFire: u.uFire, uAge: { value: 0 }, uSize: { value: 900 } }, dark: { uDim: { value: 0 } },
      geo: { sheet: new THREE.PlaneGeometry(W, 1, 44, 64), rod: rod(), wound: wound(), wax: wax(), ribbon: ribbon(), flakes: flakes(), fire: new THREE.PlaneGeometry(0.62, 0.98) } };
  }, []);
  useEffect(() => () => { kit.map.dispose(); Object.values(kit.geo).forEach((g) => g.dispose()); }, [kit]);
  const v = useMemo(() => ({ ahead: new THREE.Vector3(), up: new THREE.Vector3(), q: new THREE.Quaternion(), e: new THREE.Euler() }), []);

  useFrame((s, dt) => {
    const L = live.current, r = run.current, g = all.current!;
    if (still) { L.burns.length = 0; return; }
    if (r.t < 0) {
      const next = L.burns.shift();
      if (!next) { if (g.visible) { g.visible = dim.current!.visible = false; if (LAMP.spark) LAMP.spark.intensity = 0; } return; }
      if (next !== r.burn) { write(kit.paper, next); kit.map.needsUpdate = true; }
      r.burn = next; r.back = next.back; r.t = 0; r.step = 0;
    } else r.t += Math.min(dt, 0.05) * (1 + 0.6 * Math.min(L.burns.length, 3)); // several at once go quicker
    if (!r.back && L.burns[0]?.back) { L.burns.shift(); r.back = true; r.t = GONE - Math.min(r.t, GONE); r.step = r.t > GONE - FLY ? 2 : r.t > GONE - FIRE ? 1 : 0; } // undone while it still burns: it comes back from there
    const t = r.back ? GONE - r.t : r.t, cue = (n: number, at: number, act: () => void) => { if (r.step === n && r.t >= at) { r.step++; act(); } };
    if (r.back) { cue(0, 0.05, () => blaze(1.4)); cue(1, GONE - FLY, () => whoosh(0.9)); cue(2, GONE - 0.1, chime); }
    else { cue(0, 0.1, () => whoosh(1)); cue(1, FIRE - 0.1, () => blaze(2.1)); }

    // Wherever the viewer is, it opens in front of them, as large as the window allows.
    const cam = s.camera as THREE.PerspectiveCamera; v.ahead.set(0, 0, -1).applyQuaternion(cam.quaternion); v.up.set(0, 1, 0).applyQuaternion(cam.quaternion);
    const high = 2 * AWAY * Math.tan(THREE.MathUtils.degToRad(cam.fov) / 2), size = (Math.min(high, high * cam.aspect * 1.1) * 0.66) / (P + 0.05);
    const k = soft(span(t, 0.1, FLY)), open = span(t, FLY - 0.1, OPEN), wide = 1 - Math.exp(-5.5 * open) * Math.cos(7 * open), burn = span(t, FIRE, OUT);
    r.to.copy(cam.position).addScaledVector(v.ahead, AWAY).addScaledVector(v.up, 0.02 * high);
    g.visible = t < GONE; g.position.lerpVectors(from, r.to, k); g.position.y += Math.sin(k * Math.PI) * 0.5; g.scale.setScalar(THREE.MathUtils.lerp(0.9, size, k * k));
    g.quaternion.copy(cam.quaternion).multiply(v.q.setFromEuler(v.e.set(0.05 * Math.sin(t * 1.3) + (1 - k) * 5.2, 0.07 * Math.sin(t * 0.9 + 1) + (1 - k) * 1.2, 0.025 * Math.sin(t * 1.1) - (1 - k) * 2.6)));
    const long = SHUT + (P - 0.045 - SHUT) * (open >= 1 ? 1 : wide), R = Math.sqrt(ROD * ROD + (Math.max(0, P - long) / 2) * (THICK / Math.PI) + 0.00002); // what has unwound is no longer on the rolls
    top.current!.position.y = long / 2; low.current!.position.y = -long / 2; for (const o of [top.current!, low.current!]) { o.children[0].scale.set(1, R, R); o.rotation.x = (o === top.current ? 1 : -1) * long * 26; }
    kit.rollT.uAt.value = kit.rodT.uAt.value = long / 2; kit.rollL.uAt.value = kit.rodL.uAt.value = -long / 2;
    sheet.current!.scale.y = long; sheet.current!.position.z = R * 0.92; kit.u.uLong.value = long;
    const off = Math.max(0, t - FLY + 0.15); tie.current!.visible = off < 0.8; tie.current!.position.set(0.05 * off, -2.4 * off * off, 0.12 * off); tie.current!.rotation.set(off * 3, 0, off * 1.4); // the seal gives way and the ribbon drops
    kit.u.uBurn.value = burn; kit.u.uTime.value = s.clock.elapsedTime; kit.ash.uAge.value = t - FIRE; kit.ash.uSize.value = s.size.height * s.gl.getPixelRatio() * size;
    const heat = (kit.u.uFire.value = soft(span(t, FIRE - 0.05, FIRE + 0.3)) * (1 - soft(span(t, OUT - 0.35, OUT + 0.1))));
    dim.current!.visible = true; dim.current!.position.copy(cam.position).addScaledVector(v.ahead, AWAY + 0.32); dim.current!.quaternion.copy(cam.quaternion); dim.current!.scale.setScalar(high * 1.6 * Math.max(1, cam.aspect)); kit.dark.uDim.value = 0.72 * soft(span(t, 0.45, 1.3)) * (1 - soft(span(t, OUT - 0.45, GONE - 0.25)));
    if (LAMP.spark) { LAMP.spark.color.set("#ff8a35"); LAMP.spark.position.copy(g.position).addScaledVector(v.ahead, 0.4); LAMP.spark.intensity = heat * (2.6 + 0.7 * Math.sin(t * 23) * Math.sin(t * 13)); }
    if (r.t > GONE) r.t = -1;
  });
  const cloth = { vertexShader: PARCHMENT_VERT, fragmentShader: PARCHMENT_FRAG, side: THREE.DoubleSide, transparent: true }; // solid, but drawn after the orb, whose light would otherwise lie on top of it
  return (
    <>
      <mesh ref={dim} visible={false} renderOrder={900} frustumCulled={false}><planeGeometry /><Shader vertexShader={EDGE_FIRE_VERT} fragmentShader={DIM_FRAG} uniforms={kit.dark} transparent depthWrite={false} /></mesh>
      <group ref={all} visible={false}>
        <mesh ref={sheet} renderOrder={901} geometry={kit.geo.sheet} frustumCulled={false}><Shader {...cloth} uniforms={kit.page} /></mesh>
        {([[top, kit.rollT, kit.rodT], [low, kit.rollL, kit.rodL]] as const).map(([ref, roll, stick], i) => <group ref={ref} key={i}><mesh renderOrder={901} geometry={kit.geo.wound} frustumCulled={false}><Shader {...cloth} uniforms={roll} /></mesh><mesh renderOrder={901} geometry={kit.geo.rod} frustumCulled={false}><Shader {...cloth} uniforms={stick} /></mesh></group>)}
        <group ref={tie}><mesh renderOrder={901} geometry={kit.geo.ribbon} frustumCulled={false}><Shader {...cloth} uniforms={kit.band} /></mesh><mesh renderOrder={901} geometry={kit.geo.wax} position={[0, 0, 0.029]} frustumCulled={false}><Shader {...cloth} uniforms={kit.wax} /></mesh></group>
        <mesh geometry={kit.geo.fire} position={[0, 0.17, 0.045]} renderOrder={902} frustumCulled={false}><Shader vertexShader={EDGE_FIRE_VERT} fragmentShader={EDGE_FIRE_FRAG} uniforms={kit.u} transparent depthWrite={false} depthTest={false} blending={THREE.CustomBlending} blendSrc={THREE.OneFactor} blendDst={THREE.OneMinusSrcAlphaFactor} /></mesh>
        <points geometry={kit.geo.flakes} renderOrder={903} frustumCulled={false}><Shader vertexShader={ASH_VERT} fragmentShader={ASH_FRAG} uniforms={kit.ash} transparent depthWrite={false} blending={THREE.CustomBlending} blendSrc={THREE.OneFactor} blendDst={THREE.OneMinusSrcAlphaFactor} /></points>
      </group>
    </>
  );
}
/** Where on the shelf the scrolls lie. */
export const LIES = (at: THREE.Vector3, turn: number) => new THREE.Vector3(-0.26, 0.93, 0.2).applyAxisAngle(UP, turn).add(at);
