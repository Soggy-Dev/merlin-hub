import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { CRYSTAL_FRAG, CRYSTAL_VERT, GLASS_VERT, MOLTEN_FRAG, MOLTEN_VERT, PANE_FRAG, SLAB_FRAG, SLAB_VERT, TICKER_FRAG, TICKER_VERT } from "../glow";
import { ROOM } from "../safe";
import { BELT, flowPlot, layout, linePlot, monthsOf, panes, Pen, strip, tint, trendPlot, worthPlot, write, type Fonts, type Piece, type Wall } from "./pieces";

/** From the wall's own measures (along, up, off the wall) to the room. */
export const onWall = (s: number, y: number, off = 0, to = new THREE.Vector3()) => { const a = s / ROOM.r, r = ROOM.r - off; return to.set(ROOM.x + r * Math.cos(a), y, ROOM.z + r * Math.sin(a)); };
const FACE = 0.045; // how far the slabs stand off the stone
type Out = { pos: number[]; [name: string]: number[] };
const geo = (o: Out, sizes: Record<string, number>, index?: number[]) => { const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(o.pos, 3)); for (const [k, n] of Object.entries(sizes)) g.setAttribute(k, new THREE.Float32BufferAttribute(o[k], n)); if (index) g.setIndex(index); return g; };
/** A sheet that follows the curve, with `put` called for every corner (0 to 1 both ways). */
function sheet(o: Out, index: number[], s: number, y: number, w: number, h: number, off: number, put: (u: number, v: number) => void) { const n = Math.max(1, Math.ceil(w / 0.16)), base = o.pos.length / 3, p = new THREE.Vector3(); for (let i = 0; i <= n; i++) for (const v of [0, 1]) { onWall(s + (w * i) / n, y + h * v, off, p); o.pos.push(p.x, p.y, p.z); put(i / n, v); } for (let i = 0; i < n; i++) { const a = base + i * 2; index.push(a, a + 2, a + 1, a + 1, a + 2, a + 3); } }
/** A bar that follows the curve. */
const bar = (s: number, y: number, w: number, h: number, from: number, to: number) => { const g = new THREE.BoxGeometry(w, h, to - from, Math.max(1, Math.ceil(w / 0.16)), 1, 1).toNonIndexed(), p = g.getAttribute("position"), v = new THREE.Vector3(); g.deleteAttribute("uv"); for (let i = 0; i < p.count; i++) { onWall(s + w / 2 + p.getX(i), y + h / 2 + p.getY(i), (from + to) / 2 - p.getZ(i), v); p.setXYZ(i, v.x, v.y, v.z); } const idx = p.array as Float32Array; for (let i = 0; i < idx.length; i += 9) for (let k = 0; k < 3; k++) { const t = idx[i + 3 + k]; idx[i + 3 + k] = idx[i + 6 + k]; idx[i + 6 + k] = t; } g.computeVertexNormals(); return g; };

const shader = (vertexShader: string, fragmentShader: string, uniforms: Record<string, THREE.IUniform>, more: THREE.ShaderMaterialParameters = {}) => { const m = new THREE.ShaderMaterial({ vertexShader, fragmentShader, toneMapped: false, ...more }); m.uniforms = uniforms; return m; };
/** Sharp enough for a big screen, and no sharper: the sides are nearer to the viewer than the middle. */
const FINE = { near: 440, far: 340 }, STRIP = 256;
/** How fast the banner goes, in metres a second: about half a minute from one end to the other. */
const SLOW = 0.17;

/** The wall of charts. Built from what is known, painted again when that changes, and gone without a trace. */
export class Hanging {
  group = new THREE.Group(); pieces: Piece[] = [];
  private uni = { uHot: { value: -1 }, uHotK: { value: 0 }, uLit: { value: 1 }, uDraw: { value: 0 }, uGrow: { value: 0 }, uLight: { value: 0 }, uTime: { value: 0 }, uText: { value: null as THREE.Texture | null }, uOff: { value: 0 }, uWide: { value: 1 } }; private col = { value: -1 }; private pane = { value: -1 };
  private m = {
    slab: shader(SLAB_VERT, SLAB_FRAG, this.uni), molten: shader(MOLTEN_VERT, MOLTEN_FRAG, this.uni, { transparent: true, depthWrite: false, blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor }),
    crystal: shader(CRYSTAL_VERT, CRYSTAL_FRAG, { ...this.uni, uAt: this.col }, { side: THREE.DoubleSide }), glass: shader(GLASS_VERT, PANE_FRAG, { ...this.uni, uAt: this.pane }), ticker: shader(TICKER_VERT, TICKER_FRAG, this.uni),
    gold: new THREE.MeshStandardMaterial({ color: "#e8c874", metalness: 0.95, roughness: 0.3, emissive: "#6b4a14", emissiveIntensity: 0.45 }),
  };
  private ink = new Map<string, { mesh: THREE.Mesh<THREE.BufferGeometry, THREE.MeshBasicMaterial>; canvas: HTMLCanvasElement }>(); private magic: Partial<Record<"molten" | "crystal" | "glass", THREE.Mesh>> = {}; private fixed: THREE.Mesh[] = []; private text: { canvas: HTMLCanvasElement; long: number } | null = null;
  private born = { draw: 0, grow: 0, light: 0 }; private pace = 0; private key = ""; private data: Wall | null = null; private wanted: { id: string; i: number } | null = null;
  constructor(private fonts: Fonts, private still: boolean, private aniso: number) {}

  /** Paints everything at once, before the next picture of the room is drawn. */
  show(d: Wall) {
    this.data = d; const next = layout(d), key = JSON.stringify(next.map((p) => [p.id, p.s, p.y, p.w, p.h]));
    if (key !== this.key) { this.key = key; this.pieces = next; this.hang(); }
    for (const p of next) if (p.kind !== "movers") this.paint(p, d); this.runes(d); this.charts(d);
  }
  private hang() {
    for (const f of this.fixed) { this.group.remove(f); f.geometry.dispose(); } this.fixed = []; for (const { mesh } of this.ink.values()) this.drop(mesh); this.ink.clear();
    const slab: Out = { pos: [], aIn: [], aSize: [], aId: [] }, si: number[] = [], bars: THREE.BufferGeometry[] = [];
    this.pieces.forEach((p, id) => {
      if (p.kind !== "movers") sheet(slab, si, p.s, p.y, p.w, p.h, FACE, (u, v) => { slab.aIn.push(u * p.w, v * p.h); slab.aSize.push(p.w, p.h); slab.aId.push(id); });
      const t = p.kind === "portfolio" ? 0.042 : 0.024, deep = p.kind === "portfolio" ? 0.1 : 0.075; bars.push(bar(p.s - t, p.y - t, p.w + 2 * t, t, 0, deep), bar(p.s - t, p.y + p.h, p.w + 2 * t, t, 0, deep), bar(p.s - t, p.y, t, p.h, 0, deep), bar(p.s + p.w, p.y, t, p.h, 0, deep));
      for (const [x, y] of [[p.s, p.y], [p.s + p.w, p.y], [p.s, p.y + p.h], [p.s + p.w, p.y + p.h]]) { const b = new THREE.SphereGeometry(t * 0.95, 10, 6).toNonIndexed(), at = onWall(x + (x === p.s ? -t / 2 : t / 2), y + (y === p.y ? -t / 2 : t / 2), deep); b.deleteAttribute("uv"); bars.push(b.translate(at.x, at.y, at.z)); }
      if (p.kind === "movers") { const o: Out = { pos: [], uv: [] }, i: number[] = []; sheet(o, i, p.s, p.y, p.w, p.h, FACE + 0.01, (u, v) => o.uv.push(u, v)); this.keep(new THREE.Mesh(geo(o, { uv: 2 }, i), this.m.ticker), 0); return; }
      const o: Out = { pos: [], uv: [] }, i: number[] = []; sheet(o, i, p.s, p.y, p.w, p.h, FACE + 0.012, (u, v) => o.uv.push(u, v));
      const canvas = document.createElement("canvas"), fine = Math.abs(p.s + p.w / 2) > 2.8 ? FINE.near : FINE.far; canvas.width = Math.round(p.w * fine); canvas.height = Math.round(p.h * fine);
      const t2 = new THREE.CanvasTexture(canvas); t2.colorSpace = THREE.SRGBColorSpace; t2.anisotropy = this.aniso; const mesh = new THREE.Mesh(geo(o, { uv: 2 }, i), new THREE.MeshBasicMaterial({ map: t2, transparent: true, depthWrite: false, toneMapped: false })); mesh.renderOrder = 4; this.group.add(mesh); this.ink.set(p.id, { mesh, canvas });
    });
    this.keep(new THREE.Mesh(geo(slab, { aIn: 2, aSize: 2, aId: 1 }, si), this.m.slab), 0); this.keep(new THREE.Mesh(mergeGeometries(bars)!, this.m.gold), 0); bars.forEach((b) => b.dispose());
  }
  private keep(m: THREE.Mesh, order: number) { m.renderOrder = order; this.group.add(m); this.fixed.push(m); }
  private drop(m: THREE.Mesh<THREE.BufferGeometry, THREE.MeshBasicMaterial>) { this.group.remove(m); m.geometry.dispose(); const c = m.material.map!.image as HTMLCanvasElement; m.material.map!.dispose(); m.material.dispose(); c.width = c.height = 0; }
  private paint(p: Piece, d: Wall) { const { mesh, canvas } = this.ink.get(p.id)!, g = canvas.getContext("2d")!; g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, canvas.width, canvas.height); g.setTransform(canvas.width / (p.w * 100), 0, 0, canvas.height / (p.h * 100), 0, 0); write(p, d, new Pen(g, this.fonts)); mesh.material.map!.needsUpdate = true; }
  private runes(d: Wall) {
    const p = this.pieces.find((q) => q.kind === "movers")!, canvas = this.text?.canvas ?? document.createElement("canvas"), g = canvas.getContext("2d")!, was = BELT.spots, order = was.map((s) => s.symbol), next = strip(d, new Pen(g, this.fonts), p.h, false, order), long = next.spots.length ? next.long : Math.max(p.w, next.long);
    // What stands at the left edge stays there, even when a figure before it got longer or a stock came or went.
    const edge = was.find((s) => BELT.at >= s.from && BELT.at < s.to), same = edge && next.spots.find((s) => s.symbol === edge.symbol); BELT.at = same ? (same.from + ((BELT.at - edge.from) / (edge.to - edge.from)) * (same.to - same.from)) % long : 0; BELT.long = long; BELT.spots = next.spots;
    if (this.text?.long !== long) { this.uni.uText.value?.dispose(); canvas.width = Math.min(8192, Math.round(long * STRIP)); canvas.height = Math.round(p.h * STRIP); const t = new THREE.CanvasTexture(canvas); t.colorSpace = THREE.NoColorSpace; t.wrapS = THREE.RepeatWrapping; t.anisotropy = this.aniso; this.uni.uText.value = t; this.text = { canvas, long }; }
    g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, canvas.width, canvas.height); g.setTransform(canvas.width / (long * 100), 0, 0, canvas.height / (p.h * 100), 0, 0); strip(d, new Pen(g, this.fonts), p.h, true, order); this.uni.uText.value!.needsUpdate = true; this.uni.uWide.value = p.w / long;
  }
  private set(k: "molten" | "crystal" | "glass", g: THREE.BufferGeometry | null, order: number) { const was = this.magic[k]; if (was) { this.group.remove(was); was.geometry.dispose(); delete this.magic[k]; } if (g) { const m = new THREE.Mesh(g, this.m[k]); m.renderOrder = order; m.frustumCulled = false; this.group.add(m); this.magic[k] = m; } }
  private charts(d: Wall) {
    const line: Out = { pos: [], aLine: [] }, li: number[] = [], v = new THREE.Vector3();
    /** A ribbon through the points, cut where a value is missing. */
    const run = (p: Piece, y: (number | null)[], X: (i: number) => number, Y: (v: number) => number, wide: number, kind: number, late: number, cuts: number[] = []) => {
      const n = y.length; let part: { x: number; y: number; k: number }[] = [];
      const lay = () => { if (part.length > 1) { const base = line.pos.length / 3; part.forEach((a, i) => { const b = part[Math.max(0, i - 1)], c = part[Math.min(part.length - 1, i + 1)], u1 = Math.hypot(a.x - b.x, a.y - b.y) || 1, u2 = Math.hypot(c.x - a.x, c.y - a.y) || 1; let nx = -((i ? (a.y - b.y) / u1 : 0) + (i < part.length - 1 ? (c.y - a.y) / u2 : 0)), ny = (i ? (a.x - b.x) / u1 : 0) + (i < part.length - 1 ? (c.x - a.x) / u2 : 0); const l = Math.hypot(nx, ny) || 1, stretch = i && i < part.length - 1 ? Math.min(1.8, 2 / l) : 1; nx = (nx / l) * stretch; ny = (ny / l) * stretch; for (const side of [-1, 1]) { onWall(p.s + a.x + nx * wide * side, p.y + p.h - (a.y + ny * wide * side), FACE + (kind === 1 ? 0.004 : 0.007), v); line.pos.push(v.x, v.y, v.z); line.aLine.push(a.k, side, kind, late); } }); for (let i = 0; i < part.length - 1; i++) { const a = base + i * 2; li.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); } } part = []; };
      y.forEach((q, i) => { if (q == null || !Number.isFinite(q)) return lay(); if (cuts.includes(i)) lay(); part.push({ x: X(i), y: Y(q), k: n > 1 ? i / (n - 1) : 0 }); }); lay();
    };
    for (const p of this.pieces) {
      if (p.kind === "portfolio") { const q = linePlot(p, d); if (q) { if (d.line!.index) run(p, d.line!.index, q.X, q.Y, 0.026, 1, 0.1); run(p, d.line!.line, q.X, q.Y, 0.075, 0, 0); } }
      else if (p.kind === "worth") { const q = worthPlot(p, d), b = d.money?.by_day ?? []; if (q) run(p, b.map((x) => x.net), q.X, q.Y, 0.036, 2, 0.35, b.flatMap((x, i) => (i && x.known !== b[i - 1].known ? [i] : []))); }
      else if (p.kind === "plaque") { const q = trendPlot(p, d); if (q) run(p, d.trends[p.symbol!]!.price, q.X, q.Y, 0.03, 2, 0.5 + 0.05 * this.pieces.indexOf(p)); }
    }
    const gold = line.pos.length ? geo(line, { aLine: 4 }, li) : null; gold?.computeBoundingSphere(); this.set("molten", gold, 2); // both sides of a ribbon are seen the same
    this.m.molten.side = THREE.DoubleSide;

    const f = this.pieces.find((p) => p.kind === "flow"), q = f && flowPlot(f, d);
    if (f && q) {
      const o: Out = { pos: [], aCol: [], aFace: [], aFoot: [] }, all = monthsOf(d), r = Math.min(0.045, q.wide * 0.21), foot = f.y + f.h - q.foot, N = 6;
      all.forEach((m, i) => [m.money_in, m.net_spent].forEach((value, which) => {
        const x = f.s + q.X(i) + (which ? 1 : -1) * (r + 0.004), high = q.foot - q.Y(Math.max(0, value)); if (high <= 0) return;
        // An unfinished month is broken off: its highest point is what it has reached so far.
        const at = (k: number) => { const a = (k / N) * Math.PI * 2; return [Math.cos(a) * r, FACE + 0.012 + r * 0.75 + Math.sin(a) * r * 0.75, m.partial ? high * (1 - 0.16 * ((k * 5 + which * 2) % N) / N) - (k % 2) * Math.min(0.03, high * 0.2) : high] as const; }, top = Math.max(...Array.from({ length: N }, (_, k) => at(k)[2]));
        const put = (dx: number, off: number, y: number, n: THREE.Vector3) => { onWall(x + dx, foot + y, off, v); o.pos.push(v.x, v.y, v.z); onWall(x + dx, foot, off, v); o.aFoot.push(v.x, v.y, v.z); o.aCol.push(y / high, which, i / all.length, i); o.aFace.push(n.x, n.y, n.z); };
        for (let k = 0; k < N; k++) {
          const a = at(k), b = at((k + 1) % N), n = onWall(x + a[0], 0, a[1]).sub(onWall(x + b[0], 0, b[1])); n.set(n.z, 0, -n.x).normalize(); const mid = onWall(x + (a[0] + b[0]) / 2, 0, (a[1] + b[1]) / 2).sub(onWall(x, 0, FACE + 0.012 + r * 0.75)); if (n.dot(mid) < 0) n.negate(); const up = new THREE.Vector3(0, 1, 0), ya = a[2] + high - top, yb = b[2] + high - top;
          put(a[0], a[1], 0, n); put(b[0], b[1], 0, n); put(b[0], b[1], yb, n); put(a[0], a[1], 0, n); put(b[0], b[1], yb, n); put(a[0], a[1], ya, n); put(a[0], a[1], ya, up); put(b[0], b[1], yb, up); put(0, FACE + 0.012 + r * 0.75, m.partial ? high * 0.9 : high, up);
        }
      }));
      this.set("crystal", geo(o, { aCol: 4, aFace: 3, aFoot: 3 }), 1);
    } else this.set("crystal", null, 1);

    const g = this.pieces.find((p) => p.kind === "holdings")!, all = panes(g, d);
    if (all.length) { const o: Out = { pos: [], aPane: [], aTint: [] }, gi: number[] = []; all.forEach((a, id) => { const c = tint(a.gain).map((n) => n / 255); sheet(o, gi, g.s + a.x, g.y + g.h - a.y - a.h, a.w, a.h, FACE + 0.005, (u, w) => { o.aPane.push(u * a.w, w * a.h, a.w, a.h); o.aTint.push(c[0], c[1], c[2], id); }); }); this.set("glass", geo(o, { aPane: 4, aTint: 4 }, gi), 1); } else this.set("glass", null, 1);
  }
  /** What the pointer is on, and the mark in it. */
  point(id: string | null, mark: number) { this.uni.uHot.value = id ? this.pieces.findIndex((p) => p.id === id) : this.uni.uHot.value; this.wanted = id ? { id, i: mark } : null; }
  /** Each chart comes to life once, when it is there and the viewer is; then only the metal glimmers and the banner goes round. */
  tick(time: number, dt: number, seen: boolean) {
    const u = this.uni, still = this.still, on = (k: keyof typeof this.born, there: unknown, late: number, seconds: number) => { if (!seen || !there) return 0; this.born[k] ||= time + late; return still ? 1 : THREE.MathUtils.clamp((time - this.born[k]) / seconds, 0, 1); };
    u.uTime.value = still ? 0 : time; u.uHotK.value += ((this.wanted ? 1 : 0) - u.uHotK.value) * (still ? 1 : 1 - Math.exp(-dt * 9)); this.col.value = this.wanted?.id === "flow" ? this.wanted.i : -1; this.pane.value = this.wanted?.id === "holdings" ? this.wanted.i : -1;
    const e = on("draw", this.data?.line || (this.data?.stocks && !this.data.stocks.rows.length), 0.15, 2.8); u.uDraw.value = e * e * (3 - 2 * e); u.uGrow.value = on("grow", this.magic.crystal, 0.3, 1.8); u.uLight.value = on("light", this.magic.glass, 0.2, 2);
    // The banner never stops by itself. A stock under the pointer holds it, and the arrow keys bring one to the middle.
    const held = this.wanted?.id === "movers", goes = BELT.spots.length > 0 && seen && !still && !held; this.pace += ((goes ? SLOW : 0) - this.pace) * (still ? 1 : 1 - Math.exp(-dt * (held ? 16 : 3))); if (!held) BELT.goal = null;
    if (BELT.goal != null) { let by = (BELT.goal - BELT.at) % BELT.long; if (Math.abs(by) > BELT.long / 2) by -= Math.sign(by) * BELT.long; BELT.at += by * (still ? 1 : 1 - Math.exp(-dt * 9)); } else BELT.at += this.pace * dt;
    BELT.at = ((BELT.at % BELT.long) + BELT.long) % BELT.long; u.uOff.value = BELT.at / BELT.long;
  }
  dispose() { Object.assign(BELT, { long: 1, at: 0, goal: null, spots: [] }); for (const { mesh } of this.ink.values()) this.drop(mesh); for (const f of this.fixed) f.geometry.dispose(); for (const m of Object.values(this.magic)) m?.geometry.dispose(); for (const m of Object.values(this.m)) m.dispose(); this.uni.uText.value?.dispose(); this.uni.uText.value = null; if (this.text) this.text.canvas.width = this.text.canvas.height = 0; this.text = null; this.group.clear(); this.data = null; }
}
