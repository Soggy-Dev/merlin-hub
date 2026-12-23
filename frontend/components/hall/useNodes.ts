"use client";

import { topicName, type Topic } from "../topics";
import { toneOf, type Entry } from "./entry";

/** Where the viewer is: the whole hall, the orb's first layer, or one topic's entries (its id from topics.json). */
export type Layer = "hall" | "topics" | (string & {});

/** A node that is part of the scene itself. God's Eye is the only one: the way through it opens there. */
export interface OrbNode {
  id: string;
  kind: "topic" | "eye";
  label: string;
  note: string;
  at: [number, number, number]; // inside the orb, in orb radii, +z towards the viewer
  size: number; // metres
  tone: [number, number, number];
  count?: number;
  /** How many of its entries wait for the owner: it glows while there are any. */
  waiting?: number;
}
export const EYE: OrbNode = { id: "eye", kind: "eye", label: "God’s Eye", note: "the live globe", at: [0, -0.4, 0.7], size: 0.17, tone: [0.36, 0.7, 1] };
/** One entry as a point of light in the orb, on a line from its division. */
export interface Dot { id: string; at: [number, number, number]; from: [number, number, number]; tone: [number, number, number]; needs: boolean; seed: number }
export const NO_NODES: OrbNode[] = [], NO_DOTS: Dot[] = [];

export const PER_PAGE = 8;
const time = (e: Entry) => new Date(e.created_at ?? 0).getTime();
/** What waits for the owner first, then problems, then the newest. */
export const inOrder = (all: Entry[]) => { const rank = (e: Entry) => (e.rating === "needs_you" ? 0 : toneOf(e).tone === "red" ? 1 : 2); return [...all].sort((a, b) => rank(a) - rank(b) || time(b) - time(a)); };
/** The entries that belong in the orb: neither noise nor moved to the Great Board. */
export const inOrb = (records: Entry[]) => records.filter((e) => !e.on_board);

export interface Group { id: string; name: string; count: number; waiting: number }
/** Only topics that hold something, in the order of the list. A topic taken off the list keeps its node while it has entries. */
export function groupsOf(records: Entry[], topics: Topic[]): Group[] {
  const count = new Map<string, Group>();
  for (const e of inOrb(records)) { const g = count.get(e.domain) ?? { id: e.domain, name: topicName(topics, e.domain), count: 0, waiting: 0 }; g.count++; if (e.rating === "needs_you") g.waiting++; count.set(e.domain, g); }
  return [...topics.map((t) => t.id), ...[...count.keys()].filter((id) => !topics.some((t) => t.id === id))].flatMap((id) => count.get(id) ?? []);
}

/** Every word has to be found somewhere in the entry; those with a match in the title come first. Noise and tests are found here too. */
export function search(all: Entry[], words: string, topics: Topic[], who: (id: string) => string): Entry[] {
  const ask = words.toLowerCase().split(/[\s,]+/).filter(Boolean);
  if (!ask.length) return [];
  const hits = all.flatMap((e) => {
    const title = `${e.short_title} ${e.title}`.toLowerCase(), rest = `${e.preview} ${e.summary} ${who(e.source_agent)} ${topicName(topics, e.domain)} ${e.files.join(" ")} ${e.id}`.toLowerCase();
    return ask.every((w) => title.includes(w) || rest.includes(w)) ? [{ e, n: ask.filter((w) => title.includes(w)).length }] : [];
  });
  return hits.sort((a, b) => b.n - a.n || time(b.e) - time(a.e)).map((h) => h.e);
}

/** Each division keeps its colour whatever else is in the orb. Checked against each other for colour-blind eyes on the orb's dark ground; the name always stands beside it. */
const HUES: Record<string, string> = { ENGINEERING: "#2fae9c", SOFTWARE: "#8d78dd", BUSINESS: "#d8688f", RESEARCH: "#7a9a2e", CREATIVE: "#5b8fe0", LIFE: "#c08a2a" };
export const hueOf = (id: string) => HUES[id] ?? "#a89a86";
const toneFrom = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255) as [number, number, number];
const chance = (id: string, n: number) => { let h = 2166136261 ^ n; for (let i = 0; i < id.length; i++) h = Math.imul(h ^ id.charCodeAt(i), 16777619); h ^= h >>> 15; h = Math.imul(h, 2246822519); return ((h ^ (h >>> 13)) >>> 0) / 4294967296; };
/** On the near side of the orb, at this angle and this far out. */
const spot = (a: number, r: number): [number, number, number] => [Math.cos(a) * r, Math.sin(a) * r, 0.62 * Math.sqrt(Math.max(0, 1 - r * r))];

/** The open orb: divisions on a ring round the core, with room at the bottom for God's Eye, and behind each one its entries: what waits for the owner nearest, then the newest. */
export function mapOf(records: Entry[], topics: Topic[]): { nodes: OrbNode[]; dots: Dot[] } {
  const groups = groupsOf(records, topics), EYE_ROOM = 1.2, round = Math.PI * 2 - EYE_ROOM, weight = groups.map((g) => 2.4 + Math.sqrt(g.count)), all = weight.reduce((a, b) => a + b, 0);
  const nodes: OrbNode[] = [EYE], dots: Dot[] = [];
  let a = -Math.PI / 2 - EYE_ROOM / 2 + Math.PI * 2; // from the lower left, clockwise
  groups.forEach((g, i) => {
    const wide = (round * weight[i]) / all, mid = a - wide / 2, tone = toneFrom(hueOf(g.id)), at = spot(mid, 0.5), fan = Math.min(wide * 0.84, 2.3); a -= wide;
    nodes.push({ id: g.id, kind: "topic", label: g.name, note: g.waiting ? `${g.waiting} need${g.waiting === 1 ? "s" : ""} you` : "nothing needs you", at, size: 0.125, tone, count: g.count, waiting: g.waiting });
    const mine = inOrder(inOrb(records).filter((e) => e.domain === g.id)), FIRST = 0.84, LAST = 0.97;
    let gap = 0.115; const rows = () => { const n: number[] = []; for (let r = FIRST; r <= LAST; r += gap) n.push(Math.floor((fan * r) / gap) + 1); return n; };
    while (gap > 0.012 && rows().reduce((x, y) => x + y, 0) < mine.length) gap *= 0.93;
    let from = 0;
    rows().forEach((room, k) => {
      const r = FIRST + k * gap, some = mine.slice(from, from + room); from += room;
      some.forEach((e, j) => { const off = (n: number) => (chance(e.id, n) - 0.5) * gap * 0.42; dots.push({ id: e.id, at: spot(mid - ((j - (some.length - 1) / 2) * gap + off(1)) / r, Math.min(0.97, r + off(2))), from: at, tone, needs: e.rating === "needs_you", seed: chance(e.id, 3) }); });
    });
  });
  return { nodes, dots };
}

/** Why an entry isn't in the orb. Archived and trashed ones come from lists of their own. */
export type Away = "noise" | "test" | "board" | "archived" | "trash";
export const AWAY: { id: Away; name: string }[] = [{ id: "noise", name: "Noise" }, { id: "test", name: "Tests" }, { id: "board", name: "Great Board" }, { id: "archived", name: "Archived" }, { id: "trash", name: "Trash" }];
/** Every entry is either in the orb or in exactly one of these. */
export function awayOf(all: Entry[], archived: Entry[], trashed: Entry[]): { e: Entry; why: Away }[] {
  return [
    ...all.flatMap((e): { e: Entry; why: Away }[] => (e.is_test ? [{ e, why: "test" }] : e.rating === "noise" ? [{ e, why: "noise" }] : e.on_board ? [{ e, why: "board" }] : [])),
    ...archived.map((e) => ({ e, why: "archived" as const })), ...trashed.map((e) => ({ e, why: "trash" as const })),
  ];
}
