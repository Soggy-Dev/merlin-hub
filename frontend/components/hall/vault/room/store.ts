import { useSyncExternalStore } from "react";
import type { Camera } from "three";
import type { Deed } from "./banker";
import type { Money, Performance, Settings, Stocks, Trend } from "../api";

/** Everything the room knows. It is held here, between the page and the scene, only while the viewer is in the vault. */
export interface Known { money: Money | null; stocks: Stocks | null; line: Performance | null; trends: Record<string, Trend | null>; settings: Settings | null; covered: boolean; /** Charges this week that stand out, as the week's report counts them. */ odd: number; why: { money: string; stocks: string; settings: string }; /** The piece that is open, and the one under the pointer. */ open: string | null; hot: string | null; said: string }
const empty = (): Known => ({ money: null, stocks: null, line: null, trends: {}, settings: null, covered: false, odd: 0, why: { money: "", stocks: "", settings: "" }, open: null, hot: null, said: "" });
let known = empty();
const ears = new Set<() => void>();
export const look = () => known;
export const listen = (f: () => void) => { ears.add(f); return () => { ears.delete(f); }; };
/** What came back the same is kept as it was, so nothing is drawn again for it. Whoever draws hears of a change at once, before the next frame. */
export function tell(news: Partial<Known>) {
  const now = known as unknown as Record<string, unknown>, k = Object.entries(news).filter(([n, v]) => now[n] !== v && !(v && typeof v === "object" && JSON.stringify(now[n]) === JSON.stringify(v)));
  if (k.length) { known = { ...known, ...Object.fromEntries(k) }; ears.forEach((f) => f()); }
}
export const clear = () => { EYE.asked = ""; EYE.askedAt = -1; EYE.banker = false; ASKED.length = 0; known = empty(); ears.forEach((f) => f()); };
export const useKnown = () => useSyncExternalStore(listen, look, look);
/** Read every frame, so it isn't React's: where the pointer is (-1 to 1), and the camera that sees the room. */
export const EYE = { x: 0, y: 0, camera: null as Camera | null, /** The piece under the pointer, and which mark in it. */ asked: "", askedAt: -1, /** The pointer is on the banker. */ banker: false };
/** What the banker is asked to do, by the page. He takes it from here. */
export const ASKED: { deed: Deed; piece?: string }[] = [];
