import { useSyncExternalStore } from "react";
import type { Entry } from "./entry";

/** Which entries are new to the owner: they came in during the last day and have not been opened here yet. Only their ids are kept, in this browser. */
const KEY = "merlin-opened-entries", DAY = 86_400_000, NONE: ReadonlySet<string> = new Set();
let opened: ReadonlySet<string> | null = null;
const listeners = new Set<() => void>();
const read = (): ReadonlySet<string> => { if (!opened) try { opened = new Set(JSON.parse(localStorage.getItem(KEY) ?? "[]") as string[]); } catch { opened = new Set(); } return opened; };
export function markOpened(id: string) {
  if (read().has(id)) return;
  opened = new Set([...read(), id].slice(-300)); // more than arrive in a day
  try { localStorage.setItem(KEY, JSON.stringify([...opened])); } catch { /* then it is only known until the page closes */ }
  listeners.forEach((f) => f());
}
export const useOpened = () => useSyncExternalStore((f) => { listeners.add(f); return () => { listeners.delete(f); }; }, read, () => NONE);
export const isNew = (e: Entry, seen: ReadonlySet<string>) => !!e.created_at && Date.now() - new Date(e.created_at).getTime() < DAY && !seen.has(e.id);
