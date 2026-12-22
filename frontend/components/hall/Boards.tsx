"use client";

import { useFrame, useLoader, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { BLANK, nameIn, type AgentInfo, type Look } from "../agents";
import { verdictOf, type Entry } from "./entry";
import { pretty, readFigure } from "./figure";
import { now, type Live } from "./live";
import Shader from "./Shader";
import { BOARD_FRAG, GLASS_VERT } from "./shaders";
import { Pen, sketchFigure, sketchPanel, type Ink } from "./sketch";
import { awakeOf, mirrors, placeTag, STAGE, withDraco } from "./stage";
import { HOME, type Pose } from "./view";

const SIZE = 50, W = 1024, H = 720, INK: Ink = { line: "#e8c48a", text: "#ffe9c4", faint: "#e8c48a30", series: ["#c98a2e", "#5b9be6", "#a98be0", "#6fae7a", "#d0707a"] }, DIM = "#d9b27c";
export interface BoardAt { id: string; pos: [number, number, number]; width: number; label: string }
/** Two hang in the dark behind the council, one by the right wall. */
export const BOARDS: BoardAt[] = [
  { id: "figures", pos: [-4.05, 3.55, -13.2], width: 2.95, label: "Figures from the latest entries" },
  { id: "tally", pos: [4.05, 3.55, -13.2], width: 2.95, label: "Entries by time, agent and audit" },
  { id: "latest", pos: [5.25, 2.8, -9.3], width: 2.2, label: "The latest entries" },
];
const facing = (b: BoardAt) => Math.atan2(HOME.pos.x - b.pos[0], HOME.pos.z - b.pos[2]) * 0.92;
/** Where to stand to read one. */
export function boardPose(id: string): Pose | null {
  const b = BOARDS.find((x) => x.id === id);
  if (!b) return null;
  const at = new THREE.Vector3(...b.pos), a = facing(b), far = b.width * 1.02;
  return { pos: new THREE.Vector3(at.x + Math.sin(a) * far, at.y + 0.05, at.z + Math.cos(a) * far), at };
}

/* ---------- what is written on them: only what the records say ---------- */
interface Page { key: string; entry?: string; draw: (p: Pen) => void }
const heading = (p: Pen, s: string, note?: string) => {
  p.text(p.wrap(s, 66, W - 100, 1, 600)[0], 50, 84, 66, "#ffd894", "left", 600);
  if (note) p.text(p.wrap(note, 40, W - 100, 1)[0], 50, 132, 40, DIM);
  p.stroke([[54, note ? 152 : 106], [W - 54, note ? 152 : 106]], INK.line, 2.5, 0.4);
};
const ago = (at: string | null) => {
  if (!at) return "";
  const d = new Date(at), m = (Date.now() - d.getTime()) / 60000;
  return m < 1 ? "just now" : m < 60 ? `${Math.floor(m)} min ago` : m < 1440 ? `${Math.floor(m / 60)} h ago` : d.toLocaleDateString(undefined, { day: "numeric", month: "short" });
};
const bars = (x: string[], y: number[]) => ({ traces: [{ type: "bar", name: "", x, y, base: null, text: null, mode: "", xa: "x", ya: "y" }], caption: "", range: null });

function pagesOf(all: Entry[], agents: AgentInfo[] | null): Record<string, Page[]> {
  const who = (e: Entry) => nameIn(agents, e.source_agent).replace(/^./, (c) => c.toUpperCase()), out: Record<string, Page[]> = { figures: [], tally: [], latest: [] };
  if (!all.length) { const none: Page = { key: "none", draw: (p) => { heading(p, "No entries yet"); p.text("The first one will be drawn here.", 54, 190, SIZE, DIM); } }; return { figures: [none], tally: [none], latest: [none] }; }

  // The latest entries that came with a chart or with figures of their own.
  for (const e of all) {
    if (out.figures.length === 4) break;
    const f = readFigure(e.plotly_chart), nums = e.metrics.filter((m) => typeof m.value === "number" && Number.isFinite(m.value) && m.label);
    const note = `${who(e)}, ${ago(e.created_at)}${verdictOf(e.audit_status).audited ? "" : ", not audited yet"}`;
    if (f) out.figures.push({ key: `f${e.id}${e.audit_status}`, entry: e.id, draw: (p) => { heading(p, f.title || e.title, note); sketchFigure(p, f.panels.slice(0, 2), { x: 54, y: 176, w: W - 108, h: H - 206 }, INK, 32); } });
    else if (nums.length) out.figures.push({ key: `m${e.id}${e.audit_status}`, entry: e.id, draw: (p) => {
      heading(p, e.title, note);
      const four = nums.slice(0, 4), one = four.length === 1;
      four.forEach((m, i) => { const x = 54 + (i % 2) * 470, y = 270 + Math.floor(i / 2) * 250; const big = one ? 140 : 98, n = `${pretty(m.value)}${m.unit === "%" || m.unit === "°" ? m.unit : ""}`, wide = p.width(n, big, 600); p.text(n, x, y + (one ? 40 : 0), big, "#ffc873", "left", 600); if (m.unit && !/^(%|°)$/.test(m.unit)) p.text(p.wrap(m.unit, 44, Math.max(60, (one ? W - 108 : 440) - wide - 14), 1)[0], x + wide + 14, y + (one ? 40 : 0), 44, INK.text); p.wrap(m.label, 38, one ? W - 108 : 420, 3).forEach((l, k) => p.text(l, x, y + (one ? 100 : 52) + k * 42, 38, INK.text)); });
    } });
  }
  if (!out.figures.length) out.figures.push({ key: "nofig", draw: (p) => { heading(p, "No figures yet"); p.text("Entries with numbers or a chart appear here.", 54, 190, SIZE, DIM); } });

  // When they came: by day, or in three-hour steps while the whole log is younger than three days.
  const times = all.map((e) => new Date(e.created_at ?? 0)).filter((d) => d.getTime() > 0), newest = Math.max(...times.map(Number)), oldest = Math.min(...times.map(Number));
  const byDay = newest - oldest > 2 * 864e5, step = byDay ? 864e5 : 108e5, floor = (d: Date) => { const f = new Date(d); if (byDay) f.setHours(0, 0, 0, 0); else f.setHours(Math.floor(f.getHours() / 3) * 3, 0, 0, 0); return f.getTime(); };
  const last = floor(new Date(newest)), slots = Array.from({ length: 8 }, (_, i) => floor(new Date(last - (7 - i) * step + (byDay ? 36e5 * 12 : 0)))), counts = slots.map((s) => times.filter((t) => floor(t) === s).length);
  const names = slots.map((s, i) => { const d = new Date(s); return byDay ? d.toLocaleDateString(undefined, { day: "numeric", month: "short" }) : `${String(d.getHours()).padStart(2, "0")}:00${i === 0 || d.getHours() < 3 ? `\n${d.toLocaleDateString(undefined, { day: "numeric", month: "short" })}` : ""}`; });
  out.tally.push({ key: `t${counts}${last}`, draw: (p) => { heading(p, "When entries arrived", byDay ? "Per day, last eight days with the newest" : "Every three hours, up to the newest entry"); sketchPanel(p, bars(names, counts), { x: 54, y: 170, w: W - 108, h: H - 200 }, INK, 34); } });

  const list = (title: string, note: string, rows: [string, number, string?][]) => (p: Pen) => {
    heading(p, title, note);
    const top = Math.max(...rows.map((r) => r[1]), 1), pitch = Math.min(108, (H - 200) / rows.length), left = 54 + Math.max(...rows.map((r) => p.width(r[0], SIZE))) + 30;
    rows.forEach(([name, n, mark], i) => {
      const y = 190 + i * pitch, w = ((W - 140 - left) * n) / top, h = Math.min(50, pitch * 0.6);
      p.text(name, left - 30, y + h * 0.5 + 15, SIZE, INK.text, "right");
      p.stroke([[left, y - 8], [left, y + h + 8]], INK.line, 3);
      if (n) { p.stroke([[left, y], [left + w, y], [left + w, y + h], [left, y + h]], INK.series[0], 4); const z: [number, number][] = []; for (let d = 18, k = 0; d < w + h; d += 18, k++) { const a: [number, number] = [left + Math.max(0, d - h), y + Math.min(h, d)], b: [number, number] = [left + Math.min(w, d), y + Math.max(0, d - w)]; z.push(...(k % 2 ? [b, a] : [a, b])); } if (z.length > 1) p.stroke(z, INK.series[0], 2.6, 0.16); }
      p.text(`${n}${mark ? ` ${mark}` : ""}`, left + w + 18, y + h * 0.5 + 15, SIZE, INK.text, "left", 600);
    });
  };
  const per = new Map<string, number>(); for (const e of all) per.set(who(e), (per.get(who(e)) ?? 0) + 1);
  const ranked = [...per].sort((a, b) => b[1] - a[1]), many: [string, number][] = ranked.length > 6 ? [...ranked.slice(0, 5), ["Others", ranked.slice(5).reduce((a, r) => a + r[1], 0)]] : ranked;
  out.tally.push({ key: `a${JSON.stringify(many)}`, draw: list("Who wrote them", `${all.length} ${all.length === 1 ? "entry" : "entries"} in all`, many) });
  const said = new Map<string, number>([["Not audited yet", 0], ["Verified", 0], ["Discrepancy found", 0]]); for (const e of all) { const v = verdictOf(e.audit_status).say; said.set(v, (said.get(v) ?? 0) + 1); }
  out.tally.push({ key: `v${JSON.stringify([...said])}`, draw: list("What the audits found", "Entries by audit result", [...said]) });

  const five = all.slice(0, 5);
  out.latest.push({ key: `l${five.map((e) => e.id + e.audit_status)}`, entry: five[0].id, draw: (p) => {
    heading(p, "Latest entries");
    five.forEach((e, i) => { const y = 164 + i * 112; p.ring(74, y - 14, 9, INK.series[0], 4, i ? undefined : INK.series[0]); p.text(p.wrap(e.title, SIZE, W - 160, 1)[0], 106, y, SIZE, INK.text); p.text(`${who(e)}, ${ago(e.created_at)}`, 106, y + 42, 35, DIM); });
  } });
  return out;
}

/* ---------- Gemma, who writes them ---------- */
const HAND = new THREE.Vector3(-0.045, -0.085, 0.125); // from the right glove to the tip of the quill
const REST = new THREE.Vector3(0, 0.92, -9.1), SCALE = 1.18;
/** The blank figure as Gemma: smaller, since it floats, and in a warm grey of its own. */
function blank(from: THREE.Object3D) {
  const inner = from.clone(true), root = new THREE.Group();
  inner.traverse((o) => { const mesh = o as THREE.Mesh; if (!mesh.isMesh) return; const m = (mesh.material as THREE.MeshStandardMaterial).clone(); if (m.name === "tint") m.color.set("#3b3328"); if (m.name === "tinttrim") m.color.set("#d9b06a"); if (m.name === "tintglow") { m.color.set("#ffd894"); m.emissive.set("#ffd894"); } mesh.material = m; });
  inner.scale.setScalar(0.62); root.add(inner); return root;
}
interface Desk { ctx: CanvasRenderingContext2D; tex: THREE.CanvasTexture; pages: Page[]; at: number; shown: string; pen: Pen | null; t: number; long: number; since: number; clearing: number }

export default function Boards({ look, records, agents, live, still, hot, reading, onHover, onPick }: { look: Look; records: Entry[] | null; agents: AgentInfo[] | null; live: React.RefObject<Live>; still: boolean; hot: string | null; reading: string | null; onHover: (id: string, over: boolean) => void; onPick: (id: string, entry?: string) => void }) {
  const gltf = useLoader(GLTFLoader, look.url, withDraco), aniso = useThree((s) => s.gl.capabilities.getMaxAnisotropy());
  const desks = useMemo(() => new Map(BOARDS.map((b): [string, Desk] => {
    const c = document.createElement("canvas"); c.width = W; c.height = H;
    const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.NoColorSpace; tex.anisotropy = Math.min(8, aniso);
    return [b.id, { ctx: c.getContext("2d")!, tex, pages: [], at: 0, shown: "", pen: null, t: 0, long: 1, since: 0, clearing: 0 }];
  })), [aniso]);
  const u = useMemo(() => new Map(BOARDS.map((b) => [b.id, { uTex: { value: desks.get(b.id)!.tex }, uShow: { value: 0 }, uTime: { value: 0 }, uHot: { value: 0 } }])), [desks]);
  const font = useRef("serif"), panels = useRef(new Map<string, THREE.Mesh>());
  useEffect(() => { font.current = getComputedStyle(document.querySelector("main")!).getPropertyValue("--font-hand") || "serif"; }, []);
  useEffect(() => { if (!records) return; const p = pagesOf(records, agents); for (const [id, d] of desks) { d.pages = p[id]; if (d.at >= d.pages.length) d.at = 0; } }, [records, agents, desks]);

  const { root, part, mats, headAt } = useMemo(() => {
    const root = look === BLANK ? blank(gltf.scene) : gltf.scene, part: Record<string, THREE.Object3D> = {}, mats: Record<string, THREE.MeshStandardMaterial> = {};
    for (const n of ["Body", "Head", "Mark", "HandL", "HandR", "Scroll0", "Scroll1", "Scroll2", "Scroll3"]) { part[n] = root.getObjectByName(n) ?? new THREE.Object3D(); if (!part[n].parent) root.add(part[n]); }
    root.updateMatrixWorld(true); part.Head.attach(part.Mark);
    root.traverse((o) => { const m = (o as THREE.Mesh).material as THREE.MeshStandardMaterial | undefined; if (m) { mirrors(m, m.name === "gem" ? 3.2 : 2.1); mats[m.name] = m; m.userData.glow ??= m.emissiveIntensity; } });
    for (const n of ["gem", "mark"]) mats[n] ??= Object.assign(new THREE.MeshStandardMaterial(), { userData: { glow: 0, mirror: 0 } });
    return { root, part, mats, headAt: part.Head.position.y };
    /* eslint-disable-next-line react-hooks/exhaustive-deps */
  }, [gltf]);
  const body = useRef<THREE.Group>(null), v = useMemo(() => ({ tip: new THREE.Vector3(), goal: new THREE.Vector3(), hand: new THREE.Vector3(), pos: REST.clone(), a: new THREE.Vector3(), work: 0, turn: 0, look: 0 }), []);
  const awake = awakeOf("GEMMA");

  useFrame((s, dt) => {
    const step = Math.min(dt, 0.05), t = still ? 0 : s.clock.elapsedTime, L = live.current, ease = (k: number) => (still ? 1 : 1 - Math.exp(-step * k));
    let busy: string | null = null;
    for (const [id, d] of desks) if (d.pen) busy = id;
    // One board at a time. New entries first; otherwise a page has its time and then makes room for the next one.
    if (!busy && STAGE.boards.value > 0.9 && !L.sorting) for (const [id, d] of desks) {
      if (!d.pages.length) continue;
      const page = d.pages[d.at], stale = d.shown !== "" && !d.pages.some((p) => p.key === d.shown), due = !still && d.pages.length > 1 && now() - d.since > 34 + 9 * [...desks.keys()].indexOf(id) && reading !== id;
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
        const was = Math.floor(d.t * d.long * 24); d.t = Math.min(1, d.t + step / d.long);
        if (d.t === 1 || Math.floor(d.t * d.long * 24) !== was) { d.ctx.clearRect(0, 0, W, H); const tip = d.pen!.draw(d.ctx, d.t); d.tex.needsUpdate = true; v.tip.set(tip.x / W - 0.5, 0.5 - tip.y / H, 0); }
        if (d.t === 1) { d.pen = null; d.since = now(); }
      }
    }
    for (const b of BOARDS) { const x = u.get(b.id)!, order = BOARDS.indexOf(b) * 0.22; x.uShow.value = THREE.MathUtils.clamp((STAGE.boards.value - order) / 0.56, 0, 1); if (!still) x.uTime.value = t; x.uHot.value += ((hot === b.id || reading === b.id ? 1 : 0) - x.uHot.value) * ease(9); }

    /* Gemma */
    const g = body.current!, at = busy ? BOARDS.find((b) => b.id === busy)! : null, writing = !!at && !!desks.get(busy!)?.pen;
    if (at) { const a = facing(at), inner = at.pos[0] > 0 ? -1 : 1, far = at.width * 0.5 + 0.45; v.goal.set(at.pos[0] + Math.cos(a) * inner * far + Math.sin(a) * 0.35, at.pos[1] - 0.95, at.pos[2] - Math.sin(a) * inner * far + Math.cos(a) * 0.35); }
    else v.goal.copy(REST);
    const poke = still ? 9 : now() - (L.poke.GEMMA ?? -99), whirl = Math.exp(-poke * 1.5) * (poke < 6 ? 1 : 0);
    v.pos.lerp(v.goal, ease(1.7));
    g.position.copy(v.pos); g.position.y += Math.sin(t * 1.1) * 0.05 + (poke < 1.2 ? Math.sin((poke / 1.2) * Math.PI) * 0.35 : 0);
    const speed = v.a.copy(v.goal).sub(v.pos), want = Math.atan2(HOME.pos.x - v.pos.x, HOME.pos.z - v.pos.z) * 0.9 + (writing ? (at!.pos[0] > 0 ? 0.55 : -0.55) : 0);
    v.turn += (want - v.turn) * ease(3); v.work += ((L.sorting ? 1 : 0) - v.work) * ease(2.5);
    g.rotation.set(THREE.MathUtils.clamp(speed.z * 0.06, -0.2, 0.2), v.turn + (poke < 1.2 ? (1 - (1 - poke / 1.2) ** 3) * Math.PI * 2 : 0), THREE.MathUtils.clamp(-speed.x * 0.09, -0.32, 0.32));
    part.Body.rotation.z = Math.sin(t * 0.9) * 0.04; part.Head.position.y = headAt + Math.sin(t * 1.3 + 1) * 0.018;
    part.Head.rotation.set(writing ? -0.05 : 0.04, writing ? (at!.pos[0] > 0 ? 0.35 : -0.35) : Math.sin(t * 0.4) * 0.25, Math.sin(t * 0.7) * 0.05);
    const hand = part.HandR.position;
    if (writing && desks.get(busy!)!.clearing <= 0 && v.pos.distanceTo(v.goal) < 0.9) { panels.current.get(busy!)!.localToWorld(v.hand.copy(v.tip).multiply(v.a.set(at!.width, (at!.width * H) / W, 1)).setZ(0.03)); g.updateMatrixWorld(); g.worldToLocal(v.hand).sub(HAND); hand.lerp(v.hand, ease(22)); }
    else hand.lerp(v.hand.set(0.33, 0.505 + Math.sin(t * 1.3) * 0.03, 0.1), ease(4));
    part.HandL.position.set(-0.33, 0.505 + Math.sin(t * 1.1 + 2) * 0.03, 0.1);
    for (let i = 0; i < 4; i++) { const o = part[`Scroll${i}`], a = t * (0.35 + 2.6 * v.work + 5 * whirl) + (i * Math.PI) / 2, r = 0.5 + 0.1 * v.work + 0.25 * whirl; v.look = r; o.position.set(Math.cos(a) * r, 0.36 + 0.16 * (i % 2) + Math.sin(t * 1.2 + i * 1.7) * 0.05 + 0.35 * v.work * (i % 2 ? 1 : 0.4), Math.sin(a) * r); o.rotation.set(0, -a, 0.2); }
    mats.gem.emissiveIntensity = mats.gem.userData.glow * awake.value * (1 + 0.15 * Math.sin(t * 1.7) + v.work * (1.6 + 1.1 * Math.sin(t * 6)) + 2.5 * whirl + (hot === "GEMMA" ? 0.9 : 0));
    mats.mark.emissiveIntensity = mats.mark.userData.glow * awake.value * (1 + 0.6 * v.work + whirl);
    g.scale.setScalar(SCALE * THREE.MathUtils.smoothstep(awake.value, 0, 1)); g.visible = awake.value > 0.01;
    for (const m of Object.values(mats)) m.envMapIntensity = m.userData.mirror * Math.max(0.05, awake.value);
    placeTag("card-GEMMA", v.a.copy(g.position).setY(g.position.y + 1.55), s.camera, s.size);
    if (hot === "GEMMA") placeTag("name", v.a, s.camera, s.size);
  });

  return (
    <>
      {BOARDS.map((b) => (
        <mesh key={b.id} ref={(m) => { if (m) panels.current.set(b.id, m); }} position={b.pos} rotation={[0, facing(b), 0]} renderOrder={2.5}
          onPointerOver={(e) => { e.stopPropagation(); onHover(b.id, true); }} onPointerOut={() => onHover(b.id, false)}
          onClick={(e) => { e.stopPropagation(); const d = desks.get(b.id)!; onPick(b.id, d.pages[d.at]?.entry); }}>
          <planeGeometry args={[b.width, (b.width * H) / W]} />
          <Shader vertexShader={GLASS_VERT} fragmentShader={BOARD_FRAG} uniforms={u.get(b.id)!} transparent depthWrite={false} />
        </mesh>
      ))}
      <group ref={body} onPointerOver={(e) => { e.stopPropagation(); onHover("GEMMA", true); }} onPointerOut={() => onHover("GEMMA", false)} onClick={(e) => { e.stopPropagation(); onPick("GEMMA"); }}>
        <primitive object={root} />
      </group>
    </>
  );
}
