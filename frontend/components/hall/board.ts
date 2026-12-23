import * as THREE from "three";
import { isHeavy, toneOf, type Entry } from "./entry";
import { fovFor, HALL, HOME, type Pose } from "./view";

export type BoardId = "results" | "needs" | "great";
export interface BoardAt { id: BoardId; pos: [number, number, number]; width: number; height: number; label: string; share: number }
const END = HALL.firstPier + HALL.bay * HALL.bays; // how far down the hall its back wall is
/** Two stand behind the council, far enough out that the orb never covers them; the Great Board stands against the back wall. `share` is how much of the window's height the slate takes when it is read. */
export const BOARDS: BoardAt[] = [
  { id: "results", pos: [-4.38, 3.5, -11.6], width: 3, height: 2.109, label: "The newest results", share: 0.8 },
  { id: "needs", pos: [4.38, 3.5, -11.6], width: 3, height: 2.109, label: "What needs you", share: 0.8 },
  { id: "great", pos: [0, 2.8, -END + 0.75], width: 6.6, height: 4, label: "The Great Board", share: 0.76 },
];
export const isBoard = (id: string | null): id is BoardId => BOARDS.some((b) => b.id === id);
export const facing = (b: BoardAt) => Math.atan2(HOME.pos.x - b.pos[0], HOME.pos.z - b.pos[2]) * 0.92;
/** How much of the window the slate fills, as [width, height] in pixels. The page laid over it uses the same sum. */
export function slateOn(id: BoardId, w: number, h: number): [number, number] {
  const b = BOARDS.find((x) => x.id === id)!, ratio = b.width / b.height, high = Math.min(b.share * h, (0.9 * w) / ratio);
  return [high * ratio, high];
}
/** Straight in front of a board, as far away as that takes. */
export function boardPose(id: string, w: number, h: number): Pose | null {
  const b = BOARDS.find((x) => x.id === id);
  if (!b) return null;
  const at = new THREE.Vector3(...b.pos), a = facing(b), far = (b.height * h) / slateOn(b.id, w, h)[1] / (2 * Math.tan((fovFor(w / h) * Math.PI) / 360));
  return { pos: new THREE.Vector3(at.x + Math.sin(a) * far, at.y, at.z + Math.cos(a) * far), at };
}
/** The way to a board: round the orb, over the council's heads. */
export function wayTo(id: string, from: THREE.Vector3, to: THREE.Vector3) {
  const side = id === "needs" ? 1 : -1, on = from.z < -8 ? [] : [new THREE.Vector3(side * 2.35, 3.45, -5.7)];
  if (id === "great") on.push(new THREE.Vector3(side * 1.5, 3.3, -13.4));
  return new THREE.CatmullRomCurve3([from.clone(), ...on, to.clone()], false, "centripetal");
}

export const waits = (e: Entry) => e.rating === "needs_you" || (!e.rating && toneOf(e).tone === "red");
/** Heavy results belong on the Great Board, and so does anything the owner moved there. */
export const onGreat = (e: Entry) => e.on_board || isHeavy(e);
export const boardFor = (e: Entry): BoardId => (onGreat(e) ? "great" : waits(e) ? "needs" : "results");
