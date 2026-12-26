import type { Entry } from "./entry";

/**
 * Light mode's picture of the entries: a ring of topics round the core, each one a branching neuron, and each entry a light on one of its branches.
 * Only numbers are made here, no drawing (that is orb.ts in app/hall/light). The layout is the approved mockup's; new is that nothing depends on chance: each topic grows from its own name and from its oldest entry on, so a new entry adds a light and hardly moves the others.
 */
export type V3 = [number, number, number];
export interface Node { id: string; topic: number; p: V3; size: number; needs: boolean; seed: number; par: Node | null; at: number; d: number } // `at`: its place in `nodes`; `d`: how far it is from the core along the branches
export interface Neuron { id: string; hue: V3; p: V3; r: number; count: number }
/** One band of triangles. Each corner has WIDE numbers: place, direction, side and width, colour and strength, way from the core and seed. `own`: whose it is, a node's `at`, or -2 and less for a topic's trunk. */
export interface Strands { data: number[]; own: number[] }
export interface Web { nodes: Node[]; topics: Neuron[]; strands: Strands }
export const WIDE = 14, trunk = (topic: number) => -2 - topic;

export const add = (a: V3, b: V3, k = 1): V3 => [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k], sub = (a: V3, b: V3) => add(a, b, -1), len = (a: V3) => Math.hypot(a[0], a[1], a[2]);
export const norm = (a: V3): V3 => { const l = len(a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; }, cross = (a: V3, b: V3): V3 => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], mix = (a: V3, b: V3, t: number) => add(a, sub(b, a), t);
export const AMBER: V3 = [1, 0.42, 0.1], HOT: V3 = [1, 0.72, 0.38], GOLD: V3 = [1, 0.66, 0.22];
/** The topics' colours. None is amber or gold: amber is the orb, and gold is what waits for the owner. */
const HUES: Record<string, V3> = { SOFTWARE: [0.7, 0.46, 1], ENGINEERING: [0.16, 0.88, 0.78], BUSINESS: [0.66, 0.9, 0.22], RESEARCH: [0.3, 0.62, 1], LIFE: [1, 0.36, 0.52], CREATIVE: [0.98, 0.42, 0.95] }, OTHER: V3 = [0.8, 0.82, 0.86];

/** Chance that comes out the same every time. */
export interface Dice { one: () => number; from: (a: number, b: number) => number; ball: () => V3 }
export function dice(seed: number): Dice {
  let s = (Math.abs(Math.floor(seed)) % 2147483646) + 1;
  const one = () => (s = (s * 16807) % 2147483647) / 2147483647, from = (a: number, b: number) => a + one() * (b - a);
  const ball = (): V3 => { let p: V3; do p = [from(-1, 1), from(-1, 1), from(-1, 1)]; while (len(p) > 1); return p; };
  one(); one(); return { one, from, ball };
}
const hash = (id: string) => { let h = 2166136261; for (let i = 0; i < id.length; i++) h = Math.imul(h ^ id.charCodeAt(i), 16777619); return h >>> 0; };

interface Curve { c0: V3; c1: V3; a0: number; a1: number; w0: number; w1: number; d0: number; seed: number; own: number; seg?: number; bend?: number }
/** A soft bent strand from a to b. */
export function curve(to: Strands, dice: Dice, a: V3, b: V3, o: Curve): number {
  const n = o.seg ?? 14, long = len(sub(b, a)), way = sub(b, a), bend = dice.ball().map((v) => v * long * (o.bend ?? 0.22)) as V3, at: V3[] = [];
  for (let i = 0; i <= n; i++) { const s = i / n; at.push(add(add(a, way, s), bend, Math.sin(s * Math.PI))); }
  for (let i = 0; i <= n; i++) {
    const s = i / n, t = norm(sub(at[Math.min(n, i + 1)], at[Math.max(0, i - 1)])), c = mix(o.c0, o.c1, s);
    const corner = (side: number) => { to.data.push(...at[i], ...t, side, o.w0 + (o.w1 - o.w0) * s, ...c, o.a0 + (o.a1 - o.a0) * s, o.d0 + long * s, o.seed); to.own.push(o.own); };
    if (!i && to.own.length) { to.data.push(...to.data.slice(-WIDE)); to.own.push(to.own[to.own.length - 1]); corner(-1); } // a seam without width between two strands
    corner(-1); corner(1);
  }
  return o.d0 + long;
}

const HOME = 10.9, AIRY = 0.75; // how far away the viewer is, and how far apart the lights of the mockup's largest topic are: closer together they are drawn smaller
/** How far apart two places look from where the viewer is. Depth itself counts for nothing much: one light behind another hides it. */
const apart = (a: V3, b: V3) => { const u = HOME / (HOME + a[2]), v = HOME / (HOME + b[2]); return Math.hypot(a[0] * u - b[0] * v, a[1] * u - b[1] * v, (a[2] - b[2]) * 0.08); };
/** Whether a light may be here: seen by the viewer, clear of the core, and inside its own topic's part of the ring. */
const fits = (p: V3, own: Neuron, all: Neuron[]) => {
  const far = HOME + p[2], x = Math.abs(p[0]), y = Math.abs(p[1]); if (Math.hypot(p[0], p[1]) < 2.1 || y > Math.min(4.5, 0.42 * far) || x > 0.86 * far) return false;
  const near = (t: Neuron) => { const u = HOME / far, v = HOME / (HOME + t.p[2]); return Math.hypot(p[0] * u - t.p[0] * v, p[1] * u - t.p[1] * v) / t.r; }, mine = near(own); return all.every((t) => t === own || near(t) >= mine + 0.1);
};

/** A topic grows in steps of about a sixth, not with each entry: in between, a new light moves none of the others. */
const grown = (n: number) => { let s = 1; while (s < n) s = Math.ceil(s * 1.17); return s; };
export function webOf(records: Pick<Entry, "id" | "domain" | "rating" | "created_at">[], order: string[]): Web {
  const by = new Map<string, typeof records>(); for (const e of records) { const l = by.get(e.domain); if (l) l.push(e); else by.set(e.domain, [e]); }
  const place = (id: string) => { const i = order.indexOf(id); return i < 0 ? order.length : i; };
  const big = [...by.keys()].sort((a, b) => by.get(b)!.length - by.get(a)!.length || place(a) - place(b) || (a < b ? -1 : 1));
  // The two largest stand across from each other, the small ones between them. Among themselves they keep the order of the list, so that none changes places because it has grown.
  const listed = (l: string[]) => l.sort((a, b) => place(a) - place(b) || (a < b ? -1 : 1)), two = listed(big.slice(0, 2)), rest = listed(big.slice(2)), half = Math.ceil(rest.length / 2), ring = [two[0], ...rest.slice(0, half), two[1], ...rest.slice(half)].filter((id) => id !== undefined);
  const luck = ring.map((id) => dice(hash(id))), topics: Neuron[] = ring.map((id) => ({ id, hue: HUES[id] ?? OTHER, p: [0, 0, 0], r: 0.72 * grown(by.get(id)!.length) ** 0.37 + 0.55, count: by.get(id)!.length }));
  const all = topics.reduce((s, t) => s + t.r + 0.6, 0); let a = Math.PI * 1.06;
  topics.forEach((t, i) => { const w = ((t.r + 0.6) / all) * Math.PI * 2; if (i) a -= w / 2; t.p = [Math.cos(a) * 5.75, Math.sin(a) * 3.15, luck[i].from(-0.7, 0.7)]; a -= w / 2; });

  const nodes: Node[] = [], strands: Strands = { data: [], own: [] };
  topics.forEach((t, i) => {
    const mine = luck[i], seed = mine.one(), first = nodes.length, own = trunk(i), base = { c0: HOT, c1: t.hue, d0: 0, own };
    const d0 = curve(strands, mine, [0, 0, 0], t.p, { ...base, a0: 0.95, a1: 0.8, w0: 0.045, w1: 0.026, seed, seg: 36, bend: 0.16 });
    for (let k = 0; k < 2; k++) curve(strands, mine, [0, 0, 0], add(t.p, mine.ball(), 0.5), { ...base, a0: 0.4, a1: 0.2, w0: 0.02, w1: 0.012, seed: mine.one(), seg: 30, bend: 0.22 });
    // A place for each: of some that are possible, the one with the most room round it. Each has dice of its own, so that a new entry does not throw anew for the others.
    const free: { node: Node; best: number; to: Node | null }[] = [], deep = Math.min(t.r, 3.6) * 0.6, tries = Math.min(90, 24 + grown(t.count) / 3);
    for (const e of [...by.get(t.id)!].sort((x, y) => (x.created_at ?? "").localeCompare(y.created_at ?? "") || (x.id < y.id ? -1 : 1))) {
      const own = dice(hash(e.id)); let best: V3 | null = null, room = -1;
      for (let k = 0, good = 0; good < tries && k < 7 * tries; k++) {
        const b = own.ball(), p = add(t.p, [b[0] * t.r * 1.12, b[1] * t.r * 0.82, b[2] * deep]); if (!fits(p, t, topics)) continue; good++;
        let d = Math.min(9, apart(p, t.p)); for (const f of free) d = Math.min(d, apart(f.node.p, p)); if (d > room) { room = d; best = p; }
      }
      free.push({ node: { id: e.id, topic: i, p: best ?? add(t.p, own.ball(), 0.6), size: own.from(0.55, 1), needs: e.rating === "needs_you", seed: own.one(), par: null, at: 0, d: 0 }, best: Infinity, to: null });
    }
    let room = 0; for (const f of free) { let d = 9; for (const g of free) if (g !== f) d = Math.min(d, apart(f.node.p, g.node.p)); room += d; }
    const small = free.length > 5 ? Math.min(1, Math.max(0.5, room / free.length / AIRY)) : 1, thin = Math.sqrt(small);
    // The branches: always the light that is nearest to what has grown already, a little sooner when that is near the core.
    const reach = (p: V3, d: number, n: Node | null) => { for (const f of free) { const v = len(sub(f.node.p, p)) + 0.3 * (d - d0); if (v < f.best) { f.best = v; f.to = n; } } };
    reach(t.p, d0, null);
    while (free.length) {
      let k = 0; for (let j = 1; j < free.length; j++) if (free[j].best < free[k].best) k = j;
      const { node: f, to: u } = free.splice(k, 1)[0], from = u?.p ?? t.p, d = u?.d ?? d0, near = Math.max(0.35, 1 - (d - d0) / 7);
      f.par = u; f.at = nodes.length; f.size = small * (f.needs ? 1.35 : f.size); nodes.push(f);
      f.d = curve(strands, mine, from, f.p, { c0: t.hue, c1: t.hue, a0: 0.62 * near, a1: 0.42 * near, w0: 0.032 * near * thin, w1: 0.014 * thin, d0: d, seed, own: f.at }); reach(f.p, f.d, f);
    }
    // A few hair-thin side branches make it read as a neuron, not as a chart.
    for (const f of nodes.slice(first)) for (let k = 0; k < 2; k++) curve(strands, mine, f.p, add(f.p, mine.ball(), 0.75 * small), { c0: t.hue, c1: t.hue, a0: 0.3, a1: 0, w0: 0.012, w1: 0.004, d0: f.d, seed: mine.one(), own: f.at, seg: 7, bend: 0.3 });
  });
  return { nodes, topics, strands };
}

/** What a list of lights brings with it: each one's whole way back to the core. `nodes` and `topics` shine themselves; the points on the way only when the list is short. */
export function pathsOf(web: Web, list: Node[]): { own: Set<number>; nodes: Set<number>; topics: Set<number> } {
  const own = new Set<number>(), nodes = new Set<number>(), topics = new Set<number>();
  for (const n of list) { nodes.add(n.at); topics.add(n.topic); own.add(trunk(n.topic)); for (let u: Node | null = n; u; u = u.par) { own.add(u.at); if (list.length < 9) nodes.add(u.at); } }
  return { own, nodes, topics };
}
