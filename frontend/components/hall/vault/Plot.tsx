"use client";

import { useCallback, useRef, useState } from "react";
import css from "./vault.module.css";

/** Measures the chart from when it is there until it goes. With too few days there is only a sentence and no chart, and the chart can come later, when more days are known. */
const useWidth = () => { const [w, setW] = useState(0), eye = useRef<ResizeObserver | null>(null), box = useCallback((e: HTMLDivElement | null) => { eye.current?.disconnect(); eye.current = null; if (e) { eye.current = new ResizeObserver(([r]) => setW(Math.round(r.contentRect.width))); eye.current.observe(e); } }, []); return [box, w] as const; };
/** Round steps that cover from lo to hi. */
export function ticks(lo: number, hi: number, n = 4) { const raw = (hi - lo || Math.abs(hi) || 1) / n, p = 10 ** Math.floor(Math.log10(raw)), m = raw / p, s = (m <= 1 ? 1 : m <= 2 ? 2 : m <= 2.5 ? 2.5 : m <= 5 ? 5 : 10) * p, out: number[] = []; for (let v = Math.floor(lo / s) * s; v < hi + s * 0.999; v += s) out.push(Math.abs(v) < s * 1e-6 ? 0 : v); return out; }

export interface Line { name: string; color: string; y: (number | null)[]; dash?: boolean; thin?: boolean }
/** One axis, thin lines, and a hairline that reads every series at the day under the pointer (or the arrow keys). A gap in the data is a gap in the line. */
export function Lines({ x, lines, show, axis, name, breaks = [], height = 210, label }: { x: string[]; lines: Line[]; breaks?: number[]; show: (v: number) => string; axis?: (v: number) => string; name: (x: string) => string; height?: number; label: string }) {
  const [box, w] = useWidth(), [at, setAt] = useState<number | null>(null);
  const all = lines.flatMap((l) => l.y.filter((v): v is number => v != null)), n = x.length;
  if (all.length < 2) return <p className={css.quiet}>Not enough days yet for a line.</p>;
  const t = ticks(Math.min(...all), Math.max(...all)), lo = t[0], hi = t[t.length - 1], say = axis ?? show, left = Math.max(...t.map((v) => say(v).length)) * 8.6 + 14, right = w - 12, top = 10, foot = height - 28;
  const X = (i: number) => left + (n > 1 ? (i / (n - 1)) * (right - left) : 0), Y = (v: number) => foot - ((v - lo) / (hi - lo || 1)) * (foot - top);
  const path = (y: Line["y"]) => { let d = "", on = false; y.forEach((v, i) => { if (v == null) { on = false; return; } d += `${on && !breaks.includes(i) ? "L" : "M"}${X(i).toFixed(1)} ${Y(v).toFixed(1)}`; on = true; }); return d; };
  const marks = [...new Set([0, 1, 2, 3, 4].map((k) => Math.round((k * (n - 1)) / 4)))], here = at == null ? null : Math.min(at, n - 1);
  const find = (e: React.PointerEvent) => { const r = e.currentTarget.getBoundingClientRect(); setAt(Math.max(0, Math.min(n - 1, Math.round(((e.clientX - r.left - left) / (right - left)) * (n - 1))))); };
  return (
    <div ref={box} className={css.plot}>
      {lines.length > 1 && <p className={css.legend}>{lines.map((l) => <span key={l.name}><i style={{ borderTopColor: l.color, borderTopStyle: l.dash ? "dashed" : "solid" }} />{l.name}</span>)}</p>}
      {w > 0 && <svg width={w} height={height} role="img" aria-label={label} tabIndex={0} onPointerMove={find} onPointerLeave={() => setAt(null)} onBlur={() => setAt(null)}
        onKeyDown={(e) => { const by = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0; if (by) { e.preventDefault(); e.stopPropagation(); setAt((a) => Math.max(0, Math.min(n - 1, (a ?? (by > 0 ? -1 : n)) + by))); } }}>
        {t.map((v) => <g key={v}><path d={`M${left} ${Y(v)}H${right}`} className={css.grid} /><text x={left - 8} y={Y(v) + 5} textAnchor="end">{say(v)}</text></g>)}
        {marks.map((i) => <text key={i} x={X(i)} y={height - 6} textAnchor={i === 0 ? "start" : i === n - 1 ? "end" : "middle"}>{name(x[i])}</text>)}
        {lines.map((l) => <path key={l.name} d={path(l.y)} fill="none" stroke={l.color} strokeWidth={l.thin ? 1.5 : 2} strokeDasharray={l.dash ? "5 4" : undefined} strokeLinejoin="round" strokeLinecap="round" />)}
        {here != null && <><path d={`M${X(here)} ${top}V${foot}`} className={css.hair} />{lines.map((l) => l.y[here] != null && <circle key={l.name} cx={X(here)} cy={Y(l.y[here]!)} r="4.5" fill={l.color} stroke="#1d2320" strokeWidth="2" />)}</>}
      </svg>}
      {here != null && <div className={css.tip} style={X(here) > w / 2 ? { right: w - X(here) + 12 } : { left: X(here) + 12 }}><span>{name(x[here])}</span>{lines.map((l) => <p key={l.name}><i style={{ borderTopColor: l.color }} /><b>{l.y[here] == null ? "not available" : show(l.y[here]!)}</b>{lines.length > 1 && l.name}</p>)}</div>}
    </div>
  );
}

/** Two bars a month, from one baseline. */
export function Pairs({ x, sets, show, axis, name, label, height = 210 }: { x: string[]; sets: { name: string; color: string; y: number[] }[]; show: (v: number) => string; axis: (v: number) => string; name: (x: string) => string; label: string; height?: number }) {
  const [box, w] = useWidth(), [at, setAt] = useState<number | null>(null), t = ticks(0, Math.max(1, ...sets.flatMap((s) => s.y))), hi = t[t.length - 1], left = Math.max(...t.map((v) => axis(v).length)) * 8.6 + 14, right = w - 4, foot = height - 28, top = 10, wide = (right - left) / x.length, bar = Math.min(22, (wide * 0.72) / sets.length);
  return (
    <div ref={box} className={css.plot}>
      <p className={css.legend}>{sets.map((s) => <span key={s.name}><i data-box style={{ background: s.color }} />{s.name}</span>)}</p>
      {w > 0 && <svg width={w} height={height} role="group" aria-label={label}>
        {t.map((v) => { const y = foot - (v / hi) * (foot - top); return <g key={v}><path d={`M${left} ${y}H${right}`} className={css.grid} /><text x={left - 8} y={y + 5} textAnchor="end">{axis(v)}</text></g>; })}
        {x.map((m, i) => { const mid = left + wide * (i + 0.5); return (
          <g key={m} tabIndex={0} role="img" aria-label={`${name(m)}: ${sets.map((s) => `${s.name} ${show(s.y[i])}`).join(", ")}`} onPointerEnter={() => setAt(i)} onPointerLeave={() => setAt(null)} onFocus={() => setAt(i)} onBlur={() => setAt(null)} opacity={at == null || at === i ? 1 : 0.6}>
            <rect x={mid - wide / 2} y={top} width={wide} height={height - top} fill="transparent" />
            {sets.map((s, k) => { const h = Math.max(0, (s.y[i] / hi) * (foot - top)), r = Math.min(4, h), bx = mid + (k - sets.length / 2) * (bar + 2) + 1; return h > 0 && <path key={s.name} fill={s.color} d={`M${bx} ${foot}V${foot - h + r}q0 ${-r} ${r} ${-r}h${bar - 2 * r}q${r} 0 ${r} ${r}V${foot}z`} />; })}
            <text x={mid} y={height - 6} textAnchor="middle">{name(m)}</text>
          </g>); })}
      </svg>}
      {at != null && <div className={css.tip} style={at > x.length / 2 ? { right: w - (left + wide * at) + 8 } : { left: left + wide * (at + 1) + 8 }}><span>{name(x[at])}</span>{sets.map((s) => <p key={s.name}><i style={{ borderTopColor: s.color }} /><b>{show(s.y[at])}</b>{s.name}</p>)}</div>}
    </div>
  );
}
