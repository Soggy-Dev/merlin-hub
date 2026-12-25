"use client";

import { createPortal, useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { STONES } from "../../HallModel";
import { LightMapLoader, loadEnvironment, withDraco } from "../../stage";
import { MOTE_FRAG, MOTE_VERT } from "../glow";
import { aside, DOOR, fovIn, ROOM, SAFE, STAND, type Way } from "../safe";
import { BLANK, fetchLooks } from "../../../agents";
import { Banker, errands, greeting } from "./banker";
import { ASKED, EYE, listen, look, tell } from "./store";
import { Hanging, onWall } from "./wall3d";

const LIGHT = 2 * 3.4; // LIGHT_SCALE in tools/blender/pack_textures.py, and how bright the room is
/** How much of the window the page beside an open piece takes. */
export const PART = 0.56;

/** The passage between hall and room is part of the door (VaultDoor.tsx), and wide enough for the open leaf: the room's own wall ends round it. */
const PASSAGE = `if(vRoom.x<8.02&&vRoom.y>0.03&&distance(vRoom.yz,vec2(${DOOR.at.y.toFixed(2)},${DOOR.at.z.toFixed(2)}))<2.03) discard;`;
function stone(light: THREE.Texture): Record<string, THREE.Material> {
  const n = (v: number) => new THREE.Vector2(v, v), all: Record<string, THREE.Material> = {};
  const lit = (name: string, p: THREE.MeshStandardMaterialParameters) => {
    const m = new THREE.MeshStandardMaterial({ vertexColors: true, lightMap: light, lightMapIntensity: LIGHT * Math.PI, envMapIntensity: 0, ...p });
    // The baked light holds all of it already: the live lamps only add their glint.
    m.onBeforeCompile = (sh) => { sh.fragmentShader = sh.fragmentShader.replace("#include <lights_fragment_begin>", "#include <lights_fragment_begin>\n reflectedLight.directDiffuse=vec3(0.0);"); sh.vertexShader = sh.vertexShader.replace("void main() {", "varying vec3 vRoom;\nvoid main() { vRoom=position;"); sh.fragmentShader = sh.fragmentShader.replace("void main() {", `varying vec3 vRoom;\nvoid main() { ${PASSAGE}`); }; m.customProgramCacheKey = () => "treasury"; all[name] = m;
  };
  lit("wall", { ...STONES.wall, color: "#a9adb8", normalScale: n(1.2) }); lit("vault", { ...STONES.vault, color: "#8e96a8", normalScale: n(1.1) }); lit("trim", { ...STONES.trim, color: "#a7a89f", normalScale: n(1.1) }); lit("floor", { ...STONES.floor, color: "#8d95a6", roughness: 0.6, envMapIntensity: 0.25, normalScale: n(1.1) });
  lit("oak", { ...STONES.oak, color: "#7c6248", roughness: 0.7, envMapIntensity: 0.4 }); lit("felt", { color: "#0b2a1d", roughness: 0.95 }); lit("iron", { color: "#3d434c", metalness: 0.85, roughness: 0.46, envMapIntensity: 0.9 }); lit("steel", { color: "#5d6875", metalness: 0.8, roughness: 0.36, envMapIntensity: 1 }); lit("gold", { color: "#ecc468", metalness: 0.9, roughness: 0.28, envMapIntensity: 1.5, emissive: "#4a3508", emissiveIntensity: 0.5 });
  all.lamp_cool = new THREE.MeshBasicMaterial({ color: new THREE.Color(1.6, 2.6, 4.2) }); all.lamp_warm = new THREE.MeshBasicMaterial({ color: new THREE.Color(4.2, 2.2, 0.8) }); all.sky = new THREE.MeshBasicMaterial({ color: new THREE.Color(0.35, 0.75, 1.7) });
  return all;
}
/** The room's files stay in memory after the first visit (about 1 MB), so that coming back fetches nothing. */
const kept = new Map<string, Promise<string>>();
const own = (url: string) => { let at = kept.get(url); if (!at) { at = fetch(url).then(async (r) => { if (!r.ok) throw new Error(`${url}: ${r.status}`); return URL.createObjectURL(await r.blob()); }); at.catch(() => kept.delete(url)); kept.set(url, at); } return at; };
function motes() { const n = 170, p = new Float32Array(n * 3), m = new Float32Array(n * 4), g = new THREE.BufferGeometry(); for (let i = 0; i < n; i++) { const a = Math.random() * 6.283, r = 2.7 * Math.sqrt(Math.random()); p.set([ROOM.x + r * Math.cos(a), Math.random() * 8, ROOM.z + r * Math.sin(a)], i * 3); m.set([Math.random(), Math.random(), Math.random(), Math.random()], i * 4); } g.setAttribute("position", new THREE.BufferAttribute(p, 3)); g.setAttribute("aMore", new THREE.BufferAttribute(m, 4)); return g; }
const fontsOf = () => { const s = getComputedStyle(document.querySelector("main") ?? document.body), of = (k: string, or: string) => s.getPropertyValue(k).trim() || or; return { title: of("--font-display", "Georgia, serif"), text: of("--font-garamond", "Georgia, serif") }; };

/** The round room itself: its own scene, drawn by the hall's camera. While the door opens it is seen through the hole in the wall; from the moment the viewer stands in it, the hall isn't drawn at all. */
export default function Treasury({ still, way }: { still: boolean; way: Way }) {
  const { gl, scene: hall } = useThree(), room = useMemo(() => new THREE.Scene(), []), wall = useRef<Hanging | null>(null), man = useRef<{ b: Banker; met: boolean; since: number; told: string; read: number } | null>(null), uni = useMemo(() => ({ uTime: { value: 0 }, uPx: { value: 1 } }), []), now = useRef({ pos: STAND.pos.clone(), at: STAND.at.clone(), x: 0, y: 0, begun: 0 }), t1 = useMemo(() => new THREE.Vector3(), []), t2 = useMemo(() => new THREE.Vector3(), []), [broken, setBroken] = useState<Error | null>(null);
  if (broken) throw broken; // caught around the room: the flat page opens instead
  useEffect(() => {
    let gone = false; const trash: { dispose: () => void }[] = [];
    void (async () => {
      const fonts = fontsOf(), loader = new GLTFLoader(); withDraco(loader);
      const [model, light, env] = await Promise.all([own("/models/vault.glb").then((u) => loader.loadAsync(u)), own("/hall/light_vault.webp").then((u) => new LightMapLoader().loadAsync(u)), loadEnvironment(), ...[`700 40px ${fonts.title}`, `500 40px ${fonts.text}`, `600 40px ${fonts.text}`].map((f) => document.fonts.load(f, "0A").catch(() => []))]) as unknown as [{ scene: THREE.Group }, THREE.Texture, THREE.Texture | null];
      light.channel = 1; light.colorSpace = THREE.SRGBColorSpace; light.anisotropy = 4; light.needsUpdate = true; const made = stone(light); trash.push({ dispose: () => { (light.image as ImageBitmap).close?.(); light.dispose(); } }, ...Object.values(made));
      model.scene.traverse((o) => { const m = o as THREE.Mesh; if (!m.isMesh) return; trash.push(m.geometry); const old = m.material as THREE.Material; m.material = made[old.name] ?? made.iron; old.dispose(); });
      if (gone) return trash.forEach((t) => t.dispose());
      room.environment = env; room.background = new THREE.Color("#04060a"); room.add(model.scene);
      const lamp = new THREE.PointLight("#ffb46a", 5.5, 6, 1.6), sky = new THREE.DirectionalLight("#7fb2ff", 1.5); lamp.position.set(13.1, 2.9, ROOM.z + 0.5); sky.position.set(ROOM.x - 2.2, 9, ROOM.z - 1.2); sky.target.position.set(14.4, 1.2, ROOM.z); room.add(lamp, sky, sky.target);
      const dust = new THREE.Points(motes(), new THREE.ShaderMaterial({ vertexShader: MOTE_VERT, fragmentShader: MOTE_FRAG, uniforms: uni, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending })); (dust.material as THREE.ShaderMaterial).uniforms = uni; dust.frustumCulled = false; dust.renderOrder = 6; room.add(dust); trash.push(dust.geometry, dust.material as THREE.Material);
      const w = new Hanging(fonts, still, Math.min(8, gl.capabilities.getMaxAnisotropy())); wall.current = w; w.show(look()); room.add(w.group);
      const figure = await own((await fetchLooks()).banker?.url ?? BLANK.url).then((u) => loader.loadAsync(u)).catch(() => loader.loadAsync(BLANK.url)).catch(() => null); if (gone) return; // without him the room still works
      if (figure) { const b = new Banker(figure.scene, still); room.add(b.group); man.current = { b, met: false, since: 0, told: "", read: 0 }; trash.push(b); if (process.env.NODE_ENV !== "production") (window as unknown as { __banker?: Banker }).__banker = b; }
      await gl.compileAsync(room, EYE.camera ?? new THREE.PerspectiveCamera(), room); if (gone) return;
      const pictures = new Set<THREE.Texture>([light]); w.group.traverse((o) => { const m = (o as THREE.Mesh).material as THREE.MeshBasicMaterial | undefined; if (m?.map) pictures.add(m.map); });
      for (const t of pictures) { gl.initTexture(t); await new Promise((f) => requestAnimationFrame(f)); if (gone) return; }
      SAFE.ready = true;
    })().catch((e) => { if (!gone) setBroken(e instanceof Error ? e : new Error(String(e))); });
    const off = listen(() => wall.current?.show(look()));
    return () => { gone = true; off(); wall.current?.dispose(); wall.current = null; man.current = null; trash.forEach((t) => t.dispose()); room.clear(); room.environment = null; EYE.camera = null; gl.renderLists.dispose(); };
  }, [gl, room, still, uni]);

  /** The banker's day: he greets whoever comes in, says what is due, and does what he is asked. */
  function attend(time: number, delta: number, eye: THREE.Vector3, w: Hanging | null) {
    const m = man.current; if (!m || SAFE.t < 0.3) return; const d = look(), piece = (id: string) => w?.pieces.find((p) => p.id === id) ?? null, over = EYE.asked ? piece(EYE.asked) : null; m.b.hot = EYE.banker; m.b.gaze = over ? onWall(over.s + over.w / 2, over.y + over.h / 2, 0, t1) : null;
    if (SAFE.inside && way === "inside") {
      if (!m.met) { m.met = true; m.since = time; m.b.ask("greet"); if (!d.open) tell({ said: greeting(new Date().getHours()) }); }
      const due = time - m.since > (m.told ? 75 : 5.5) && !d.open && !m.b.deed ? errands(d.money, d.odd) : [], next = due[(due.findIndex((e) => e.said === m.told) + 1) % (due.length || 1)]; if (next) { m.since = time; m.told = next.said; m.b.ask(next.deed); tell({ said: next.said }); }
      const read = Math.max(0, ...(d.money?.accounts ?? []).map((a) => a.at), ...(d.stocks?.rows ?? []).map((r) => r.price_at ?? 0)); if (read > m.read) { if (m.read) m.b.ask("news"); m.read = read; }
      for (const a of ASKED.splice(0)) m.b.ask(a.deed, a.piece ? piece(a.piece) : null);
    } m.b.tick(time, delta, eye);
  }
  // Inside, the viewer stands still, leans a little towards the pointer, and steps up to what is opened.
  useFrame(({ camera, size, clock }, delta) => {
    const cam = camera as THREE.PerspectiveCamera, dt = Math.min(delta, 0.05), n = now.current, w = wall.current; EYE.camera = cam; uni.uTime.value = still ? 0 : clock.elapsedTime; uni.uPx.value = size.height * gl.getPixelRatio();
    w?.point(EYE.asked || null, EYE.askedAt); w?.tick(clock.elapsedTime, dt, SAFE.t > 0.84); attend(clock.elapsedTime, delta, cam.position, w);
    if (!SAFE.inside || way !== "inside") { n.pos.copy(STAND.pos); n.at.copy(STAND.at); n.x = n.y = 0; return; }
    const open = look().open, p = open ? w?.pieces.find((q) => q.id === open) : null, part = open ? PART : 0, aspect = size.width / size.height, fov = fovIn(aspect), k = still ? 1 : 1 - Math.exp(-dt * 3.8);
    if (p) { const tan = Math.tan((fov * Math.PI) / 360), far = Math.min(8, Math.max(1.7, p.w / (2 * tan * aspect * (1 - part) * 0.84), p.h / (2 * tan * 0.78))); onWall(p.s + p.w / 2, p.y + p.h / 2, 0, t2); onWall(p.s + p.w / 2, p.y + p.h / 2, far, t1); if (far > ROOM.r) t1.lerpVectors(t1, STAND.pos, 0.2); }
    else if (open) { t2.set(13.4, 1.05, ROOM.z); t1.set(10.4, 2.35, ROOM.z); } else { t1.copy(STAND.pos); t2.copy(STAND.at); }
    n.pos.lerp(t1, k); n.at.lerp(t2, k); SAFE.part += (part - SAFE.part) * k; const lean = still ? 0 : open ? 0.12 : 1, q = 1 - Math.exp(-dt * 2.4); n.x += (EYE.x * lean - n.x) * q; n.y += (EYE.y * lean - n.y) * q;
    cam.position.set(n.pos.x, n.pos.y + n.y * 0.09, n.pos.z + n.x * 0.2); cam.lookAt(n.at); if (cam.fov !== fov) { cam.fov = fov; cam.updateProjectionMatrix(); } aside(cam, SAFE.part, size.width, size.height); cam.updateMatrixWorld();
    if (process.env.NODE_ENV !== "production") { const eye = (window as unknown as { __eye?: number[] }).__eye; if (eye) { cam.clearViewOffset(); cam.position.set(eye[0], eye[1], eye[2]); cam.lookAt(eye[3], eye[4], eye[5]); cam.fov = eye[6]; cam.updateProjectionMatrix(); cam.updateMatrixWorld(); } } // for close-ups while testing
  }, -0.4);

  // Takes over the drawing: first the room, then the hall in front of it, both with the same depth.
  useFrame(({ camera }) => {
    const auto = gl.autoClear, seen = SAFE.ready && (SAFE.inside || SAFE.t > 0.36), shade = gl.shadowMap.needsUpdate;
    if (seen) { gl.shadowMap.needsUpdate = false; gl.render(room, camera); gl.shadowMap.needsUpdate = shade; }
    if (SAFE.inside) return;
    const back = hall.background; if (seen) { gl.autoClear = false; hall.background = null; } gl.render(hall, camera); hall.background = back; gl.autoClear = auto;
  }, 1);
  return createPortal(null, room);
}
