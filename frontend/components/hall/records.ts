"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { Entry } from "./entry";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

/** Every entry that is not a test, newest first, for the boards and the name cards. Read again whenever something arrives. */
export function useRecords(on: boolean, news: number) {
  const [records, setRecords] = useState<Entry[] | null>(null), again = useRef<ReturnType<typeof setTimeout>>(undefined);
  const load = useCallback(async () => {
    clearTimeout(again.current);
    try {
      const r = await fetch(`${API_URL}/api/submissions?include_test=false&limit=500`);
      if (!r.ok) throw new Error(String(r.status));
      setRecords(await r.json());
    } catch { again.current = setTimeout(load, 8000); } // the hub may still be starting
  }, []);
  useEffect(() => { if (on) void load(); return () => clearTimeout(again.current); }, [on, news, load]);
  return { records, reload: load };
}
