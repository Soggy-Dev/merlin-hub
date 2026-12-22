"use client";

import { verdictOf, type Tone } from "./entry";
import { useCallback, useEffect, useMemo, useState } from "react";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

/** Where the viewer is: the whole hall, the orb's first layer, or one division's entries. */
export type Layer = "hall" | "divisions" | "AEROSPACE" | "APPAREL";

export interface OrbNode {
  id: string;
  kind: "division" | "eye" | "entry";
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
  const [entries, setEntries] = useState<Row[] | null>(null);
  const [failed, setFailed] = useState(false);
  const open = layer !== "hall";
  const load = useCallback(async () => {
    try {
      const r = await fetch(`${API_URL}/api/submissions?include_test=false`);
      if (!r.ok) throw new Error(String(r.status));
      setEntries(await r.json());
      setFailed(false);
    } catch { setFailed(true); }
  }, []);
  useEffect(() => { if (open) void load(); }, [open, load]);

  const nodes = useMemo<OrbNode[]>(() => {
    if (layer === "hall") return [];
    if (layer === "divisions") {
      const count = (d: string) => {
        if (!entries) return failed ? "entries unavailable" : "";
        const n = entries.filter((e) => e.domain === d).length;
        return n === 1 ? "1 entry" : `${n} entries`;
      };
      return [
        { id: "AEROSPACE", kind: "division", label: "Aerospace", note: count("AEROSPACE"), at: [-0.52, 0.3, 0.62], size: 0.2, tone: [1, 0.62, 0.24] },
        { id: "APPAREL", kind: "division", label: "Apparel", note: count("APPAREL"), at: [0.52, 0.3, 0.62], size: 0.2, tone: [1, 0.62, 0.24] },
        { id: "eye", kind: "eye", label: "God’s Eye", note: "the live globe", at: [0, -0.36, 0.72], size: 0.17, tone: [0.36, 0.7, 1] },
      ];
    }
    const mine = (entries ?? []).filter((e) => e.domain === layer).slice(0, MOST);
    return mine.map((e, i) => { // newest in the middle, older ones spiralling out over the near side of the orb
      const r = mine.length === 1 ? 0 : 0.86 * Math.sqrt(i / (mine.length - 1)), a = i * 2.39996 + 0.6;
      const v = verdictOf(e.audit_status);
      return { id: e.id, kind: "entry", label: e.title, note: v.say.toLowerCase(), at: [r * Math.cos(a), r * Math.sin(a), Math.sqrt(1 - r * r) * 0.8], size: 0.082, tone: LIGHT[v.tone] } as OrbNode;
    });
  }, [layer, entries, failed]);
  return { nodes, failed: failed && !entries, reload: load };
}
