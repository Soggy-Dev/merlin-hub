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
}
export const EYE: OrbNode = { id: "eye", kind: "eye", label: "God’s Eye", note: "the live globe", at: [0, -0.4, 0.7], size: 0.17, tone: [0.36, 0.7, 1] };
export const NO_NODES: OrbNode[] = [], EYE_ONLY: OrbNode[] = [EYE];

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
