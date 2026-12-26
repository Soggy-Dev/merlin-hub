import * as THREE from "three";
import { arc, chance, PARTS, spring, type Mats, type Rig } from "../../acts";
import { clothe } from "../../HallCharacters";
import * as sound from "../../sound";
import { dayName, type Money } from "../api";
import { ROOM } from "../safe";
import { AT, COIN, Desk, HELD, KNOB, LEAN, paper, PEN, TOP } from "./desk";
import { Figure, pose, turned, type Grip, type Pose, type Side, type V3 } from "./figure";
import { bump, glide, Track, type Key } from "./moves";
import { onWall } from "./wall3d";
import type { Piece } from "./pieces";

/** He can be heard only while he does what he was asked for. His own work goes on all the time, so it is silent. */
let asked = false;
const only = <A extends unknown[]>(f: (...a: A) => void) => (...a: A) => { if (asked) f(...a); }, jingle = only(sound.jingle), ping = only(sound.ping), slap = only(sound.slap), thump = only(sound.thump), tap = only(sound.tick), whoosh = only(sound.whoosh);

/** Where he stands: behind the middle of the counter, a step forward, looking at the viewer. */
export const POST = new THREE.Vector3(14.18, 0, ROOM.z);
export type Deed = "greet" | "point" | "coin" | "scroll" | "keys" | "news";

/** What he has to bring up without being asked, in his own words. Names and days only, never an amount. */
export function errands(m: Money | null, odd = 0): { deed: "keys" | "scroll"; said: string }[] {
  if (!m) return []; const out: { deed: "keys" | "scroll"; said: string }[] = [], today = Date.parse(`${m.today}T12:00:00`);
  for (const c of m.connections) if (c.repair) out.push({ deed: "keys", said: `${c.bank} needs you to sign in again. It’s in the ledger.` });
  const late = m.bills.find((b) => b.overdue), soon = m.bills.filter((b) => !b.overdue && b.day && Date.parse(`${b.day}T12:00:00`) - today <= 3 * 86_400_000 && Date.parse(`${b.day}T12:00:00`) >= today).sort((a, b) => (a.day < b.day ? -1 : 1))[0];
  if (late) out.push({ deed: "scroll", said: `${late.name} is overdue.` }); else if (soon) out.push({ deed: "scroll", said: `${soon.name} is due ${soon.day === m.today ? "today" : `${soon.sure ? "on" : "around"} ${dayName(soon.day)}`}.` });
  else if (odd > 0) out.push({ deed: "scroll", said: `${odd === 1 ? "One charge" : `${odd} charges`} this week looked unusual. See Money in and spending.` });
  return out;
}
export const greeting = (hour: number) => `Good ${hour < 5 ? "evening" : hour < 12 ? "morning" : hour < 18 ? "afternoon" : "evening"}. The books are open.`;

const SHINE: Record<string, number> = { onyx: 1.5, felt: 1.1, ribbon: 1.1, satin: 0.9 };
/** What is black and polished on him mirrors the room in its own light, not in the warm light of the hall, and round the mark on his face the black takes on some of its glow. */
function polish(m: THREE.MeshStandardMaterial) {
  if (!(m.name in SHINE)) return; m.userData.shine = SHINE[m.name]; const face = m.name === "onyx";
  m.onBeforeCompile = (sh) => {
    if (face) sh.vertexShader = "varying vec3 vFace;\n" + sh.vertexShader.replace("#include <begin_vertex>", "#include <begin_vertex>\n vFace = position;");
    sh.fragmentShader = (face ? "varying vec3 vFace;\n" : "") + sh.fragmentShader.replace("#include <lights_fragment_end>", `#include <lights_fragment_end>
      { vec3 cool = vec3(0.80, 0.92, 1.12), lum = vec3(0.30, 0.59, 0.11); reflectedLight.indirectSpecular = dot(reflectedLight.indirectSpecular, lum) * cool; reflectedLight.indirectDiffuse = dot(reflectedLight.indirectDiffuse, lum) * cool;
        #ifdef USE_CLEARCOAT
          clearcoatSpecularIndirect = dot(clearcoatSpecularIndirect, lum) * cool;
        #endif
        ${face ? "float far = length(vFace.xy - vec2(0.0, 0.215)); totalEmissiveRadiance += step(0.0, vFace.z) * vec3(0.72, 0.86, 1.0) * (0.10 * smoothstep(0.060, 0.092, far) * exp(-max(far - 0.092, 0.0) / 0.022) + 0.05 * exp(-max(far - 0.088, 0.0) / 0.020) + 0.05 * exp(-max(far - 0.088, 0.0) / 0.075));" : ""} }`);
  }; m.customProgramCacheKey = () => `polish-${face}`;
}

/* ---------- how his hands hold things ---------- */
type Look = (out: THREE.Vector3) => void;
type Script = Generator<void, void, void>;
const V = () => new THREE.Vector3(), UP = new THREE.Vector3(0, 1, 0), ONE = new THREE.Quaternion(), a = V(), b = V(), c = V(), d = V(), e = V(), q = new THREE.Quaternion(), q2 = new THREE.Quaternion();
const fingers = (...v: number[][]) => Float32Array.from(v.flat()); // sideways, then the three joints, first finger to little finger, thumb last
const FLAT = fingers([0.02, 0.02, 0.02, 0], [0, 0.02, 0, 0], [-0.02, 0.02, 0, 0], [-0.05, 0.02, 0, 0], [0.05, -0.16, -0.02, 0]), LOOSE = fingers([0, 0.28, 0.38, 0.2], [0, 0.36, 0.46, 0.25], [0, 0.44, 0.52, 0.28], [-0.03, 0.5, 0.52, 0.28], [0.2, 0.05, 0.12, 0.05]), PALM = fingers([0.03, 0.12, 0.22, 0.12], [0, 0.16, 0.26, 0.14], [-0.02, 0.2, 0.3, 0.16], [-0.06, 0.24, 0.3, 0.16], [0.15, -0.2, 0, 0]), CUP = fingers([0.02, 0.62, 0.7, 0.35], [0, 0.68, 0.74, 0.38], [0, 0.74, 0.78, 0.4], [-0.02, 0.8, 0.78, 0.4], [0.55, 0.1, 0.3, 0.2]), POINT = fingers([0, -0.04, 0.05, 0.03], [0, 1.15, 1.45, 0.75], [0, 1.25, 1.5, 0.8], [0, 1.3, 1.5, 0.8], [0.75, 0.42, 0.55, 0.4]), CHEST = fingers([0.02, 0.10, 0.12, 0.06], [0, 0.10, 0.12, 0.06], [-0.02, 0.10, 0.12, 0.06], [-0.05, 0.12, 0.12, 0.06], [-0.05, -0.1, 0, 0]);
/** Which way hand and thumb point for each thing he does; x is counted outwards from him. */
const DROP = -0.034; // he lets a coin go just inside the rim, and it slides to the middle
const WAY = { rest: [[-0.24, -0.02, 1], [-1, -0.06, -0.2]], write: [[-0.22, -0.16, 0.95], [-0.8, 0.55, 0.1]], coin: [[-0.12, -0.55, 0.83], [-0.95, -0.12, 0.12]], pan: [[0.18, -0.26, 0.96], [-0.97, -0.10, -0.07]], knob: [[-0.18, -0.50, 0.85], [-0.95, -0.15, 0.1]], toss: [[-0.14, 0.02, 1], [-0.12, 1, 0]], palm: [[-0.10, 0.10, 1], [1, 0.12, 0]], leaf: [[-0.72, -0.36, 0.62], [-0.55, -0.25, -0.75]], chest: [[-1, 0.42, -0.10], [0.4, 1, 0.12]], ring: [[-0.96, -0.12, 0.02], [0, 0.9, 0.5]], scroll: [[-0.16, 0.20, 0.97], [-1, 0.06, -0.15]] } as const satisfies Record<string, readonly [V3, V3]>;
const NIB = new THREE.Vector3(-0.21, 0.87, -0.42).normalize(); // the quill in the +x hand, from the nib upwards
const HOME = { L: -0.142, R: 0.142 } as const, ROWS = 14, LINE = 2.35, G = 7.4; // lines on a page, seconds a line takes, and how fast what is thrown comes down

interface Held { o: THREE.Object3D; d: Side; p: THREE.Vector3; q: THREE.Quaternion; offP: THREE.Vector3; offQ: THREE.Quaternion; t: number }

/** The treasurer. He works by himself; what is clicked or falls due makes him look up, and afterwards he goes on where he was. */
export class Banker {
  group = new THREE.Group(); desk = new Desk(); deed: { name: Deed; t: number; to?: THREE.Vector3 } | null = null;
  /** Where the pointer is on the wall, so that his eyes can follow it; and who hears what he does. */
  gaze: THREE.Vector3 | null = null; hot = false;
  private root: THREE.Object3D; private rig: Rig = {}; private mats: Mats = []; private fig: Figure | null = null; private rest = new Map<THREE.Object3D, THREE.Vector3>();
  private now = 0; private run: Script | null = null; private waiting: { name: Deed; to?: THREE.Vector3 }[] = []; private pause = 2.4; private jobs = 0; private at!: Record<Side, Track>; private grips!: Record<"pen" | "coin" | "big" | "knob" | "toss" | "leaf" | "ring" | "scroll" | "two", Grip>;
  // what is where: this stays when he is called away, and he goes on from it
  private held: Held[] = []; private page = { row: 11, run: 0, todo: 5 }; private leaf = { x: 0, v: 0, held: false, turned: false }; private lies: ("stack" | "pan" | "hand")[] = ["stack", "stack", "stack"]; private stamped = -1; private ink = 0; private nibAt = V(); private onPage = 0; private writing = false; private fly: { from: THREE.Vector3; t: number; long: number; to: THREE.Vector3 } | null = null; private open = 0;
  // his body
  private body = { yaw: { x: 0, v: 0 }, lean: { x: 0.03, v: 0 }, tip: { x: 0, v: 0 }, hip: { x: 0, v: 0 }, low: { x: 0, v: 0 }, look: { x: 0, v: 0 }, up: { x: 0, v: 0 }, roll: { x: 0, v: 0 }, hot: { x: 0, v: 0 } }; private want = { yaw: 0, lean: 0, tip: 0, nod: 0, roll: 0 }; private stand = { side: 1, until: 3, n: 0 }; private eyes: Look | null = null; private glance: { to: THREE.Vector3; until: number; next: number; n: number } = { to: V(), until: 0, next: 4, n: 0 };
  private hang = { was: V(), v: V(), keys: [{ x: 0, v: 0 }, { x: 0, v: 0 }], chain: [{ x: 0, v: 0 }, { x: 0, v: 0 }], fob: [{ x: 0, v: 0 }, { x: 0, v: 0 }], shake: 0, lift: V(), to: V() }; private drum = { L: 0, R: 0 }; private eye = V(); private poses = { L: pose(), R: pose() }; private soon = pose();

  constructor(model: THREE.Object3D, private still: boolean, color = "#d9b06a") {
    const root = (this.root = model), rig = this.rig; root.updateMatrixWorld(true); for (const p of PARTS) { rig[p] = root.getObjectByName(p); if (rig[p]) this.rest.set(rig[p]!, rig[p]!.position.clone()); } const man = Figure.fits(root);
    root.traverse((o) => { const mesh = o as THREE.Mesh; if (!mesh.isMesh) return; mesh.frustumCulled = false; const m = mesh.material as THREE.MeshStandardMaterial; if (this.mats.some((x) => x.m === m)) return;
      if (m instanceof THREE.MeshPhysicalMaterial) m.sheen = 0; if (m.name === "tint") m.color.set(color).multiplyScalar(0.34); if (m.name === "tinttrim") m.color.set(color); if (m.name === "tintglow") { m.color.set(color); m.emissive.set(color); }
      if (man) clothe(m, 0.1); polish(m); this.mats.push({ m, glow: m.emissive.clone(), power: m.emissiveIntensity }); });
    this.group.position.copy(POST); this.group.rotation.y = -Math.PI / 2; this.group.add(root, this.desk.group); if (!man) return;
    const f = (this.fig = new Figure(root)), ease3 = [[0, 0.6, 0.8, 0.4], [0, 0.8, 0.9, 0.5], [0, 0.95, 1.0, 0.55], [0, 1.0, 0.95, 0.5], [0.3, 0.2, 0.2, 0.1]], disc = (r: number): Partial<Record<number, V3>> => ({ 4: [-r, 0, 0], 0: [r * 0.5, r * 0.47, r * 0.71], 1: [r * 0.98, r * 0.06, r * 0.14] });
    this.grips = { pen: f.grip("pen", [-0.030, -0.058, 0.103], { 4: [-0.003, -0.001, -0.002], 0: [0.000, 0.002, 0.0035], 1: [0.012, -0.007, 0.001] }, ease3), coin: f.grip("coin", [-0.030, -0.058, 0.100], disc(COIN.r), ease3), two: f.grip("two", [-0.030, -0.058, 0.100], { 4: [-COIN.r, 0, 0], 0: [COIN.r * 0.84, COIN.r * 0.1, COIN.r * 0.54] }, [[0, 0.6, 0.8, 0.4], [0, 1.2, 1.4, 0.75], [0, 1.25, 1.45, 0.8], [0, 1.3, 1.45, 0.8], [0.3, 0.2, 0.2, 0.1]]), big: f.grip("big", [-0.032, -0.058, 0.102], { 4: [-0.027, 0, 0], 0: [0.008, 0.014, 0.0215], 1: [0.025, 0.005, 0.009] }, ease3), knob: f.grip("knob", [-0.026, -0.058, 0.096], { 4: [-0.017, -0.002, -0.006], 0: [0.003, 0.006, 0.017], 1: [0.017, 0.002, 0.007] }, ease3),
      leaf: f.grip("leaf", [-0.033, -0.060, 0.104], { 4: [0, -0.0015, 0], 0: [0, 0.0015, 0.002], 1: [0.017, 0.0015, 0.004] }, ease3), ring: f.grip("ring", [-0.034, -0.060, 0.104], { 4: [-0.002, -0.002, 0], 0: [0.002, 0.002, 0.002] }, ease3), scroll: f.grip("scroll", [-0.020, -0.024, 0.112], { 0: [-0.012, -0.004, 0.008], 1: [0.012, -0.004, 0.008] }, [[0, 1.1, 1.3, 0.6], [0, 1.1, 1.3, 0.6], [0, 1.2, 1.35, 0.7], [0, 1.25, 1.35, 0.7], [0.5, 0.3, 0.3, 0.2]]),
      toss: f.grip("toss", [-0.062, -0.046, 0.100], { 4: [0.020, -0.004, -0.010] }, [[0, 1.05, 1.35, 0.7], [0, 1.2, 1.45, 0.75], [0, 1.25, 1.5, 0.8], [0, 1.3, 1.5, 0.8], [0.4, 0.4, 0.4, 0.2]]) };
    { const o = pose(), touch: Partial<Record<number, V3>> = {}, h = o.w.set(HOME.R, paper(HOME.R) + 0.0385, 0.392); turned("R", ...WAY.rest, o.q); for (let i = 0; i < 5; i++) { f.pad(i, FLAT, a).applyQuaternion(o.q).add(h); a.y = paper(a.x) + 0.0006; touch[i] = a.sub(h).applyQuaternion(q.copy(o.q).invert()).toArray() as V3; } this.lying = f.grip("lying", [0, 0, 0], touch, Array.from({ length: 5 }, (_, i) => Array.from(FLAT.subarray(i * 4, i * 4 + 4)))).f; }
    this.at = { L: new Track(this.home("L")), R: new Track(this.home("R")) };
  }

  /* ---------- poses: each is a function, so that a hand can follow something that moves ---------- */
  /** Both hands rest on the open book. */
  private home = (s: Side) => (o: Pose) => { const x = HOME[s]; turned(s, ...WAY.rest, o.q); o.f.set(this.lying); o.w.set(x, paper(x) + 0.0385, 0.392); };
  private lying: Float32Array = FLAT;
  /** The hand is wherever it has to be for the thing it holds to be at `to`. `open` spreads thumb and first two fingers before it closes. */
  private hold = (s: Side, g: Grip, way: readonly [V3, V3], to: (out: THREE.Vector3) => unknown, open = 0, turn = 0) => (o: Pose) => { turned(s, way[0], way[1], o.q); if (turn) o.q.premultiply(q.setFromAxisAngle(e.set(0, 0, 1), turn)); o.f.set(g.f); if (open) { o.f[1] -= 0.30 * open; o.f[2] -= 0.18 * open; o.f[5] -= 0.26 * open; o.f[6] -= 0.16 * open; o.f[16] -= 0.10 * open; o.f[17] -= 0.32 * open; } to(d); o.w.copy(d).sub(this.inHand(s, g.at, e).applyQuaternion(o.q)); };
  private inHand(s: Side, p: THREE.Vector3, out: THREE.Vector3) { out.copy(p); if (s === "L") out.x = -out.x; return out; }
  private put = (s: Side, way: readonly [V3, V3], f: Float32Array, w: V3) => (o: Pose) => { turned(s, way[0], way[1], o.q); o.f.set(f); o.w.set(...w); };
  /** The quill's nib at a place, the quill leaning along `lean`. */
  private quill = (lean: THREE.Vector3, to: (out: THREE.Vector3) => unknown, open = 0) => (o: Pose) => { turned("L", ...WAY.write, o.q); this.inHand("L", NIB, e).applyQuaternion(o.q); o.q.premultiply(q.setFromUnitVectors(e, lean)); o.f.set(this.grips.pen.f); if (open) { o.f[1] -= 0.28 * open; o.f[2] -= 0.12 * open; o.f[5] += 0.10 * open; o.f[17] -= 0.32 * open; } to(d); o.w.copy(d).addScaledVector(lean, PEN).sub(this.inHand("L", this.grips.pen.at, e).applyQuaternion(o.q)); };
  /** Where the nib belongs: on its line, as far as it is written. */
  private nib = (lift = 0) => (out: THREE.Vector3) => { const x = -(0.09 + 0.82 * this.page.run) * 0.19; return out.set(x, paper(x) + 0.0012 + lift, AT.book.z + 0.135 - 0.27 * ((this.page.row + 0.62) / ROWS)); };
  private well = (up: number) => (out: THREE.Vector3) => out.copy(AT.well).addScaledVector(LEAN, up);

  /* ---------- small steps his scripts are made of ---------- */
  private *wait(s: number): Script { for (const end = this.now + s; this.now < end; ) yield; }
  private *move(s: Side, keys: Key[], until = 0): Script { this.at[s].play(keys); yield* this.wait(until || this.at[s].end); }
  private take(s: Side, o: THREE.Object3D, p: THREE.Vector3, turn: THREE.Quaternion) { const at = this.fig!.at("Hand" + s, c), h = this.poses[s].q; q2.copy(h).invert(); this.held.push({ o, d: s, p: p.clone(), q: turn.clone(), offP: o.position.clone().sub(at).applyQuaternion(q2), offQ: q2.clone().multiply(o.quaternion), t: 0 }); }
  private drop(o: THREE.Object3D) { this.held = this.held.filter((h) => h.o !== o); }
  private has(o: THREE.Object3D) { return this.held.find((h) => h.o === o); }
  /** How a round thing with its axis upright lies in the hand. */
  private upright(s: Side, way: readonly [V3, V3]) { return turned(s, way[0], way[1], new THREE.Quaternion()).invert(); }
  /** Back to the book: over it first with the fingers a little raised, so that they land last. `swing` is how far the hand goes round on the way. */
  private back(s: Side, long = 0.85, swing: V3 = [0, 0.02, 0]): Key[] { const over = (o: Pose) => { this.home(s)(o); o.w.y += 0.045; o.w.z -= 0.02; for (let i = 0; i < 5; i++) o.f[i * 4 + 1] -= 0.10; }; return [{ from: 0, at: long * 0.76, to: over, lift: swing }, { from: long * 0.56, at: long, to: this.home(s) }]; }
  /** Up from where the hand is, before it goes anywhere. */
  private up(s: Side, high = 0.032): Key { const w = this.at[s].pose_.w.clone(), turn = this.at[s].pose_.q.clone(); const f = this.at[s].pose_.f.slice(); for (let i = 0; i < 4; i++) f[i * 4 + 1] += 0.06; w.y += high; w.z -= 0.012; return { from: 0, at: 0.30, to: (o) => { o.w.copy(w); o.q.copy(turn); o.f.set(f); } }; }

  /** Empties a hand: what it holds goes to its place first. */
  private *free(s: Side): Script {
    if (s === "L" && this.has(this.desk.quill)) yield* this.sheathe();
    if (s === "R" && this.lies.includes("hand")) yield* this.unload();
    if (s === "R" && this.has(this.desk.stamp)) { yield* this.move("R", [{ from: 0, at: 0.5, to: this.hold("R", this.grips.knob, WAY.knob, (o) => o.copy(AT.stamp).setY(TOP + KNOB)), lift: [0, 0.06, 0] }]); this.drop(this.desk.stamp); }
  }

  /* ---------- the ledger ---------- */
  private *unsheathe(): Script {
    this.eyes = (o) => o.copy(AT.well); const p = this.inHand("L", this.grips.pen.at, V()), n = this.inHand("L", NIB, V());
    yield* this.move("L", [{ from: 0, at: 0.52, to: this.quill(LEAN, this.well(0.012), 1), lift: [-0.02, 0.07, -0.02] }, { from: 0.44, at: 0.66, to: this.quill(LEAN, this.well(0)) }], 0.64); this.take("L", this.desk.quill, p.addScaledVector(n, -PEN), new THREE.Quaternion().setFromUnitVectors(UP, n)); tap();
    yield* this.move("L", [{ from: 0, at: 0.24, to: this.quill(LEAN, this.well(0.02)) }, { from: 0.18, at: 0.40, to: this.quill(LEAN, this.well(0.004)) }, { from: 0.36, at: 0.72, to: this.quill(LEAN, this.well(0.085)) }], 0.58); // a dip, a tap on the rim
  }
  private *sheathe(): Script { this.writing = false; this.eyes = (o) => o.copy(AT.well); yield* this.move("L", [{ from: 0, at: 0.55, to: this.quill(LEAN, this.well(0.08)), lift: [0, 0.05, 0] }, { from: 0.46, at: 0.80, to: this.quill(LEAN, this.well(0)) }]); this.drop(this.desk.quill); yield* this.move("L", [{ from: 0, at: 0.22, to: this.quill(LEAN, this.well(0.02), 1) }], 0.16); this.eyes = null; }
  private *line(): Script {
    this.eyes = this.nib(); yield* this.move("L", [{ from: 0, at: 0.46, to: this.quill(HELD, this.nib()), lift: [0, 0.022, 0] }], 0.45); this.writing = true;
    for (let t = this.page.run * LINE; this.page.run < 1; ) { yield; t += this.step; const word = (t / LINE) * 7, k = word - Math.floor(word); this.ink = 1 - 0.6 * Math.sin(Math.PI * Math.max(0, k - 0.66) / 0.34) ** 2; this.page.run = Math.min(1, (Math.floor(word) + glide(Math.min(1, k / 0.97)) * 0.35 + 0.65 * k) / 7); }
    this.writing = false; this.page.row++; this.page.run = 0; this.page.todo--;
  }
  private leafAt = (out: THREE.Vector3) => { const w = Math.PI * (1 - this.leaf.x); return out.set(Math.cos(w) * 0.158, AT.page + TOP + 0.004 + Math.sin(w) * 0.158, AT.book.z - 0.098); };
  /** The free hand takes the corner of the page, lifts it over, lets it fall and smooths it flat. */
  private *leafOver(): Script {
    this.eyes = this.leafAt; this.at.L.play([{ from: 0, at: 0.6, to: this.put("L", WAY.write, this.grips.pen.f, [-0.33, 0.99, 0.40]) }]); const g = this.grips.leaf, turn = () => -0.42 * Math.PI * glide(this.leaf.x * 1.5), on = (open: number) => (o: Pose) => this.hold("R", g, WAY.leaf, this.leafAt, open, turn())(o);
    yield* this.move("R", [this.up("R", 0.05), { from: 0.08, at: 0.66, to: on(1), lift: [0, 0.06, 0] }, { from: 0.60, at: 0.80, to: on(0) }]); this.leaf.held = true; let said = false;
    for (let t = 0; t < 0.95; t += this.step) { this.leaf.x = 0.60 * glide(t / 1.05); if (!said && t > 0.3) { said = true; slap(0.25); } yield; }
    this.leaf.held = false; this.leaf.v = 1.1; this.at.R.play([{ from: 0, at: 0.62, to: (o) => { this.home("R")(o); o.w.x += 0.02; o.w.z += 0.05; }, lift: [0.02, 0.05, 0] }, { from: 0.55, at: 1.05, to: this.home("R") }]); yield* this.wait(0.7);
  }
  private *stampIt(): Script {
    const s = this.desk.stamp, g = this.grips.knob, over = (at: THREE.Vector3, y: number) => this.hold("R", g, WAY.knob, (o) => o.copy(at).setY(y + KNOB)), page = paper(AT.mark.x); this.eyes = (o) => o.copy(AT.stamp);
    yield* this.move("R", [{ from: 0, at: 0.5, to: this.hold("R", g, WAY.knob, (o) => o.copy(AT.stamp).setY(TOP + KNOB + 0.012), 1), lift: [0, 0.06, 0] }, { from: 0.42, at: 0.66, to: over(AT.stamp, TOP) }]); this.take("R", s, g.at, this.upright("R", WAY.knob)); this.eyes = (o) => o.copy(AT.mark);
    this.at.R.play([{ from: 0, at: 0.55, to: over(AT.mark, page + 0.085), lift: [0, 0.05, 0] }, { from: 0.50, at: 0.74, to: over(AT.mark, page + 0.115) }, { from: 0.72, at: 0.92, to: over(AT.mark, page) }]); yield* this.wait(0.62); this.want.lean += 0.07; yield* this.wait(0.24); thump(); slap(0.5); this.stamped = this.now; yield* this.wait(0.3); this.want.lean -= 0.07;
    yield* this.move("R", [{ from: 0, at: 0.3, to: over(AT.mark, page + 0.06) }, { from: 0.22, at: 0.72, to: over(AT.stamp, TOP + 0.03) }, { from: 0.66, at: 0.86, to: over(AT.stamp, TOP) }]); this.drop(s); tap(); yield* this.move("R", this.back("R"), 0.6);
  }
  private *ledger(): Script {
    if (this.page.todo <= 0) this.page.todo = 5; if (!this.has(this.desk.quill)) yield* this.unsheathe();
    while (this.page.todo > 0) { if (this.page.row >= ROWS) yield* this.leafOver(); else yield* this.line(); }
    this.at.L.play([{ from: 0, at: 0.6, to: this.quill(HELD, (o) => this.nib(0.07)(o).add(e.set(-0.05, 0, 0))) }]); yield* this.wait(0.25); yield* this.stampIt(); yield* this.sheathe(); yield* this.move("L", this.back("L"), 0.75);
  }

  /* ---------- the scales ---------- */
  private coinAt = (i: number) => (out: THREE.Vector3) => out.set(AT.stack.x, TOP + (5.5 + i) * COIN.h, AT.stack.z);
  private slot = (n: number, up = 0) => (out: THREE.Vector3) => { this.desk.pan(n, out).y += up; return out; };
  private count(where: "stack" | "pan" | "hand") { return this.lies.filter((x) => x === where).length; }
  /** The coins in his hand go into the pan, or back on their pile. */
  private *unload(pan = false): Script {
    const ids = [0, 1, 2].filter((i) => this.lies[i] === "hand"), g = this.grips.coin, low = ids[0], n = this.count("pan"), to = (up: number, open = 0) => this.hold("R", g, WAY.coin, (o) => this.coinAt(low)(o).add(e.set(0, up + ((ids.length - 1) / 2) * COIN.h, 0)), open);
    if (pan) yield* this.move("R", [{ from: 0, at: 0.50, to: this.inPan(n, 0.030, -0.100), lift: [-0.02, 0.03, -0.03] }, { from: 0.44, at: 0.74, to: this.inPan(n, 0.006, DROP) }]);
    else yield* this.move("R", [{ from: 0, at: 0.56, to: to(0.035), lift: [-0.02, 0.05, -0.02] }, { from: 0.48, at: 0.72, to: to(0.002) }]);
    for (const i of ids) { this.lies[i] = pan ? "pan" : "stack"; this.drop(this.desk.loose[i]); } ping(0.18);
    if (pan) yield* this.move("R", [{ from: 0, at: 0.16, to: this.inPan(n, 0.008, DROP - 0.004, 0.35) }, { from: 0.08, at: 0.44, to: this.inPan(n, 0.030, -0.110, 0.35) }], 0.28);
    else yield* this.move("R", [{ from: 0, at: 0.16, to: to(0.004, 1) }, { from: 0.10, at: 0.5, to: to(0.05, 0.8) }], 0.26);
  }
  /** His hand at the near pan: low, from his own side, through the gap between the cords, with three fingers folded. */
  private inPan(n: number, up: number, back = 0, open = 0) { return this.hold("R", this.grips.two, WAY.pan, (o) => { this.slot(n, up)(o).z += back; return o; }, open); }
  private grab(ids: number[], how: readonly [V3, V3] = WAY.coin) { const mid = (ids.length - 1) / 2, way = this.upright("R", how); ids.forEach((i, n) => { this.lies[i] = "hand"; this.take("R", this.desk.loose[i], a.set(0, (n - mid) * COIN.h, 0).applyQuaternion(way).add(this.grips.coin.at), way); }); ping(0.1); }
  private *scales(): Script {
    const g = this.grips.coin; this.drum.L = 0;
    while (this.count("stack") || this.count("hand")) {
      if (!this.count("hand")) { const i = this.count("stack") - 1; this.eyes = (o) => o.copy(AT.stack); yield* this.move("R", [{ from: 0, at: 0.46, to: this.hold("R", g, WAY.coin, (o) => this.coinAt(i)(o).add(e.set(0, 0.014, 0)), 1), lift: [0, 0.04, -0.01] }, { from: 0.40, at: 0.60, to: this.hold("R", g, WAY.coin, this.coinAt(i)) }]); this.grab([i]); }
      this.eyes = (o) => this.slot(0)(o); yield* this.unload(true);
    }
    this.at.R.play([{ from: 0, at: 0.75, to: this.put("R", WAY.rest, LOOSE, [0.262, 0.905, 0.352]), lift: [0, 0.02, -0.02] }]); this.eyes = (o) => o.copy(AT.scale).setY(TOP + 0.29); this.drum.L = 1; yield* this.wait(1.7); this.want.nod = 0.16; yield* this.wait(0.35); this.want.nod = 0; yield* this.wait(0.6); this.drum.L = 0; // level: a nod
    this.eyes = (o) => this.slot(1)(o); yield* this.move("R", [{ from: 0, at: 0.50, to: this.inPan(1, 0.012, -0.090, 0.4), lift: [0, 0.03, -0.02] }, { from: 0.44, at: 0.68, to: this.inPan(1, 0.002, -0.010, 0.4) }, { from: 0.68, at: 0.84, to: this.inPan(1, 0.002, -0.010) }]); this.grab([0, 1, 2], WAY.pan); yield* this.move("R", [{ from: 0, at: 0.36, to: this.inPan(1, 0.020, -0.110) }], 0.24); this.eyes = (o) => o.copy(AT.stack); yield* this.unload(); yield* this.move("R", this.back("R"), 0.6);
  }

  /* ---------- what he does when he is asked, or when something is due ---------- */
  private *greet(): Script {
    yield* this.free("R"); this.eyes = null; this.at.R.play([this.up("R"), { from: 0.10, at: 0.80, to: this.put("R", WAY.chest, CHEST, [0.158, 1.030, 0.262]), lift: [0.05, 0.02, 0.10], over: 0.03 }]); yield* this.wait(0.62);
    this.want.lean = 0.20; this.want.nod = 0.20; yield* this.wait(0.72); this.want.lean = 0; this.want.nod = 0; yield* this.wait(0.50); yield* this.move("R", this.back("R", 1.0, [0.04, 0.02, 0.07]), 0.95);
  }
  private *point(): Script {
    const deed = this.deed!, to = V().copy(deed.to ?? POST); this.group.updateMatrixWorld(true); this.group.worldToLocal(to); const angle = Math.atan2(to.x, to.z), s: Side = angle < 0 ? "L" : "R", m = s === "R" ? 1 : -1, target = V().copy(to), dir = V();
    const aim = () => { this.fig!.at("Arm" + s, dir); dir.subVectors(target, dir).normalize(); }, face = () => { this.want.yaw = m * THREE.MathUtils.clamp(Math.abs(Math.atan2(target.x, target.z)) - 0.85, 0, 1.15); }, reach = (far: number, f: Float32Array) => (o: Pose) => { aim(); turned(s, [m * dir.x, dir.y, dir.z], [-0.45, 0.9, 0.05], o.q); o.f.set(f); this.fig!.at("Arm" + s, d); o.w.copy(d).addScaledVector(dir, far); o.w.y -= 0.02; };
    this.eyes = (o) => o.copy(target); face(); if ((s === "L" && this.has(this.desk.quill)) || (s === "R" && this.held.some((h) => h.d === "R"))) { yield* this.free(s); this.eyes = (o) => o.copy(target); }
    whoosh(0.35); this.at[s].play([this.up(s), { from: 0.08, at: 0.48, to: (o) => { reach(0.27, LOOSE)(o); o.w.y -= 0.05; }, lift: [m * 0.05, 0.02, 0] }, { from: 0.34, at: 0.82, to: reach(0.515, POINT), over: 0.04 }]); yield* this.wait(1.05); let had = deed.to;
    for (let t = 0, n = 0; t < 2.0; t += this.step) {
      if (deed.to && deed.to !== had) { had = deed.to; const from = target.clone(), next = this.group.worldToLocal(deed.to.clone()); t = 0; n = 0; for (let k = 0; k < 0.45; k += this.step) { target.lerpVectors(from, next, glide(k / 0.45)); face(); yield; } }
      if (n < 2 && t > 0.1 + n * 0.34) { n++; this.at[s].play([{ from: 0, at: 0.15, to: reach(0.548, POINT) }, { from: 0.13, at: 0.33, to: reach(0.515, POINT) }]); } yield;
    }
    this.want.yaw = 0; this.eyes = null; yield* this.move(s, this.back(s, 1.1, [m * 0.05, 0.05, 0.02]), 1.05);
  }
  private *coin(): Script {
    yield* this.free("L"); const o = this.desk.coin, { big, toss } = this.grips, pile = (up: number) => (p: THREE.Vector3) => p.set(AT.purse.x, TOP + 7 * COIN.h + 0.0027 + up, AT.purse.z), lying = this.upright("L", WAY.coin), onThumb = this.inHand("L", toss.at, V()), flat = new THREE.Quaternion().setFromUnitVectors(UP, a.set(1, 0, 0)), show: V3 = [-0.215, 1.02, 0.36];
    this.eyes = (p) => pile(0)(p); yield* this.move("L", [{ from: 0, at: 0.52, to: this.hold("L", big, WAY.coin, pile(0.016), 1), lift: [-0.02, 0.05, -0.02] }, { from: 0.46, at: 0.68, to: this.hold("L", big, WAY.coin, pile(0)) }]); this.take("L", o, this.inHand("L", big.at, V()), lying); ping(0.25);
    this.at.L.play([{ from: 0, at: 0.62, to: this.put("L", WAY.toss, toss.f, show), lift: [-0.02, 0.02, 0.02] }]); yield* this.wait(0.12); const h = this.has(o)!; h.offP.copy(h.p); h.offQ.copy(h.q); h.p.copy(onThumb); h.q.copy(flat); h.t = 0; this.eyes = (p) => p.copy(o.position); yield* this.wait(0.52); // on the way up it slides from his fingertips onto the thumb
    const flicked = Float32Array.from(toss.f); flicked.set([-0.1, -0.25, -0.1, -0.1], 16); this.want.lean = 0.03; this.at.L.play([{ from: 0, at: 0.26, to: this.put("L", WAY.toss, toss.f, [show[0], show[1] - 0.055, show[2]]) }, { from: 0.24, at: 0.40, to: this.put("L", WAY.toss, flicked, [show[0], show[1] + 0.045, show[2]]) }]); yield* this.wait(0.35);
    const from = o.position.clone(), high = 0.40, held = V(), catchAt = this.put("L", WAY.palm, PALM, [show[0] + 0.005, show[1] - 0.02, show[2] - 0.05]); this.drop(o); ping(1); this.want.lean = 0; const inPalm = this.inHand("L", a.set(-0.002, -0.0245, 0.074), V()), long = 2 * Math.sqrt((2 * high) / G) + 0.02; this.fly = { from, t: 0, long, to: held };
    this.at.L.play([{ from: 0.03, at: 0.20, to: this.put("L", WAY.toss, flicked, [show[0], show[1] + 0.02, show[2]]) }, { from: 0.12, at: 0.52, to: catchAt }]); for (let t = 0; t < long; t += this.step) { catchAt(this.soon); held.copy(inPalm).applyQuaternion(this.soon.q).add(this.soon.w); held.y += 0.001; this.fly.t = t; yield; } this.fly = null; o.quaternion.copy(q.setFromAxisAngle(a.set(1, 0, 0), 0)); o.position.copy(held); ping(0.5);
    this.take("L", o, inPalm, new THREE.Quaternion().setFromUnitVectors(UP, a.set(0, -1, 0))); const w = catchAt; this.at.L.play([{ from: 0, at: 0.15, to: (p) => { w(p); p.w.y -= 0.045; p.f.set(CUP); } }, { from: 0.11, at: 0.55, to: (p) => { w(p); p.w.y += 0.012; p.f.set(CUP); } }, { from: 0.55, at: 0.95, to: (p) => { w(p); p.w.y += 0.03; p.w.z -= 0.01; } }]); yield* this.wait(1.25); this.want.nod = 0.10; yield* this.wait(0.45); this.want.nod = 0;
    // the fingers close, the hand turns over, and the coin comes out between thumb and fingertips
    this.at.L.play([{ from: 0, at: 0.30, to: (p) => { w(p); p.f.set(CUP); } }, { from: 0.22, at: 0.86, to: this.hold("L", big, WAY.coin, pile(0.05)) }, { from: 0.80, at: 1.04, to: this.hold("L", big, WAY.coin, pile(0)) }]); yield* this.wait(0.34); const k = this.has(o)!; k.offP.copy(k.p); k.offQ.copy(k.q); this.inHand("L", big.at, k.p); k.q.copy(lying); k.t = 0; this.eyes = (p) => pile(0)(p); yield* this.wait(0.70); this.drop(o); ping(0.2); this.eyes = null;
    yield* this.move("L", [{ from: 0, at: 0.16, to: this.hold("L", big, WAY.coin, pile(0.004), 1) }, ...this.back("L", 0.85, [0, 0.04, 0]).map((k) => ({ ...k, from: k.from + 0.12, at: k.at + 0.12 }))], 0.9);
  }
  private *scroll(): Script {
    yield* this.free("R"); const s = this.desk.scroll, g = this.grips.scroll, up = this.hold("R", g, WAY.scroll, (o) => o.set(0.415, 1.375, 0.40)), below = this.hold("R", g, WAY.scroll, (o) => o.set(0.40, 0.70, 0.30)); this.eyes = (o) => o.set(0.40, 0.75, 0.32); this.want.tip = 0.09; this.want.lean = 0.05; // from the shelf under the counter
    yield* this.move("R", [this.up("R", 0.045), { from: 0.14, at: 0.76, to: below, lift: [0.09, 0.05, -0.12] }], 0.74); s.visible = true; this.open = 0; s.position.set(0.30, 0.70, 0.32); this.take("R", s, a.copy(g.at).add(e.set(-0.108, 0, 0)), turned("R", ...WAY.scroll, new THREE.Quaternion()).invert()); slap(0.5); this.want.tip = 0; this.want.lean = 0;
    this.eyes = (o) => o.copy(s.position); yield* this.move("R", [{ from: 0, at: 0.85, to: up, lift: [0.05, 0, -0.03], over: 0.03 }], 0.62); for (let t = 0; t < 0.6; t += this.step) { this.open = glide(t / 0.6); yield; } this.open = 1; yield* this.wait(0.5); this.eyes = null; yield* this.wait(0.9); this.want.nod = 0.14; yield* this.wait(0.4); this.want.nod = 0; yield* this.wait(0.9);
    for (let t = 0; t < 0.45; t += this.step) { this.open = 1 - glide(t / 0.45); yield; } this.open = 0; slap(0.25); yield* this.move("R", [{ from: 0, at: 0.75, to: below, lift: [0.05, 0, -0.03] }], 0.74); this.drop(s); s.visible = false; yield* this.move("R", this.back("R", 1.05, [0.08, 0.05, -0.16]), 1.0);
  }
  private *keys(): Script {
    yield* this.free("R"); const g = this.grips.ring, ring = (o: THREE.Vector3) => this.fig!.at("Chest", o, KEYS).add(this.hang.lift); this.eyes = (o) => ring(o);
    yield* this.move("R", [this.up("R", 0.075), { from: 0.17, at: 0.80, to: this.hold("R", g, WAY.ring, ring, 1), lift: [0.07, 0.05, 0.08] }, { from: 0.74, at: 0.92, to: this.hold("R", g, WAY.ring, ring) }]); this.hang.to.set(0.012, 0.018, 0.05); yield* this.wait(0.3);
    jingle(); for (let t = 0; t < 1.0; t += this.step) { this.hang.shake = Math.sin(t * 24) * bump(t / 1.0); if (t > 0.55 && t - this.step <= 0.55) jingle(); yield; } this.hang.shake = 0; this.eyes = null; this.want.nod = 0.14; yield* this.wait(0.35); this.want.nod = 0; this.hang.to.set(0, 0, 0); yield* this.wait(0.35);
    yield* this.move("R", [{ from: 0, at: 0.16, to: this.hold("R", g, WAY.ring, ring, 1) }, ...this.back("R", 1.0, [0.07, 0.06, 0.05]).map((k) => ({ ...k, from: k.from + 0.12, at: k.at + 0.12 }))], 1.05);
  }
  private *news(): Script { tap(); this.eyes = null; this.want.nod = -0.08; this.want.lean = -0.03; yield* this.wait(0.55); this.want.nod = 0.13; this.want.lean = 0.03; yield* this.wait(0.45); this.want.nod = 0; this.want.lean = 0; yield* this.wait(0.7); }

  /** Something for him to do. He leaves his work for it, but he can be shown another piece while he points. */
  ask(name: Deed, piece?: Piece | null) {
    const to = piece ? onWall(piece.s + piece.w / 2, piece.y + piece.h / 2, 0.1) : undefined;
    if (this.deed?.name === "point" && name === "point" && to && this.want.yaw * this.side(to) >= 0) { this.deed.to = to; return; }
    if (this.deed || this.waiting.length) { if (this.waiting.length < 2 && this.deed?.name !== name) this.waiting.push({ name, to }); return; }
    this.start(name, to);
  }
  private side(to: THREE.Vector3) { return this.group.worldToLocal(a.copy(to)).x; }
  private start(name: Deed, to?: THREE.Vector3) { this.calm(); this.deed = { name, t: 0, to }; this.run = null; if (!this.fig || this.still) return; if (this.has(this.desk.quill) && name !== "coin") this.at.L.play([{ from: 0, at: 0.5, to: this.quill(HELD, this.nib(0.055)) }]); this.run = this[name](); }
  /** Whatever he was at is over: nothing of it goes on by itself. */
  private calm() { this.writing = false; this.leaf.held = false; this.drum.L = this.drum.R = 0; Object.assign(this.want, { yaw: 0, lean: 0, tip: 0, nod: 0, roll: 0 }); this.eyes = null; this.hang.to.set(0, 0, 0); this.hang.shake = 0; }
  private step = 0;

  /** What comes next: a deed that waits, or his work. */
  private direct(dt: number) {
    if (this.deed) this.deed.t += dt;
    if (!this.run) { const n = this.waiting.shift(); if (n) this.start(n.name, n.to); else if ((this.pause -= dt) < 0) { this.calm(); const half = this.has(this.desk.quill) || this.page.todo < 5 && this.page.todo > 0 ? "ledger" : this.count("pan") || this.count("hand") ? "scales" : this.jobs++ % 2 ? "scales" : "ledger"; this.run = this[half](); } }
    asked = !!this.deed; if (this.run?.next().done) { this.run = null; this.pause = this.deed ? 0.9 : 3.4 + 1.6 * chance(this.jobs); if (this.deed || !this.has(this.desk.quill)) this.eyes = null; this.deed = null; }
  }

  tick(time: number, delta: number, eye: THREE.Vector3) {
    const dt = Math.min(delta, 0.05), desk = this.desk, fig = this.fig; desk.light(0.95); this.step = this.still ? 0 : dt; this.group.worldToLocal(this.eye.copy(eye));
    for (const { m, glow, power } of this.mats) { m.envMapIntensity = m.metalness > 0.5 ? 1.7 : m.userData.shine ?? 0.55; m.emissiveIntensity = power > 0 && glow.getHex() ? power : 1; if (!(power > 0 && glow.getHex())) m.emissive.copy(m.color).multiplyScalar(PALE[m.name] ?? 0.12); }
    if (!fig) return this.plain(time, dt);
    this.now += this.step; if (!this.still) this.direct(dt); const { L, R } = this.at; L.step(this.step); R.step(this.step); this.stance(dt, time); this.arms(time); this.things(dt); this.dangle(dt); this.group.updateMatrixWorld(true);
  }

  /** The body goes where the hands are about to go, and gets there first. */
  private stance(dt: number, time: number) {
    const s = this.body, w = this.want, still = this.still, need = (d: Side) => { const o = this.at[d].pose(0.30, this.soon).w; return Math.max(0, Math.hypot(o.x - (d === "R" ? 0.258 : -0.258), o.y - 1.135, o.z + 0.012) - 0.505); }, turnedAway = Math.abs(w.yaw) > 0.3, r = turnedAway ? 0 : need("R"), l = turnedAway ? 0 : need("L");
    if (this.now > this.stand.until) { this.stand.side = -this.stand.side; this.stand.n++; this.stand.until = this.now + 6 + 4.5 * chance(this.stand.n + 40); } // his weight goes from one leg to the other
    const lean = 0.03 + w.lean + Math.min(0.26, 1.7 * Math.max(r, l)) + (this.writing ? 0.05 : 0), yaw = w.yaw + THREE.MathUtils.clamp((l - r) * 1.5, -0.2, 0.2), sway = 0.013 * this.stand.side; if (still) return void this.fig!.stand({ yaw: 0, lean: 0.03, tip: 0, hipX: 0, hipY: 0, breath: 0, late: 0, headYaw: 0, headPitch: 0.02, headRoll: 0 });
    spring(s.yaw, yaw, dt, turnedAway || Math.abs(s.yaw.x) > 0.3 ? 5.6 : 6.5, 0.95); spring(s.lean, lean, dt, 7, 0.95); spring(s.tip, w.tip + (l - r) * 0.4, dt, 6, 0.95); spring(s.hip, sway, dt, 2.1); spring(s.low, -0.004 - 0.02 * Math.abs(s.yaw.x) - 0.05 * Math.max(0, s.lean.x - 0.08), dt, 5); const warm = spring(s.hot, this.hot && !this.deed ? 1 : 0, dt, 6);
    // where he looks: at his work, at what is pointed out, at who stands before him, and now and then aside
    const g = this.glance; if (this.now > g.next) { g.n++; const busy = !!this.eyes; g.until = this.now + (busy ? 0.75 : 1.1 + 0.9 * chance(g.n)); g.next = g.until + 4 + 4 * chance(g.n + 7); if (busy) g.to.copy(this.eye); else g.to.set(...([[0.5, 1.0, 0.6], [-1.6, 1.7, 1.6], [0, 0.85, 0.58], [1.7, 1.8, 1.4], [-0.38, 0.85, 0.5]] as V3[])[Math.floor(chance(g.n + 3) * 5) % 5]); }
    if (this.eyes) this.eyes(a); else a.copy(this.eye); if (this.now < g.until && !this.deed) a.copy(g.to); if (warm > 0.4) a.copy(this.eye); if (this.gaze && !this.deed) this.group.worldToLocal(a.copy(this.gaze)); this.fig!.at("Head", b); b.y += 0.11; a.sub(b);
    const near = THREE.MathUtils.clamp(Math.atan2(a.x, a.z), s.yaw.x - 1.12, s.yaw.x + 1.12), down = THREE.MathUtils.clamp(-Math.atan2(a.y, Math.hypot(a.x, a.z)), -0.34, 0.60) * 0.72; spring(s.look, near * (Math.abs(s.yaw.x) > 0.2 || this.deed?.name === "point" ? 1 : 0.86), dt, 7.5, 0.9); spring(s.up, down + w.nod, dt, 8, 0.88); spring(s.roll, w.roll - 0.10 * THREE.MathUtils.clamp(s.look.x - s.yaw.x, -0.6, 0.6) + 0.04 * warm, dt, 5);
    const in_ = (time % 4.3) / 4.3, breath = in_ < 0.42 ? glide(in_ / 0.42) : 1 - glide((in_ - 0.42) / 0.5); // in a little faster than out, then a rest
    this.breath = breath; this.fig!.stand({ yaw: s.yaw.x, lean: s.lean.x, tip: s.tip.x, hipX: s.hip.x, hipY: s.low.x, breath, late: breath, headYaw: s.look.x, headPitch: s.up.x + 0.008 * Math.sin(time * 0.83), headRoll: s.roll.x });
  }
  private breath = 0;

  private arms(time: number) {
    for (const s of ["L", "R"] as const) { const o = this.poses[s], from = this.at[s].pose_; o.w.copy(from.w); o.q.copy(from.q); o.f.set(from.f); const k = this.drum[s]; if (k && !this.still) for (let i = 0; i < 4; i++) { const u = (time * 1.15 + i * 0.09) % 1.6; o.f[i * 4 + 1] -= 0.30 * bump(u / 0.34) * k; }
      if (s === "L" && this.writing) { const w = 0.045 * Math.sin(time * 17) * this.ink; o.f[1] += w; o.f[2] -= w * 0.7; o.f[5] += w * 0.8; o.f[17] += w * 0.5; } this.fig!.reach(s, o, this.still ? 0 : this.breath); }
  }

  /** Everything he handles: in his hand, in the pan, in the air, or where it belongs. */
  private things(dt: number) {
    const { desk, fig, leaf } = this; for (const h of this.held) { h.t += this.step; const k = glide(h.t / 0.22), turn = this.poses[h.d].q; h.o.position.lerpVectors(h.offP, h.p, k).applyQuaternion(turn).add(fig!.at("Hand" + h.d, c)); h.o.quaternion.copy(turn).multiply(q.copy(h.offQ).slerp(h.q, k)); }
    const pen = this.has(desk.quill); this.onPage = pen ? this.onPage + ((this.writing ? 1 : 0) - this.onPage) * (1 - Math.exp(-16 * dt)) : 0;
    if (pen && this.onPage > 0.002) { a.set(0, PEN, 0).applyQuaternion(desk.quill.quaternion).add(desk.quill.position); const t = this.now; if (this.writing) this.nib((1 - this.ink) * 0.0067)(this.nibAt).add(e.set(0.0012 * Math.sin(t * 23) * this.ink, 0, 0.0030 * Math.sin(t * 17) * this.ink)); b.copy(this.nibAt); d.subVectors(a, b).normalize(); q.setFromUnitVectors(c.set(0, 1, 0).applyQuaternion(desk.quill.quaternion), d); desk.quill.quaternion.premultiply(q.slerp(ONE, 1 - this.onPage)); desk.quill.position.copy(a).sub(c.set(0, PEN, 0).applyQuaternion(desk.quill.quaternion)); }
    if (!pen) this.settle(desk.quill, AT.well, q.setFromUnitVectors(UP, LEAN), dt); if (!this.has(desk.stamp)) this.settle(desk.stamp, AT.stamp, ONE, dt);
    for (let i = 0, n = 0; i < 3; i++) { const o = desk.loose[2 - i]; if (this.lies[2 - i] === "pan") { this.settle(o, desk.pan(n++, d), ONE, dt, 40); } else if (this.lies[2 - i] === "stack") this.settle(o, this.coinAt(2 - i)(d), ONE, dt); }
    if (this.fly) { const f = this.fly, u = f.t / f.long; desk.coin.position.lerpVectors(f.from, f.to, u); desk.coin.position.y += 0.5 * G * f.t * (f.long - f.t); desk.coin.quaternion.setFromAxisAngle(a.set(1, 0, 0), u * Math.PI * 10); } else if (!this.has(desk.coin)) this.settle(desk.coin, d.set(AT.purse.x, TOP + 7 * COIN.h + 0.0027, AT.purse.z), ONE, dt);
    if (desk.scroll.visible) desk.scroll.scale.set(1, Math.max(0.05, this.open), 1);
    if (!leaf.held && leaf.x > 0) { leaf.v += (leaf.x > 0.5 ? 1 : -1) * 7 * this.step; leaf.x += leaf.v * this.step; if (leaf.x >= 1) { leaf.x = leaf.v = 0; this.page.row = 0; this.page.run = 0; slap(0.2); } else if (leaf.x <= 0) leaf.x = leaf.v = 0; }
    desk.write(this.page.row + this.page.run * 0.999, leaf.x); desk.weigh(this.count("pan"), dt); desk.press(this.stamped < 0 ? -1 : this.now - this.stamped);
  }
  /** What was put down lies still a moment later, exactly where it belongs. */
  private settle(o: THREE.Object3D, p: THREE.Vector3, turn: THREE.Quaternion, dt: number, pace = 22) { const k = this.still ? 1 : 1 - Math.exp(-dt * pace); o.position.lerp(p, k); o.quaternion.slerp(turn, k); }

  /** Keys, chain and seal hang from his waistcoat by their own weight, so they come after him and swing out. */
  private dangle(dt: number) {
    const h = this.hang, fig = this.fig!; if (this.still || dt <= 0) return; fig.at("Chest", a, FRONT); b.subVectors(a, h.was).divideScalar(dt); if (h.was.lengthSq() === 0) b.set(0, 0, 0); h.was.copy(a); c.subVectors(b, h.v); const k = 1 - Math.exp(-dt * 14); h.v.addScaledVector(c, k); c.multiplyScalar(k / dt).applyQuaternion(q.copy(fig.turn("Chest")).invert()); // how hard the front of him is pushed, in his own directions
    const x = THREE.MathUtils.clamp(-c.x / 9.8, -0.5, 0.5), z = THREE.MathUtils.clamp(c.z / 9.8, -0.4, 0.05), bow = -this.body.lean.x; h.lift.lerp(h.to, 1 - Math.exp(-dt * 9));
    const swing = (s: { x: number; v: number }[], pace: number, damp: number, more = 1) => { spring(s[0], x * more, dt, pace, damp); spring(s[1], z * more + bow, dt, pace, damp); }; swing(h.keys, 10, 0.09, 1.3); swing(h.chain, 13, 0.13, 0.8); swing(h.fob, 11.5, 0.10, 1.2);
    fig.swing("Keys", Math.min(0.04, h.keys[1].x), 0, h.keys[0].x + 0.34 * h.shake, a.copy(h.lift).add(e.set(0.004 * h.shake, 0, 0))); fig.swing("ChainL", Math.min(0.03, h.chain[1].x * 0.7), 0, h.chain[0].x * 0.5); fig.swing("ChainR", Math.min(0.03, h.chain[1].x * 0.7), 0, h.chain[0].x * 0.5); fig.swing("Fob", Math.min(0.03, h.fob[1].x), 0, h.fob[0].x);
  }

  /** The blank figure, where there is no character of the owner's own: it stands there, looks, and nods. */
  private plain(time: number, dt: number) {
    const { rig, rest, still } = this, t = still ? 0 : time, body = rig.Body, head = rig.Head; if (this.deed && (this.deed.t += dt) > 2) this.deed = null; if (!this.deed && this.waiting.length) { const n = this.waiting.shift()!; this.start(n.name, n.to); } const p = this.deed?.t ?? 0, s = this.body; spring(s.look, THREE.MathUtils.clamp(Math.atan2(this.eye.x, this.eye.z), -1, 1), dt, 5);
    if (body) body.position.y = rest.get(body)!.y + 0.006 * Math.sin(t * 1.4); if (head) { head.position.y = rest.get(head)!.y + 0.008 * Math.sin(t * 1.4 - 0.4); head.rotation.set(-0.07 + (this.deed ? 0.28 * arc(p, 0.4, 1.4) : 0), still ? 0 : s.look.x, 0.03 * Math.sin(t * 0.5)); }
    for (const [o, k] of [[rig.ArmL, -1], [rig.ArmR, 1]] as const) if (o) o.rotation.x = Math.sin(t * 1.4 + k) * 0.03 - (this.deed && k > 0 ? 0.6 * arc(p, 0.1, 2) : 0); this.desk.write(this.page.row, 0); this.desk.weigh(0, dt); this.desk.press(-1);
  }
  /** For the checks: that nothing jumps, nothing is held in thin air, and no wrist is bent too far. */
  probe() {
    const at = (n: string) => this.fig!.at(n, V()).toArray(), tips = (s: Side) => [0, 1, 2, 3, 4].map((f) => this.fig!.tip(s, f, this.poses[s], V()).toArray()); if (!this.fig) return null;
    return { now: this.now, deed: this.deed?.name ?? "", run: !!this.run, wrist: { L: at("HandL"), R: at("HandR") }, elbow: { L: at("ForeL"), R: at("ForeR") }, chest: at("Chest"), head: this.fig.turn("Head").toArray(), turn: { L: this.poses.L.q.toArray(), R: this.poses.R.q.toArray() }, f: { L: Array.from(this.poses.L.f), R: Array.from(this.poses.R.f) }, tips: { L: tips("L"), R: tips("R") }, seen: structuredClone(this.fig.seen), held: this.held.map((h) => [h.d, h.o === this.desk.quill ? "quill" : h.o === this.desk.stamp ? "stamp" : h.o === this.desk.coin ? "coin" : h.o === this.desk.scroll ? "scroll" : "small"]), quill: this.desk.quill.position.toArray(), coin: this.desk.coin.position.toArray(), stamp: this.desk.stamp.position.toArray(), loose: this.desk.loose.map((o) => o.position.toArray()), page: { ...this.page }, leaf: this.leaf.x, lies: [...this.lies], body: { yaw: this.body.yaw.x, lean: this.body.lean.x } };
  }
  dispose() { this.desk.dispose(); this.fig?.dispose(); this.root.traverse((o) => { const m = o as THREE.Mesh; if (!m.isMesh) return; m.geometry.dispose(); (m as THREE.SkinnedMesh).skeleton?.dispose(); }); for (const { m } of this.mats) m.dispose(); this.group.removeFromParent(); }
}
/** The key ring and the middle of his waistcoat, from his chest. */
const KEYS = new THREE.Vector3(0.15, -0.128, 0.215), FRONT = new THREE.Vector3(0, -0.12, 0.23);
/** How much light the parts of him give off by themselves, so that white stays white under cool light. */
const PALE: Record<string, number> = { onyx: 0, felt: 0.4, waistcoat: 0.22, silk: 0.16, pearl: 0.2, shirt: 0.17, glove: 0.20, trim: 0.2, brass: 0.16, robe: 0.5, vest: 0.45, satin: 0.3, seam: 0.1 };
