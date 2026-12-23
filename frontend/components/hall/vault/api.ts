import { createContext, useContext } from "react";

/** Everything private comes from the briefing program on this computer, which answers no page but this one. Nothing of it is stored in the browser. */
export const HERE = process.env.NEXT_PUBLIC_BRIEFING_URL || "http://127.0.0.1:8787";

export interface Account { id: string; name: string; bank: string; mask: string; type: string; subtype: string; current: number | null; available: number | null; most: number | null; currency: string; at: number; live: number; gone: number; called?: string; debt: { due?: string | null; least?: number | null; statement?: number | null; overdue?: boolean } | null }
export interface Connection { id: string; bank: string; made: number; repair: boolean; wrong: string; history: boolean; ok: number | null; accounts: { name: string; mask: string; type: string; subtype: string; at: number; live: number; gone: number; called?: string }[] }
export interface Move { id: string; day: string; name: string; said: string; amount: number; currency: string; pending: boolean; kind: string; category: string; where: string; fixed: boolean; marked?: string; why?: string }
/** Deposits marked as income by a fixed rule, and those only the owner can explain. */
export interface Marks { marked: Move[]; unclear: Move[] }
export interface Repeat { id?: string; name: string; every: string; amount: number; last: string; next: string; bill: string | boolean; monthly: number; rose: number; before?: number | null; category: string; times?: number; state?: string; yours?: boolean; ended?: boolean }
export interface Money {
  env: "sandbox" | "production"; today: string; first: string | null; ready: boolean; reading: boolean;
  worth: { have: number; owe: number; net: number; left_out: string[]; retirement?: { name: string; amount: number | null } | null };
  reach?: { id: string; name: string; subtype: string; what: string; count: number; first: string | null; last: string | null; empty: boolean; balances: string | null; lacks?: string }[]; by_day: { day: string; net: number; known: number; read: number }[];
  months: { month: string; money_in: number; net_spent: number; kept: number; partial: boolean }[]; accounts: Account[]; connections: Connection[];
  bills: { name: string; day: string; amount: number | null; statement?: number; overdue: boolean; sure: boolean }[];
  subscriptions: Repeat[]; standing?: Repeat[]; standing_monthly?: number; dismissed?: Repeat[]; history?: number;
  subscriptions_monthly: number; missing: string[]; unclear?: number; choices: { id: string; name: string }[];
}
export interface Report {
  kind: "day" | "week" | "month"; start: string; end: string; over: boolean; days: number; money_in: number; income: number; other_in: number; net_spent: number; spent: number; refunds: number; fees: number; kept: number; moved: number; moved_in: number; card: number; cash: number; loan: number; pending: number; covers: boolean; words: string;
  categories: { id: string; name: string; amount: number; before: number | null }[]; merchants: { name: string; amount: number }[]; foreign: { name: string; amount: number; currency: string }[];
  before: { money_in: number; net_spent: number; kept: number; fees: number } | null; moves: Move[]; unusual: Move[]; fees_list: Move[]; worth: { from: number; to: number; change: number; accounts: number; of: number } | null;
}
export interface Proof { at: number; passed: boolean; rows: { what: string; ok: boolean; detail: string }[] }
export interface Settings { keys: { id: string; name: string; set: boolean }[]; mode: "sandbox" | "production"; money_at: string; used: number; limit: number; ready: boolean; connections: Connection[]; reading: boolean; proof: Proof | null }

export class Down extends Error {}
async function send<T>(path: string, init: RequestInit, wait: number): Promise<T> {
  let r: Response;
  try { r = await fetch(`${HERE}/private/${path}`, { ...init, cache: "no-store", signal: AbortSignal.timeout(wait) }); } catch { throw new Down("The briefing program isn’t answering. Start M.E.R.L.I.N from its desktop icon."); }
  const a = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(r.status === 403 ? "The briefing refused this page. Money can only be read in the hall on this computer." : a.error || "That went wrong. Try again.");
  return a as T;
}
export const get = <T,>(path: string) => send<T>(path, {}, 20_000);
export const post = <T = { said?: string }>(path: string, body: unknown) => send<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }, 150_000);

/** What stands where a value is missing. Never a zero: that would be a figure. */
export const GONE = "not available";

/** Whether figures are covered, for a screenshot. Everything that prints money asks here. */
export const Covered = createContext(false);
const whole = new Map<string, Intl.NumberFormat>();
export function money(cents: number | null | undefined, covered: boolean, how: { currency?: string; round?: boolean; sign?: boolean } = {}) {
  if (cents == null || !Number.isFinite(cents)) return GONE;
  if (covered) return "•••••";
  const key = `${how.currency ?? "USD"}${how.round ? 0 : 2}`;
  let f = whole.get(key);
  if (!f) try { f = new Intl.NumberFormat("en-US", { style: "currency", currency: how.currency || "USD", minimumFractionDigits: how.round ? 0 : 2, maximumFractionDigits: how.round ? 0 : 2 }); whole.set(key, f); } catch { return `${(cents / 100).toFixed(2)} ${how.currency}`; }
  return (cents < 0 ? "−" : how.sign && cents > 0 ? "+" : "") + f.format(Math.abs(cents) / 100);
}
export const useMoney = () => { const c = useContext(Covered); return (cents: number | null | undefined, how?: Parameters<typeof money>[2]) => money(cents, c, how); };

/** The same for a sentence that has amounts in it. */
export const veil = (text: string, covered: boolean) => (covered ? text.replace(/[−-]?\$\s?[\d,]+(\.\d+)?/g, "•••••") : text);

const at = (day: string) => new Date(`${day}T12:00:00`), real = (day: string | null | undefined): day is string => !!day && !Number.isNaN(at(day).getTime());
export const dayName = (day: string | null | undefined, long = false) => !real(day) ? "date not available" : at(day).toLocaleDateString("en-US", long ? { weekday: "long", month: "long", day: "numeric" } : { month: "short", day: "numeric" });
export const monthName = (m: string, long = false) => !real(`${m}-01`) ? "date not available" : at(`${m}-01`).toLocaleDateString("en-US", long ? { month: "long", year: "numeric" } : { month: "short" });
export const when = (s: number | null | undefined) => { if (!s) return "never"; const d = new Date(s * 1000), same = d.toDateString() === new Date().toDateString(); return same ? `today, ${d.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })}` : d.toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }); };
export const step = (kind: Report["kind"], day: string, by: number) => { const d = at(day); if (kind === "month") d.setMonth(d.getMonth() + by, 1); else d.setDate(d.getDate() + by * (kind === "week" ? 7 : 1)); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };

export interface Holding { symbol: string; name: string; kind: string; account: string; shares: string | null; cost: number | null; average: number | null; price: number | null; price_at: number | null; price_day: string | null; live: boolean; value: number | null; today: number | null; today_percent: number | null; gain: number | null; gain_percent: number | null; currency: string; share: number | null }
export interface Rules { move: number; highs: boolean; earnings: number; weight: number }
export interface Stocks {
  part?: string; parts?: { id: string; name: string }[];
  env: Money["env"]; reading: boolean; open: boolean; rows: Holding[]; total: number | null; cost: number | null; gain: number | null; gain_unknown: number; today: number | null; today_percent: number | null; today_known: number; notes: string[]; missing: string[]; rules: Rules;
  checks: { account: string; broker: number | null; holdings: number | null; gap: number | null; fits: boolean; at: number }[]; watch: { symbol: string; price: number | null; at: number | null; today_percent: number | null }[];
  alerts: { symbol: string; kind: string; text: string }[]; news: { url: string; title: string; source: string; at: number; symbols: string }[]; earnings: { symbol: string; day: string; hour: string }[];
  realized: { sold: { day: string; symbol: string; name: string; shares: string; got: number; cost: number | null; gain: number | null }[]; gain: number | null; unknown: number };
  dividends: { rows: { day: string; amount: number; name: string; symbol: string | null }[]; total: number; year: number }; trades_from: string;
  trades: { id: string; day: string; symbol: string; name: string; type: string; subtype: string; shares: string | null; price: string | null; amount: number | null; fees: number | null }[];
}
export interface Trend { symbol: string; span: string; days: string[]; missing?: string; price: number[]; a50: (number | null)[]; a200: (number | null)[]; index: (number | null)[] | null; change: number; index_change: number | null; from: string; full: boolean; high: number; low: number; year: boolean; swing: number | null; deepest: number; below: number; last50: number | null; last200: number | null }
export interface Performance { span: string; days: string[]; missing?: string; line: number[]; index: (number | null)[] | null; value: (number | null)[]; change: number; index_change: number | null; swing: number | null; deepest: number; below: number; from: string; left_out: string[]; broken: string }
export const percent = (v: number | null | undefined, sign = true) => (v == null || !Number.isFinite(v) ? GONE : `${v < 0 ? "−" : sign && v > 0 ? "+" : ""}${Math.abs(v).toFixed(Math.abs(v) < 100 ? 1 : 0)}%`);
export const price = (v: number | null | undefined) => (v == null || !Number.isFinite(v) ? GONE : `$${v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: v < 1 ? 4 : 2 })}`);
