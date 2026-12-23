"use client";

import { useLoader, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { useFrame } from "./frame";
import { BLANK, nameIn, type AgentInfo, type Look } from "../agents";
import { ago, toneOf, type Entry } from "./entry";
import { GONE, useFrames } from "./BoardFrame";
import { BOARDS, facing, isBoard, onGreat, waits, type BoardId } from "./board";
import { chartOf, pretty } from "./figure";
import { isNew, useOpened } from "./fresh";
import { now, type Live } from "./live";
import Shader from "./Shader";
import { CHALK_FRAG, GLASS_VERT } from "./shaders";
import { CHALK, Pen, sketchFigure, type Ink } from "./sketch";
import { inOrder } from "./useNodes";
import { awakeOf, mirrors, placeTag, STAGE, withDraco } from "./stage";
import { articulate, flex, grip } from "./hands";
import { STAND } from "./mail";
import { shimmer, whoosh } from "./sound";
import { HOME, ORB } from "./view";
import { atWork, send, spray } from "./Sparks";

const SIZE = 50, W = 1024, H = 720, INK: Ink = CHALK, DIM = "#cdbfa2";

/* ---------- what is written on them: only what the records say ---------- */
interface Page { key: string; fresh?: boolean; draw: (p: Pen) => void }
/** The largest size at which this fits, over two lines if it has to: nothing is ever cut off. */
const fitted = (p: Pen, s: string, size: number, wide: number, lines = 2, weight = 500) => { let z = size; while (z > 26 && p.wrap(s, z, wide, 99, weight).length > lines) z -= 2; return { z, lines: p.wrap(s, z, wide, 99, weight) }; };
const NEW = "#9fd0ff";
/** A small mark beside an entry that has not been opened yet. Returns how wide it is. */
function newMark(p: Pen, x: number, y: number, size: number) { const w = p.width("New", size, 600), h = size * 0.98; p.stroke([[x, y - h * 0.80], [x + w + 22, y - h * 0.80], [x + w + 22, y + h * 0.28], [x, y + h * 0.28], [x, y - h * 0.80]], NEW, 2.5, 0.3); p.text("New", x + 11, y, size, NEW, "left", 600); return w + 22; }
function heading(p: Pen, s: string, note?: string, fresh = false) {
  const f = fitted(p, s, 80, W - 100, 1, 600); let y = 34 + f.z * 0.78;
  f.lines.forEach((l, i) => { p.text(l, 50, y + i * f.z, f.z, "#ffdf9f", "left", 600); }); y += (f.lines.length - 1) * f.z;
  if (note) { const x = fresh ? 50 + newMark(p, 52, y + 52, 36) + 20 : 50; p.text(note, x, y + 52, 42, DIM); y += 52; }
  p.stroke([[54, y + 20], [W - 54, y + 20]], INK.line, 2.5, 0.4);
  return y + 20;
}

/** While nothing is read from it, the Great Board keeps a chart of the northern sky, in chalk that somebody has half wiped off. Right ascension in hours, declination in degrees, as seen from below. */
const SKY: [name: string, stars: [h: number, d: number, big?: number][], lines: string][] = [
  ["Ursa Major", [[11.06, 61.8, 2], [11.03, 56.4, 1], [11.9, 53.7, 1], [12.26, 57], [12.9, 56, 2], [13.4, 54.9, 1], [13.79, 49.3, 2]], "0-1-2-3-0 3-4-5-6"],
  ["Ursa Minor", [[2.53, 89.3, 2], [17.5, 86.6], [16.77, 82], [15.73, 77.8], [16.3, 75.8], [15.35, 71.8, 1], [14.85, 74.2, 1]], "0-1-2-3-4-5-6-3"],
  ["Cassiopeia", [[0.15, 59.2, 1], [0.68, 56.5, 1], [0.95, 60.7, 2], [1.43, 60.2, 1], [1.9, 63.7]], "0-1-2-3-4"],
  ["Cygnus", [[20.69, 45.3, 2], [20.37, 40.3, 1], [19.94, 35.1], [19.51, 28, 1], [20.77, 34, 1], [19.75, 45.1, 1], [19.28, 53.4]], "0-1-2-3 4-1-5-6"],
  ["Lyra", [[18.62, 38.8, 2], [18.75, 37.6], [18.91, 36.9], [18.98, 32.7], [18.83, 33.4]], "0-1-2-3-4-1"],
  ["Orion", [[5.92, 7.4, 2], [5.42, 6.3, 1], [5.53, -0.3, 1], [5.6, -1.2, 1], [5.68, -1.9, 1], [5.8, -9.7, 1], [5.24, -8.2, 2], [5.59, 9.9]], "0-4-5-6-2-1-0 2-3-4 0-7-1"],
  ["Gemini", [[7.58, 31.9, 2], [7.76, 28, 2], [6.73, 25.1], [6.38, 22.5, 1], [6.63, 16.4, 1], [7.34, 22]], "0-2-3 0-1-5-4"],
  ["Leo", [[10.14, 12, 2], [10.12, 16.8], [10.33, 19.8, 1], [10.28, 23.4], [9.76, 23.8], [11.24, 20.5, 1], [11.82, 14.6, 2], [11.24, 15.4]], "0-1-2-3-4 2-5-6-7-0"],
  ["Boötes", [[14.26, 19.2, 2], [14.75, 27.1, 1], [15.26, 33.3], [15.03, 40.4], [14.53, 38.3], [14.53, 30.4]], "0-1-2-3-4-5-0"],
  ["Pegasus", [[23.08, 15.2, 1], [23.06, 28.1, 1], [0.14, 29.1, 2], [0.22, 15.2, 1], [22.69, 10.8], [21.74, 9.9, 1]], "0-1-2-3-0-4-5"],
];
function stars(p: Pen) {
  const X = W / 2, Y = H / 2 + 4, R = 335, wide = 1.36, INKS = { ring: "#cfc3a82e", fine: "#cfc3a81a", line: "#d8c9a440", star: "#fff2d660", name: "#e3cf9f58", path: "#e8b05a48" };
  const at = (h: number, d: number): [number, number] => { const a = (h / 24) * Math.PI * 2 + 0.5, r = ((90 - d) / 102) * R; return [X - Math.sin(a) * r * wide, Y - Math.cos(a) * r]; };
  const round = (d: number, color: string, w: number) => p.stroke(Array.from({ length: 73 }, (_, i) => at(i / 3, d)), color, w, 0.2);
  for (const d of [60, 30]) round(d, INKS.fine, 2); round(0, INKS.ring, 2); round(-12, INKS.ring, 3); round(-15.5, INKS.ring, 2);
  for (let h = 0; h < 24; h += 2) p.stroke([at(h, 78), at(h, -12)], INKS.fine, 1.6, 0.2);
  for (let i = 0; i < 72; i++) p.stroke([at(i / 3, -12), at(i / 3, i % 3 ? -13.6 : -15.5)], INKS.ring, 2, 0.1);
  p.stroke(Array.from({ length: 64 }, (_, i) => -2.2 + (i / 63) * 16.4).map((h) => at(h, 23.4 * Math.sin((h / 12) * Math.PI))).filter(([x, y]) => Math.hypot((x - X) / wide, y - Y) < R), INKS.path, 2.5, 0.2); // the way of the sun
  for (let i = 0; i < 150; i++) { const q = (n: number) => { const s = Math.sin(i * 12.99 + n * 78.2) * 43758.5; return s - Math.floor(s); }, [x, y] = at(q(1) * 24, 88 - 98 * Math.sqrt(q(2))); p.ring(x, y, 0.8 + 1.1 * q(3), "#fff2d64a", 1, "#fff2d64a"); }
  for (const [name, list, lines] of SKY) {
    const pt = list.map(([h, d]) => at(h, d));
    for (const l of lines.split(" ")) p.stroke(l.split("-").map((n) => pt[+n]), INKS.line, 2.2, 0.3);
    pt.forEach(([x, y], i) => p.ring(x, y, 2.6 + 1.7 * (list[i][2] ?? 0), INKS.star, 1.5, INKS.star));
    p.text(name, pt.reduce((a, q) => a + q[0], 0) / pt.length, Math.max(...pt.map((q) => q[1])) + 32, 27, INKS.name, "center");
  }
}

/** What stands on them while the hub is away: never an empty slate. */
function noHub(): Record<BoardId, Page[]> {
  const page = (title: string): Page => ({ key: `away ${title}`, draw: (p) => { const y = heading(p, title); p.text("The hub isn’t answering yet.", 54, y + 70, 44, DIM); p.text("Your entries appear as soon as it does.", 54, y + 126, 44, DIM); } });
  return { results: [page("Results")], needs: [page("Needs you")], great: [{ key: "stars only", draw: stars }] };
}
function pagesOf(all: Entry[], agents: AgentInfo[] | null, seen: ReadonlySet<string>): Record<BoardId, Page[]> {
  const who = (e: Entry) => nameIn(agents, e.source_agent).replace(/^./, (c) => c.toUpperCase()), name = (e: Entry) => e.short_title || e.title;
  const newest = (l: Entry[]) => [...l.filter((e) => isNew(e, seen)), ...l.filter((e) => !isNew(e, seen))]; // new entries first, otherwise in the order they had
  const waiting = newest(inOrder(all.filter(waits))), results: Page[] = [];
  // The newest real results, with the figures that came with them.
  for (const e of newest(all)) {
    if (results.length === 4) break;
    if (e.rating !== "result" && !e.plotly_chart) continue;
    const f = chartOf(e), nums = e.metrics.filter((m) => typeof m.value === "number" && Number.isFinite(m.value) && m.label), note = `${who(e)}, ${ago(e.created_at)}, ${toneOf(e).say.toLowerCase()}`, fresh = isNew(e, seen);
    if (f) results.push({ key: `f${e.id}${e.audit_status}${fresh}`, fresh, draw: (p) => { const y = heading(p, name(e), note, fresh); sketchFigure(p, f.panels.slice(0, 2), { x: 54, y: y + 24, w: W - 108, h: H - y - 54 }, INK, 38); } });
    else if (nums.length) results.push({ key: `m${e.id}${e.audit_status}${fresh}`, fresh, draw: (p) => {
      const y0 = heading(p, name(e), note, fresh), four = nums.slice(0, 4), one = four.length === 1, wide = one ? W - 108 : 430;
      four.forEach((m, i) => {
        const x = 54 + (i % 2) * 480, y = y0 + 118 + Math.floor(i / 2) * 250, big = one ? 150 : 104, tight = /^(%|°)$/.test(m.unit ?? ""), n = `${pretty(m.value)}${tight ? m.unit : ""}`, w = p.width(n, big, 600);
        p.text(n, x, y + (one ? 40 : 0), big, "#ffd27a", "left", 600); if (m.unit && !tight) p.text(m.unit, x + w + 14, y + (one ? 40 : 0), w + p.width(m.unit, 44) + 14 > wide ? 30 : 44, INK.text);
        const l = fitted(p, m.label, 42, wide, 3); l.lines.forEach((s, k) => p.text(s, x, y + (one ? 100 : 50) + k * l.z * 1.08, l.z, INK.text));
      });
    } });
  }
  if (!results.length) results.push({ key: "none", draw: (p) => { const y = heading(p, "No results yet"); p.text("Entries with measured results appear here.", 54, y + 70, 44, DIM); } });
  // Four to a page; the pages take turns like the results do.
  const needs = Array.from({ length: Math.max(1, Math.ceil(waiting.length / 4)) }, (_, n): Page => { const few = waiting.slice(n * 4, n * 4 + 4), of = Math.ceil(waiting.length / 4); return { key: `n${n}/${waiting.length}${few.map((e) => e.id + e.audit_status + name(e) + isNew(e, seen))}`, fresh: few.some((e) => isNew(e, seen)), draw: (p) => {
    const y0 = heading(p, "Needs you", waiting.length ? `${waiting.length === 1 ? "1 entry waits" : `${waiting.length} entries wait`} for you${of > 1 ? `, page ${n + 1} of ${of}` : ""}` : undefined);
    if (!few.length) { p.text("Nothing waits for you.", 54, y0 + 80, SIZE, INK.text); return; }
    const pitch = Math.min(140, (H - y0 - 30) / few.length);
    few.forEach((e, i) => { const y = y0 + 70 + i * pitch, red = toneOf(e).tone === "red", f = fitted(p, name(e), 58, W - 170, 1); p.ring(76, y - 14, 10, red ? "#e8837a" : INK.series[0], 4, red ? "#e8837a" : undefined); p.text(f.lines.join(" "), 108, y, f.z, INK.text); const x = isNew(e, seen) ? 108 + newMark(p, 110, y + 45, 34) + 18 : 108; p.text(`${who(e)}, ${ago(e.created_at)}${red ? ", problem found" : ""}`, x, y + 45, 40, DIM); });
  } }; });
  const great: Page = { key: all.some(onGreat) ? "stars" : "stars only", draw: stars }; // what is on it is written when the viewer comes
  return { results, needs, great: [great] };
}

/* ---------- Gemma, who writes them ---------- */
const HAND = new THREE.Vector3(-0.045, -0.085, 0.125); // from the right glove to the tip of the quill
const REST = new THREE.Vector3(0, 1.1, -10.8), SCALE = 1.18;
/** From behind the chairs to the door, outside them and out of reach of the door, which needs 1.9 m to swing. */
const ROUND = new THREE.CatmullRomCurve3([REST.clone(), new THREE.Vector3(-1.6, 1.2, -10.85), new THREE.Vector3(-3.35, 1.2, -10.2), new THREE.Vector3(-3.95, 1.05, -8.95), STAND.clone()], false, "centripetal");
/** Where a sorted scroll goes: a gap in the shelf. */
const PLACE = new THREE.Vector3(5.2, 0.95, -8.75);
/** The scroll that is being read: two rods and the sheet between them. */
function unrolled() {
  const c = document.createElement("canvas"); c.width = 256; c.height = 360; const g = c.getContext("2d")!; g.fillStyle = "#cfb27c"; g.fillRect(0, 0, 256, 360);
  for (let i = 0; i < 19; i++) { if (i % 6 === 5) continue; g.fillStyle = "rgb(58 32 12 / 0.7)"; let x = 26; while (x < 222) { const w = 8 + ((x * 5 + i * 37) % 26); g.fillRect(x, 34 + i * 15.6, Math.min(w, 230 - x), 4); x += w + 6; } }
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8;
  const paper = new THREE.MeshStandardMaterial({ map: tex, emissiveMap: tex, emissive: "#ffffff", emissiveIntensity: 0.16, roughness: 0.85, side: THREE.DoubleSide }), wood = new THREE.MeshStandardMaterial({ color: "#5a3517", emissive: "#5a3517", emissiveIntensity: 0.12, roughness: 0.5 }), group = new THREE.Group();
  const sheet = new THREE.Mesh(new THREE.PlaneGeometry(0.27, 1, 1, 14), paper), rods = [1, -1].map(() => new THREE.Mesh(new THREE.CylinderGeometry(0.013, 0.013, 0.34, 14).rotateZ(Math.PI / 2), wood)), rolls = [1, -1].map(() => new THREE.Mesh(new THREE.CylinderGeometry(1, 1, 0.268, 20).rotateZ(Math.PI / 2), paper));
  group.add(sheet, ...rods, ...rolls); group.rotation.x = -0.35; group.visible = false; mirrors(paper, 0.3); mirrors(wood, 0.8);
  const p = sheet.geometry.getAttribute("position"), flat = Float32Array.from(p.array as Float32Array);
  return { group, set(k: number) { const h = 0.05 + 0.34 * k; for (let i = 0; i < p.count; i++) { const y = flat[i * 3 + 1]; p.setY(i, y * h); p.setZ(i, 0.022 * Math.cos(y * Math.PI) * k); } p.needsUpdate = true; rods.forEach((r, i) => { r.position.y = rolls[i].position.y = (i ? -1 : 1) * h * 0.5; const fat = 0.016 + 0.016 * (1 - k); rolls[i].scale.set(1, fat, fat); }); } };
}
/** The blank figure as Gemma: smaller, since it floats, and in a warm grey of its own. */
function blank(from: THREE.Object3D) {
  const inner = from.clone(true), root = new THREE.Group();
  inner.traverse((o) => { const mesh = o as THREE.Mesh; if (!mesh.isMesh) return; const m = (mesh.material as THREE.MeshStandardMaterial).clone(); if (m.name === "tint") m.color.set("#3b3328"); if (m.name === "tinttrim") m.color.set("#d9b06a"); if (m.name === "tintglow") { m.color.set("#ffd894"); m.emissive.set("#ffd894"); } mesh.material = m; });
  inner.scale.setScalar(0.62); root.add(inner); return root;
}
const HUE = "#ffd894";
/** A page put down all at once. */
function whole(d: Desk, font: string, page = d.pages[0]) { if (!page) return; d.ctx.globalCompositeOperation = "source-over"; d.ctx.clearRect(0, 0, W, H); const pen = new Pen(d.ctx, font); page.draw(pen); pen.draw(d.ctx, 1); d.tex.needsUpdate = true; }
interface Desk { ctx: CanvasRenderingContext2D; tex: THREE.CanvasTexture; pages: Page[]; at: number; shown: string; pen: Pen | null; t: number; long: number; since: number; clearing: number }

export default function Boards({ look, records, failed, agents, live, still, hot, reading, inside, onHover, onPick }: { look: Look; records: Entry[] | null; failed: boolean; agents: AgentInfo[] | null; live: React.RefObject<Live>; still: boolean; hot: string | null; reading: string | null; /** The orb is open, so the boards at the sides are out of the way. */ inside: boolean; onHover: (id: string, over: boolean) => void; onPick: (id: string) => void }) {
  const gltf = useLoader(GLTFLoader, look.url, withDraco), aniso = useThree((s) => s.gl.capabilities.getMaxAnisotropy());
  const desks = useMemo(() => new Map(BOARDS.map((b): [string, Desk] => {
    const c = document.createElement("canvas"); c.width = W; c.height = H;
    const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.NoColorSpace; tex.anisotropy = Math.min(8, aniso);
    return [b.id, { ctx: c.getContext("2d")!, tex, pages: [], at: 0, shown: "", pen: null, t: 0, long: 1, since: 0, clearing: 0 }];
  })), [aniso]);
  const u = useMemo(() => new Map(BOARDS.map((b) => [b.id, { uTex: { value: desks.get(b.id)!.tex }, uShow: { value: 0 }, uTime: { value: 0 }, uHot: { value: 0 }, uAway: { value: 0 }, uGone: { value: 0 } }])), [desks]);
  const frames = useFrames(BOARDS.map((b) => ({ w: b.width, h: b.height, floor: -b.pos[1], great: b.id === "great" })));
  const font = useRef("serif"), panels = useRef(new Map<string, THREE.Mesh>()), sides = useRef(new Map<string, THREE.Group>());
  const lettered = useRef(false); // the handwriting has loaded: words drawn before that would be in another letter
  useEffect(() => {
    font.current = getComputedStyle(document.querySelector("main")!).getPropertyValue("--font-hand") || "serif";
    void Promise.all([500, 600].map((w) => document.fonts.load(`${w} 50px ${font.current}`, "Needs you 0123"))).catch(() => {}).then(() => { lettered.current = true; });
  }, []);
  const seen = useOpened();
  useEffect(() => {
    if (!records && !failed) return;
    const p = records ? pagesOf(records, agents, seen) : noHub();
    for (const [id, d] of desks) {
      const had = new Set(d.pages.map((x) => x.key)); d.pages = p[id as BoardId]; if (d.at >= d.pages.length) d.at = 0;
      const come = had.size ? d.pages.findIndex((x) => x.fresh && !had.has(x.key)) : -1; if (come >= 0) { d.at = come; d.since = now(); } // what has just come in is shown next
    }
  }, [records, failed, agents, desks, seen]);

  const { root, part, mats, hands, page, headAt } = useMemo(() => {
    const root = look === BLANK ? blank(gltf.scene) : gltf.scene, part: Record<string, THREE.Object3D> = {}, mats: Record<string, THREE.MeshStandardMaterial> = {};
    for (const n of ["Body", "Head", "Mark", "HandL", "HandR", "Book", "Quill", "Scroll0", "Scroll1", "Scroll2", "Scroll3"]) { part[n] = root.getObjectByName(n) ?? new THREE.Object3D(); if (!part[n].parent) root.add(part[n]); }
    root.updateMatrixWorld(true); part.Head.attach(part.Mark); const hands = { L: articulate(part.HandL), R: articulate(part.HandR) };
    if (hands.L) { part.HandL.attach(part.Book); part.HandR.attach(part.Quill); }
    root.traverse((o) => { const m = (o as THREE.Mesh).material as THREE.MeshStandardMaterial | undefined; if (m) { mirrors(m, m.name === "gem" ? 3.2 : 2.1); mats[m.name] = m; m.userData.glow ??= m.emissiveIntensity; } });
    for (const n of ["gem", "mark"]) mats[n] ??= Object.assign(new THREE.MeshStandardMaterial(), { userData: { glow: 0, mirror: 0 } });
    const page = unrolled(); root.add(page.group);
    return { root, part, mats, hands, page, headAt: part.Head.position.y };
    /* eslint-disable-next-line react-hooks/exhaustive-deps */
  }, [gltf]);
  const body = useRef<THREE.Group>(null), v = useMemo(() => ({ tip: new THREE.Vector3(), goal: new THREE.Vector3(), hand: new THREE.Vector3(), pos: REST.clone(), a: new THREE.Vector3(), b: new THREE.Vector3(), q: new THREE.Quaternion(), work: 0, turn: 0, look: 0, door: 0, rush: 0, mail: 0, open: 0, sort: 0, sorted: -99, held: 0, duty: 0, u: 0, up: false }), []);
  const awake = awakeOf("GEMMA");

  useFrame((s, dt) => {
    const step = Math.min(dt, 0.05), t = still ? 0 : s.clock.elapsedTime, L = live.current, ease = (k: number) => (still ? 1 : 1 - Math.exp(-step * k));
    GONE.value = still ? +inside : THREE.MathUtils.clamp(GONE.value + (inside ? step : -step) / 0.45, 0, 1); for (const o of sides.current.values()) o.visible = GONE.value < 1;
    const reads = isBoard(reading), slate = reads ? desks.get(reading)! : null; STAGE.reading = THREE.MathUtils.clamp(STAGE.reading + (still ? (reads ? 1 : -1) : (reads ? step : -step) / 0.35), 0, 1);
    // Behind the loading page every board gets its first words at once. From then on they are written by hand.
    if (!STAGE.written && STAGE.boards.value > 0 && lettered.current && [...desks.values()].every((d) => d.pages.length)) { for (const d of desks.values()) { d.shown = d.pages[0].key; d.since = now(); whole(d, font.current); } STAGE.written = true; }
    if (slate?.pen || (slate?.pages.length && !slate.pages.some((p) => p.key === slate.shown))) { if (!slate.pen) { slate.at = 0; slate.shown = slate.pages[0].key; } slate.pen = null; slate.clearing = 0; slate.since = now(); whole(slate, font.current, slate.pages.find((p) => p.key === slate.shown)); } // what is being read is finished at once, and nobody writes on it
    let busy: string | null = null;
    for (const [id, d] of desks) if (d.pen) busy = id;
    // One board at a time. New entries first; otherwise a page has its time and then makes room for the next one.
    const far = desks.get("great")!; // too far for Gemma to go each time: it is simply there
    if (STAGE.written && far.pages.length && far.shown !== far.pages[0].key) { far.shown = far.pages[0].key; whole(far, font.current); }
    if (!busy && !reads && STAGE.written && !L.sorting && v.sort < 0.02 && !L.hands && now() - v.sorted > 1.2) for (const [id, d] of desks) {
      if (id === "great" || !d.pages.length) continue;
      const held = inside || hot === "results" || hot === "needs", rest = 34 + 9 * [...desks.keys()].indexOf(id); // nothing changes under the pointer
      if (held && d.shown) { d.since = Math.max(d.since, now() - rest + 4); continue; }
      const page = d.pages[d.at], stale = d.shown !== "" && !d.pages.some((p) => p.key === d.shown), due = !still && d.pages.length > 1 && now() - d.since > rest && reading !== id;
      if (d.shown === page.key && !due && !stale) continue;
      if (due) d.at = (d.at + 1) % d.pages.length; else if (stale) d.at = 0;
      const next = d.pages[d.at];
      d.clearing = d.shown ? 0.45 : 0; d.shown = next.key; d.pen = new Pen(d.ctx, font.current); next.draw(d.pen); d.t = 0; d.long = still ? 0.001 : Math.min(7.5, Math.max(3.2, d.pen.length / 1500));
      busy = id; break;
    }
    if (busy) {
      const d = desks.get(busy)!;
      if (d.clearing > 0) { d.clearing -= step; d.ctx.globalCompositeOperation = "destination-out"; d.ctx.fillStyle = "rgb(0 0 0 / 0.16)"; d.ctx.fillRect(0, 0, W, H); d.ctx.globalCompositeOperation = "source-over"; if (d.clearing <= 0) d.ctx.clearRect(0, 0, W, H); d.tex.needsUpdate = true; }
      else {
        const was = Math.floor(d.t * d.long * 24); d.t = GONE.value === 1 ? 1 : Math.min(1, d.t + step / d.long);
        if (d.t === 1 || Math.floor(d.t * d.long * 24) !== was) { d.ctx.clearRect(0, 0, W, H); const tip = d.pen!.draw(d.ctx, d.t); d.tex.needsUpdate = true; v.tip.set(tip.x / W - 0.5, 0.5 - tip.y / H, 0); }
        if (d.t === 1) { d.pen = null; d.since = now(); }
      }
    }
    for (const b of BOARDS) { const x = u.get(b.id)!, order = BOARDS.indexOf(b) * 0.22; if (b.id !== "great") x.uGone.value = GONE.value; x.uShow.value = THREE.MathUtils.clamp((STAGE.boards.value - order) / 0.56, 0, 1); x.uAway.value += ((reading === b.id ? (desks.get(b.id)!.shown === "stars only" ? 0.45 : 1) : 0) - x.uAway.value) * ease(5); x.uHot.value += ((hot === b.id || reading === b.id ? 1 : 0) - x.uHot.value) * ease(9); }

    /* Gemma */
    const g = body.current!, at = busy ? BOARDS.find((b) => b.id === busy)! : null, writing = !!at && !!desks.get(busy!)?.pen;
    if (at) { const a = facing(at), inner = at.pos[0] > 0 ? -1 : 1, far = at.width * 0.5 + 0.45; v.goal.set(at.pos[0] + Math.cos(a) * inner * far + Math.sin(a) * 0.35, at.pos[1] - 0.95, at.pos[2] - Math.sin(a) * inner * far + Math.cos(a) * 0.35); }
    else v.goal.copy(REST);
    const poke = still ? 9 : now() - (L.poke.GEMMA ?? -99), whirl = Math.exp(-poke * 1.5) * (poke < 6 ? 1 : 0);
    v.pos.lerp(v.goal, ease(1.7));
    // To the door and back: round behind the chairs, quickly and without a jerk, wherever the way begins.
    const mail = still ? null : L.hands, to = mail ? 1 : 0, w = mail ? 4.4 : 3; v.rush += ((to - v.door) * w * w - 2 * w * v.rush) * step; v.door += v.rush * step; if (!mail && v.door < 0.0005) v.door = v.rush = 0;
    const way = THREE.MathUtils.clamp(v.door, 0, 1); ROUND.getPoint(way, g.position).addScaledVector(v.a.subVectors(v.pos, REST), 1 - way);
    g.position.y += Math.sin(t * 1.1) * 0.05 * (1 - 0.7 * way) + (poke < 1.2 ? Math.sin((poke / 1.2) * Math.PI) * 0.35 : 0);
    v.mail += ((mail ? 1 : 0) - v.mail) * ease(8);
    const speed = v.a.copy(v.goal).sub(v.pos); if (way > 0) speed.set(-v.rush * 2.4, 0, v.rush * 0.8);
    let want = Math.atan2(HOME.pos.x - g.position.x, HOME.pos.z - g.position.z) * 0.9 + (writing ? (at!.pos[0] > 0 ? 0.55 : -0.55) : 0);
    if (mail) want = mail.toss > 0.3 ? 1.15 : mail.read > 0.3 ? 0.45 : Math.atan2(mail.at.x - g.position.x, mail.at.z - g.position.z); // to the door, to the letter, to the orb
    v.turn += Math.atan2(Math.sin(want - v.turn), Math.cos(want - v.turn)) * ease(mail ? 8 : 3); v.work += (((L.sorting || L.busy) && !mail ? (L.sorting ? 1 : 0.6) : 0) - v.work) * ease(2.5);
    g.rotation.set(THREE.MathUtils.clamp(speed.z * 0.06, -0.2, 0.2) + (mail ? 0.16 * mail.toss : 0), v.turn + (poke < 1.2 ? (1 - (1 - poke / 1.2) ** 3) * Math.PI * 2 : 0), THREE.MathUtils.clamp(-speed.x * 0.09, -0.32, 0.32));
    part.Body.rotation.z = Math.sin(t * 0.9) * 0.04; part.Head.position.y = headAt + Math.sin(t * 1.3 + 1) * 0.018;
    const bent = Math.max(v.open, mail?.read ?? 0);
    part.Head.rotation.set((writing ? -0.05 : 0.04) + 0.30 * bent, (writing ? (at!.pos[0] > 0 ? 0.35 : -0.35) : Math.sin(t * 0.4) * 0.25) * (1 - bent) + 0.14 * Math.sin(t * 2.4) * bent, Math.sin(t * 0.7) * 0.05);
    g.scale.setScalar(Math.max(0.001, SCALE * THREE.MathUtils.smoothstep(awake.value * (1 - STAGE.reading), 0, 1))); g.updateMatrixWorld();

    /* A scroll drifts by, is taken, unrolled and read, rolled up again, and goes to its place on the shelf. */
    // While Merlin audits she writes a few lines in her book, takes a scroll, reads it through and sends it up to the orb, and begins again.
    const audits = !still && L.busy && !L.sorting && !mail && !writing; v.duty += ((audits ? 1 : 0) - v.duty) * ease(3); v.u = audits || v.sort > 0 ? v.u + step : 0; if (v.u > 9.5 && v.sort <= 0) v.u = 0;
    const scribe = v.duty * (1 - Math.min(1, v.sort * 1.5)) * THREE.MathUtils.smoothstep(v.u, 0.3, 1.1), wanted = !mail && !writing && (L.sorting || (audits && v.u > 5 && v.u < 7.6)); if (wanted && v.sort <= 0) v.up = !L.sorting; if (wanted && v.sort <= 0 && now() - v.sorted > 1.4) v.sort = 0.001;
    if (v.sort > 0) { v.sort = Math.min(1, v.sort + step / 0.8); const read = wanted && v.sort >= 1; v.held = read ? v.held + step : v.held; v.open += ((v.sort >= 1 && (read || v.held < 1.6) ? 1 : 0) - v.open) * ease(5); if (v.sort >= 1 && !read) v.held += step; if (v.sort >= 1 && !wanted && v.held > 1.6 && v.open < 0.04) { v.sort = v.held = v.open = 0; v.sorted = now(); if (v.up) { g.localToWorld(v.a.set(0, 0.72, 0.42)); spray(v.a, { hue: HUE, n: 14, speed: 0.6, wide: 1, life: 0.6, fall: 0.3 }); send(v.a, HUE); } else whoosh(0.7); } }
    const gone = now() - v.sorted, take = v.sort > 0 ? v.sort * v.sort * (3 - 2 * v.sort) : 0, both = Math.max(take, 0);
    page.group.visible = v.open > 0.02; page.set(v.open); page.group.position.set(0, 0.70 + 0.01 * Math.sin(t * 1.6), 0.40);
    for (let i = 0; i < 4; i++) { // the others keep drifting, slowly, each on a ring of its own
      const o = part[`Scroll${i}`], a = t * (0.13 + 0.025 * i) + 0.5 * Math.sin(t * 0.9 + i) * v.duty + 5 * whirl + (i * Math.PI) / 2, r = 0.52 + 0.05 * Math.sin(t * 0.31 + i * 2) + 0.25 * whirl;
      o.position.set(Math.cos(a) * r, 0.38 + 0.17 * (i % 2) + Math.sin(t * 0.55 + i * 1.7) * 0.07, Math.sin(a) * r); o.rotation.set(0.18 * Math.sin(t * 0.4 + i), -a + 0.3 * Math.sin(t * 0.23 + i * 3), 0.2 + 0.15 * Math.sin(t * 0.5 + i)); o.scale.setScalar(1); o.visible = true;
      if (i) continue;
      if (take > 0) { o.position.lerp(v.b.set(0, 0.70, 0.40), take); o.rotation.set(o.rotation.x * (1 - take), o.rotation.y * (1 - take) + Math.round(o.rotation.y / Math.PI) * Math.PI * take, o.rotation.z * (1 - take) + (Math.PI / 2) * 0 * take); o.visible = v.open < 0.06; }
      else if (gone < 1.5) { const k = Math.min(1, gone / 1.1), e = k * k * (3 - 2 * k); g.worldToLocal(v.a.copy(v.up ? ORB : PLACE)); o.position.set(0, 0.70, 0.40).lerp(v.a, e); o.position.y += 0.9 * Math.sin(e * Math.PI); o.rotation.set(e * 6.28, 0, e * 1.2); if (v.up) o.scale.setScalar(Math.max(0.001, 1 - e * e)); o.visible = k < 1; }
      else o.scale.setScalar(THREE.MathUtils.smoothstep(gone, 1.5, 2.3)); // a new one comes into the ring
    }
    for (let i = 0; i < 4; i++) { const o = part[`Scroll${i}`], k = o.scale.x * (1 - v.mail); o.scale.setScalar(Math.max(0.001, k)); o.visible &&= k > 0.02; } // out of the way of a letter

    const hand = part.HandR.position, pull = mail ? mail.k : 0;
    if (writing && desks.get(busy!)!.clearing <= 0 && !mail && way < 0.05 && v.pos.distanceTo(v.goal) < 0.9) { panels.current.get(busy!)!.localToWorld(v.hand.copy(v.tip).multiply(v.a.set(at!.width, at!.height, 1)).setZ(0.03)); g.worldToLocal(v.hand).sub(HAND); hand.lerp(v.hand, ease(22)); }
    else hand.lerp(v.hand.set(0.33, 0.505 + Math.sin(t * 1.3) * 0.03, 0.1), ease(4));
    part.HandL.position.lerp(v.hand.set(-0.33, 0.505 + Math.sin(t * 1.1 + 2) * 0.03, 0.1), ease(4));
    if (scribe > 0.001) { // the book is held before her, and the quill runs along its lines
      const x = (t * 0.62) % 1, line = Math.floor(t * 0.62) % 5, run = x < 0.84 ? x / 0.84 : 1 - (x - 0.84) / 0.16, lift = x > 0.84 ? 0.02 * Math.sin(((x - 0.84) / 0.16) * Math.PI) : 0.004 * Math.max(0, Math.sin(t * 24));
      part.HandL.position.lerp(v.hand.set(-0.05, 0.50, 0.30), scribe); v.b.set(-0.12 + 0.14 * run, 0.585 + lift, 0.335 + 0.018 * line + 0.004 * Math.sin(t * 27)).sub(HAND); hand.lerp(v.b, scribe); part.Head.rotation.x += 0.30 * scribe; part.Head.rotation.y = part.Head.rotation.y * (1 - scribe) + (0.10 * run - 0.12) * scribe;
      if (x < 0.84 && Math.random() < step * 16) spray(g.localToWorld(v.a.copy(v.b).add(HAND)), { hue: "#8fc4ff", n: 1, speed: 0.22, wide: 0.8, life: 0.7, size: 0.006, fall: 0.2 });
    }
    for (const [h, side] of [[part.HandL, -1], [part.HandR, 1]] as const) {
      h.rotation.set(0, 0, 0);
      if (both > 0) { h.position.lerp(v.hand.set(side * 0.165, 0.70 + (side * 0.005), 0.33), both); h.rotation.set(-0.5 * both, -side * 0.5 * both, side * 0.9 * both); }
      if (pull > 0) { // a hand at each edge of the letter, open until it is there
        g.worldToLocal(v.hand.set(side * 0.27, -0.02, -0.02).applyQuaternion(mail!.face).add(mail!.at)); h.position.lerp(v.hand, pull); h.rotation.set(-0.35 * pull, -side * 0.7 * pull, side * 0.9 * pull);
      }
      if (mail) h.position.y += 0.10 * mail.toss;
    }
    const near = pull * (mail!?.read > 0 || (mail && mail.at.distanceTo(g.position) < 1.2 && pull > 0.95) ? 1 : 0.15);
    grip(hands.R, Math.max(writing ? 0.55 : 0.4, 0.8 * near, 0.6 * both) * (1 - 0.9 * (mail?.toss ?? 0)), ease(14)); grip(hands.L, Math.max(0.12 + 0.08 * Math.sin(t * 0.8), 0.8 * near, 0.6 * both) * (1 - 0.9 * (mail?.toss ?? 0)), ease(14)); flex(hands.L); flex(hands.R);
    const full = 1 - Math.max(v.mail, both); for (const o of [part.Book, part.Quill]) { o.scale.setScalar(Math.max(0.001, full)); o.visible = full > 0.02; } // put away while the hands are full
    mats.gem.emissiveIntensity = mats.gem.userData.glow * awake.value * (1 + 0.15 * Math.sin(t * 1.7) + v.work * (1.6 + 1.1 * Math.sin(t * 6)) + 2.5 * whirl + (hot === "GEMMA" ? 0.9 : 0));
    mats.mark.emissiveIntensity = mats.mark.userData.glow * awake.value * (1 + 0.6 * v.work + whirl);
    if (poke < 0.4 && poke >= 0 && L.poke.GEMMA !== v.look) { v.look = L.poke.GEMMA!; L.spark = { at: now(), pos: g.position.clone().setY(g.position.y + 0.9), hue: "#6aa8ff", wide: 1, kind: 7 }; shimmer(); }
    g.visible = awake.value * (1 - STAGE.reading) > 0.01; atWork("GEMMA", g.localToWorld(v.a.set(0, 0.72, 0.42)), HUE, writing || mail ? 0 : v.duty);
    for (const m of Object.values(mats)) m.envMapIntensity = m.userData.mirror * Math.max(0.05, awake.value);
    placeTag("card-GEMMA", v.a.copy(g.position).setY(g.position.y + 1.55), s.camera, s.size);
    if (hot === "GEMMA") placeTag("name", v.a, s.camera, s.size);
  });

  return (
    <>
      {BOARDS.map((b, i) => { const s = frames.sets[i], m = b.id === "great" ? frames.mats : frames.side; return (
        <group key={b.id} ref={(o) => { if (o && b.id !== "great") sides.current.set(b.id, o); }} position={b.pos} rotation={[0, facing(b), 0]} onPointerOver={(e) => { e.stopPropagation(); if (!inside) onHover(b.id, true); }} onPointerOut={() => onHover(b.id, false)} onClick={(e) => { e.stopPropagation(); onPick(b.id); }}>
          <mesh geometry={s.oak} material={m.oak} renderOrder={1.5} /><mesh geometry={s.iron} material={m.iron} renderOrder={1.5} /><mesh geometry={s.chalk} material={m.chalk} renderOrder={1.5} /><mesh geometry={s.slate} material={m.slate} position-z={0.012} renderOrder={1.5} />
          <mesh ref={(o) => { if (o) panels.current.set(b.id, o); }} position-z={0.016} renderOrder={2.5}>
            <planeGeometry args={[b.width, b.height]} />
            <Shader vertexShader={GLASS_VERT} fragmentShader={CHALK_FRAG} uniforms={u.get(b.id)!} transparent depthWrite={false} />
          </mesh>
        </group>
      ); })}
      <group ref={body} name="gemma" onPointerOver={(e) => { e.stopPropagation(); onHover("GEMMA", true); }} onPointerOut={() => onHover("GEMMA", false)} onClick={(e) => { e.stopPropagation(); live.current.poke.GEMMA = now(); onPick("GEMMA"); }}>
        <mesh visible={false} position={[0, 0.55, 0]}><capsuleGeometry args={[0.42, 1.0, 4, 10]} /></mesh>{/* somewhere to click: she is thin, and the orb is right behind */}
        <primitive object={root} />
      </group>
    </>
  );
}
