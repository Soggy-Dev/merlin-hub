"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import RoundTableHud, { HudItem } from "./RoundTableHud";

// Loaded on the client only; three.js never runs during server rendering.
const Scene = dynamic(() => import("./scene/RoundTableScene"), { ssr: false });

function hasWebGL(): boolean {
  try {
    const c = document.createElement("canvas");
    return !!(c.getContext("webgl2") || c.getContext("webgl"));
  } catch {
    return false;
  }
}

// Framed 3D Round Table. Read-only: selecting a gem only changes which entry is shown below.
export default function RoundTableStage({
  items,
  activeId,
  onSelect,
}: {
  items: HudItem[];
  activeId: string | null;
  onSelect: (id: string) => void;
}) {
  const [webgl, setWebgl] = useState<boolean | null>(null);
  useEffect(() => setWebgl(hasWebGL()), []);

  if (webgl === false) return <RoundTableHud items={items} activeId={activeId} onSelect={onSelect} />;

  return (
    <div className="relic-panel relative h-[560px] overflow-hidden" aria-label="Round Table, one seat per source agent">
      {webgl && <Scene items={items} activeId={activeId} onSelect={onSelect} />}
      <div className="pointer-events-none absolute inset-x-0 top-0 flex items-start justify-between p-5">
        <div>
          <p className="font-display text-[11px] tracking-[0.4em] text-[#b98a4e]">THE ROUND TABLE</p>
          <p className="mt-1 text-[11px] text-stone-400">Drag to turn the hall. Gems are submissions; click one to open it.</p>
        </div>
        <p className="text-[11px] text-stone-500">Read-only view: nothing here triggers an audit</p>
      </div>
      <div className="pointer-events-none absolute inset-x-0 bottom-0 flex justify-center gap-5 p-4 text-[10px] tracking-widest text-stone-400">
        {[
          ["#10b981", "VERIFIED"],
          ["#f43f5e", "DISCREPANCY"],
          ["#38bdf8", "DEFERRED"],
          ["#64748b", "SKIPPED"],
          ["#f59e0b", "UNVERIFIED"],
        ].map(([c, l]) => (
          <span key={l} className="flex items-center gap-1.5">
            <i className="inline-block h-2 w-2 rotate-45" style={{ background: c }} />
            {l}
          </span>
        ))}
      </div>
    </div>
  );
}
