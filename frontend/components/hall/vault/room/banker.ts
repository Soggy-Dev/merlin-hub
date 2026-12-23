import * as THREE from "three";
import { apply, arc, armsOf, bring, drum, ease, hold, lift5, PARTS, pose, settle, spring, type Act, type Arms, type Mats, type Rig, type V3 } from "../../acts";
import { articulate, flex, tipOf, turned, type Hand } from "../../hands";
import { clothe, JOINTS } from "../../HallCharacters";
import { jingle, ping, slap, thump, tick as tap, whoosh } from "../../sound";
import { dayName, type Money } from "../api";
import { ROOM } from "../safe";
import { AT, Desk, HELD, KNOB, LEAN, paper, PEN, TOP } from "./desk";
import { onWall } from "./wall3d";
import type { Piece } from "./pieces";

/** Where he stands: behind the middle of the counter, a step forward, looking at the viewer. */
export const POST = new THREE.Vector3(14.30, 0, ROOM.z);
export type Deed = "greet" | "point" | "coin" | "scroll" | "keys" | "news";
export const LONG: Record<Deed, number> = { greet: 2.8, point: 4.2, coin: 4.9, scroll: 5.6, keys: 3.0, news: 1.8 };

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

/* ---------- his work ---------- */
const ROW = 2.15, ROWS = 4, TURN = 1.9, FIRST = 1.35, PAGE = ROWS * ROW + TURN; // seconds a line takes, lines a page, turning it, and taking up the quill
const COUNT = 1.9, REST = 1.7, BACK = 2.3, ROUND = 3 * COUNT + REST + BACK; // each coin, waiting for the beam, and taking them back
const JOBS = [["ledger", FIRST + 2 * PAGE + 1.3], ["scales", ROUND * 2], ["ledger", FIRST + PAGE + 1.3], ["scales", ROUND]] as const;
const PINCH = [0.62, 0.95, 1.05, 1.05, 0.62], POINT = [0, 0.98, 1, 1, 0.7];
interface Grip { bends: number[]; at: THREE.Vector3 } // how the fingers are bent, and where thumb and first finger then meet, from the wrist
const a = new THREE.Vector3(), b = new THREE.Vector3(), c = new THREE.Vector3(), d = new THREE.Vector3(), q = new THREE.Quaternion(), q2 = new THREE.Quaternion(), UP = new THREE.Vector3(0, 1, 0);

/** The treasurer. He works by himself; what is clicked or falls due makes him look up, and afterwards he takes up something new. */
export class Banker {
  group = new THREE.Group(); desk = new Desk(); deed: { name: Deed; t: number; to?: THREE.Vector3 } | null = null;
  private root: THREE.Object3D; private rig: Rig = {}; private rest: Map<THREE.Object3D, THREE.Vector3>; private mats: Mats = []; private arms: Arms | null; private keys?: THREE.Object3D; private hands: { L: Hand | null; R: Hand | null }; private grips = new Map<string, Grip>();
  private turn = { x: 0, v: 0 }; private yaw = { x: 0, v: 0 }; private pitch = { x: 0, v: 0 }; private work = { x: 0, v: 0 }; private hung = { x: 0, v: 0 }; private wide = { x: 0, v: 0 }; private task: { job: "ledger" | "scales"; u: number; long: number } | null = null; private next = 0; private pause = 2.6; private stamped = -1; private cue = 0; private waiting: { name: Deed; to?: THREE.Vector3 }[] = []; private was = new THREE.Vector3(); private held = 0;
  /** Where the pointer is on the wall, so that his eyes can follow it; and who hears what he does. */
  gaze: THREE.Vector3 | null = null; hot = false;

  constructor(model: THREE.Object3D, private still: boolean, color = "#d9b06a") {
    const root = (this.root = model), rig = this.rig; for (const p of PARTS) rig[p] = root.getObjectByName(p); this.keys = root.getObjectByName("Keys"); root.updateMatrixWorld(true);
    this.hands = { L: articulate(rig.HandL), R: articulate(rig.HandR) }; if (rig.Eyes) (rig.Head ?? rig.Body)!.attach(rig.Eyes); if (this.keys) rig.Chest?.attach(this.keys);
    for (const [up, down] of JOINTS) if (rig[up] && rig[down]) rig[up].attach(rig[down]);
    root.traverse((o) => { const mesh = o as THREE.Mesh; if (!mesh.isMesh) return; mesh.frustumCulled = false; const m = mesh.material as THREE.MeshStandardMaterial; if (this.mats.some((x) => x.m === m)) return;
      if (m instanceof THREE.MeshPhysicalMaterial) m.sheen = 0; if (m.name === "tint") m.color.set(color).multiplyScalar(0.34); if (m.name === "tinttrim") m.color.set(color); if (m.name === "tintglow") { m.color.set(color); m.emissive.set(color); }
      if (rig.Chest) clothe(m, 0.1); polish(m); this.mats.push({ m, glow: m.emissive.clone(), power: m.emissiveIntensity }); });
    this.rest = new Map([...Object.values(rig), this.keys].filter(Boolean).map((o) => [o!, o!.position.clone()])); this.arms = armsOf(rig, this.rest, this.hands.L, this.hands.R); if (this.arms) this.arms.seed = 5;
    this.group.position.copy(POST); this.group.rotation.y = -Math.PI / 2; this.group.add(root, this.desk.group);
  }
  /** Where the tips of thumb and first finger meet when the fingers are bent like this. Worked out once: the wrist is then put where they reach what they hold. */
  private grip(side: "L" | "R", name: string, bends: number[]): Grip {
    const key = side + name, known = this.grips.get(key); if (known) return known; const h = this.hands[side]!, had = h.bend.slice(); h.bend.set(bends); flex(h); h.root.updateWorldMatrix(true, true); tipOf(h, 0, a); tipOf(h, 4, b); const at = h.root.worldToLocal(a.lerp(b, 0.5)).clone(); h.bend.set(had); flex(h);
    const made = { bends, at }; this.grips.set(key, made); return made;
  }
  /** Brings thumb and first finger to a place, by `k`: the wrist goes wherever it has to. x is his own, not counted outwards. */
  private pinch(side: "L" | "R", k: number, to: THREE.Vector3, f: V3, thumb: V3, name = "pinch", bends = PINCH, open = 0) {
    if (k <= 0) return; const m = side === "R" ? 1 : -1, g = this.grip(side, name, bends); turned(m as 1 | -1, [m * f[0], f[1], f[2]], [m * thumb[0], thumb[1], thumb[2]], q2); d.copy(g.at).applyQuaternion(q2); d.subVectors(to, d);
    bring(this.arms!, side, k, [m * d.x, d.y, d.z], f, thumb); lift5(this.arms!, side, k, (i) => bends[i] - open * (i === 4 ? 0.35 : i ? 0.12 : 0.3));
  }
  /** Where they really meet now, in his own space. */
  private meet(side: "L" | "R", out: THREE.Vector3) { const h = this.hands[side]!; tipOf(h, 0, out); tipOf(h, 4, b); return this.group.worldToLocal(out.lerp(b, 0.5)); }

  /** Something for him to do. What he is at is finished first, but he can be shown another piece while he points. */
  ask(name: Deed, piece?: Piece | null) {
    const to = piece ? onWall(piece.s + piece.w / 2, piece.y + piece.h / 2, 0.1) : undefined;
    if (this.deed?.name === "point" && name === "point" && to && this.deed.t < 3.2) { this.deed.to = to; this.deed.t = Math.min(this.deed.t, 0.9); return; }
    if (this.deed || this.waiting.length) { if (this.waiting.length < 2 && this.deed?.name !== name) this.waiting.push({ name, to }); return; }
    this.start(name, to);
  }
  private start(name: Deed, to?: THREE.Vector3) { this.deed = { name, t: 0, to }; this.cue = 0; }
  private hear(t: number, cues: [number, () => void][]) { while (this.cue < cues.length && t >= cues[this.cue][0]) cues[this.cue++][1](); }

  tick(time: number, delta: number, eye: THREE.Vector3) {
    const dt = Math.min(delta, 0.05), still = this.still, t = still ? 0 : time, { rig, rest, root, arms, desk } = this, on = (x: number) => (still ? 0 : x); desk.reset(); desk.light(0.95);
    if (this.deed) { this.deed.t += dt; if (this.deed.t > LONG[this.deed.name]) this.deed = null; } if (!this.deed && this.waiting.length && this.work.x < 0.01) { const n = this.waiting.shift()!; this.start(n.name, n.to); }
    const deed = this.deed, p = deed ? deed.t : 0;

    // Work: one job after the other with a breath in between. A deed takes him away from it; he comes back to something new.
    if (!deed && !still && !this.waiting.length) { if (this.task) { this.task.u += dt; if (this.task.u > this.task.long) { this.task = null; this.pause = 2.2; } } else if (this.work.x < 0.002 && (this.pause -= dt) < 0) { const [job, long] = JOBS[this.next++ % JOBS.length]; this.task = { job, u: 0, long }; } }
    else if (this.work.x < 0.002) { this.task = null; this.pause = 1.1; }
    const k = still ? 0 : THREE.MathUtils.clamp(spring(this.work, this.task && !deed && !this.waiting.length ? 1 : 0, dt, 8), 0, 1), task = this.task;

    // Which way he stands and looks.
    let face = 0, side = 1; if (deed?.name === "point" && deed.to && !still) { a.copy(deed.to); this.group.worldToLocal(a); const way = Math.atan2(a.x, a.z); side = way < 0 ? -1 : 1; face = side * THREE.MathUtils.clamp(Math.abs(way) - 0.95, 0, 1.1) * hold(p, 0, 0.45, 3.1, 3.4); }
    const body = still ? 0 : spring(this.turn, face, dt, 5.2, 0.95); root.rotation.y = body; root.position.set(0, 0, -0.10 * Math.min(1, Math.abs(body) / 1.2));
    b.copy(eye); this.group.worldToLocal(b); let look = Math.atan2(b.x, b.z), up = -0.10; const wall = this.gaze; if (wall && !deed) { a.copy(wall); this.group.worldToLocal(a); look = THREE.MathUtils.clamp(Math.atan2(a.x, a.z), -0.8, 0.8) * 0.55; }
    if (deed?.name === "point" && deed.to && p < 1.7) { a.copy(deed.to); this.group.worldToLocal(a); look = THREE.MathUtils.clamp(Math.atan2(a.x, a.z), -1.95, 1.95); up = -0.3; } if (deed?.name === "coin") up = -0.05 - 0.34 * arc(p, 0.85, 1.9) + 0.30 * hold(p, 2.0, 2.6, 4.2, 4.8); if (deed?.name === "scroll") { look = 0.28 * hold(p, 0.6, 1.2, 2.4, 3); up = 0; } if (deed?.name === "keys") up = 0.24 * hold(p, 0.1, 0.6, 1.5, 2.1);
    const busy = k * (task ? 1 : 0), eyes = task?.job === "scales" ? 0.42 : -0.06; look += (eyes - look) * busy; up += ((task?.job === "scales" ? 0.24 : 0.40) - up) * busy;
    const yaw = still ? 0 : spring(this.yaw, THREE.MathUtils.clamp(look - body, -1.15, 1.15), dt, 5, 0.92), pitch = still ? 0 : spring(this.pitch, up, dt, 5, 0.92), warm = still ? 0 : spring(this.wide, this.hot ? 1 : 0, dt, 7);

    for (const { m, glow, power } of this.mats) { m.envMapIntensity = m.metalness > 0.5 ? 1.7 : m.userData.shine ?? 0.55; m.emissiveIntensity = power > 0 && glow.getHex() ? power : 1; if (!(power > 0 && glow.getHex())) m.emissive.copy(m.color).multiplyScalar(PALE[m.name] ?? 0.12); }
    const act: Act = { rig, rest, root, mats: this.mats, arms, t, dt: still ? 0 : dt }, pulse = deed?.name === "coin" ? 2.2 * Math.exp(-Math.max(0, p - 3.42) * 2.6) * (p > 3.42 ? 1 : 0) : 0, look2 = LOOK; desk.write(11, 0);
    if (!arms || !rig.Chest) return this.plain(act, yaw, pitch, p, deed, dt); // the blank figure: it has no fingers to work with
    settle(arms, t); pose(act, { hot: warm * 0.8, work: Math.max(pulse, 0.25 * busy), look: look2, yaw, pitch }, 99, still, 1); rig.Head!.rotation.y = yaw; rig.Head!.rotation.x = pitch + 0.02 * Math.sin(t * 0.9);
    for (const s of ["L", "R"] as const) { bring(arms, s, 1, [0.158, 0.938, 0.478], [-0.07, -0.05, 1], [-1, 0, 0]); lift5(arms, s, 1, (i) => 0.03 - 0.16 * Math.max(0, Math.sin(t * 0.8 + i * 0.7 + (s === "L" ? 0 : 2.6))) ** 6); } // his hands rest on the open book
    if (task) (task.job === "ledger" ? this.ledger : this.scales).call(this, act, k, task.u, t, dt); else desk.weigh(0, dt);
    if (deed && !still) this.act(act, deed.name, p, t, body, side);
    apply(arms, act);
    // The keys hang from the vest: they swing behind whatever he does.
    if (this.keys) { c.copy(rig.Chest.position); const push = still ? 0 : (c.x - this.was.x) * 26 + (this.turn.v * 0.22 + arms.turn.v * 0.5) + (deed?.name === "keys" ? 1.1 * Math.sin(p * 21) * hold(p, 0.75, 0.9, 1.7, 2.0) : 0); this.was.copy(c); spring(this.hung, THREE.MathUtils.clamp(push, -0.9, 0.9), dt, 9, 0.18); this.keys.rotation.z = this.hung.x * 0.7; this.keys.rotation.x = Math.abs(this.hung.x) * -0.12; }
    this.group.updateMatrixWorld(true); if (!still) this.hold(deed?.name, p, k, task); desk.press(this.stamped < 0 ? -1 : time - this.stamped); if (deed?.name === "coin" && p >= 3.42 && p < 3.55 && time - this.stamped > 1) this.stamped = time;
  }

  /* The quill is dipped, runs along the lines, and goes back; every fourth line the page is full and is turned over. */
  private at(u: number) { // where the quill's nib should be, how far it is written, and how far the page has gone over
    const v = Math.max(0, u - FIRST), page = Math.floor(v / PAGE), w = v - page * PAGE, line = Math.min(ROWS - 1, Math.floor(w / ROW)), x = w / ROW - line, row = 7 + line, run = w < ROWS * ROW ? ease(Math.min(1, x / 0.84)) * 0.15 + 0.85 * Math.min(1, x / 0.84) : 1, home = w < ROWS * ROW && line < ROWS - 1 ? ease((x - 0.84) / 0.16) : 0;
    return { v, page, w, row, run, home, leaf: w > ROWS * ROW ? ease((w - ROWS * ROW - 0.45) / 0.95) : 0 };
  }
  private nib(out: THREE.Vector3, row: number, run: number, t: number, lift: number) { const x = -(0.09 + 0.82 * run) * 0.19; return out.set(x, paper(x) + 0.0012 + lift, AT.book.z + 0.135 - 0.27 * ((row + 0.62) / 14) + 0.0032 * Math.sin(t * 19) * (1 - Math.min(1, lift * 60))); }
  private ledger(act: Act, k: number, u: number, t: number, dt: number) {
    const arms = act.arms!, end = this.task!.long - 1.3, s = this.at(Math.min(u, end - 0.01)), took = ease((u - 0.5) / 0.15), away = ease((u - end) / 0.6), reachIn = ease(u / 0.5);
    b.copy(AT.well).addScaledVector(LEAN, PEN); this.nib(a, u < FIRST ? 7 : s.row, u < FIRST ? 0 : s.home ? s.run * (1 - s.home) : s.run, t, 0.012 * arc(s.home, 0, 1)); if (s.home > 0 && s.home < 1 && u > FIRST) { this.nib(c, s.row + 1, 0, t, 0); this.nib(a, s.row, 1, t, 0); a.lerp(c, s.home); a.y += 0.014 * Math.sin(s.home * Math.PI); } a.addScaledVector(HELD, PEN);
    const go = ease((u - 0.65) / 0.6) * (1 - away); c.lerpVectors(b, a, go); c.y += 0.05 * Math.sin(go * Math.PI);
    if (s.w > ROWS * ROW) { // the hand takes the corner and goes over with it, the quill still between the fingers
      const w = s.w - ROWS * ROW, on = hold(w, 0, 0.42, 1.42, TURN), ang = Math.PI * (1 - s.leaf); d.set(Math.cos(ang) * 0.175, paper(0.1) + 0.012 + Math.sin(ang) * 0.17, AT.book.z - 0.055); c.lerp(d, on); }
    const slack = 1 - (reachIn * (1 - ease((u - end - 0.65) / 0.55)));
    this.pinch("L", k * (1 - slack), c, [0.30, -0.30, 0.90], [-0.85, 0.45, 0.25], "pen", PINCH, 0.5 * (1 - took) + 0.5 * ease((away - 0.9) / 0.1)); this.held = took * (1 - ease((u - end - 0.6) / 0.08));
    bring(arms, "R", k * ease(u / 0.8), [0.150, 0.934, 0.500], [-0.10, -0.06, 1], [-1, 0, 0]); lift5(arms, "R", k, (i) => 0.02 - 0.1 * Math.max(0, Math.sin(t * 0.7 + i))); // the other hand keeps the book flat
    const shown = u < FIRST ? 7 : s.row + s.run * 0.999; this.desk.write(Math.min(10.999, shown), u < FIRST ? 0 : s.leaf); this.desk.weigh(0, dt); act.rig.Head!.rotation.y += 0.10 * k * (s.run - 0.5) * (1 - s.home) * -1; if (!this.turnedAt && s.leaf > 0.2) { this.turnedAt = true; slap(0.25); } if (s.leaf < 0.1) this.turnedAt = false;
  }
  private turnedAt = false;

  /* Three coins go into the pan one by one, against a weight; the beam swings, comes to rest level, and he takes them back. */
  private scales(act: Act, k: number, u: number, t: number, dt: number) {
    const w = u % ROUND, i = Math.min(2, Math.floor(w / COUNT)), v = w - i * COUNT, back = w - 3 * COUNT - REST, laid = w < 3 * COUNT ? i + (v > 1.08 ? 1 : 0) : back < 0.62 ? 3 : 0; this.desk.weigh(this.work.x > 0.4 ? laid : 0, dt);
    const from = (j: number, out: THREE.Vector3) => out.set(AT.stack.x, TOP + (5.5 + j) * 0.0066 + 0.004, AT.stack.z); let grip = 1, near = 1;
    if (w < 3 * COUNT) { from(2 - i, a); this.desk.pan(i, b).y += 0.012; const go = ease((v - 0.42) / 0.62) - ease((v - 1.28) / 0.6) * 1; c.lerpVectors(a, b, go); c.y += 0.055 * Math.sin(Math.min(1, go) * Math.PI); if (i === 2 && v > 1.28) { const o = ease((v - 1.28) / 0.6); c.lerpVectors(b, d.set(0.30, 0.92, 0.60), o); } grip = ease((v - 0.28) / 0.12) * (1 - ease((v - 1.04) / 0.12)); this.carry = v > 0.36 && v < 1.08 ? { n: [2 - i], on: grip } : null; }
    else if (back < 0) { c.set(0.30, 0.92, 0.60); near = 1; grip = 0; this.carry = null; }
    else { this.desk.pan(1, b).y += 0.008; from(1, a); const go = ease((back - 0.8) / 0.75); c.set(0.30, 0.92, 0.60).lerp(b, ease(back / 0.5)); c.lerp(a, go); c.y += 0.05 * Math.sin(go * Math.PI); c.lerp(d.set(0.30, 0.92, 0.60), ease((back - 1.75) / 0.5)); grip = ease((back - 0.5) / 0.12) * (1 - ease((back - 1.6) / 0.12)); this.carry = back > 0.62 && back < 1.62 ? { n: [0, 1, 2], on: 1 } : null; }
    this.pinch("R", k * near * ease(u / 0.4), c, [-0.12, -0.62, 0.78], [-0.9, -0.1, 0.1], "coin", PINCH, 1 - grip); drum(act.arms!, "L", k * hold(w, 3 * COUNT, 3 * COUNT + 0.3, 3 * COUNT + REST, 3 * COUNT + REST + 0.4), t);
    act.rig.Head!.rotation.x += 0.12 * k * arc(w, 3 * COUNT + 0.9, 3 * COUNT + 1.6); // level: a nod
    for (let j = 0; j < 3; j++) { const lies = 2 - j; if ((w < 3 * COUNT ? j < i || (j === i && v >= 1.08) : back < 0.62) && this.work.x > 0.4) this.desk.pan(j, this.desk.loose[lies].position); } const beat = Math.floor(u / ROUND) * 10 + laid; if (beat !== this.beat) { if (laid > 0 && k > 0.6) ping(0.18); this.beat = beat; }
  }
  private carry: { n: number[]; on: number } | null = null; private beat = -1;

  /** What he does when he is asked, or when something is due. */
  private act(act: Act, name: Deed, p: number, t: number, body: number, side: number) {
    const arms = act.arms!, head = act.rig.Head!, desk = this.desk;
    if (name === "greet") { const k = hold(p, 0.35, 0.95, 1.9, 2.7); bring(arms, "R", k, [0.40, 1.27, 0.38], [0.10 + 0.16 * Math.sin((p - 0.9) * 8) * k, 1, 0.10], [-1, 0, 0], 0.03); head.rotation.x += 0.20 * arc(p, 1.7, 2.5) - 0.06 * hold(p, 0, 0.4, 1.4, 1.8); head.rotation.z += 0.05 * k; }
    else if (name === "point") {
      const k = hold(p, 0.25, 0.95, 3.0, 3.7), far = Math.min(1, Math.abs(body) / 1.0) * hold(p, 0, 0.3, 3.3, 3.9), R = side > 0 ? "R" : "L", other = side > 0 ? "L" : "R"; bring(arms, other, far, [0.375, 0.70, 0.10], [0.02, -1, 0.16], [-0.25, 0.1, 1], 0.32);
      a.copy(this.deed!.to!); this.group.worldToLocal(a).sub(act.root.position).applyAxisAngle(UP, -body); const s = arms[R].arm.s; d.subVectors(a, s).normalize(); if (d.z < 0.12) { d.z = 0.12; d.normalize(); } const m = side, tapped = 0.022 * arc(p, 1.5, 1.8) + 0.022 * arc(p, 1.9, 2.2); b.copy(s).addScaledVector(d, 0.50 + tapped); bring(arms, R, k, [m * b.x, b.y, b.z], [m * d.x, d.y, d.z], [-0.2, 1, 0.1]); lift5(arms, R, k, (i) => POINT[i]);
      this.hear(p, [[0.1, () => whoosh(0.35)]]); }
    else if (name === "coin") {
      this.hear(p, [[0.36, () => ping(0.25)], [0.98, () => ping(1)], [1.86, () => ping(0.4)], [2.68, () => ping(0.2)], [3.42, () => { thump(); slap(0.5); }]]);
      const take = hold(p, 0, 0.38, 2.74, 3.25), show = hold(p, 0.42, 0.90, 1.96, 2.62); a.set(AT.purse.x, TOP + 7 * 0.0066 + 0.006, AT.purse.z); c.copy(a).lerp(b.set(-0.235, 1.045, 0.50), show); c.y -= 0.03 * arc(p, 0.80, 0.98) - 0.035 * arc(p, 0.96, 1.14) + 0.045 * arc(p, 1.84, 2.02); const palm = ease((show - 0.2) / 0.7);
      this.pinch("L", take, c, [-0.12 * (1 - palm) - 0.05 * palm, -0.60 * (1 - palm) + 0.10 * palm, 0.8], [-0.9 * (1 - palm) + 0.15 * palm, 0.9 * palm, 0.1], "coin", PINCH, 1 - ease((p - 0.26) / 0.1) * (1 - ease((p - 2.68) / 0.1))); const flick = arc(p, 0.94, 1.12); arms.L.bend[4] -= 0.9 * flick; const wait = hold(p, 1.1, 1.3, 1.72, 1.86); lift5(arms, "L", wait * take, (i) => (i === 4 ? 0.1 : 0.30));
      const press = hold(p, 2.20, 2.75, 4.1, 4.75), carry = hold(p, 2.86, 3.2, 3.62, 4.05), blow = ease((p - 3.26) / 0.16) ** 2 * (1 - ease((p - 3.56) / 0.2)); a.copy(AT.stamp).setY(TOP + KNOB); b.copy(AT.mark).setY(paper(AT.mark.x) + KNOB); c.lerpVectors(a, b, carry); c.y += 0.17 * Math.sin(Math.min(1, carry) * Math.PI * 0.5) * (1 - blow) * (carry > 0 ? 1 : 0); this.pinch("R", press, c, [-0.25, -0.55, 0.8], [-0.85, -0.2, 0.2], "knob", [0.7, 0.8, 0.85, 0.9, 0.55], 1 - ease((p - 2.72) / 0.12) * (1 - ease((p - 4.08) / 0.12))); head.rotation.x += 0.10 * arc(p, 3.36, 3.8);
    } else if (name === "scroll") { this.hear(p, [[0.75, () => slap(0.5)], [4.7, () => slap(0.25)]]); const k = hold(p, 0, 0.75, 4.6, 5.5); a.set(0.30, 0.86, 0.36).lerp(b.set(0.47, 1.45, 0.38), k); this.pinch("R", hold(p, 0, 0.4, 5.0, 5.6), a, [-0.45, 0.35, 0.8], [-0.4, 0.8, -0.3], "coin", PINCH, 0); head.rotation.x += 0.12 * arc(p, 2.6, 3.3); desk.scroll.visible = k > 0.03; desk.scroll.scale.set(1, Math.max(0.04, ease((k - 0.55) / 0.45)), 1); }
    else if (name === "keys") { this.hear(p, [[0.8, jingle], [1.35, jingle]]); const k = hold(p, 0, 0.62, 2.0, 2.8), ring = this.keys; if (ring) { ring.getWorldPosition(a); this.group.worldToLocal(a); a.y -= 0.028; a.z += 0.012; a.x += 0.006 * Math.sin(p * 21) * hold(p, 0.75, 0.9, 1.7, 2); this.pinch("R", k, a, [-0.72, -0.30, -0.10], [0.1, 0.55, 0.75], "coin", PINCH, 1 - ease((p - 0.6) / 0.12)); } head.rotation.x += 0.14 * arc(p, 2.0, 2.7); }
    else { head.rotation.x += -0.10 * hold(p, 0, 0.4, 1.1, 1.7) + 0.13 * arc(p, 0.9, 1.6); this.hear(p, [[0.1, () => tap()]]); }
  }
  /** Puts what is held into the hand that holds it, after the arms have moved. */
  private hold(name: Deed | undefined, p: number, k: number, task: { job: string; u: number } | null) {
    const desk = this.desk;
    if (task?.job === "ledger" && this.held > 0) { const on = this.held * ease(k * 1.6 - 0.3); this.meet("L", a); q.setFromUnitVectors(UP, LEAN); const go = ease((task.u - 0.65) / 0.5) * (1 - ease((task.u - this.task!.long + 1.3) / 0.6)); q2.setFromUnitVectors(UP, HELD); q.slerp(q2, go); c.set(0, -PEN, 0).applyQuaternion(q).add(a); desk.quill.position.lerp(c, on); desk.quill.quaternion.slerp(q, on); }
    if (task?.job === "scales" && this.carry) { this.meet("R", a); this.carry.n.forEach((n, i) => { b.copy(a); b.y += -0.002 + (i - (this.carry!.n.length - 1) / 2) * 0.0066; desk.loose[n].position.lerp(b, ease(k * 1.6 - 0.3)); }); }
    if (name === "coin") {
      if (p > 0.38 && p < 2.70) { this.meet("L", a); a.y += 0.006; const up = (p - 0.98) / 0.88; desk.coin.position.copy(a); if (up > 0 && up < 1) { this.toss ??= a.clone(); desk.coin.position.lerpVectors(this.toss, a, up); desk.coin.position.y += 4 * 0.44 * up * (1 - up); desk.coin.rotation.x = up * Math.PI * 12; } else { desk.coin.rotation.x = 0; if (up >= 1) this.toss = null; } } else this.toss = null;
      if (p > 2.76 && p < 4.12) { this.meet("R", a); a.y -= KNOB; desk.stamp.position.lerp(a, Math.min(1, Math.max(0, (p - 2.76) / 0.08)) * (1 - ease((p - 4.02) / 0.1))); }
    }
    if (name === "scroll") { this.meet("R", a); desk.scroll.position.copy(a).add(b.set(-0.085, 0, 0.018)); desk.scroll.rotation.set(0.10, -0.12, 0.03 * Math.sin(p * 3)); }
  }
  private toss: THREE.Vector3 | null = null;
  /** The blank figure, where there is no character of the owner's own: it stands there, looks, and nods. */
  private plain(act: Act, yaw: number, pitch: number, p: number, deed: { name: Deed } | null, dt: number) { const { rig, rest, t } = act, body = rig.Body, head = rig.Head; if (body) body.position.y = rest.get(body)!.y + 0.006 * Math.sin(t * 1.4); if (head) { head.position.y = rest.get(head)!.y + 0.008 * Math.sin(t * 1.4 - 0.4); head.rotation.set(pitch * 0.7 + (deed ? 0.28 * arc(p, 0.4, 1.4) : 0), yaw, 0.03 * Math.sin(t * 0.5)); } for (const [o, s] of [[rig.ArmL, -1], [rig.ArmR, 1]] as const) if (o) o.rotation.x = Math.sin(t * 1.4 + s) * 0.03 - (deed && s > 0 ? 0.6 * arc(p, 0.1, 2) : 0); this.desk.weigh(0, dt); this.desk.press(-1); }
  /** For the check that nothing jumps and nothing is held in thin air. */
  probe() { const h = (s: "L" | "R") => { const v = new THREE.Vector3(); this.rig[s === "L" ? "HandL" : "HandR"]?.getWorldPosition(v); return this.group.worldToLocal(v).toArray(); }; const v = new THREE.Vector3(), low = (s: "L" | "R") => (this.hands[s] ? Math.min(...[0, 1, 2, 3, 4].map((f) => this.group.worldToLocal(tipOf(this.hands[s]!, f, v)).y)) : 9); return { L: h("L"), R: h("R"), low: [low("L"), low("R")], pinch: this.arms ? [this.meet("L", v).toArray(), this.meet("R", v).toArray()] : null, nib: this.desk.quill.position.toArray(), pen: this.held, job: this.task?.job ?? "", u: this.task?.u ?? 0, work: this.work.x, deed: this.deed?.name ?? "", p: this.deed?.t ?? 0, head: this.rig.Head?.quaternion.toArray() ?? [], coin: this.desk.coin.position.toArray() }; }
  dispose() { this.desk.dispose(); this.root.traverse((o) => { const m = o as THREE.Mesh; if (!m.isMesh) return; m.geometry.dispose(); (m as THREE.SkinnedMesh).skeleton?.dispose(); }); for (const { m } of this.mats) m.dispose(); this.group.removeFromParent(); }
}
const LOOK = new THREE.Vector2();
/** How much light the parts of him give off by themselves, so that white stays white under cool light. */
const PALE: Record<string, number> = { onyx: 0, felt: 0.4, waistcoat: 0.22, silk: 0.16, pearl: 0.2, shirt: 0.17, glove: 0.20, trim: 0.2, brass: 0.16, robe: 0.5, vest: 0.45, satin: 0.3, seam: 0.1 };
