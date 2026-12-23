import * as THREE from "three";

/**
 * Hands with fingers. The model says where they bend (`fingers` on HandL and HandR: one chain per finger from knuckle to tip,
 * the thumb last; `thick` is half a finger's thickness); the bones are made here, so a hand stays one mesh and costs one draw call.
 */
export interface Hand { root: THREE.Object3D; bones: { bone: THREE.Bone; axis: THREE.Vector3; finger: number; joint: number }[]; bend: Float32Array; chains: THREE.Vector3[][]; thick: number; grips: Map<number, Grip>; pole: Grip | null; wrap: number }
/** How this hand closes round a pole: where the pole lies, in the hand's own space, and how far every joint bends before it touches. */
export interface Grip { at: THREE.Vector3; bend: number[] }
type P = [number, number, number];
/** What a hand is made of, so that all of it bends with the fingers. */
const FLESH = new Set(["bone", "silver", "skin", "nail", "glove", "seam", "trim", "star", "rubber", "joint"]);
const UP = new THREE.Vector3(0, 1, 0);
const step = (x: number) => { const v = Math.min(1, Math.max(0, x)); return v * v * (3 - 2 * v); };

export function articulate(root: THREE.Object3D | undefined): Hand | null {
  if (!root?.userData.fingers) return null;
  const chains = (JSON.parse(root.userData.fingers) as P[][]).map((c) => c.map((p) => new THREE.Vector3(...p)));
  const palm = new THREE.Bone(), list: THREE.Bone[] = [palm], bones: Hand["bones"] = [], from: number[] = [];
  root.add(palm);
  chains.forEach((c, f) => {
    let up: THREE.Object3D = palm, at = new THREE.Vector3(); from.push(list.length);
    for (let j = 0; j < c.length - 1; j++) {
      const bone = new THREE.Bone(), dir = c[j + 1].clone().sub(c[j]).normalize();
      bone.position.copy(c[j]).sub(at); at = c[j]; up.add(bone); up = bone; list.push(bone);
      bones.push({ bone, axis: UP.clone().cross(dir).normalize(), finger: f, joint: j });
    }
  });
  root.updateMatrixWorld(true);
  const fleshy = !!root.userData.thick, give = fleshy ? 0.0105 : 0.0075, wide = Math.max(0.026, (root.userData.thick ?? 0) + 0.012); // skin and cloth follow a joint more softly than bone
  const skeleton = new THREE.Skeleton(list), meshes: THREE.Mesh[] = [], p = new THREE.Vector3(), d = new THREE.Vector3(), q = new THREE.Vector3(), into = new THREE.Matrix4();
  root.traverse((o) => { const m = o as THREE.Mesh; if (m.isMesh && FLESH.has((m.material as THREE.Material).name)) meshes.push(m); });
  for (const mesh of meshes) {
    const pos = mesh.geometry.getAttribute("position"), idx = new Uint16Array(pos.count * 4), wt = new Float32Array(pos.count * 4);
    into.copy(root.matrixWorld).invert().multiply(mesh.matrixWorld);
    for (let i = 0; i < pos.count; i++) {
      p.fromBufferAttribute(pos, i).applyMatrix4(into);
      let best = wide, a = 0, b = 0, w = 0;
      chains.forEach((c, f) => {
        for (let j = 0; j < c.length - 1; j++) {
          d.copy(c[j + 1]).sub(c[j]); const len = d.length(); d.divideScalar(len);
          const s = q.copy(p).sub(c[j]).dot(d), far = q.addScaledVector(d, -Math.min(len, Math.max(j ? 0 : -0.012, s))).length();
          if (far >= best) continue;
          best = far; const own = from[f] + j, r = give; // near a joint the skin follows both sides
          if (s < r) { a = j ? own - 1 : 0; b = own; w = step((s + r) / (2 * r)); }
          else if (j < c.length - 2 && s > len - r) { a = own; b = own + 1; w = step((s - len + r) / (2 * r)); }
          else { a = own; b = own; w = 1; }
          if (fleshy && !j && a !== own + 1 && b === own) { if (a === own) a = 0; w *= step((wide - far) / 0.008); } // the palm gives way little by little
        }
      });
      idx[i * 4] = a; idx[i * 4 + 1] = b; wt[i * 4] = 1 - w; wt[i * 4 + 1] = w;
    }
    const g = mesh.geometry.clone(); g.setAttribute("skinIndex", new THREE.BufferAttribute(idx, 4)); g.setAttribute("skinWeight", new THREE.BufferAttribute(wt, 4));
    const skin = new THREE.SkinnedMesh(g, mesh.material); skin.name = mesh.name; skin.position.copy(mesh.position); skin.quaternion.copy(mesh.quaternion); skin.scale.copy(mesh.scale); skin.frustumCulled = false;
    mesh.parent!.add(skin); skin.updateMatrixWorld(true); skin.bind(skeleton);
    if (mesh.children.length) for (const c of [...mesh.children]) skin.add(c);
    if (mesh === root) { root.add(skin); skin.position.set(0, 0, 0); skin.quaternion.identity(); skin.scale.set(1, 1, 1); (mesh as THREE.Mesh).geometry = new THREE.BufferGeometry(); } else mesh.removeFromParent();
  }
  return { root, bones, bend: new Float32Array(chains.length), chains, thick: root.userData.grip ?? root.userData.thick ?? 0.0125, grips: new Map(), pole: null, wrap: 0 };
}

const CURL = [0.75, 1.05, 0.8];
/** Bends every finger by its own amount: 0 as modelled, 1 a closed grip, below 0 lifted off the table. */
export function flex(h: Hand | null | undefined) {
  if (!h) return;
  h.bones.forEach(({ bone, axis, finger, joint }, i) => {
    const k = h.bend[finger], thumb = finger === h.bend.length - 1, free = k < 0 ? (joint ? k * 0.12 : k) : k * CURL[Math.min(joint, 2)] * (thumb ? 0.6 : 1);
    bone.quaternion.setFromAxisAngle(axis, h.pole ? free + (h.pole.bend[i] - free) * h.wrap : free);
  });
}
const LEAST = [0, 0, 0], MOST = [1.5, 1.7, 1.1], THUMB_LEAST = [0, -0.15, -0.25], THUMB_MOST = [1.1, 0.5, 0.4];
/** The grip round a pole of this radius that runs across the palm: the fingers close over it and the thumb under it, joint by joint, each until it touches. */
export function gripOf(h: Hand, radius: number): Grip {
  const known = h.grips.get(radius); if (known) return known;
  const fingers = h.chains.slice(0, -1), y = fingers.reduce((a, c) => a + c[0].y, 0) / fingers.length, z = fingers.reduce((a, c) => a + c[0].z, 0) / fingers.length, near = radius + h.thick;
  const at = new THREE.Vector3(0, y - near - 0.001, z - 0.4 * radius - 0.004), bend: number[] = [], P = new THREE.Vector3(), Q = new THREE.Quaternion(), turn = new THREE.Quaternion(), seg = new THREE.Vector3();
  const clear = () => { const l = seg.y * seg.y + seg.z * seg.z, s = l ? Math.min(1, Math.max(0, ((at.y - P.y) * seg.y + (at.z - P.z) * seg.z) / l)) : 0; return Math.hypot(P.y + seg.y * s - at.y, P.z + seg.z * s - at.z); }; // from the bone to the middle of the pole, which runs along x
  h.chains.forEach((c, f) => {
    const thumb = f === h.chains.length - 1; P.copy(c[0]); Q.identity();
    for (let j = 0; j < c.length - 1; j++) {
      const { axis } = h.bones.find((b) => b.finger === f && b.joint === j)!, lo = (thumb ? THUMB_LEAST : LEAST)[Math.min(j, 2)], hi = (thumb ? THUMB_MOST : MOST)[Math.min(j, 2)], steps = 80;
      let best = thumb ? hi : lo;
      for (let i = 0; i <= steps; i++) {
        const k = thumb ? hi + ((lo - hi) * i) / steps : lo + ((hi - lo) * i) / steps;
        seg.subVectors(c[j + 1], c[j]).applyQuaternion(turn.setFromAxisAngle(axis, k).premultiply(Q));
        if (i && clear() < near) break;
        best = k;
      }
      bend.push(best); Q.multiply(turn.setFromAxisAngle(axis, best)); P.add(seg.subVectors(c[j + 1], c[j]).applyQuaternion(Q));
    }
  });
  const made = { at, bend }; h.grips.set(radius, made); return made;
}
/** Where the end of a finger is now, in the world. 0 is the index finger, the last one the thumb. The bones have to be up to date. */
export function tipOf(h: Hand, finger: number, out: THREE.Vector3) { const c = h.chains[finger], n = c.length; return h.bones.find((b) => b.finger === finger && b.joint === n - 2)!.bone.localToWorld(out.subVectors(c[n - 1], c[n - 2])); }
const pinches = new WeakMap<Hand, Map<string, Grip>>();
/** Where thumb and first finger meet when the fingers are bent like this, in the hand's own space. Worked out once. */
export function pinchOf(h: Hand, bends: number[]): Grip {
  let mine = pinches.get(h); if (!mine) pinches.set(h, (mine = new Map())); const key = bends.join(), known = mine.get(key); if (known) return known;
  const had = h.bend.slice(), wrap = h.wrap, a = new THREE.Vector3(), b = new THREE.Vector3(); h.wrap = 0; h.bend.set(bends.slice(0, h.bend.length)); flex(h); h.root.updateWorldMatrix(true, true); tipOf(h, 0, a); tipOf(h, h.chains.length - 1, b);
  const at = h.root.worldToLocal(a.lerp(b, 0.5)).clone(); h.bend.set(had); h.wrap = wrap; flex(h); const made = { bend: bends, at }; mine.set(key, made); return made;
}
export const grip = (h: Hand | null | undefined, k: number, soft = 1) => { if (h) for (let i = 0; i < h.bend.length; i++) h.bend[i] += (k - h.bend[i]) * soft; };

/* ---------- arms that reach ---------- */
export interface Arm { arm: THREE.Object3D; fore: THREE.Object3D; hand: THREE.Object3D; s: THREE.Vector3; e: THREE.Vector3; w: THREE.Vector3; side: 1 | -1 }
/** `rest`: where each joint is relative to its parent. The three add up to places in the character's own space. */
export function armOf(rest: Map<THREE.Object3D, THREE.Vector3>, arm: THREE.Object3D | undefined, fore: THREE.Object3D | undefined, hand: THREE.Object3D | undefined, side: 1 | -1): Arm | null {
  if (!arm || !fore || !hand) return null;
  const s = rest.get(arm)!.clone(), e = rest.get(fore)!.clone().add(s), w = rest.get(hand)!.clone().add(e);
  return { arm, fore, hand, s, e, w, side };
}
const T = new THREE.Vector3(), D = new THREE.Vector3(), N = new THREE.Vector3(), E = new THREE.Vector3(), A = new THREE.Vector3(), B = new THREE.Vector3(), q1 = new THREE.Quaternion(), q2 = new THREE.Quaternion();
/** Brings the wrist to `to` (in the character's space) and turns the hand to `turn`, which is how it is turned from flat on the table. `away` is how far it has left its rest, 0 to 1. The elbow stays out and low. */
export function reach(a: Arm, to: THREE.Vector3, turn: THREE.Quaternion, away: number) {
  const l1 = a.e.distanceTo(a.s), l2 = a.w.distanceTo(a.e);
  D.subVectors(to, a.s); let len = D.length(); D.divideScalar(len); len = Math.min(l1 + l2 - 0.004, Math.max(Math.abs(l1 - l2) + 0.004, len)); T.copy(a.s).addScaledVector(D, len);
  const along = (l1 * l1 - l2 * l2 + len * len) / (2 * len), out = Math.sqrt(Math.max(0, l1 * l1 - along * along));
  N.subVectors(a.e, a.s).addScaledVector(A.set(a.side * 0.35, -0.55, -0.1), 0.45 * away); N.addScaledVector(D, -N.dot(D)).normalize();
  E.copy(a.s).addScaledVector(D, along).addScaledVector(N, out);
  q1.setFromUnitVectors(A.subVectors(a.e, a.s).normalize(), B.subVectors(E, a.s).normalize());
  q2.setFromUnitVectors(A.subVectors(a.w, a.e).normalize(), B.subVectors(T, E).normalize());
  a.arm.quaternion.copy(q1); a.fore.quaternion.copy(q1).invert().multiply(q2);
  a.hand.quaternion.copy(q2).invert().multiply(turn);
}
const M = new THREE.Matrix4(), F = new THREE.Vector3(), S = new THREE.Vector3(), Y = new THREE.Vector3();
/** How a hand is turned when its fingers point along `f` and its thumb along `t`. Flat on the table that is ahead, and inwards. */
export function turned(side: 1 | -1, f: [number, number, number], t: [number, number, number], out = new THREE.Quaternion()) {
  F.set(...f).normalize(); S.set(...t).multiplyScalar(-side); S.addScaledVector(F, -S.dot(F)).normalize(); Y.crossVectors(F, S);
  return out.setFromRotationMatrix(M.makeBasis(S, Y, F));
}
