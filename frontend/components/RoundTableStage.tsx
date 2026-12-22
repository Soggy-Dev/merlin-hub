"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";
import { useAgents } from "./agents";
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

// The whole page background. Read-only: selecting a gem or character only changes which entry is shown.
export default function RoundTableStage({
  items,
  activeId,
  onSelect,
}: {
  items: HudItem[];
  activeId: string | null;
  onSelect: (id: string) => void;
}) {
  const agents = useAgents();
  const [webgl, setWebgl] = useState<boolean | null>(null);
  useEffect(() => setWebgl(hasWebGL()), []);

  return (
    <div className="fixed inset-0 z-0" aria-label="Round Table, one seat per source agent">
      {webgl === false ? (
        <div className="flex h-full items-center justify-center p-24">
          <div className="w-full max-w-3xl">
            <RoundTableHud agents={agents ?? []} items={items} activeId={activeId} onSelect={onSelect} />
          </div>
        </div>
      ) : (
        webgl && agents && <Scene agents={agents} items={items} activeId={activeId} onSelect={onSelect} />
      )}
      <div className="pointer-events-none absolute inset-x-0 bottom-3 flex flex-col items-center gap-1.5 text-[10px] tracking-widest text-stone-400">
        <div className="flex gap-5">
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
        <p className="normal-case tracking-normal text-stone-500">Drag to turn the hall, scroll to zoom, click a character or gem to open it. Read-only: nothing here triggers an audit.</p>
      </div>
    </div>
  );
}
