"use client";

import { useThree } from "@react-three/fiber";
import { useEffect, useRef } from "react";
import * as THREE from "three";
import { DRACOLoader } from "three/examples/jsm/loaders/DRACOLoader.js";
import type { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { KTX2Loader } from "three/examples/jsm/loaders/KTX2Loader.js";
import { useFrame } from "./frame";
import FLAMES from "./flames.json";

/**
 * What there is to see, and how much is really loaded. Written by Opening.tsx and read by everything
 * in the hall every frame, so it lives here rather than in React state. The uniforms are shared by all the shaders that use them.
 */
const N = FLAMES.length;
export const STAGE = {
  lit: { value: new Float32Array(N) }, // one per torch; a little over 1 while it catches
  candles: { value: new Float32Array(N) },
  hall: { value: 0 }, // moonlight, windows, dust
  orb: { value: 0 },
  boards: { value: 0 },
  written: false, // every board has something on it
  reading: 0, // 0 to 1: the viewer stands in front of a board, and nothing may move between them
  open: false, // everything is loaded and shown
};
export const fireMean = () => STAGE.lit.value.reduce((a, b) => a + Math.min(b, 1), 0) / N;

const awake = new Map<string, { value: number }>();
/** How far a member of the council has appeared, 0 to 1. */
export const awakeOf = (id: string) => { let u = awake.get(id); if (!u) awake.set(id, (u = { value: STAGE.open ? 1 : 0 })); return u; };

/** Where each member sits, for whatever has to reach them. */
export const SEATS = new Map<string, THREE.Object3D>();

/** Pieces of the page that the scene puts in place every frame: name cards and labels. */
export const TAGS = new Map<string, HTMLElement>();
const spot = new THREE.Vector3();
export function placeTag(id: string, at: THREE.Vector3, camera: THREE.Camera, size: { width: number; height: number }) {
  const el = TAGS.get(id);
  if (!el) return;
  spot.copy(at).project(camera);
  el.style.transform = `translate(${((spot.x * 0.5 + 0.5) * size.width).toFixed(1)}px, ${((0.5 - spot.y * 0.5) * size.height).toFixed(1)}px)`;
}

/** Everything at once: fires, council, orb and boards. */
export function showAll() {
  STAGE.lit.value.fill(1); STAGE.candles.value.fill(1);
  STAGE.hall.value = STAGE.orb.value = STAGE.boards.value = 1;
  for (const u of awake.values()) u.value = 1;
  STAGE.open = true;
}

/* ---------- loading ---------- */

/** One set of decoder workers for every model. */
const draco = new DRACOLoader().setDecoderPath("/draco/").setWorkerLimit(4);
export const withDraco = (l: GLTFLoader) => { l.setDRACOLoader(draco); };

/** Pictures decoded away from the main thread, so that uploading one never stops the animation. */
class Bitmaps extends THREE.Loader<THREE.Texture> {
  protected flip: "flipY" | "none" = "flipY";
  load(url: string, onLoad: (t: THREE.Texture) => void, _p?: (e: ProgressEvent) => void, onError?: (e: unknown) => void) {
    new THREE.ImageBitmapLoader(this.manager).setOptions({ imageOrientation: this.flip, premultiplyAlpha: "none", colorSpaceConversion: "none" }).load(url, (b) => {
      const t = new THREE.Texture(b);
      t.flipY = false; // already the right way up
      t.needsUpdate = true;
      onLoad(t);
    }, undefined, onError);
  }
}

/** Stone and wood, in a form the graphics chip keeps compressed: a quarter of the memory, and quicker to read while drawing. */
const ktx = new KTX2Loader().setTranscoderPath("/basis/").setWorkerLimit(4);
let asked = false;
export const withGl = (gl: THREE.WebGLRenderer) => { if (!asked) { asked = true; ktx.detectSupport(gl); } };
export class StoneLoader extends THREE.Loader<THREE.CompressedTexture> {
  load(url: string, onLoad: (t: THREE.CompressedTexture) => void, onProgress?: (e: ProgressEvent) => void, onError?: (e: unknown) => void) { ktx.load(url, onLoad, onProgress, onError); }
}

// A lamp that is out, or too far away to reach a surface, adds nothing to it: skip its sums instead of working them out to zero.
{
  const all = "\t\tRE_Direct( directLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );", C = THREE.ShaderChunk;
  const at = C.lights_fragment_begin.indexOf(all), spots = C.lights_fragment_begin.indexOf("NUM_SPOT_LIGHTS");
  if (at > 0 && at < spots) C.lights_fragment_begin = C.lights_fragment_begin.slice(0, at) + "\t\tif ( directLight.visible ) " + all.trim() + C.lights_fragment_begin.slice(at + all.length);
}
export class LightMapLoader extends Bitmaps { protected flip = "none" as const; }

const STAGES = ["hall", "council", "events"] as const;
export type StageName = (typeof STAGES)[number];
const prepared = new Map<StageName, number>(); // 0 to 1 each
let files = 0;
const FILES = 26; // about as many as there are; only the line on the loading page depends on it
{
  const m = THREE.DefaultLoadingManager;
  m.onProgress = (_u, loaded) => { files = Math.max(files, loaded); };
}
export const isReady = (s: StageName) => prepared.get(s) === 1;
export const allReady = () => STAGES.every(isReady);
/** Files read, and shaders and pictures handed to the graphics chip. Measured, never guessed; it ends at 1 only when all of it is done. */
export const progress = () => (allReady() ? 1 : Math.min(0.98, 0.5 * Math.min(1, files / FILES) + 0.5 * (STAGES.reduce((a, s) => a + (prepared.get(s) ?? 0), 0) / STAGES.length)));

/** The hall as metal sees it: made once from the real hall (open /hall?probe) and kept as a file, because making it at every start took as long as everything else together. */
let environment: Promise<THREE.Texture | null> | null = null;
export const loadEnvironment = () => (environment ??= (async () => {
  const r = await fetch("/hall/probe.webp");
  if (!r.ok) throw new Error(String(r.status));
  const b = await createImageBitmap(await r.blob(), { premultiplyAlpha: "none", colorSpaceConversion: "none" });
  const c = document.createElement("canvas"); c.width = b.width; c.height = b.height;
  const g = c.getContext("2d", { willReadFrequently: true })!; g.drawImage(b, 0, 0);
  const w = b.width, h = b.height / 2, p = g.getImageData(0, 0, w, h * 2).data, out = new Uint16Array(w * h * 4), one = THREE.DataUtils.toHalfFloat(1); // the top half holds the colour, the bottom half its exponent
  for (let i = 0; i < w * h; i++) {
    const k = 2 ** (p[(i + w * h) * 4] - 128) / 255;
    for (let j = 0; j < 3; j++) out[i * 4 + j] = THREE.DataUtils.toHalfFloat(p[i * 4 + j] * k);
    out[i * 4 + 3] = one;
  }
  const t = new THREE.DataTexture(out, w, h, THREE.RGBAFormat, THREE.HalfFloatType, THREE.CubeUVReflectionMapping as unknown as THREE.Mapping, THREE.ClampToEdgeWrapping, THREE.ClampToEdgeWrapping, THREE.LinearFilter, THREE.LinearFilter);
  t.generateMipmaps = false;
  t.needsUpdate = true;
  return t;
})().catch((e) => { console.error("The reflections could not be read:", e); return null; }));

/** Marks a material that mirrors the hall this strongly. */
export const mirrors = (m: THREE.Material, strength: number) => { m.userData.mirror = strength; };

const frame = () => new Promise<void>((f) => requestAnimationFrame(() => f()));
const WARM = 9; // a layer only the warm-up camera sees
const queue: { mesh: THREE.Object3D; root: THREE.Object3D; done: () => void }[] = [];

/**
 * Part of the hall that stays hidden until it can be drawn without a pause: its shaders are built side by side in the background,
 * its pictures uploaded one per frame, and then each piece is drawn once into a single pixel.
 */
export function Stage({ name, children }: { name: StageName; children: React.ReactNode }) {
  const g = useRef<THREE.Group>(null), { gl, scene, camera } = useThree();
  useEffect(() => {
    let gone = false;
    const root = g.current!;
    void (async () => {
      const env = await loadEnvironment();
      if (scene.environment !== env) scene.environment = env;
      const meshes: THREE.Object3D[] = [], pictures = new Set<THREE.Texture>();
      root.traverse((o) => {
        const m = o as THREE.Mesh;
        if (!m.material) return;
        meshes.push(o);
        for (const mat of [m.material].flat() as THREE.MeshStandardMaterial[]) {
          if (mat.userData.mirror) { mat.envMap = env; mat.envMapIntensity = mat.userData.mirror; }
          for (const t of [mat.map, mat.normalMap, mat.roughnessMap, mat.lightMap]) if (t) pictures.add(t);
          const u = (mat as unknown as THREE.ShaderMaterial).uniforms;
          if (u) for (const k in u) if ((u[k]?.value as THREE.Texture)?.isTexture) pictures.add(u[k].value);
        }
      });
      const built = gl.compileAsync(root, camera, scene);
      let n = 0;
      for (const t of pictures) { gl.initTexture(t); prepared.set(name, (0.3 * ++n) / pictures.size); await frame(); if (gone) return; }
      for (const t of pictures) if ((t as THREE.CompressedTexture).isCompressedTexture) t.mipmaps!.length = 0; // the graphics chip has them now; no second copy in memory
      await built;
      if (gone) return;
      prepared.set(name, 0.6);
      n = 0;
      await Promise.all(meshes.map((mesh) => new Promise<void>((done) => queue.push({ mesh, root, done: () => { prepared.set(name, 0.6 + (0.39 * ++n) / meshes.length); done(); } }))));
      if (gone) return;
      root.visible = true;
      gl.shadowMap.needsUpdate = true;
      prepared.set(name, 1);
    })().catch((e) => { console.error(e); root.visible = true; prepared.set(name, 1); });
    return () => { gone = true; };
  }, [gl, scene, camera, name]);
  return <group ref={g} visible={false}>{children}</group>;
}

/** Works through the warm-up a few milliseconds at a time. */
export function Warmer() {
  const own = useRef<THREE.Camera | null>(null);
  useFrame(({ gl, scene, camera }) => {
    if (!queue.length) return;
    if (!own.current) {
      own.current = camera.clone();
      own.current.layers.set(WARM);
      scene.traverse((o) => { if ((o as THREE.Light).isLight) o.layers.enable(WARM); });
    }
    const start = performance.now(), clear = gl.autoClear;
    gl.autoClear = false; gl.setScissorTest(true); gl.setScissor(0, 0, 1, 1);
    do {
      const { mesh, root, done } = queue.shift()!, was = { shown: root.visible, cull: mesh.frustumCulled }, hidden: THREE.Object3D[] = [];
      root.visible = true; mesh.frustumCulled = false; mesh.layers.enable(WARM);
      for (let p: THREE.Object3D | null = mesh; p && p !== root; p = p.parent) if (!p.visible) { hidden.push(p); p.visible = true; }
      gl.render(scene, own.current);
      hidden.forEach((p) => { p.visible = false; });
      root.visible = was.shown; mesh.frustumCulled = was.cull; mesh.layers.disable(WARM);
      done();
    } while (queue.length && performance.now() - start < 5);
    gl.setScissorTest(false); gl.autoClear = clear;
  }, -3);
  return null;
}
