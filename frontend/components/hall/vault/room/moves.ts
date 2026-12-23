import * as THREE from "three";
import { copy, pose, type Pose } from "./figure";

/**
 * How a hand gets from one place to the next. A hand follows a chain of keys, and each key blends from wherever the ones before it have brought the hand.
 * Keys may overlap: then the hand passes through a place without stopping there. A new chain starts with the place and the speed the hand has now, so it can be broken off at any time.
 */
export interface Key { from: number; at: number; to: (out: Pose) => void; /** how far it swings out on the way */ lift?: readonly [number, number, number]; /** how far it first draws back, and how far it goes past, as a part of the way */ wind?: number; over?: number }

/** 0 to 1 without a jump in speed or in force. */
export const glide = (x: number) => { const u = Math.min(1, Math.max(0, x)); return u * u * u * (10 - 15 * u + 6 * u * u); };
/** Up and down again, just as smooth. */
export const bump = (x: number) => (x <= 0 || x >= 1 ? 0 : (4 * x * (1 - x)) ** 3);
/** A reach is fastest a little before its middle, and the arrival takes longer than the start. */
const way = (x: number, wind: number, over: number) => { const c = Math.min(1, Math.max(0, x)), u = c * (1.22 - 0.22 * c); return wind || over ? (1 + wind + over) * glide((u - (wind ? 0.16 : 0)) / (over ? (wind ? 0.60 : 0.76) : wind ? 0.84 : 1)) - wind * glide(u / 0.26) - over * glide((u - 0.72) / 0.28) : glide(u); };

const LAG = 0.03, NEXT = 0.011, CARRY = 0.11; // the wrist's turn comes behind the arm, each finger behind the one before; how long the old speed goes on
const tmp = pose(), v = new THREE.Vector3(), q = new THREE.Quaternion(), ONE = new THREE.Quaternion();

export class Track {
  t = 0; private start = pose(); private speed = { w: new THREE.Vector3(), q: new THREE.Quaternion(), f: new Float32Array(20) }; private keys: Key[] = []; private last = pose(); private now = pose(); private had = 0; end = 0;
  constructor(at: (out: Pose) => void) { this.keys = [{ from: -1, at: 0, to: at }]; at(this.now); copy(this.last, this.now); }
  /** Starts a new chain from the pose and the speed of this moment. */
  play(keys: Key[]) {
    copy(this.start, this.now); const s = this.speed; if (this.had > 0) { s.w.subVectors(this.now.w, this.last.w).divideScalar(this.had).clampLength(0, 2.5); s.q.copy(this.last.q).invert().premultiply(this.now.q); for (let i = 0; i < 20; i++) s.f[i] = Math.max(-9, Math.min(9, (this.now.f[i] - this.last.f[i]) / this.had)); }
    this.turning = this.had; this.keys = keys; this.t = 0; this.end = Math.max(...keys.map((k) => k.at));
  }
  private turning = 0;
  step(dt: number) { this.t += dt; copy(this.last, this.now); this.had = dt; this.pose(0, this.now); return this.now; }
  get pose_() { return this.now; }
  /** Where the hand will be in `ahead` seconds: the body starts moving before the hand does. */
  pose(ahead: number, out: Pose) {
    const t = this.t + ahead, on = CARRY * (1 - Math.exp(-t / CARRY)); let first = 0; this.keys.forEach((k, i) => { if (t > k.at + 0.1) first = i + 1; }); // what an arrived key has covered no longer matters
    if (first) this.keys[first - 1].to(out); else { out.w.copy(this.start.w).addScaledVector(this.speed.w, on); out.q.copy(this.start.q); if (this.turning > 0) out.q.premultiply(turn(this.speed.q, on / this.turning)); for (let i = 0; i < 20; i++) out.f[i] = this.start.f[i] + this.speed.f[i] * on; }
    for (let n = first; n < this.keys.length; n++) {
      const k = this.keys[n]; if (t <= k.from) continue; k.to(tmp); const long = k.at - k.from, u = (t - k.from) / long, wind = k.wind ?? 0, over = k.over ?? 0, s = way(u, wind, over);
      v.subVectors(tmp.w, out.w); out.w.addScaledVector(v, s); if (k.lift) { const b = bump(u); out.w.x += k.lift[0] * b; out.w.y += k.lift[1] * b; out.w.z += k.lift[2] * b; }
      const sq = way(u - LAG / long, wind * 0.5, over); if (sq >= 1 || sq <= 0) { if (sq >= 1 && !over) out.q.copy(tmp.q); else if (sq > 0) out.q.slerp(tmp.q, 1); } else out.q.slerp(tmp.q, sq);
      for (let f = 0; f < 5; f++) { const sf = way(u - (NEXT * (f === 4 ? 0 : f)) / long, 0, 0); for (let j = 0; j < 4; j++) out.f[f * 4 + j] += (tmp.f[f * 4 + j] - out.f[f * 4 + j]) * sf; }
    }
    return out;
  }
}
/** A small turn, done `n` times over. */
function turn(from: THREE.Quaternion, n: number) { const w = Math.min(1, Math.abs(from.w)), half = Math.acos(w), s = Math.sqrt(1 - w * w); if (s < 1e-5) return q.copy(ONE); const a = Math.min(0.9, half * n), k = (Math.sin(a) / s) * Math.sign(from.w || 1); return q.set(from.x * k, from.y * k, from.z * k, Math.cos(a)); }
