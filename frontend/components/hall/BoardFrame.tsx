"use client";

import { useLoader, useThree } from "@react-three/fiber";
import { useMemo } from "react";
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { mirrors, StoneLoader, withGl } from "./stage";

const OAK = ["Diffuse", "nor_gl", "Rough"].map((k) => `/hall/tex/wood_table_worn_${k}.ktx2`);

/** Wood grain that runs along the timber, in metres, whatever the size of the piece. */
function grain(g: THREE.BufferGeometry, along: "x" | "y") {
  const p = g.getAttribute("position"), n = g.getAttribute("normal"), uv = new Float32Array(p.count * 2), shift = Math.abs(Math.sin(p.count * 7.3 + p.getX(0) * 13 + p.getY(0) * 31)) * 4;
  for (let i = 0; i < p.count; i++) {
    const side = Math.abs(n.getX(i)) > 0.7, top = Math.abs(n.getY(i)) > 0.7, x = p.getX(i), y = p.getY(i), z = p.getZ(i);
    const long = along === "x" ? (side ? z : x) : top ? z : y, wide = along === "x" ? (top ? z : y) : side ? z : x;
    uv[i * 2] = long / 1.3 + shift; uv[i * 2 + 1] = wide / 1.3 + shift * 0.37;
  }
  g.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
  return g;
}
const block = (w: number, h: number, d: number, x: number, y: number, z: number, along: "x" | "y" = w > h ? "x" : "y", r = 0.018) => grain(new RoundedBoxGeometry(w, h, d, 2, Math.min(r, w / 2.1, h / 2.1, d / 2.1)).translate(x, y, z), along);
const plain = (g: THREE.BufferGeometry) => { const o = g.index ? g.toNonIndexed() : g; for (const k of Object.keys(o.attributes)) if (!["position", "normal", "uv"].includes(k)) o.deleteAttribute(k); return o; };
const join = (all: THREE.BufferGeometry[]) => mergeGeometries(all.map(plain))!;

/** A carved head for the Great Board: a low pointed arch with a quatrefoil cut through it. */
function arch(w: number, rise: number) {
  const s = new THREE.Shape(); s.moveTo(-w / 2, 0); s.lineTo(-w / 2, 0.09);
  s.bezierCurveTo(-w * 0.32, 0.1, -w * 0.14, rise * 0.5, 0, rise); s.bezierCurveTo(w * 0.14, rise * 0.5, w * 0.32, 0.1, w / 2, 0.09); s.lineTo(w / 2, 0); s.closePath();
  const r = rise * 0.115, c = rise * 0.4, hole = new THREE.Path();
  for (let q = 0; q < 4; q++) { const a = (q * Math.PI) / 2; hole.absarc(Math.cos(a) * r, c + Math.sin(a) * r, r * 0.92, a - 1.9, a + 1.9, false); }
  s.holes.push(hole);
  for (const side of [-1, 1]) { const o = new THREE.Path(); o.absarc(side * w * 0.17, rise * 0.2, rise * 0.075, 0, Math.PI * 2, true); s.holes.push(o); }
  return grain(new THREE.ExtrudeGeometry(s, { depth: 0.09, bevelEnabled: true, bevelThickness: 0.02, bevelSize: 0.018, bevelSegments: 2, curveSegments: 18 }).translate(0, 0, -0.03), "x");
}
const finial = (x: number, y: number, s: number) => grain(new THREE.LatheGeometry([[0, 0], [0.075, 0], [0.08, 0.03], [0.045, 0.055], [0.04, 0.08], [0.085, 0.14], [0.09, 0.19], [0.055, 0.26], [0.02, 0.31], [0, 0.34]].map(([a, b]) => new THREE.Vector2(a * s, b * s)), 14).translate(x, y, 0), "y");

/** The timber, the iron and the slate of one board that stands on the floor. The writing surface is w by h, its middle at the origin. */
function build(w: number, h: number, floor: number, great: boolean) {
  const t = great ? 0.19 : 0.13, d = great ? 0.17 : 0.12, X = w / 2 + t / 2, Y = h / 2 + t / 2, oak: THREE.BufferGeometry[] = [], iron: THREE.BufferGeometry[] = [];
  oak.push(block(w + t * 2 + 0.1, t, d, 0, Y, 0), block(w + t * 2 + 0.1, t, d, 0, -Y, 0), block(w + 0.04, t * 0.22, d * 0.55, 0, h / 2 + t * 0.02, d * 0.34), block(w + 0.04, t * 0.22, d * 0.55, 0, -h / 2 - t * 0.02, d * 0.34));
  oak.push(block(w * 0.72, 0.035, 0.13, 0, -Y - t * 0.1, d / 2 + 0.05)); // a ledge for the chalk
  const top = Y + t / 2, foot = floor;
  for (const s of [-1, 1]) {
    oak.push(block(t, top - foot + 0.05, d * 1.15, s * X, (top + foot) / 2, 0, "y"), block(t * 0.22, h, d * 0.55, s * (w / 2 + t * 0.02), 0, d * 0.34, "y"));
    oak.push(block(t * 1.3, 0.13, 0.95, s * X, foot + 0.065, 0, "x", 0.03), finial(s * X, top + 0.02, great ? 1.15 : 0.75));
    for (const f of [-1, 1]) { const b = block(t * 0.7, 0.62, 0.07, 0, 0, 0, "y"); b.rotateX(f * 0.62).translate(s * X, foot + 0.32, f * 0.24); oak.push(b); } // braces
    for (const v of [-1, 1]) {
      iron.push(new RoundedBoxGeometry(t * 2.6, t * 0.62, 0.016, 1, 0.006).translate(s * (X - t * 0.85), v * Y, d * 0.58 + 0.012), new RoundedBoxGeometry(t * 0.62, t * 2.6, 0.016, 1, 0.006).translate(s * X, v * (Y - t * 0.85), d * 0.58 + 0.014));
      for (const [rx, ry] of [[0, 0], [t * 1.75, 0], [0, t * 1.75]]) iron.push(new THREE.SphereGeometry(t * 0.13, 10, 6, 0, Math.PI * 2, 0, Math.PI / 2).rotateX(Math.PI / 2).translate(s * (X - rx), v * (Y - ry), d * 0.58 + 0.018));
    }
  }
  if (great) oak.push(arch(w + t * 0.6, 0.62).translate(0, top - 0.02, 0)); else oak.push(block(w * 0.6, 0.07, d * 0.8, 0, top + 0.03, 0));
  const chalk = join([0.1, 0.17, -0.22].map((x, i) => new THREE.CapsuleGeometry(0.011, 0.07 - i * 0.012, 3, 8).rotateZ(Math.PI / 2).rotateY(0.3 * (i - 1)).translate(x * w, -Y - t * 0.1 + 0.03, d / 2 + 0.06)));
  const slate = new THREE.PlaneGeometry(w + 0.02, h + 0.02);
  return { oak: join(oak), iron: join(iron), chalk, slate };
}

/** Slate with the ghosts of what was wiped off it. */
function slateTexture() {
  const c = document.createElement("canvas"); c.width = 512; c.height = 340;
  const g = c.getContext("2d")!; g.fillStyle = "#23282b"; g.fillRect(0, 0, 512, 340);
  let n = 7; const r = () => { n = (n * 16807) % 2147483647; return n / 2147483647; };
  for (let i = 0; i < 90; i++) { const x = r() * 512, y = r() * 340, w = 60 + r() * 190, k = g.createRadialGradient(0, 0, 0, 0, 0, w); g.save(); g.translate(x, y); g.rotate(-0.35 + r() * 0.5); g.scale(1, 0.16 + r() * 0.2); k.addColorStop(0, `rgb(${r() > 0.35 ? "196 200 196" : "8 10 12"} / ${0.03 + r() * 0.05})`); k.addColorStop(1, "rgb(0 0 0 / 0)"); g.fillStyle = k; g.fillRect(-w, -w, w * 2, w * 2); g.restore(); }
  for (let i = 0; i < 1500; i++) { g.fillStyle = `rgb(215 218 212 / ${r() * 0.09})`; g.fillRect(r() * 512, r() * 340, 1 + r() * 2, 1); }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
}

/** How far the boards at the sides have gone while the orb is open: 0 there, 1 gone. */
export const GONE = { value: 0 };
/** The same material, but it can dissolve. It stays a solid one, so nothing has to be sorted or built again when it does. */
function dissolving(m: THREE.MeshStandardMaterial) {
  const c = m.clone();
  c.onBeforeCompile = (s) => { s.uniforms.uGone = GONE; s.fragmentShader = `uniform float uGone;\n${s.fragmentShader}`.replace("#include <clipping_planes_fragment>", "#include <clipping_planes_fragment>\n  if(fract(52.9829189*fract(dot(gl_FragCoord.xy,vec2(0.06711056,0.00583715))))<uGone) discard;"); };
  c.customProgramCacheKey = () => "dissolving";
  return c;
}

export interface FrameSize { w: number; h: number; floor: number; great: boolean }
/** The boards themselves, without what is written on them. The two at the sides share materials that can dissolve. */
export function useFrames(sizes: FrameSize[]) {
  withGl(useThree((s) => s.gl));
  const maps = useLoader(StoneLoader, OAK);
  return useMemo(() => {
    const [map, normalMap, roughnessMap] = maps.map((m, i) => { const t = m.clone(); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 4; t.colorSpace = i ? THREE.NoColorSpace : THREE.SRGBColorSpace; t.needsUpdate = true; return t; });
    const oak = new THREE.MeshStandardMaterial({ map, normalMap, roughnessMap, color: "#b2946c", normalScale: new THREE.Vector2(1.1, 1.1), emissive: "#ff9a55", emissiveMap: map, emissiveIntensity: 0.075 }), iron = new THREE.MeshStandardMaterial({ color: "#3b3633", metalness: 0.88, roughness: 0.48 }), chalk = new THREE.MeshStandardMaterial({ color: "#d8d2c4", roughness: 0.95 });
    const wiped = slateTexture(), slate = new THREE.MeshStandardMaterial({ map: wiped, roughness: 0.86, emissive: "#ffe2c4", emissiveMap: wiped, emissiveIntensity: 0.42 }); // a little light of their own stands for the many fires that are only baked into the walls
    for (const [m, k] of [[oak, 0.55], [iron, 1.5], [chalk, 0.6], [slate, 0.5]] as const) mirrors(m, k);
    return { mats: { oak, iron, chalk, slate }, side: { oak: dissolving(oak), iron: dissolving(iron), chalk: dissolving(chalk), slate: dissolving(slate) }, sets: sizes.map((s) => build(s.w, s.h, s.floor, s.great)) };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [maps]);
}
