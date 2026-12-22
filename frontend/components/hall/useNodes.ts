"use client";

import { useTopics, topicName } from "../topics";
import { verdictOf, type Tone } from "./entry";
import { useCallback, useEffect, useMemo, useState } from "react";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

/** Where the viewer is: the whole hall, the orb's first layer, or one topic's entries (its id from topics.json). */
export type Layer = "hall" | "topics" | (string & {});

export interface OrbNode {
  id: string;
  kind: "topic" | "eye" | "entry";
  label: string;
  note: string;
  at: [number, number, number]; // inside the orb, in orb radii, +z towards the viewer
  size: number; // metres
  tone: [number, number, number];
}

interface Row { id: string; title: string; domain: string; audit_status: string; is_test?: boolean }

/** On entry nodes colour means one thing: the audit status. */
const LIGHT: Record<Tone, [number, number, number]> = { green: [0.3, 0.95, 0.38], red: [1, 0.16, 0.1], amber: [1, 0.62, 0.08], grey: [0.6, 0.6, 0.62] };
const MOST = 40; // more than this and the nodes stop being separate targets

/** The nodes of a layer. Entries are read from the hub each time the orb is opened; test entries belong in the cauldron. */
export function useNodes(layer: Layer) {
  const topics = useTopics();
  const [entries, setEntries] = useState<Row[] | null>(null);
  const [failed, setFailed] = useState(false);
  const open = layer !== "hall";
  const load = useCallback(async () => {
    try {
      const r = await fetch(`${API_URL}/api/submissions?include_test=false&limit=500`);
      if (!r.ok) throw new Error(String(r.status));
      setEntries(await r.json());
      setFailed(false);
    } catch { setFailed(true); }
  }, []);
  useEffect(() => { if (open) void load(); }, [open, load]);

  const nodes = useMemo<OrbNode[]>(() => {
    if (layer === "hall") return [];
    if (layer === "topics") {
      const count = new Map<string, number>();
      for (const e of entries ?? []) count.set(e.domain, (count.get(e.domain) ?? 0) + 1);
      const ids = [...topics.map((t) => t.id), ...[...count.keys()].filter((id) => !topics.some((t) => t.id === id))]; // a topic taken off the list keeps its node while it has entries
      const used = entries ? ids.filter((id) => count.has(id)) : failed ? ids : []; // only topics that hold something
      const many = used.length > 5, size = used.length < 4 ? 0.19 : many ? 0.135 : 0.16, reach = many ? 0.2 : 0.1;
      return [
        ...used.map((id, i): OrbNode => { // spread over the top of a ring around the core; the globe has the bottom to itself
          const a = Math.PI * (used.length === 1 ? 0.5 : 1 + reach - ((1 + 2 * reach) * i) / (used.length - 1)), n = count.get(id);
          return { id, kind: "topic", label: topicName(topics, id), note: n ? (n === 1 ? "1 entry" : `${n} entries`) : "entries unavailable", at: [0.64 * Math.cos(a), 0.09 + (many ? 0.62 : 0.52) * Math.sin(a), 0.6], size, tone: [1, 0.62, 0.24] };
        }),
        { id: "eye", kind: "eye", label: "God’s Eye", note: "the live globe", at: [0, -0.4, 0.7], size: 0.17, tone: [0.36, 0.7, 1] },
      ];
    }
    const mine = (entries ?? []).filter((e) => e.domain === layer).slice(0, MOST);
    return mine.map((e, i) => { // newest in the middle, older ones spiralling out over the near side of the orb
      const r = mine.length === 1 ? 0 : 0.86 * Math.sqrt(i / (mine.length - 1)), a = i * 2.39996 + 0.6;
      const v = verdictOf(e.audit_status);
      return { id: e.id, kind: "entry", label: e.title, note: v.say.toLowerCase(), at: [r * Math.cos(a), r * Math.sin(a), Math.sqrt(1 - r * r) * 0.8], size: 0.082, tone: LIGHT[v.tone] } as OrbNode;
    });
  }, [layer, entries, failed, topics]);
  return { nodes, failed: failed && !entries, reload: load };
}
