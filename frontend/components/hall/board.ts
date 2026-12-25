import * as THREE from "three";
import { BOARDS, slateOn, type BoardAt } from "./slates";
import { fovFor, HOME, type Pose } from "./view";

export * from "./slates";
export const facing = (b: BoardAt) => Math.atan2(HOME.pos.x - b.pos[0], HOME.pos.z - b.pos[2]) * 0.92;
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
