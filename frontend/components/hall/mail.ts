import * as THREE from "three";
import { HALL } from "./view";

/**
 * The post, on one timeline per letter, in seconds from the moment it is announced. The parts overlap: Gemma is on the way before the door
 * is open, and the next letter leaves the door while the last one is still in the air. Entries are stored long before; none of this holds them up.
 */
export const DOOR = { glow: 0, open: 0.32, pop: 0.72, caught: 1.62, turned: 2.12, toss: 2.72, away: 2.92, hit: 4.42, end: 6.2 };
export const RHYTHM = 2.3; // from one letter to the next
/** The same by raven: it leaves its perch, lands on an arm, its letter is taken, read and tossed. */
export const WING = { off: 0, land: 2.3, taken: 2.75, read: 3.05, home: 3.5, toss: 4.0, away: 4.2, hit: 5.6, back: 6.2, end: 7.4 };

export const DOORWAY = { x: -(HALL.halfWidth + 0.35), z: -(HALL.firstPier + HALL.bay * (HALL.doorBay + 0.5)), leaf: -(HALL.halfWidth - 0.1) };
export const FROM = new THREE.Vector3(DOORWAY.x + 0.1, 1.35, DOORWAY.z + 0.05);
/** Where Gemma stands to catch, where the letter meets the gloves, and where it is held to be read. */
export const STAND = new THREE.Vector3(-4.72, 0.86, -7.62), CATCH = new THREE.Vector3(-5.18, 1.62, -7.98), READ = new THREE.Vector3(-4.36, 1.62, -7.12);

/** What Gemma has to do with the letter in hand right now. Post writes it, Boards.tsx acts it out. */
export interface Catch { at: THREE.Vector3; face: THREE.Quaternion; k: number; read: number; toss: number }
export const span = (t: number, a: number, b: number) => THREE.MathUtils.clamp((t - a) / (b - a), 0, 1);
export const soft = (t: number) => t * t * (3 - 2 * t);

/* ---------- by raven ---------- */
/** Where the raven sits, up on a pier, and where it lands: on the raised arm of whoever sent for it (in their own space). */
export const PERCH = new THREE.Vector3(6.16, 6.37, -11.74), ARM = new THREE.Vector3(-0.47, 1.25, 0.47), OPEN_AT = new THREE.Vector3(0.02, 1.27, 0.66);
const c1 = new THREE.Vector3(), c2 = new THREE.Vector3(), arm = new THREE.Vector3();
/** Down in one long swoop, a rest on the arm, and back up. */
export function ravenAt(t: number, seat: THREE.Object3D, out: THREE.Vector3) {
  seat.localToWorld(arm.copy(ARM));
  const down = span(t, WING.off, WING.land), up = span(t, WING.home, WING.back), k = up > 0 ? 1 - up * up * (3 - 2 * up) : 1 - (1 - down) ** 1.7 * (1 - 0.4 * down);
  c1.set(PERCH.x - 2.6, PERCH.y - 0.2, PERCH.z + 0.6); seat.localToWorld(c2.set(-0.75, 1.95, 1.75)); // straight out from the wall, and down to the arm from the front: there is room for the wings
  const a = (1 - k) ** 3, b = 3 * k * (1 - k) ** 2, c = 3 * k * k * (1 - k), d = k ** 3;
  return out.set(0, 0, 0).addScaledVector(PERCH, a).addScaledVector(c1, b).addScaledVector(c2, c).addScaledVector(arm, d);
}
