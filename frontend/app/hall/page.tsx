"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useRef, useState } from "react";
import { MathUtils } from "three";
import { useAgents } from "@/components/agents";
import type { Agent } from "@/components/hall/HallCharacters";
import GodsEye from "@/components/hall/GodsEye";
import Results from "@/components/hall/Results";
import { useNodes, type Layer, type OrbNode } from "@/components/hall/useNodes";
import type { Gate } from "@/components/hall/Portal";
import { useLive } from "@/components/hall/live";
import { useSound } from "@/components/hall/sound";
import styles from "./hall.module.css";

const HallScene = dynamic(() => import("@/components/hall/HallScene"), { ssr: false });

export default function HallPage() {
  const [hover, setHover] = useState(false);
  const [layer, setLayer] = useState<Layer>("hall");
  const [gate, setGate] = useState<Gate>("shut");
  const [hotNode, setHotNode] = useState<string | null>(null);
  const focus = layer !== "hall";
  const { nodes, failed, reload } = useNodes(layer);
  const [reading, setReading] = useState<string | null>(null);
  const shut = useCallback(() => setReading(null), []);
  const buttons = useRef(new Map<string, HTMLElement>());
  const nodeButton = useCallback((id: string) => buttons.current.get(id), []);
  const go = useCallback((to: Layer) => { setHotNode(null); setLayer(to); }, []);
  const back = useCallback(() => {
    setGate((g) => (g === "open" || g === "opening" ? "closing" : g));
    if (gate === "shut") go(layer === "AEROSPACE" || layer === "APPAREL" ? "divisions" : "hall");
  }, [gate, layer, go]);
  const pick = (n: OrbNode) => {
    if (n.kind === "division") go(n.id as Layer);
    else if (n.kind === "eye") { setHotNode(null); setGate("opening"); }
    else { setHotNode(null); setReading(n.id); }
  };
  const agents = useAgents();
  const [agent, setAgent] = useState<Agent | null>(null);
  const [ready, setReady] = useState(false);
  const [still, setStill] = useState(false);
  const root = useRef<HTMLElement>(null);
  const turn = useRef({ yaw: 0, pitch: 0 });

  useEffect(() => {
    const q = window.matchMedia("(prefers-reduced-motion: reduce)");
    const sync = () => setStill(q.matches);
    sync();
    q.addEventListener("change", sync);
    return () => q.removeEventListener("change", sync);
  }, []);

  useEffect(() => {
    const key = (e: KeyboardEvent) => e.key === "Escape" && !reading && back(); // an open sheet closes itself first
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [back, reading]);

  useEffect(() => {
    const hot = hover || !!agent;
    if (hot) document.body.dataset.sceneHot = "1";
    else delete document.body.dataset.sceneHot;
    document.body.classList.toggle("cursor-hot", hot);
  }, [hover, agent]);

  const onAgent = useCallback((id: Agent, over: boolean) => setAgent((now) => (over ? id : now === id ? null : now)), []);
  const { off, toggle } = useSound();
  const { live, status, news } = useLive(ready, agents);
  useEffect(() => { if (news && focus) void reload(); }, [news]); // eslint-disable-line react-hooks/exhaustive-deps
  const onThrough = useCallback(() => setGate("open"), []), onBack = useCallback(() => setGate("shut"), []);
  const came = useRef(false);
  useEffect(() => { // back on the node we left through
    if (gate === "shut" && came.current) buttons.current.get("eye")?.focus({ preventScroll: true });
    came.current = gate !== "shut";
  }, [gate]);
  const onReady = useCallback(() => setReady(true), []);
  const onPick = useCallback(() => { if (layer === "hall") go("divisions"); }, [layer, go]);
  const onAway = useCallback(() => { if (gate === "shut") back(); }, [gate, back]);
  const turnBy = (e: React.KeyboardEvent) => {
    const step = MathUtils.degToRad(10), max = MathUtils.degToRad(40);
    const dir = e.key === "ArrowLeft" ? -1 : e.key === "ArrowRight" ? 1 : 0;
    if (!dir) return;
    e.preventDefault();
    turn.current.yaw = MathUtils.clamp(turn.current.yaw + dir * step, -max, max);
  };

  return (
    <main ref={root} className={styles.hall} data-ready={ready && !!agents} data-gate={gate} data-reading={!!reading}>
      <GodsEye gate={gate} onLeave={back} />
      <HallScene hover={hover} focus={focus} turn={turn} still={still} live={live} agents={agents} agent={agent} onAgent={onAgent} onHover={setHover} onPick={onPick} onAway={onAway} nodes={nodes} hotNode={hotNode} nodeButton={nodeButton} gate={gate} onThrough={onThrough} onBack={onBack} onReady={onReady} labels={root} />
      <h1 className={styles.title}>Merlin</h1>
      <span className={styles.agentName} data-shown={!!agent}>{agents?.find((c) => c.id === agent)?.name}</span>
      <button
        type="button"
        className={styles.orbName}
        data-shown={hover && !focus}
        aria-pressed={focus}
        aria-describedby="orb-keys"
        onFocus={(e) => e.currentTarget.matches(":focus-visible") && setHover(true)}
        onBlur={() => setHover(false)}
        onKeyDown={turnBy}
        onClick={() => go(focus ? "hall" : "divisions")}
      >
        Merlin: all audit entries
      </button>
      <span id="orb-keys" hidden>Left and right arrow keys turn the orb.</span>
      <nav aria-label={layer === "divisions" ? "Inside the orb" : "Entries"} className={styles.nodes} data-shown={gate === "shut" && !reading} inert={gate !== "shut"}>
        {nodes.map((n) => (
          <button
            key={n.id}
            ref={(el) => { if (el) buttons.current.set(n.id, el); else buttons.current.delete(n.id); }}
            type="button"
            className={styles.node}
            data-kind={n.kind}
            data-hot={hotNode === n.id}
            data-no-snap
            onPointerEnter={() => setHotNode(n.id)}
            onPointerLeave={() => setHotNode((h) => (h === n.id ? null : h))}
            onFocus={() => setHotNode(n.id)}
            onBlur={() => setHotNode((h) => (h === n.id ? null : h))}
            onClick={() => pick(n)}
          >
            <span className={styles.nodeName}>{n.label}<small>{n.note}</small></span>
          </button>
        ))}
      </nav>
      {failed && focus && gate === "shut" && <p className={styles.status} data-shown role="alert">Can’t reach the MERLIN hub, so its entries aren’t shown</p>}
      <p className={styles.status} role="status" data-shown={!!status && !(failed && focus)}>{status}</p>
      <button type="button" className={styles.sound} aria-label={off ? "Turn sound on" : "Mute sound"} title={off ? "Turn sound on" : "Mute sound"} data-off={off} data-away={gate !== "shut" || !!reading} onClick={toggle}>
        <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="M4 9.5v5h3.4L12 18.6V5.4L7.4 9.5z" />
          {off ? <path d="M16 9.6l4.8 4.8M20.8 9.6L16 14.4" /> : <path d="M15.4 9.2a4 4 0 0 1 0 5.6M18 6.8a7.4 7.4 0 0 1 0 10.4" />}
        </svg>
      </button>
      {reading && <Results key={reading} id={reading} still={still} news={news} onClose={shut} onChanged={reload} />}
    </main>
  );
}
