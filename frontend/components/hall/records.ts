"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Entry, Rating } from "./entry";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

/** All entries, newest first, read again whenever something arrives. `records` leaves out tests and noise: those are only found by searching. */
export function useRecords(on: boolean, news: number) {
  const [all, setAll] = useState<Entry[] | null>(null), [failed, setFailed] = useState(false), again = useRef<ReturnType<typeof setTimeout>>(undefined);
  const load = useCallback(async () => {
    clearTimeout(again.current);
    try {
      const r = await fetch(`${API_URL}/api/submissions?limit=500`);
      if (!r.ok) throw new Error(String(r.status));
      setAll(await r.json()); setFailed(false);
    } catch { setFailed(true); again.current = setTimeout(load, 8000); } // the hub may still be starting
  }, []);
  useEffect(() => { if (on) void load(); return () => clearTimeout(again.current); }, [on, news, load]);
  const records = useMemo(() => all?.filter((e) => !e.is_test && e.rating !== "noise") ?? null, [all]);
  /** The owner's own rating. Shown at once; if it could not be saved, the next reading takes it back. */
  const rate = useCallback(async (id: string, rating: Rating) => {
    setAll((was) => was?.map((e) => (e.id === id ? { ...e, rating, rated_by: "you" } : e)) ?? null);
    try { await fetch(`${API_URL}/api/submissions/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ rating }) }); } finally { void load(); }
  }, [load]);
  return { records, all, failed: failed && !all, rate, reload: load };
}

/** What has been archived or put in the trash. The hub leaves both out of its normal list, so they are asked for when the orb opens. */
export function useAway(on: boolean, news: unknown) {
  const [archived, setArchived] = useState<Entry[]>([]), [trashed, setTrashed] = useState<Entry[]>([]);
  useEffect(() => {
    if (!on) return;
    let gone = false;
    const get = async (which: string, set: (e: Entry[]) => void) => { try { const r = await fetch(`${API_URL}/api/submissions?${which}=true&limit=500`); if (r.ok) { const list = await r.json(); if (!gone) set(list); } } catch { /* the orb already says when the hub can't be reached */ } };
    void get("archived", setArchived); void get("trashed", setTrashed);
    return () => { gone = true; };
  }, [on, news]);
  return { archived, trashed };
}
