import * as THREE from "three";

/**
 * One skinned figure on a skeleton: spine, collarbones, arms that twist along their length, wrists, and three joints in every finger.
 * All of it is worked out in the figure's own space (it looks along +z, y is up). A bone is not turned at all in the pose the figure was modelled in,
 * so a bone's turn is simply how far it has moved from there. Half-way bones (Delt, Elbow, Wrist, H..) turn half as far as the joint they sit in and keep cloth round.
 */
export type Side = "L" | "R";
export type V3 = [number, number, number];
/** A hand: where its wrist is, how it is turned from flat on the table with the fingers ahead, and for each finger how far it goes sideways and how its three joints bend. */
export interface Pose { w: THREE.Vector3; q: THREE.Quaternion; f: Float32Array }
export const pose = (): Pose => ({ w: new THREE.Vector3(), q: new THREE.Quaternion(), f: new Float32Array(20) });
export const copy = (to: Pose, from: Pose) => { to.w.copy(from.w); to.q.copy(from.q); to.f.set(from.f); return to; };
/** How the body stands: turned, leaning ahead, tipped to a side, and where the hips are. Head angles are in the figure's space, not the body's. */
export interface Stance { yaw: number; lean: number; tip: number; hipX: number; hipY: number; breath: number; late: number; headYaw: number; headPitch: number; headRoll: number }
interface Node { bone: THREE.Bone; off: THREE.Vector3; up: Node | null; p: THREE.Vector3; q: THREE.Quaternion }
/** Fingers closed on something: how they are bent, and where that something then is, in the hand's own space (for the +x hand; the other is its mirror). */
export interface Grip { f: Float32Array; at: THREE.Vector3 }

const V = () => new THREE.Vector3(), Q = () => new THREE.Quaternion(), clamp = THREE.MathUtils.clamp;
const e1 = new THREE.Euler(0, 0, 0, "YXZ"), a = V(), b = V(), c = V(), d1 = V(), d2 = V(), D = V(), N = V(), best = V(), E = V(), T = V(), n = V(), m4 = new THREE.Matrix4(), q1 = Q(), q2 = Q(), q3 = Q(), full = Q(), fore = Q(), swing = Q(), twist = Q(), ONE = Q(), UP = new THREE.Vector3(0, 1, 0), Z = new THREE.Vector3(0, 0, 1);
const smooth = (x: number) => { const t = clamp(x, 0, 1); return t * t * (3 - 2 * t); };
const euler = (x: number, y: number, z: number, out: THREE.Quaternion) => out.setFromEuler(e1.set(x, y, z));
/** How a hand is turned when its fingers point along `f` and its thumb towards `t`. */
export function turned(side: Side, f: V3, t: V3, out: THREE.Quaternion) {
  const s = side === "R" ? 1 : -1; c.set(s * f[0], f[1], f[2]).normalize(); a.set(s * t[0], t[1], t[2]).multiplyScalar(-s); a.addScaledVector(c, -a.dot(c)).normalize(); b.crossVectors(c, a); return out.setFromRotationMatrix(m4.makeBasis(a, b, c));
}
const frame = (along: THREE.Vector3, hinge: THREE.Vector3, out: THREE.Quaternion) => { b.crossVectors(hinge, along).normalize(); return out.setFromRotationMatrix(m4.makeBasis(along, b, hinge)); };

export class Figure {
  private nodes = new Map<string, Node>(); private skeleton: THREE.Skeleton; meshes: THREE.SkinnedMesh[] = [];
  private arms: Record<Side, { s: 1 | -1; l1: number; l2: number; u: THREE.Vector3; v: THREE.Vector3; base: THREE.Quaternion; low: THREE.Quaternion }>;
  /** Fingers of the +x hand: knuckle to tip, which way each closes, and how thick it is at its end. */
  private chains: THREE.Vector3[][]; private close: THREE.Vector3[][]; private pads: number[]; private grips = new Map<string, Grip>();
  /** For the checks: how far each wrist is bent, how far each forearm is twisted, and how far a hand is from where it was wanted. */
  seen = { L: { side: 0, bend: 0, twist: 0, short: 0 }, R: { side: 0, bend: 0, twist: 0, short: 0 } };

  static fits(root: THREE.Object3D) { let ok = false; root.traverse((o) => { if ((o as THREE.SkinnedMesh).isSkinnedMesh && o.parent && (o as THREE.SkinnedMesh).skeleton.getBoneByName("ForeBR")) ok = true; }); return ok; }
  constructor(root: THREE.Object3D) {
    root.updateWorldMatrix(true, true); const own = root.matrixWorld.clone().invert(); root.traverse((o) => { if ((o as THREE.SkinnedMesh).isSkinnedMesh) this.meshes.push(o as THREE.SkinnedMesh); });
    const old = this.meshes[0].skeleton, bones = old.bones.map((o) => { const x = new THREE.Bone(); x.name = o.name; return x; }), at = old.bones.map((o) => o.getWorldPosition(V()).applyMatrix4(own)), home = new THREE.Group(); let hand = "";
    root.traverse((o) => { if (o.userData.hand) hand = o.userData.hand as string; });
    old.bones.forEach((o, i) => { const up = old.bones.indexOf(o.parent as THREE.Bone); this.nodes.set(o.name, { bone: bones[i], off: at[i].clone(), up: null, p: at[i].clone(), q: Q() }); if (up < 0) home.add(bones[i]); });
    old.bones.forEach((o, i) => { const up = old.bones.indexOf(o.parent as THREE.Bone), me = this.nodes.get(o.name)!; if (up >= 0) { me.up = this.nodes.get(old.bones[up].name)!; bones[up].add(bones[i]); me.off.sub(at[up]); } bones[i].position.copy(me.off); });
    this.skeleton = new THREE.Skeleton(bones, at.map((p) => new THREE.Matrix4().makeTranslation(-p.x, -p.y, -p.z)));
    for (const mesh of this.meshes) { mesh.position.set(0, 0, 0); mesh.quaternion.identity(); mesh.scale.set(1, 1, 1); mesh.frustumCulled = false; root.add(mesh); mesh.bind(this.skeleton, new THREE.Matrix4()); } root.add(home); old.dispose();
    const arm = (d: Side) => { const S = this.node("Arm" + d).p, El = this.node("Fore" + d).p, W = this.node("Hand" + d).p, u = El.clone().sub(S), v = W.clone().sub(El), l1 = u.length(), l2 = v.length(); u.normalize(); v.normalize(); const h = V().crossVectors(u, v).normalize(); return { s: (d === "R" ? 1 : -1) as 1 | -1, l1, l2, u, v, base: frame(u, h, Q()).clone().invert(), low: frame(v, h, Q()).clone().invert() }; };
    this.arms = { L: arm("L"), R: arm("R") };
    const w = this.node("HandR").p, more = JSON.parse(hand) as { tips: V3[]; thick: number[][] }; this.pads = more.thick.map((t) => t[3]);
    this.chains = more.tips.map((tip, f) => [...[0, 1, 2].map((j) => this.node(`F${f}${j}R`).p.clone().sub(w)), new THREE.Vector3(...tip)]);
    this.close = this.chains.map((ch, f) => [0, 1, 2].map((j) => { const d = ch[j + 1].clone().sub(ch[j]).normalize(), way = f === 4 ? new THREE.Vector3(0.75, -0.65, 0.1) : new THREE.Vector3(0, -1, 0); return way.addScaledVector(d, -way.dot(d)).normalize(); }));
  }
  private node(name: string) { const x = this.nodes.get(name); if (!x) throw new Error(`The figure has no ${name}.`); return x; }
  /** Where a joint is now, in the figure's own space. */
  at(name: string, out: THREE.Vector3, off?: THREE.Vector3) { const x = this.node(name); out.copy(x.p); return off ? out.add(T.copy(off).applyQuaternion(x.q)) : out; }
  turn(name: string) { return this.node(name).q; }
  private set(x: Node, q: THREE.Quaternion) { x.q.copy(q); if (x.up) { x.p.copy(x.off).applyQuaternion(x.up.q).add(x.up.p); x.bone.quaternion.copy(x.up.q).invert().multiply(q); } else { x.p.copy(x.bone.position); x.bone.quaternion.copy(q); } }

  stand(s: Stance) {
    const hips = this.node("Hips"), waist = this.node("Waist"), chest = this.node("Chest"); this.set(this.node("Root"), ONE); hips.bone.position.set(hips.off.x + s.hipX, hips.off.y + s.hipY, hips.off.z);
    hips.q.copy(euler(s.lean * 0.22, s.yaw * 0.42, -s.hipX * 0.9, q1)); hips.p.copy(hips.bone.position).add(hips.up!.p); hips.bone.quaternion.copy(q1);
    this.set(waist, q1.copy(hips.q).multiply(euler(s.lean * 0.36, s.yaw * 0.26, s.hipX * 1.5 + s.tip * 0.45, q2))); this.set(chest, q1.copy(waist.q).multiply(euler(s.lean * 0.42 - 0.016 * s.breath, s.yaw * 0.32, s.hipX * 0.5 + s.tip * 0.55, q2)));
    euler(s.headPitch, s.headYaw, s.headRoll, q3); q3.slerp(q1.copy(chest.q).multiply(q3), 0.12); this.set(this.node("Neck"), q1.copy(chest.q).slerp(q3, 0.42)); this.set(this.node("Head"), q3);
  }
  /** Bends an arm so that its hand is where the pose says. The elbow swings to wherever the wrist is bent least, and never into the body. */
  reach(d: Side, to: Pose, late = 0) {
    const arm = this.arms[d], { s, l1, l2 } = arm, chest = this.node("Chest"), clav = this.node("Clav" + d), joint = this.node("Arm" + d);
    // the collarbone goes first: up with a raised hand, forward with a far one
    a.copy(clav.off).add(joint.off).applyQuaternion(chest.q).add(chest.p); const far = a.distanceTo(to.w), high = to.w.y - a.y; const raise = 0.34 * smooth((high + 0.12) / 0.55) + 0.022 * late, ahead = 0.30 * smooth((far - 0.40) / 0.22) * clamp((to.w.z - a.z) / 0.3, -0.5, 1);
    this.set(clav, q1.copy(chest.q).multiply(euler(0, -s * ahead, s * raise, q2))); const S = joint.p.copy(joint.off).applyQuaternion(clav.q).add(clav.p);
    D.subVectors(to.w, S); let len = D.length(); D.divideScalar(len); const most = (l1 + l2) * 0.992; this.seen[d].short = Math.max(0, len - most); len = clamp(len, 0.16, most);
    const along = (l1 * l1 - l2 * l2 + len * len) / (2 * len), out = Math.sqrt(Math.max(0, l1 * l1 - along * along));
    // which way the elbow points: down, a little out and back; then a fan of ways round that, each with its price
    N.set(s * 0.50, -0.82, -0.28).applyQuaternion(q2.copy(chest.q).slerp(ONE, 0.5)); N.addScaledVector(D, -N.dot(D)).normalize(); let sum = 0, mean = 0; q3.copy(to.q).invert();
    for (let i = -5; i <= 5; i++) {
      const phi = i * 0.2; best.copy(N).applyAxisAngle(D, phi); E.copy(S).addScaledVector(D, along).addScaledVector(best, out); d2.subVectors(T.copy(S).addScaledVector(D, len), E).normalize().applyQuaternion(q3);
      const sideways = Math.atan2(d2.x, Math.max(0.05, d2.z)), updown = Math.atan2(d2.y, Math.hypot(d2.x, Math.max(0.05, d2.z))); a.copy(E).sub(chest.p).applyQuaternion(q2.copy(chest.q).invert());
      const inside = Math.max(0, 0.275 - s * a.x) * (a.z < 0.2 ? 1 : 0.4), up = Math.max(0, E.y - S.y + 0.02), price = (sideways / 0.38) ** 2 + (updown / 0.75) ** 2 + (phi / 0.75) ** 2 + (inside / 0.045) ** 2 + (up / 0.10) ** 2, w = Math.exp(-1.6 * Math.min(price, 60)); sum += w; mean += w * phi;
    }
    N.applyAxisAngle(D, sum > 1e-30 ? mean / sum : 0); E.copy(S).addScaledVector(D, along).addScaledVector(N, out); T.copy(S).addScaledVector(D, len); d1.subVectors(E, S).normalize(); d2.subVectors(T, E).normalize(); n.crossVectors(N, D).normalize();
    // the upper arm: first only swung, further down also turned so that the elbow folds the right way
    q1.copy(clav.q).invert(); swing.setFromUnitVectors(arm.u, c.copy(d1).applyQuaternion(q1)).premultiply(clav.q); const hinge = n.clone(); full.copy(frame(d1, hinge, q2)).multiply(arm.base); fore.copy(frame(d2, hinge, q2)).multiply(arm.low);
    this.set(this.node("Delt" + d), q1.copy(clav.q).slerp(swing, 0.5)); this.set(joint, q1.copy(swing).slerp(full, 0.35)); const low = this.node("ArmT" + d); this.set(low, full); this.set(this.node("Elbow" + d), q1.copy(full).slerp(fore, 0.5)); this.set(this.node("Fore" + d), fore);
    // the forearm: the hand's turn about it is spread over its length
    q1.copy(fore).invert().multiply(to.q); const p = q1.x * arm.v.x + q1.y * arm.v.y + q1.z * arm.v.z; let ang = 2 * Math.atan2(p, q1.w); const half = -s * Math.PI / 2; while (ang > half + Math.PI) ang -= 2 * Math.PI; while (ang <= half - Math.PI) ang += 2 * Math.PI; // a palm turns up by way of the thumb, never the other way round
    this.set(this.node("ForeA" + d), q1.copy(fore).multiply(twist.setFromAxisAngle(arm.v, ang * 0.4))); const end = this.node("ForeB" + d); this.set(end, q1.copy(fore).multiply(twist.setFromAxisAngle(arm.v, ang * 0.88)));
    this.set(this.node("Wrist" + d), q1.copy(end.q).slerp(to.q, 0.5)); this.set(this.node("Hand" + d), to.q); d2.applyQuaternion(q3); this.seen[d] = { ...this.seen[d], side: Math.atan2(d2.x, d2.z), bend: Math.atan2(d2.y, Math.hypot(d2.x, d2.z)), twist: ang };
    for (let f = 0; f < 5; f++) for (let j = 0; j < 3; j++) { this.joint(f, j, to.f, s, q1); this.node(`F${f}${j}${d}`).bone.quaternion.copy(q1); this.node(`H${f}${j}${d}`).bone.quaternion.copy(ONE).slerp(q1, 0.5); }
  }
  /** One finger joint. `s` mirrors it for the other hand. */
  private joint(f: number, j: number, all: ArrayLike<number>, s: number, out: THREE.Quaternion) {
    const ch = this.chains[f], way = this.close[f][j]; c.subVectors(ch[j + 1], ch[j]).normalize().cross(way); if (s < 0) { c.y = -c.y; c.z = -c.z; } out.setFromAxisAngle(c, all[f * 4 + 1 + j]); // the mirror of a turn
    if (!j) out.premultiply(twist.setFromAxisAngle(f === 4 ? Z : UP, s * all[f * 4])); return out;
  }
  /** Where the soft side of a fingertip is when the +x hand is bent like this, in the hand's own space. */
  pad(f: number, all: ArrayLike<number>, out: THREE.Vector3) {
    const ch = this.chains[f], q = q3.identity(); out.copy(ch[0]); for (let j = 0; j < 3; j++) { q.multiply(this.joint(f, j, all, 1, q1)); out.add(T.subVectors(ch[j + 1], ch[j]).applyQuaternion(q)); } return out.add(T.copy(this.close[f][2]).multiplyScalar(this.pads[f] * 0.92).applyQuaternion(q));
  }
  /** Bends the fingers until their tips lie where they should: `touch` gives a place for some of them, `loose` says how the others are held. */
  grip(name: string, at: V3, touch: Partial<Record<number, V3>>, loose: number[][]): Grip {
    const known = this.grips.get(name); if (known) return known; const f = new Float32Array(20); loose.forEach((v, i) => f.set(v, i * 4)); const goal = V(), p = V();
    for (const [k, off] of Object.entries(touch)) {
      const i = +k, thumb = i === 4, o = i * 4, start = f.slice(o, o + 4), lo = thumb ? [-0.2, -0.45, -0.35, -0.3] : [-0.3, -0.35, -0.2, -0.15], hi = thumb ? [1.25, 0.8, 0.9, 1.0] : [0.3, 1.45, 1.6, 1.0]; goal.set(...at).add(T.set(...off!));
      const cost = () => this.pad(i, f, p).distanceToSquared(goal) * 1e4 + [0, 1, 2, 3].reduce((x, j) => x + 0.0035 * (f[o + j] - start[j]) ** 2, 0) + (thumb ? 0 : 0.02 * (f[o + 3] - 0.55 * f[o + 2]) ** 2); let least = Infinity; const found = start.slice();
      for (const [x, y, w] of [[0, 0, 0], [0.4, -0.4, 0.6], [-0.4, 0.6, 0.4], [0.7, 0.3, -0.3], [0.2, 0.9, 0.9]]) { // from a few beginnings, because fingers can get stuck on the way
        f[o] = clamp(start[0] + (thumb ? x : 0), lo[0], hi[0]); f[o + 1] = clamp(start[1] + y, lo[1], hi[1]); f[o + 2] = clamp(start[2] + w, lo[2], hi[2]); f[o + 3] = start[3]; let now = cost();
        for (let step = 0.25; step > 0.002; step *= 0.72) for (let again = 0; again < 4; again++) for (let j = 0; j < 4; j++) for (const way of [step, -step]) { const had = f[o + j]; f[o + j] = clamp(had + way, lo[j], hi[j]); const then = cost(); if (then < now) now = then; else f[o + j] = had; }
        if (now < least) { least = now; found.set(f.subarray(o, o + 4)); }
      } f.set(found, o);
      if (process.env.NODE_ENV !== "production" && this.pad(i, f, p).distanceTo(goal) > 0.004) console.info(`grip ${name}: finger ${i} is ${(p.distanceTo(goal) * 1000).toFixed(1)} mm off, ${p.sub(goal).toArray().map((x) => (x * 1000).toFixed(0))} at ${Array.from(f.subarray(o, o + 4)).map((x) => x.toFixed(2))}`);
    }
    const made = { f, at: new THREE.Vector3(...at) }; this.grips.set(name, made); return made;
  }
  /** A bone that swings by itself: the keys, the watch chain and its seal. */
  swing(name: string, x: number, y: number, z: number, move?: THREE.Vector3) { const k = this.nodes.get(name); if (!k) return; k.bone.quaternion.copy(euler(x, y, z, q1)); k.bone.position.copy(k.off); if (move) k.bone.position.add(move); }
  /** Where a fingertip is now, for the checks. */
  tip(d: Side, f: number, to: Pose, out: THREE.Vector3) { this.pad(f, to.f, out); if (d === "L") out.x = -out.x; return out.applyQuaternion(to.q).add(this.node("Hand" + d).p); }
  dispose() { this.skeleton.dispose(); }
}
