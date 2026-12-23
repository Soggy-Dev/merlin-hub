import * as THREE from "three";
import { armOf, flex, gripOf, reach, turned, type Arm, type Hand } from "./hands";
import { beep, chime, clink, shimmer, thump, tick, whoosh } from "./sound";
import { WING } from "./mail";

/**
 * What the members do. Everyone has one job that can be read from across the table, a few small things in between, and something of their own when clicked:
 *   scythe  turns an hourglass; takes the scythe in hand, drums with the fingers, looks at a closing fist
 *   typing  types on a keyboard of light, with code running over a screen; drums, thinks with the fingertips together
 *   staff   turns a map of the stars above open hands; takes the staff in hand, thinks
 *   float   the astronaut: listens to the radio in the helmet, and reads what the raven brings; drums, thumb up, takes the flag in hand
 *   hops    reads a book and turns its pages; looks about, hops
 *   hammer  works glowing iron on an anvil; looks about
 *   nod     the blank figure: listens with its hands in its sleeves, and nods
 */
export const PARTS = ["Body", "Head", "Eyes", "ArmL", "ArmR", "Chest", "Mark", "ForeL", "ForeR", "HandL", "HandR", "Scythe", "Staff", "Flag"] as const;
export type Rig = Partial<Record<(typeof PARTS)[number], THREE.Object3D>>;
export type Mats = { m: THREE.MeshStandardMaterial; glow: THREE.Color; power: number }[];
export type V3 = [number, number, number];
export const ease = (x: number) => { const v = Math.min(1, Math.max(0, x)); return v * v * (3 - 2 * v); };
/** 0 to 1 and back to 0 between a and d, holding from b to c. */
export const hold = (x: number, a: number, b: number, c: number, d: number) => ease((x - a) / (b - a)) * (1 - ease((x - c) / (d - c)));
export const arc = (t: number, a: number, b: number) => (t > a && t < b ? Math.sin(((t - a) / (b - a)) * Math.PI) : 0);
export const chance = (n: number) => { const v = Math.sin(n * 127.1 + 11.7) * 43758.5453; return v - Math.floor(v); };

/* ---------- two arms, to which several wishes can be added ---------- */
interface Side { arm: Arm; hand: Hand | null; to: THREE.Vector3; turn: THREE.Quaternion; bend: Float32Array; head: number } // `head`: how much this hand belongs to the head it touches
/** Something with weight: it sets off gently, goes a little past where it is wanted, and settles. */
export interface Spring { x: number; v: number }
export function spring(s: Spring, to: number, dt: number, pace: number, damp = 1) {
  for (let left = Math.min(dt, 0.1); left > 1e-6; left -= 0.012) { const h = Math.min(left, 0.012); s.v += ((to - s.x) * pace * pace - 2 * damp * pace * s.v) * h; s.x += s.v * h; }
  return s.x;
}
/** `lean`: how far the upper body leans back in the chair, in radians. Hands are always aimed in the character's own space, however it leans.
 *  `turn`, `tilt` and `bow` are the shoulders following the hands, `lift` is the breath in them. */
export interface Arms { L: Side; R: Side; lean: number; turn: Spring; tilt: Spring; bow: Spring; lift: number; t: number; seed: number }
export function armsOf(rig: Rig, rest: Map<THREE.Object3D, THREE.Vector3>, L: Hand | null, R: Hand | null): Arms | null {
  const l = armOf(rest, rig.ArmL, rig.ForeL, rig.HandL, -1), r = armOf(rest, rig.ArmR, rig.ForeR, rig.HandR, 1);
  const side = (arm: Arm, hand: Hand | null): Side => ({ arm, hand, to: arm.w.clone(), turn: new THREE.Quaternion(), bend: new Float32Array(5), head: 0 });
  return l && r ? { L: side(l, L), R: side(r, R), lean: 0, turn: { x: 0, v: 0 }, tilt: { x: 0, v: 0 }, bow: { x: 0, v: 0 }, lift: 0, t: 0, seed: 0 } : null;
}
const FLAT = new THREE.Quaternion(), p = new THREE.Vector3(), q = new THREE.Quaternion(), q2 = new THREE.Quaternion(), d = new THREE.Vector3(), UP = new THREE.Vector3(0, 1, 0);
export const slow = (t: number, n: number) => Math.sin(t * 0.37 + n) * 0.6 + Math.sin(t * 0.83 + n * 2.3) * 0.4; // never repeats in a way one could notice
/** Start again from hands flat on the table. */
export function settle(a: Arms, t = 0) { a.lean = 0; a.lift = 0; a.t = t; for (const s of [a.L, a.R]) { s.to.copy(s.arm.w); s.turn.copy(FLAT); s.bend.fill(0); s.head = 0; if (s.hand) s.hand.wrap = 0; } }
const BACK = new THREE.Vector3(0, 1, 0), tip = new THREE.Quaternion(), slid = new THREE.Vector3(), X = new THREE.Vector3(1, 0, 0);
/** The shoulders go with the hands: they turn and tip towards whichever is out, a little late, and shift by themselves when nothing is done. Then the arms reach from wherever the shoulders are. */
const WAIST = new THREE.Vector3(0, 1.0, 0), sway = new THREE.Quaternion(), swayed = new THREE.Euler(0, 0, 0, "YXZ");
function follow(a: Arms, { rig, dt }: Act) {
  const out = (s: Side) => d.subVectors(s.to, s.arm.w), l = out(a.L).clone(), r = out(a.R).clone(), live = dt > 0 ? 1 : 0, n = a.seed, calm = 1 - 0.85 * Math.max(a.L.head, a.R.head);
  const turn = calm * THREE.MathUtils.clamp((r.z - l.z) * 0.34 + (r.x + l.x) * 0.16, -0.09, 0.09) + live * 0.016 * slow(a.t, n + 1), tilt = calm * THREE.MathUtils.clamp((r.y - l.y) * 0.13, -0.055, 0.055) + live * 0.010 * slow(a.t * 0.9, n + 4), bow = calm * THREE.MathUtils.clamp((l.z + r.z) * 0.12 - (l.y + r.y) * 0.025, -0.03, 0.05) + live * 0.007 * slow(a.t * 0.7, n + 7);
  if (live) { spring(a.turn, turn, dt, 6.2, 0.62); spring(a.tilt, tilt, dt, 5.4, 0.62); spring(a.bow, bow, dt, 5.0, 0.7); } else { a.turn.x = turn; a.tilt.x = tilt; a.bow.x = bow; }
  sway.setFromEuler(swayed.set(a.bow.x, a.turn.x, a.tilt.x));
  for (const o of [rig.Chest!, rig.Head!, rig.ArmL!, rig.ArmR!]) { o.position.sub(WAIST).applyQuaternion(sway).add(WAIST); o.position.y += a.lift * (o === rig.ArmL || o === rig.ArmR ? 1 : 0); }
  rig.Chest!.quaternion.premultiply(sway); rig.Body!.rotation.y += a.turn.x * 0.4;
  // The head keeps its eyes where they were: it gives back most of the turn, and all of the tilt.
  q.copy(sway).slerp(FLAT, 0.75); rig.Head!.quaternion.premultiply(q);
}
export function apply(a: Arms, act: Act) {
  const { rig, rest } = act;
  for (const n of ["ArmL", "ArmR"] as const) rig[n]!.position.copy(rest.get(rig[n]!)!);
  const far = [a.L, a.R].map((s) => Math.min(1, s.to.distanceTo(s.arm.w) / 0.2)); follow(a, act);
  if (a.lean) { // Everything above the seat tips back about the small of the back, and the seat slides forward a little, so that the helmet stays clear of the chair. The legs stay.
    tip.setFromAxisAngle(X, -a.lean); slid.set(0, -0.10 * a.lean, 0.42 * a.lean);
    for (const n of ["Body", "Chest", "Head", "ArmL", "ArmR"] as const) { const o = rig[n]!; o.position.sub(BACK).applyQuaternion(tip).add(BACK).add(slid); if (n !== "ArmL" && n !== "ArmR") o.quaternion.premultiply(tip); }
    tip.invert(); for (const s of [a.L, a.R]) { s.to.sub(slid).sub(BACK).applyQuaternion(tip).add(BACK); s.turn.premultiply(tip); } tip.invert();
  }
  for (const s of [a.L, a.R]) { q.copy(sway).invert().slerp(FLAT, s.head); s.to.y -= a.lift * (1 - s.head); s.to.sub(WAIST).applyQuaternion(q).add(WAIST); s.turn.premultiply(q); } // a hand on the helmet goes with it
  for (const [i, s] of [a.L, a.R].entries()) {
    reach(s.arm, s.to, s.turn, far[i]); s.arm.arm.quaternion.premultiply(sway); if (a.lean) s.arm.arm.quaternion.premultiply(tip);
    if (s.hand) { s.hand.bend.set(s.bend.subarray(0, s.hand.bend.length)); flex(s.hand); }
  }
}
/** Brings a hand somewhere, by `k`. x counts outwards from the middle, so that the same numbers do for both sides. It goes there in a bow, up and out, the wrist a little ahead and the fingers one after another. */
export function bring(a: Arms, side: "L" | "R", k: number, to: V3, f: V3, thumb: V3, bend = 0) {
  if (k <= 0) return;
  const s = a[side], m = side === "R" ? 1 : -1;
  const way = Math.sin(Math.PI * k), far = p.set(m * to[0], to[1], to[2]).distanceTo(s.to), hang = a.t ? 0.0035 : 0;
  p.y += hang * slow(a.t * 2.1, a.seed); p.z += hang * slow(a.t * 1.7, a.seed + 3); s.to.lerp(p, k); s.to.y += way * Math.min(0.05, 0.13 * far); s.to.x += m * way * Math.min(0.035, 0.09 * far); s.turn.slerp(turned(m, [m * f[0], f[1], f[2]], [m * thumb[0], thumb[1], thumb[2]], q), k ** 0.8);
  for (let i = 0; i < 5; i++) s.bend[i] += (bend - s.bend[i]) * ease(k * 1.32 - 0.08 * Math.min(i, 4)) + 0.14 * way * (1 - k) * (i < 4 ? 1 : 0.4);
}
export const lift5 = (a: Arms, side: "L" | "R", k: number, f: (i: number) => number) => { for (let i = 0; i < 5; i++) a[side].bend[i] += (f(i) - a[side].bend[i]) * k; };

/** Everything a job needs to know in a frame. */
export interface Act { rig: Rig; rest: Map<THREE.Object3D, THREE.Vector3>; root: THREE.Object3D; mats: Mats; arms: Arms | null; t: number; dt: number; g?: number } // `g`: how much of the pastime is left when something else comes up
const poles = new WeakMap<THREE.Object3D, [THREE.Vector3, THREE.Vector3]>();
/** Half the thickness of each where it is held, and where it stands when it is. */
const GIRTH = { Scythe: 0.0262, Staff: 0.0200, Flag: 0.0160 }, HELD: V3 = [0.6, 1.12, 0.36], w = new THREE.Vector3();
/** The scythe, staff or flag swings out from the chair and stands upright beside the table; the hand comes up behind it, slides on until the pole lies in the palm, and closes. `k`: how far; `up`: metres off the floor; `spin`: turns about itself. */
function wield(a: Act, name: keyof typeof GIRTH, k: number, up = 0, spin = 0) {
  const o = a.rig[name]; if (!o || !a.arms || k <= 0) return;
  let ends = poles.get(o); if (!ends) { const e = o.userData.pole ? (JSON.parse(o.userData.pole) as V3[]).map((v) => new THREE.Vector3(...v)) : [new THREE.Vector3(), new THREE.Vector3(0, 1, 0)]; poles.set(o, (ends = [e[0], e[1]])); }
  const at = o.position.clone(), was = o.quaternion.clone(), right = a.rest.get(o)!.x > 0, m = right ? 1 : -1, s = a.arms[right ? "R" : "L"], go = ease(k / 0.62);
  q.setFromUnitVectors(d.subVectors(ends[1], ends[0]).normalize(), UP); q2.setFromAxisAngle(UP, spin).multiply(q);
  o.position.lerpVectors(at, p.set(m * HELD[0], up, HELD[2]), go); o.position.x += m * 0.16 * Math.sin(Math.PI * go); o.quaternion.slerpQuaternions(was, q2, go);
  if (!s.hand) return;
  // The wrist goes wherever it must for the pole to run through the closed fingers.
  const grip = gripOf(s.hand, GIRTH[name]), on = ease((k - 0.5) / 0.28), come = ease(k / 0.5);
  turned(m, [m * 0.62, 0, 0.78], [0, 1, 0], q); w.copy(grip.at); w.y -= 0.035 * (1 - on); w.z += 0.17 * (1 - on); w.applyQuaternion(q);
  s.to.lerp(p.set(m * HELD[0], HELD[1] + up, HELD[2]).sub(w), come); s.turn.slerp(q, come);
  for (let i = 0; i < 5; i++) s.bend[i] *= 1 - come;
  s.hand.pole = grip; s.hand.wrap = ease((k - 0.74) / 0.26);
}
export const drum = (a: Arms, side: "L" | "R", k: number, t: number) => lift5(a, side, k, (i) => (i === 4 ? -0.05 : -0.42 * Math.max(0, Math.sin(t * 7.5 + i * 0.95)) ** 2));

/** Two fingers of the right hand against the side of the helmet; `off`: metres short of it. */
function toEar(a: Arms, k: number, off: number) { a.R.head = Math.max(a.R.head, k); bring(a, "R", k, [0.48 + off, 1.44, 0.10], [-0.25, 0.93, -0.12], [0, 0.1, -1], 0.6); lift5(a, "R", k, (i) => (i < 2 ? 0.12 : i === 4 ? 0.3 : 0.95)); }

/* ---------- the jobs ---------- */
/** `k`: how much of it, `t`: a clock. The things they work with are in Props.ts. */
export const JOBS: Record<string, (a: Act, k: number, t: number) => void> = {
  scythe: (a, k, t) => { // one hand over the glass, turning it when the sand has run out
    const u = t % GLASS, turn = hold(u, 0, 0.35, 1.0, 1.5); a.rig.Head!.rotation.x += 0.16 * k; if (!a.arms) return;
    bring(a.arms, "R", k * turn, [0.10, 1.08 + 0.05 * arc(u, 0.3, 1.0), 0.54], [-0.35, -0.55, 0.75], [-0.8, 0.2, 0], 0.55);
    drum(a.arms, "L", k * (u > 3 && u < 5.5 ? 1 : 0), t);
  },
  typing: (a, k, t) => {
    a.rig.Head!.rotation.x += 0.10 * k; if (!a.arms) return;
    for (const [s, n] of [["L", 0], ["R", 5]] as const) {
      const c = t * 4.2 + n * 0.7, beat = Math.floor(c), go = ease((c - beat - 0.35) / 0.65), key = (f: (b: number) => number) => f(beat) + (f(beat + 1) - f(beat)) * go, hop = key((b) => chance(b * 0.37 + n) - 0.5) * 0.055; // from key to key, and a moment on each
      bring(a.arms, s, k, [0.155 + hop, 0.905 + 0.004 * Math.sin(t * 13 + n) + 0.012 * Math.sin(Math.PI * go), 0.525 + 0.02 * key((b) => chance(b + n))], [-0.16, -0.10, 1], [-1, 0, 0]);
      lift5(a.arms, s, k, (i) => { const b = (t * (7 + i) + n + i * 1.7) * 0.302, down = Math.max(0, Math.sin(b * Math.PI * 2)) ** 1.5; return 0.10 + 0.42 * down * (chance(Math.floor(b) + i * 3 + n) > 0.35 ? 1 : 0.12); });
    }
  },
  staff: (a, k, t) => { // palms up under the stars, fingers slowly working them
    a.rig.Head!.rotation.x += 0.06 * k; if (!a.arms) return;
    for (const [s, n] of [["L", 0], ["R", 2]] as const) { bring(a.arms, s, k, [0.235, 0.955 + 0.02 * Math.sin(t * 1.1 + n), 0.52 + 0.02 * Math.cos(t * 0.8 + n)], [-0.25, 0.25, 0.95], [1, 0.25, 0]); lift5(a.arms, s, k, (i) => 0.22 + 0.2 * Math.sin(t * 1.6 + i * 0.8 + n)); }
  },
  float: (a, k, t) => { // two fingers to the side of the helmet, and a nod now and then
    a.rig.Head!.rotation.z -= 0.07 * k; a.rig.Head!.rotation.x += 0.09 * k * arc(t % 2.6, 1.4, 2.0); if (!a.arms) return;
    toEar(a.arms, k, 0.006); drum(a.arms, "L", k * 0.8, t);
  },
  hops: (a, k, t) => { const u = t % PAGE; a.rig.Body!.rotation.x += 0.13 * k; if (a.rig.Eyes) a.rig.Eyes.position.x += 0.03 * k * Math.sin(((t % 2.6) / 2.6) * Math.PI * 2); a.rig.ArmR!.rotation.x -= 0.5 * k * arc(u, 0, 0.9); a.rig.ArmR!.rotation.y += 0.5 * k * arc(u, 0.1, 0.9); },
  hammer: (a, k, t) => { const [up, hit] = blows(t % BLOW, [0.55], 1.0); a.rig.ArmR!.rotation.x += k * (1.2 - 1.25 * up); a.rig.Body!.rotation.y *= 1 - k; a.rig.Body!.rotation.x += k * (0.10 - 0.08 * up + 0.05 * hit); if (a.rig.Eyes) a.rig.Eyes.position.y -= 0.02 * k; },
  nod: (a, k, t) => { if (a.rig.Head) { a.rig.Head.rotation.x += 0.10 * k + 0.07 * k * Math.max(0, Math.sin(t * 2.3)); a.rig.Head.rotation.z += 0.05 * k * Math.sin(t * 0.9); } },
};
export const GLASS = 7.5, PAGE = 3.4, BLOW = 1.25;
/** How far a hammer is raised, and how fresh the last blow is. */
export function blows(t: number, at: number[], big: number): [number, number] {
  return [at.reduce((a, k) => a + (t < k ? ease((t - k + 0.42) / 0.28) * (1 - Math.min(1, Math.max(0, (t - k + 0.09) / 0.09)) ** 2) : 0), 0) * big, at.reduce((a, k) => a + (t > k ? Math.exp(-(t - k) * 13) : 0), 0)];
}

/* ---------- in between ---------- */
type Idle = (a: Act, u: number, t: number) => void; // u: seconds into it, of 5
const left = (a: Act) => a.g ?? 1;
const IDLE = 5, idles: Record<string, Idle> = {
  drum: (a, u, t) => { if (a.arms) drum(a.arms, "R", left(a) * hold(u, 0, 0.4, 3.4, 4), t); },
  /** Turns a hand over, closes it finger by finger, and opens it again. */
  fist: (a, u) => { const k = left(a) * hold(u, 0, 0.9, 3.9, 4.9); if (!a.arms) return; bring(a.arms, "R", k, [0.23, 1.09, 0.50], [-0.35, 0.55, 0.75], [1, 0.2, 0.2]); lift5(a.arms, "R", k, (i) => 0.08 + 0.9 * hold(u, 1.1 + (3 - Math.min(i, 3)) * 0.16, 1.6 + (3 - Math.min(i, 3)) * 0.16, 3.0, 3.6)); a.rig.Head!.rotation.x += 0.18 * k; a.rig.Head!.rotation.y += 0.22 * k; },
  think: (a, u, t) => { const k = left(a) * hold(u, 0, 0.9, 4, 4.9); if (!a.arms) return; for (const s of ["L", "R"] as const) { bring(a.arms, s, k, [0.1725 + ((a.arms[s].hand?.thick ?? 0.0137) - 0.0137), 1.0, 0.44], [-0.18, 0.62, 0.78], [-0.1, 0.8, -0.6], 0.1); lift5(a.arms, s, k, (i) => 0.10 + 0.018 * Math.sin(t * 2.2 + i * 0.7)); } a.rig.Head!.rotation.x += 0.06 * k; },
  arms: (a, u) => { const k = left(a) * hold(u, 0, 0.9, 3.8, 5); for (const n of ["Scythe", "Staff", "Flag"] as const) if (a.rig[n]) wield(a, n, k); },
  thumb: (a, u) => { const k = left(a) * hold(u, 0, 0.6, 2.4, 3.1); if (!a.arms) return; bring(a.arms, "L", k, [0.30, 1.13, 0.52], [-0.5, 0.1, 0.85], [0, 1, 0]); lift5(a.arms, "L", k, (i) => (i === 4 ? -0.1 : 1)); a.rig.Head!.rotation.x += 0.1 * arc(u, 0.9, 1.6); },
  about: (a, u) => { const k = left(a) * hold(u, 0, 0.5, 4.2, 5); a.rig.Body!.rotation.y += 0.32 * k * Math.sin(u * 1.5); if (a.rig.Eyes) a.rig.Eyes.position.x += 0.03 * k * Math.sin(u * 1.5 + 0.4); },
  hop: (a, u) => { a.rig.Body!.position.y += left(a) * 0.07 * (arc(u, 0.2, 0.55) + arc(u, 0.62, 0.97)); a.rig.Body!.rotation.z += left(a) * 0.05 * Math.sin(u * 9) * hold(u, 0, 0.2, 1, 1.3); },
  sway: (a, u) => { if (a.rig.Head) a.rig.Head.rotation.z += left(a) * 0.09 * Math.sin(u * 1.25) * hold(u, 0, 0.5, 4.4, 5); },
};
const OWN: Record<string, string[]> = { scythe: ["arms", "drum", "fist"], typing: ["drum", "think", "fist"], staff: ["arms", "think", "drum"], float: ["drum", "thumb", "arms"], hops: ["about", "hop"], hammer: ["about", "hop"], nod: ["sway"] };
const SLOT = 11;
/** What someone is doing at this moment without being asked: usually nothing, sometimes a little thing, and now and then their job. */
export function pastime(move: string, seed: number, t: number): { n: number; job: number; idle: Idle | null; u: number } {
  const n = Math.floor(t / SLOT + seed * 0.37), u = (t / SLOT + seed * 0.37 - n) * SLOT, c = chance(n * 3.1 + seed * 17), own = OWN[move] ?? OWN.nod;
  if (c < 0.40) return { n, job: hold(u, 0.3, 1.1, SLOT - 2, SLOT - 1), idle: null, u };
  if (c < 0.82 && u < IDLE) return { n, job: 0, idle: idles[own[Math.floor(chance(n * 7.7 + seed * 5) * own.length)]], u };
  return { n, job: 0, idle: null, u };
}

/** A letter has come by raven: an arm is held out for the bird, the letter taken from it, opened, read and thrown to the orb. */
export function receive(a: Act, w: number) {
  if (!a.arms) return;
  bring(a.arms, "L", hold(w, 0.8, 1.8, WING.home, WING.home + 0.7), [0.44, 1.165, 0.40], [0.42, 0.10, 0.9], [-1, 0, 0], 0.25);
  const take = hold(w, 1.9, WING.taken - 0.05, WING.taken + 0.02, WING.read), read = hold(w, WING.taken, WING.read, WING.toss - 0.12, WING.toss + 0.12), fling = hold(w, WING.toss - 0.1, WING.toss + 0.16, WING.away + 0.05, WING.home + 1.6);
  bring(a.arms, "R", take, [-0.20, 1.15, 0.42], [-0.6, 0.05, 0.8], [0, 1, 0], 0.5 * ease((w - WING.taken + 0.2) / 0.2));
  bring(a.arms, "R", read, [0.30, 1.16, 0.52], [-0.32, 0.45, 0.8], [-0.35, 0.8, -0.4], 0.75);
  bring(a.arms, "R", fling, [0.30, 1.50, 0.45], [0, 0.75, 0.65], [-1, 0, 0], 0);
  a.rig.Head!.rotation.x += 0.20 * read - 0.16 * fling;
}

/* ---------- when they are clicked ---------- */
export type Mover = { needs: (typeof PARTS)[number][]; seconds: number; wide?: number; cues: [number, (() => void) | null, V3?][]; move: (a: Act, t: number) => void };
export const MOVES: Record<string, Mover> = {
  // The scythe comes to hand, is raised and turned once, and grounded with a thump.
  scythe: { needs: ["Scythe", "ArmL", "ForeL", "HandL", "Head"], seconds: 3.5, wide: 1.2, cues: [[0.7, () => whoosh(0.8)], [2.0, () => thump(), [-0.35, 0.72, 0.42]]], move: (a, t) => {
    const up = ease((t - 0.8) / 0.55) * (1 - Math.min(1, Math.max(0, (t - 1.77) / 0.23)) ** 2);
    wield(a, "Scythe", hold(t, 0, 0.8, 2.6, 3.5), 0.30 * up, ease((t - 0.95) / 0.9) * Math.PI * 2); a.rig.Head!.rotation.x += -0.16 * up + 0.22 * arc(t, 1.95, 2.65); } },
  // A burst of typing, the last key struck hard, and the prompt on the face blinks.
  typing: { needs: ["ArmR", "ForeL", "ForeR", "HandL", "HandR", "Head"], seconds: 2.6, cues: [[0.3, tick], [0.4, tick], [0.5, tick], [0.62, tick], [0.74, tick], [0.85, tick], [0.97, tick], [1.1, tick], [1.22, tick], [1.75, () => { thump(); chime(); }, [0, 0.95, 0.75]]], move: (a, t) => {
    JOBS.typing(a, hold(t, 0, 0.3, 2.1, 2.6), t * 1.5); const k = arc(t, 1.3, 1.78); if (a.arms) { a.arms.R.to.y += 0.20 * k; for (let i = 0; i < 5; i++) a.arms.R.bend[i] = i === 0 ? 0 : Math.max(a.arms.R.bend[i], 0.8 * hold(t, 1.25, 1.4, 1.8, 2)); }
    a.rig.Head!.rotation.x += 0.1 * arc(t, 1.7, 2.3); for (const { m } of a.mats) if (m.name === "mark" && t < 1.7) m.emissiveIntensity *= Math.sin(t * 20) > -0.2 ? 1.5 : 0.15; } },
  // Two happy hops with a spin, and both arms up.
  hops: { needs: ["Body", "ArmL", "ArmR"], seconds: 1.9, cues: [[0.02, () => whoosh(0.4)], [0.5, () => thump()], [1.22, () => { thump(); shimmer(); }, [0, 0.95, 0.5]]], move: ({ rig, rest }, t) => {
    const b = rig.Body!, hop = arc(t, 0.05, 0.5) * 0.2 + arc(t, 0.58, 1.22) * 0.42, land = Math.exp(-Math.max(0, t - 0.5) * 14) * (t > 0.5 && t < 0.58 ? 1 : 0) + (t > 1.22 ? Math.exp(-(t - 1.22) * 9) : 0);
    b.position.y = rest.get(b)!.y + hop; b.rotation.y += ease((t - 0.58) / 0.62) * Math.PI * 2; b.scale.y *= 1 - 0.13 * land; b.scale.x *= 1 + 0.07 * land;
    for (const [o, k] of [[rig.ArmL!, -1], [rig.ArmR!, 1]] as const) o.rotation.z += k * (1.0 * arc(t, 0.05, 1.3) + 0.25 * arc(t, 0, 1.9) * Math.sin(t * 22)); } },
  // Three blows on the anvil, the last the hardest.
  hammer: { needs: ["Body", "ArmL", "ArmR"], seconds: 2.4, wide: 0.7, cues: [[0.5, clink, SPARKS()], [1.0, clink, SPARKS()], [1.6, () => { clink(); thump(); }, SPARKS()]], move: ({ rig, rest }, t) => {
    const [up, hit] = blows(t, [0.5, 1.0, 1.6], 1.15), k = hold(t, 0, 0.22, 1.9, 2.4); rig.ArmR!.rotation.x += k * (1.17 - 1.35 * up); rig.Body!.rotation.y *= 1 - k; rig.Body!.rotation.x += k * (0.10 - 0.12 * up + 0.08 * hit); rig.Body!.position.y = rest.get(rig.Body!)!.y - 0.02 * hit; rig.ArmL!.rotation.z -= 0.25 * up; } },
  // The staff comes to hand, is raised, and its star flares.
  staff: { needs: ["Staff", "ArmR", "ForeR", "HandR", "Head"], seconds: 3.5, wide: 1.1, cues: [[0.5, shimmer], [1.5, chime, [0.6, 2.42, 0.36]]], move: (a, t) => {
    const up = ease((t - 0.8) / 0.6) * (1 - ease((t - 2.15) / 0.45)); wield(a, "Staff", hold(t, 0, 0.8, 2.7, 3.5), 0.24 * up, ease((t - 0.85) / 1.4) * Math.PI * 2);
    a.rig.Head!.rotation.x -= 0.2 * up; for (const { m } of a.mats) if (m.name === "star" || m.name === "mark") m.emissiveIntensity *= 1 + 2.4 * arc(t, 1.2, 2.6); } },
  // A call from far away: leans back in the chair, taps the helmet twice, the visor lights up with a map of the stars and the waves coming in, a salute, and it powers down.
  float: { needs: ["ArmL", "ForeL", "ArmR", "ForeR", "HandL", "HandR", "Head", "Body", "Chest"], seconds: 6.4, wide: 1, cues: [[0.92, tick], [1.22, tick], [1.32, shimmer, [0, 1.56, 0.02]], [3.42, () => beep(660)], [5.0, () => beep(330)]], move: (a, t) => {
    const arms = a.arms; if (!arms) return; const head = a.rig.Head!, cut = ease((t - 4.1) / 0.2);
    arms.lean = 0.17 * hold(t, 0, 0.8, 5.2, 6.2);
    bring(arms, "L", hold(t, 0.05, 0.8, 5.2, 6.2), [0.385, 0.875, 0.30], [0.02, -0.10, 1], [-1, 0, 0], 0.30); arms.L.to.y += 0.16 * (arc(t, 0.05, 0.95) + arc(t, 5.05, 6.15)); // on the arm of the chair, lifted clear of the edge of the table
    toEar(arms, hold(t, 0.2, 0.75, 2.5, 3.1), 0.035 * (1 - arc(t, 0.80, 1.04) - arc(t, 1.10, 1.34)) * (1 - ease((t - 1.3) / 0.2)));
    const s = hold(t, 2.75, 3.35, 4.15, 4.75); // up to the brow, held, and cut away
    arms.R.head = Math.max(arms.R.head, s); bring(arms, "R", s, [0.42 + 0.10 * cut, 1.555 + 0.04 * cut, 0.25 + 0.10 * cut], [-0.72, 0.58, 0.30], [-0.28, 0.09, -0.86], 0); lift5(arms, "R", s, (i) => (i === 4 ? 0.35 : 0.02));
    head.rotation.x += -0.07 * hold(t, 0.2, 0.9, 5.1, 6) + 0.05 * (arc(t, 0.86, 1.08) + arc(t, 1.16, 1.38)) + 0.12 * arc(t, 4.1, 4.7); head.rotation.y *= 1 - 0.6 * hold(t, 2.7, 3.3, 4.3, 5); head.rotation.z -= 0.05 * hold(t, 0.6, 0.9, 1.4, 2.0);
    for (const { m } of a.mats) if (m.userData.screen) { const u = m.userData.screen; u.uOn.value = t < 1.3 ? 0 : t < 4.95 ? Math.min(1, (t - 1.3) / 0.75) : Math.max(0, 1 - (t - 4.95) / 0.55); u.uOff.value = t > 4.95 ? 1 : 0; u.uSince.value = t - 1.3; } } },
  nod: { needs: [], seconds: 1.8, cues: [[0.3, chime, [0, 1.5, 0.35]]], move: ({ rig, mats }, t) => { const k = arc(t, 0, 1.8); if (rig.ArmR && !rig.HandR) rig.ArmR.rotation.x -= 1.0 * k; if (rig.Head) rig.Head.rotation.x += 0.3 * arc(t, 0.3, 1.2); for (const { m } of mats) if (m.name === "tintglow") m.emissiveIntensity *= 1 + 2 * k; } },
};
function SPARKS(): V3 { return [0.615, 0.93, 0.40]; }
/** A move whose parts the model does not have becomes a nod. */
export const moveOf = (name: string | undefined, rig: Rig) => { const m = MOVES[name ?? "nod"]; return m && m.needs.every((p) => rig[p]) ? name ?? "nod" : "nod"; };

export const REACTION = 1.9; // seconds
/** The robed figures: breath, gaze, a blink, a raised hand as thanks. Nothing is ever scaled, and the palms stay on the table unless something is done with them. */
export function pose({ rig, rest, mats, arms, t }: Act, st: { hot: number; work: number; look: THREE.Vector2; yaw: number; pitch: number }, since: number, still: boolean, side: 1 | -1) {
  const r = still || since > REACTION ? 9 : since / REACTION, raise = hold(r, 0, 0.24, 0.62, 1), nod = hold(r, 0.2, 0.34, 0.4, 0.56) + 0.55 * hold(r, 0.52, 0.62, 0.66, 0.8), flare = hold(r, 0, 0.12, 0.45, 1);
  const breath = still ? 0 : Math.sin(t * 1.25), { Body, Chest, Head } = rig, at = (o: THREE.Object3D) => rest.get(o)!;
  for (const o of [Body!, Chest!, Head!]) o.position.copy(at(o));
  Body!.rotation.set(0, 0, 0);
  Chest!.position.y = at(Chest!).y + breath * 0.008;
  Chest!.rotation.set(-breath * 0.012, THREE.MathUtils.clamp(st.yaw * 0.16, -0.16, 0.16), 0); // the shoulders follow the head a little
  Head!.position.y = at(Head!).y + breath * 0.011;
  Head!.rotation.set(-0.01 + st.pitch * 0.55 - st.look.y * 0.05 - 0.05 * st.hot + 0.19 * nod + (still ? 0 : 0.018 * Math.sin(t * 0.53)), THREE.MathUtils.clamp(st.yaw * 0.88 + st.look.x * 0.05, -1.12, 1.12), 0.05 * st.hot + (still ? 0 : 0.014 * Math.sin(t * 0.41)));
  // A blink: the light in the mark closes for a moment, sometimes twice.
  const b = t % 5.3, shut = still ? 0 : Math.max(hold(b, 4.6, 4.67, 4.70, 4.80), Math.floor(t / 5.3) % 3 === 1 ? hold(b, 4.88, 4.94, 4.97, 5.06) : 0);
  for (const { m, power } of mats) if (m.name === "mark") m.emissiveIntensity = power * (0.95 + 0.06 * Math.sin(t * 1.4) + 0.4 * st.hot + 0.9 * flare + st.work * (0.35 + 0.25 * Math.sin(t * 4))) * (1 - 0.93 * shut);
  // The raised palm faces away from the candles, so it borrows some light from the orb it is greeting.
  for (const { m } of mats) if (m.name === "raised") { m.emissive.r += 0.10 * raise; m.emissive.g += 0.062 * raise; m.emissive.b += 0.034 * raise; }
  if (!arms) return;
  arms.lift = breath * 0.005;
  if (!still) for (const [s, n] of [["L", 0], ["R", 3]] as const) { // never quite still: the hands shift on the wood, and a finger stirs now and then
    const o = arms[s]; o.to.x += 0.006 * slow(t * 0.8, n + arms.seed); o.to.z += 0.007 * slow(t * 0.7, n + 5 + arms.seed); q.setFromAxisAngle(UP, 0.05 * slow(t * 0.6, n + 2 + arms.seed)); o.turn.premultiply(q);
    const u = t % 6.7, one = Math.floor(t / 6.7) * 3.1 + n + arms.seed, who = Math.floor(chance(one) * 4), stir = chance(one + 9) < 0.55 ? arc(u, 1 + 3 * chance(one + 4), 1.7 + 3 * chance(one + 4)) : 0;
    lift5(arms, s, 1, (i) => 0.035 * Math.sin(t * 0.9 + i * 1.3 + n) - 0.045 - 0.16 * stir * (i === who ? 1 : Math.abs(i - who) === 1 ? 0.3 : 0));
  }
  bring(arms, side > 0 ? "R" : "L", raise, [0.42, 1.27, 0.40], [0.08 + 0.10 * Math.sin(since * 9), 1, 0.12], [-1, 0, 0], 0.04); // "that one is mine"
}
