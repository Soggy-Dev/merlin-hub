"use client";

import { useCallback, useEffect, useRef } from "react";

export interface Room { used: number; freeGB: number; totalGB: number; limit: number }
export const askRoom = async (): Promise<Room | null> => { try { const r = await fetch("/hall/load", { cache: "no-store" }); return r.ok ? await r.json() : null; } catch { return null; } };

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
/** Asks the hub to stay small for the next minutes: Gemma, about 3 GB, then leaves memory as soon as she has answered. */
export const askSmall = async () => { try { await fetch(`${API_URL}/api/light`, { method: "POST" }); } catch { /* asked again soon */ } };

const EVERY = 20_000, TIMES = 3, REST = 10 * 60_000, KEY = "merlin-full-until";
/** Called when the viewer asks for the full hall back: their choice holds for a while, however full the memory is. */
export const holdFull = () => { try { sessionStorage.setItem(KEY, String(Date.now() + REST)); } catch { /* storage is blocked: it may switch again sooner */ } };
const held = () => { try { return Number(sessionStorage.getItem(KEY) ?? 0) > Date.now(); } catch { return false; } };

/** Watches the computer's memory. When it is nearly full, Gemma is sent away first; if that is not enough, the 3D hall makes way for the light page, which needs almost none. */
export function useRoom(on: boolean, reading: string | null) {
  const open = useRef(reading);
  open.current = reading;
  const lighten = useCallback((auto: boolean) => { location.assign(`/hall/light${auto ? "?auto" : ""}${open.current ? `#${open.current}` : ""}`); }, []); // a page of its own: leaving this one is what really frees the memory
  useEffect(() => {
    if (!on) return;
    let full = 0;
    const t = setInterval(async () => {
      const r = await askRoom();
      full = r && r.limit > 0 && r.used >= r.limit ? full + 1 : 0;
      if (full) void askSmall();
      if (full >= TIMES && !held()) lighten(true);
    }, EVERY);
    return () => clearInterval(t);
  }, [on, lighten]);
  return lighten;
}
