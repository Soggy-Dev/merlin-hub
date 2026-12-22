"use client";

import { Fragment, useMemo, useState } from "react";
import type { AgentInfo, Look } from "./agents";
import { statusStyle } from "./status";

// Purely presentational: it renders the submissions it is given and reports clicks.
// It never fetches, never opens sockets and never calls an audit endpoint, so mounting or
// re-rendering it cannot trigger an LLM call. Selecting a node only changes which entry is shown.

export interface HudItem {
  id: string;
  source_agent: string;
  title: string;
  audit_status: string;
  is_test: boolean;
}

const RADIUS = 230; // table radius in px, before the tilt flattens it
const NODES_PER_SEAT = 4;
const TILT_DEG = 62;

export interface HudSeat { id: string; name: string; color: string; look?: Look }

/** One seat per member of the council, and the viewer's own, which also collects entries from everywhere else. */
export const seatsOf = (agents: AgentInfo[]): HudSeat[] => {
  const seats: HudSeat[] = agents.filter((a) => a.model !== "none" && a.place !== "table");
  return [...seats, agents.find((a) => a.id === "USER") ?? { id: "USER", name: "You", color: "#d9a441" }];
};
export const seatFor = (seats: HudSeat[], agent: string) => (seats.some((s) => s.id === agent) ? agent : "USER");

// Every ancestor up to .hud-tilt must keep preserve-3d (no plain wrapper divs), or the counter-tilt is lost.
// Positions an element on the rotating table and keeps it facing the viewer.
function Upright({
  theta,
  radius,
  children,
}: {
  theta: number;
  radius: number;
  children: React.ReactNode;
}) {
  return (
    <div className="hud-seat" style={{ transform: `rotate(${theta}deg) translateY(${-radius}px)` }}>
      <div className="hud-l1" style={{ transform: `rotate(${-theta}deg)` }}>
        <div className="hud-l2">
          <div className="hud-l3" style={{ transform: `rotateX(${-TILT_DEG}deg) translate(-50%, -50%)` }}>
            {children}
          </div>
        </div>
      </div>
    </div>
  );
}

export default function RoundTableHud({
  agents,
  items,
  activeId,
  onSelect,
}: {
  agents: AgentInfo[];
  items: HudItem[];
  activeId: string | null;
  onSelect: (id: string) => void;
}) {
  const [paused, setPaused] = useState(false);

  const seats = useMemo(() => {
    const all = seatsOf(agents);
    return all.map(({ id, name }, index) => {
      const mine = items.filter((i) => seatFor(all, i.source_agent) === id);
      return { name, theta: (360 / all.length) * index, total: mine.length, shown: mine.slice(0, NODES_PER_SEAT) };
    });
  }, [items, agents]);

  return (
    <div className="relative rounded-2xl border border-slate-800 bg-[#0c1424] overflow-hidden">
      <div className="flex items-center justify-between px-4 pt-3 text-[11px] uppercase tracking-wider text-slate-400">
        <span>Round Table HUD</span>
        <div className="flex items-center gap-3 normal-case tracking-normal">
          <span className="text-slate-500">Read-only view: nothing here triggers an audit</span>
          <button
            type="button"
            onClick={() => setPaused((p) => !p)}
            className="px-2 py-0.5 rounded border border-slate-700 hover:bg-slate-800 text-slate-300"
          >
            {paused ? "Spin" : "Pause"}
          </button>
        </div>
      </div>

      <div className={`hud-scene ${paused ? "hud-paused" : ""}`} aria-label="Round Table, one seat per source agent">
        <div className="hud-tilt" style={{ transform: `rotateX(${TILT_DEG}deg)` }}>
          <div className="hud-disc">
            <div className="hud-table" style={{ width: RADIUS * 2, height: RADIUS * 2, margin: -RADIUS }} />
            {seats.map((seat) => (
              <Fragment key={seat.name}>
                <Upright theta={seat.theta} radius={RADIUS + 22}>
                  <span className="hud-seat-label">
                    {seat.name} <b>{seat.total}</b>
                  </span>
                </Upright>
                {seat.shown.map((item, i) => {
                  const style = statusStyle(item.audit_status);
                  const selected = item.id === activeId;
                  return (
                    <Upright key={item.id} theta={seat.theta} radius={RADIUS * (0.78 - i * 0.17)}>
                      <button
                        type="button"
                        onClick={() => onSelect(item.id)}
                        aria-label={`${item.title} (${style.label}${item.is_test ? ", test" : ""})`}
                        title={`${item.title}\n${style.label}${item.is_test ? " • TEST" : ""}`}
                        className={`hud-node ${selected ? "hud-node-active" : ""} ${item.is_test ? "hud-node-test" : ""}`}
                        style={{ background: style.dot }}
                      />
                    </Upright>
                  );
                })}
              </Fragment>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
