import * as THREE from "three";
import C from "./hall-dims.json";

export const HALL = C;
export const ORB = new THREE.Vector3(0, C.orbHeight, -C.tableDistance);
/** Where GitHub's book lies: on the table, near the viewer's left hand. */
export const LEDGER = new THREE.Vector3(-1.02, C.tableTop, -C.tableDistance + 0.98);
export const FOV = 50;

export type Pose = { pos: THREE.Vector3; at: THREE.Vector3 };
/** Where the viewer sits: their own place at the near side of the table. */
export const HOME: Pose = { pos: new THREE.Vector3(0, C.eyeHeight, 0.35), at: new THREE.Vector3(0, C.eyeHeight, -C.tableDistance) };

/** Where the opening is seen from: closer in, looking up the dark hall. */
export const FIRST: Pose = { pos: new THREE.Vector3(0, 3.35, -0.9), at: new THREE.Vector3(0, 4.35, -14) };

/** Leaning in to the orb. */
export const ORB_POSE: Pose = { pos: new THREE.Vector3(0, C.orbHeight - 0.12, -2.35), at: new THREE.Vector3(0, C.orbHeight - 0.05, -C.tableDistance) };

/** Portrait and narrow windows need a wider lens to keep the whole orb in frame. */
export const fovFor = (aspect: number) =>
  aspect >= 1.25 ? FOV : Math.min(78, 2 * THREE.MathUtils.RAD2DEG * Math.atan((Math.tan((FOV * Math.PI) / 360) * 1.25) / Math.max(aspect, 0.4) / 1.55 + 0.05));
/** Where the scroll shelf stands, and which way it faces. */
export const SHELF = { at: new THREE.Vector3(5.5, 0, -13), turn: -0.5 };
