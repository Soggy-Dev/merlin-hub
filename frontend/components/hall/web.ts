import { hueOf, inOrder } from "./useNodes";
import type { Entry } from "./entry";

/** Light mode's picture of the entries: the orb seen from inside, as a network. Each topic is a cluster in its own colour, all of them in a circle round the core. */
export interface Spot { id: string; topic: string; x: number; y: number; r: number; needs: boolean; seed: number } // x and y from -1 to 1 across the orb, r in the same measure
export interface Link { a: number; b: number; near: boolean } // `near`: within one topic
export interface Web { spots: Spot[]; links: Link[]; topics: { id: string; hue: string; x: number; y: number; r: number }[] }

const COMMON = new Set("the a an and or of for to in on with at by from as is are was were be new demo test run result results entry report update final note notes version".split(" "));
/** The telling words of an entry, for what belongs together. */
export const wordsOf = (e: Pick<Entry, "short_title" | "title" | "preview">) => new Set(`${e.short_title} ${e.title} ${e.preview}`.toLowerCase().split(/[^a-z0-9]+/).filter((w) => w.length > 2 && !COMMON.has(w) && !/^\d+$/.test(w)));
const chance = (id: string, n: number) => { let h = 2166136261 ^ n; for (let i = 0; i < id.length; i++) h = Math.imul(h ^ id.charCodeAt(i), 16777619); h ^= h >>> 15; h = Math.imul(h, 2246822519); return ((h ^ (h >>> 13)) >>> 0) / 4294967296; };
const GOLDEN = Math.PI * (3 - Math.sqrt(5)), MOST_COMPARED = 700;

export function webOf(records: Entry[], order: string[]): Web {
  const mine = records, ids = [...order, ...new Set(mine.map((e) => e.domain))].filter((id, i, all) => all.indexOf(id) === i && mine.some((e) => e.domain === id));
  const count = ids.map((id) => mine.filter((e) => e.domain === id).length), weight = count.map((n) => 1.3 + Math.sqrt(n)), all = weight.reduce((a, b) => a + b, 0), RING = 0.64;
  const spots: Spot[] = [], topics: Web["topics"] = [], from: Entry[] = [];
  let a = -Math.PI / 2;
  ids.forEach((id, i) => {
    const wide = (Math.PI * 2 * weight[i]) / all, mid = ids.length === 1 ? -Math.PI / 2 : a + wide / 2; a += wide;
    const r = Math.min(0.335, Math.sin(Math.min(wide, Math.PI) / 2) * RING * 0.94, 0.1 + 0.05 * Math.sqrt(count[i])), x = Math.cos(mid) * RING, y = Math.sin(mid) * RING, size = Math.max(0.0075, Math.min(0.026, (r * 0.62) / Math.sqrt(count[i] + 2)));
    topics.push({ id, hue: hueOf(id), x, y, r });
    inOrder(mine.filter((e) => e.domain === id)).forEach((e, k) => { // what waits for the owner in the middle of its cluster, then the newest
      const out = r * Math.sqrt((k + 0.35) / (count[i] + 0.2)) * (0.93 + 0.14 * chance(e.id, 1)), turn = k * GOLDEN + chance(id, 2) * 6.28 + 0.3 * chance(e.id, 3);
      spots.push({ id: e.id, topic: id, x: x + Math.cos(turn) * out, y: y + Math.sin(turn) * out, r: size * (e.rating === "needs_you" ? 1.45 : 0.8 + 0.4 * chance(e.id, 4)), needs: e.rating === "needs_you", seed: chance(e.id, 5) }); from.push(e);
    });
  });
  return { spots, topics, links: linksOf(spots, from) };
}

/** Thin links: to the one or two entries with the most rare words in common, else to the nearest neighbour; and between topics only where much is shared. */
function linksOf(spots: Spot[], entries: Entry[]): Link[] {
  const n = Math.min(spots.length, MOST_COMPARED), words = entries.slice(0, n).map(wordsOf), rare = new Map<string, number>(), links: Link[] = [], had = new Set<string>();
  for (const w of words) for (const x of w) rare.set(x, (rare.get(x) ?? 0) + 1);
  const value = (w: string) => { const c = rare.get(w)!; return c < 2 || c > Math.max(6, n / 5) ? 0 : 1 / Math.log2(c + 1); };
  const add = (a: number, b: number) => { const k = a < b ? `${a} ${b}` : `${b} ${a}`; if (a === b || had.has(k)) return; had.add(k); links.push({ a, b, near: spots[a].topic === spots[b].topic }); };
  const far: [number, number, number][] = [];
  for (let a = 0; a < n; a++) {
    const own: [number, number][] = []; let beside = -1, least = 9;
    for (let b = 0; b < n; b++) {
      if (a === b) continue;
      const same = spots[a].topic === spots[b].topic, d = Math.hypot(spots[a].x - spots[b].x, spots[a].y - spots[b].y);
      if (same && b < a && d < least) { least = d; beside = b; }
      if (!same && b < a) continue;
      let v = 0; for (const w of words[a]) if (words[b].has(w)) v += value(w);
      if (same && v > 0.6) own.push([v - d, b]); else if (!same && v > 0.6) far.push([v, a, b]);
    }
    own.sort((x, y) => y[0] - x[0]).slice(0, 2).forEach(([, b]) => add(a, b));
    if (beside >= 0) add(a, beside); // every cluster hangs together
  }
  far.sort((x, y) => y[0] - x[0]).slice(0, Math.max(6, Math.round(n / 7))).forEach(([, a, b]) => add(a, b));
  return links;
}
/** The node under the pointer, a little generous, since the smallest are small. x, y and `reach` in the web's own measure. */
export function under(web: Web, x: number, y: number, reach: number): number {
  let best = -1, least = Infinity;
  web.spots.forEach((s, i) => { const d = Math.hypot(s.x - x, s.y - y) - s.r; if (d < reach && d < least) { least = d; best = i; } });
  return best;
}
