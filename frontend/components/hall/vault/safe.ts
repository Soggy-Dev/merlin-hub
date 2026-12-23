import { CatmullRomCurve3, MathUtils, Vector3, type PerspectiveCamera } from "three";
import { HALL, HOME } from "../view";

/** The way into the vault. `t` runs from 0 (the viewer's own place in the hall) to 1 (inside, in front of the wall). The door, the camera, the light and the room all read it. */
export type Way = "shut" | "opening" | "inside" | "leaving";
export const SAFE = { t: 0, ready: false, skip: false, inside: false, waited: 0, part: 0 };
export const forget = () => Object.assign(SAFE, { t: 0, ready: false, skip: false, inside: false, waited: 0, part: 0 });

/** The middle of the opening, in the wall's face; how wide it is, and the stone round it. Everything here is in the hall's own metres, and as in tools/blender/vault_door.py. */
export const DOOR = { at: new Vector3(HALL.halfWidth, 1.3, -(HALL.firstPier + HALL.bay * (HALL.doorBay + 0.5))), hole: 1.14, ring: 1.66 };
/** The round room behind it: its middle, how wide it is, and where the viewer stands. */
export const ROOM = { x: 12.1, z: DOOR.at.z, r: 4.6, eye: 2.75, back: 3.4 };
export const STAND = { pos: new Vector3(ROOM.x - ROOM.back, ROOM.eye, ROOM.z), at: new Vector3(ROOM.x + ROOM.r, ROOM.eye, ROOM.z) };

const { clamp, smoothstep, smootherstep } = MathUtils;
export const SECONDS = 3.2, HOLD = 0.3; // it waits here, with the wheel turning, until the room can be drawn
export const LEAST = 14; // seconds: if the room still isn't there by then, the flat page opens instead
export const wheelAt = (t: number) => 14.2 * smoothstep(t, 0, 0.38);
/** How far the eight bolts are drawn back. One gear moves them all, and the wheel turns that gear once it has caught. */
export const boltAt = (t: number) => smoothstep(t, 0.17, 0.38);
export const SWING = 1.52, swingAt = (t: number) => SWING * smootherstep(t, 0.42, 0.82);
/** Light that breaks out as the door gives way, and is left behind once the viewer is through. */
export const glowAt = (t: number) => smoothstep(t, 0.4, 0.56) * (1 - smoothstep(t, 0.74, 0.93));

const way = new CatmullRomCurve3([HOME.pos.clone(), new Vector3(2.5, 2.72, -3.1), new Vector3(4.35, 2.2, -7), new Vector3(5.35, 1.62, -9.1), new Vector3(DOOR.at.x + 0.2, 1.42, DOOR.at.z), new Vector3(7.75, 1.95, ROOM.z), STAND.pos.clone()], false, "centripetal");
const DOORWAY = new Vector3(DOOR.at.x + 0.5, 1.42, DOOR.at.z), look = new Vector3();
/** Where the camera is and what it looks at. One shot, without a cut: it draws near while the bolts slide, and goes through as the leaf comes round. */
export function flight(t: number, pos: Vector3, at: Vector3) {
  const near = 0.62 * smootherstep(t, 0, 0.6), through = 0.38 * smootherstep(t, 0.4, 1);
  way.getPointAt(clamp(near + through, 0, 1), pos);
  look.lerpVectors(HOME.at, DOORWAY, smootherstep(t, 0, 0.42));
  at.lerpVectors(look, STAND.at, smootherstep(t, 0.44, 0.86));
}
/** Pushes the picture aside, so that what the camera faces stands in the middle of what is left beside a page that covers `part` of the window. */
export function aside(cam: PerspectiveCamera, part: number, w: number, h: number) {
  if (part > 0.0005) cam.setViewOffset(w, h, (part * w) / 2, 0, w, h); else if (cam.view?.enabled) cam.clearViewOffset();
}
/** Too small a window for a wall of charts: the flat page is better there. */
export const roomFits = (w: number, h: number) => w >= 1000 && h >= 560 && w / h >= 1.25;
/** The whole wall in view, from its left edge to its right, on every window it is made for. */
export const fovIn = (aspect: number) => Math.max(50, 2 * MathUtils.RAD2DEG * Math.atan(0.842 / aspect));
