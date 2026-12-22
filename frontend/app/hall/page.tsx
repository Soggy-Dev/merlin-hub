"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useRef, useState } from "react";
import { MathUtils } from "three";
import { useAgents } from "@/components/agents";
import type { Agent } from "@/components/hall/HallCharacters";
import GodsEye from "@/components/hall/GodsEye";
import Results, { Rehearsal } from "@/components/hall/Results";
import { useNodes, type Layer, type OrbNode } from "@/components/hall/useNodes";
import type { Gate } from "@/components/hall/Portal";
import { useLive } from "@/components/hall/live";
import { useSound } from "@/components/hall/sound";
import { BOARDS } from "@/components/hall/Boards";
import { useDrone } from "@/components/hall/Drone";
import { verdictOf } from "@/components/hall/entry";
import type { Act, Door } from "@/components/hall/Opening";
import { useRecords } from "@/components/hall/records";
import { allReady, progress, TAGS } from "@/components/hall/stage";
import { now } from "@/components/hall/live";
import styles from "./hall.module.css";

const HallScene = dynamic(() => import("@/components/hall/HallScene"), { ssr: false });
const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const tag = (id: string) => (el: HTMLElement | null) => { if (el) TAGS.set(id, el); else TAGS.delete(id); };

/** Follows the hub and the desktop launcher until the opening is over. */
function useBoot(act: Act, door: React.RefObject<Door>) {
  const [boot, setBoot] = useState<{ step: string; error: string; loaded: boolean; alone: boolean }>({ step: "", error: "", loaded: false, alone: false });
  useEffect(() => {
    if (act === "open") return;
    let gone = false, timer: ReturnType<typeof setTimeout>, launcher: { step?: string; error?: string | null } = {}, asked = 0;
    const since = performance.now();
    const look = async () => {
      if (asked++ % 3 === 0) {
        if (!door.current.hub) try { door.current.hub = (await fetch(`${API_URL}/api/health`, { cache: "no-store", signal: AbortSignal.timeout(2500) })).ok; } catch { /* not up yet */ }
        if (!door.current.hub) try { launcher = await (await fetch("/hall/boot", { cache: "no-store" })).json(); } catch { /* started another way */ }
      }
      if (gone) return;
      const { hub } = door.current, part = Math.floor(progress() * 100), loaded = hub && allReady();
      setBoot((was) => { const next = { step: loaded ? "" : part < 100 ? `Lighting the hall, ${part}%` : launcher.step || "Waiting for the hub", error: hub ? "" : launcher.error ?? "", loaded, alone: !hub && !launcher.step && performance.now() - since > 15_000 }; return JSON.stringify(was) === JSON.stringify(next) ? was : next; });
      timer = setTimeout(look, 320);
    };
    void look();
    return () => { gone = true; clearTimeout(timer); };
  }, [act, door]);
  return boot;
}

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
    if (gate === "shut") go(layer === "hall" || layer === "topics" ? "hall" : "topics");
  }, [gate, layer, go]);
  const pick = (n: OrbNode) => {
    if (n.kind === "topic") go(n.id as Layer);
    else if (n.kind === "eye") { setHotNode(null); setGate("opening"); }
    else { setHotNode(null); setReading(n.id); }
  };
  const agents = useAgents();
  const [agent, setAgent] = useState<Agent | null>(null);
  const [act, setAct] = useState<Act>("dark"), ready = act === "open", door = useRef<Door>({ hub: false, skip: false, again: false }), beyond = useRef(false);
  const boot = useBoot(act, door), drone = useDrone();
  const [card, setCard] = useState<Agent | null>(null), [closeUp, setCloseUp] = useState<string | null>(null);
  const [still, setStill] = useState(false);
  const [prepared, setPrepared] = useState(false); // the page's own elements are drawn once (see Rehearsal) before anything moves
  useEffect(() => { let n = 0, raf = requestAnimationFrame(function next() { if (++n < 5) raf = requestAnimationFrame(next); else setPrepared(true); }); return () => cancelAnimationFrame(raf); }, []);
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
    try { door.current.again = localStorage.getItem("merlin-opened") === "1"; } catch { /* storage is blocked: the long one again */ }
    if (new URLSearchParams(location.search).has("opening")) door.current.again = false; // ?opening shows the long one
  }, []);
  useEffect(() => {
    if (ready) { try { localStorage.setItem("merlin-opened", "1"); } catch { /* fine */ } return; }
    const skip = (e: Event) => { if (door.current.hub && allReady() && !(e.target as HTMLElement).closest?.("button")) door.current.skip = true; };
    window.addEventListener("keydown", skip); window.addEventListener("pointerdown", skip);
    return () => { window.removeEventListener("keydown", skip); window.removeEventListener("pointerdown", skip); };
  }, [ready]);

  useEffect(() => {
    const key = (e: KeyboardEvent) => e.key === "Escape" && !reading && (card || closeUp ? (setCard(null), setCloseUp(null)) : back()); // an open board closes itself first
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [back, reading, card, closeUp]);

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
  const [filed, setFiled] = useState(0);
  useEffect(() => { if (!news) return; const t = setTimeout(() => setFiled(news), 8000); return () => clearTimeout(t); }, [news]); // the boards change once the letter has gone into the orb
  const { records, reload: reread } = useRecords(!!agents, filed);
  const changed = useCallback(() => { void reload(); void reread(); }, [reload, reread]);
  const busyWaiting = useCallback((w: boolean) => { live.current.fetching = w; }, [live]);
  const burn = useCallback((way: "away" | "back") => { setTimeout(() => live.current.burns.push(way), 380); }, [live]);
  const onMember = useCallback((id: Agent) => { if (layer !== "hall") return; live.current.poke[id] = now(); setCloseUp(null); setCard((c) => (c === id ? null : id)); }, [layer, live]);
  const onBoard = useCallback((id: string, entry?: string) => {
    if (id === "GEMMA") return onMember(id);
    if (layer !== "hall") return;
    setCard(null);
    if (closeUp === id && entry) setReading(entry); else setCloseUp(closeUp === id ? null : id);
  }, [layer, closeUp, onMember]);
  const onThrough = useCallback(() => setGate("open"), []), onBack = useCallback(() => setGate("shut"), []);
  const came = useRef(false);
  useEffect(() => { // back on the node we left through
    if (gate === "shut" && came.current) buttons.current.get("eye")?.focus({ preventScroll: true });
    came.current = gate !== "shut";
  }, [gate]);
  const onPick = useCallback(() => { if (layer === "hall") { setCard(null); setCloseUp(null); go("topics"); } }, [layer, go]);
  const onAway = useCallback(() => { if (card || closeUp) { setCard(null); setCloseUp(null); } else if (gate === "shut") back(); }, [gate, back, card, closeUp]);
  const turnBy = (e: React.KeyboardEvent) => {
    const step = MathUtils.degToRad(10), max = MathUtils.degToRad(40);
    const dir = e.key === "ArrowLeft" ? -1 : e.key === "ArrowRight" ? 1 : 0;
    if (!dir) return;
    e.preventDefault();
    turn.current.yaw = MathUtils.clamp(turn.current.yaw + dir * step, -max, max);
  };

  const nameOf = (id: string | null) => (id === "GEMMA" ? "Gemma" : id === "DRONE" ? "Your newest aircraft" : BOARDS.find((b) => b.id === id)?.label ?? agents?.find((c) => c.id === id)?.name);
  const spots = [...(agents ?? []).filter((a) => a.model !== "none").map((a) => a.id), "GEMMA", ...(drone ? ["DRONE"] : []), ...BOARDS.map((b) => b.id)];
  const theirs = card ? (records ?? []).filter((e) => e.source_agent === card) : [];

  return (
    <main ref={root} className={styles.hall} data-ready={ready} data-act={act} data-gate={gate} data-reading={!!reading}>
      <GodsEye gate={gate} wanted={hotNode === "eye"} beyond={beyond} onLeave={back} />
      {prepared && <HallScene hover={hover} focus={focus} turn={turn} still={still} live={live} agents={agents} agent={agent} onAgent={onAgent} onHover={setHover} onPick={onPick} onAway={onAway} nodes={nodes} hotNode={hotNode} nodeButton={nodeButton} gate={gate} onThrough={onThrough} onBack={onBack} labels={root} records={records} drone={drone} closeUp={closeUp} door={door} beyond={beyond} onAct={setAct} onMember={onMember} onBoard={onBoard} />}
      <h1 className={styles.title}>Merlin</h1>
      <div ref={tag("name")} className={styles.tag}><span className={styles.agentName} data-shown={!!agent && ready && !card && !closeUp && !focus}>{nameOf(agent)}</span></div>
      {card && !focus && (
        <div ref={tag(`card-${card}`)} className={styles.tag} key={card}>
          <section className={styles.card} aria-label={nameOf(card)}>
            <h2>{nameOf(card)}</h2>
            {card === "GEMMA" ? <p>Reads every new entry on this computer and files it under a topic{records ? `: ${new Set(records.map((e) => e.domain)).size} in use, ${records.length} entries` : ""}. Also keeps the boards up to date.</p>
              : !records ? <p>The hub hasn’t answered yet, so their entries aren’t known.</p>
              : !theirs.length ? <p>No entries yet.</p>
              : <><p>{theirs.length === 1 ? "1 entry" : `${theirs.length} entries`}, {theirs.filter((e) => verdictOf(e.audit_status).audited).length} audited. The latest:</p><button type="button" onClick={() => { setReading(theirs[0].id); setCard(null); }}>{theirs[0].title}</button></>}
          </section>
        </div>
      )}
      {drone && drone.parts.map((p) => <div key={p.name} ref={tag(`part-${p.name}`)} className={styles.tag}><span className={styles.part} data-shown={closeUp === "DRONE"}>{p.name}</span></div>)}
      {drone && <p className={styles.plate} data-shown={closeUp === "DRONE"}>{drone.file.replace(/\.(step|stp)$/i, "").replace(/_/g, " ")}<small>{drone.size_mm.map((n) => n.toLocaleString("en-US")).join(" × ")} mm, saved {new Date(drone.saved * 1000).toLocaleDateString(undefined, { dateStyle: "long" })}</small></p>}
      {act !== "open" && act !== "title" && (
        <>
          <Rehearsal />
          <div className={styles.nodesRehearsal} aria-hidden inert>
            {(["topic", "eye", "entry"] as const).map((k) => <span key={k} className={styles.node} data-kind={k} data-hot><span className={styles.nodeName}>Example<small>1 entry</small></span></span>)}
            <span className={styles.orbName} data-shown>Example</span><span className={styles.agentName} data-shown>Example</span><span className={styles.part} data-shown>Example</span>
            <p className={styles.status} data-shown>Example</p><section className={styles.card}><h2>Example</h2><p>Example</p><button type="button">Example</button></section>
          </div>
        </>
      )}
      {!ready && (
        <div className={styles.opening} data-act={act} style={{ "--pace": door.current.skip ? 7 : door.current.again ? 1.9 : 1 } as React.CSSProperties}>
          <p className={styles.sign} aria-hidden>{"M.E.R.L.I.N".split("").map((c, i) => <i key={i} style={{ animationDelay: `calc(${(0.25 + i * 0.07).toFixed(2)}s / var(--pace))` }}>{c}</i>)}</p>
          {boot.error || boot.alone ? (
            <div className={styles.trouble} role="alert">
              <h2>{boot.error ? "MERLIN couldn’t start" : "The hub isn’t answering"}</h2>
              <p>{boot.error || "The hall can open without it, but there will be no entries until it runs."}</p>
              <button type="button" onClick={() => { door.current.hub = true; }}>Open the hall anyway</button>
            </div>
          ) : <p className={styles.step} role="status">{boot.loaded ? (act === "waiting" ? "Press any key to go straight in" : "") : boot.step}</p>}
        </div>
      )}
      <nav aria-label="In the hall" className={styles.spots} inert={!ready || focus || gate !== "shut" || !!reading}>
        {spots.map((id) => <button key={id} type="button" onFocus={(e) => e.currentTarget.matches(":focus-visible") && setAgent(id)} onBlur={() => setAgent((a) => (a === id ? null : a))} onClick={() => (BOARDS.some((b) => b.id === id) || id === "DRONE" ? onBoard(id) : onMember(id))}>{nameOf(id)}</button>)}
      </nav>
      <button
        type="button"
        className={styles.orbName}
        data-shown={hover && !focus}
        aria-pressed={focus}
        aria-describedby="orb-keys"
        onFocus={(e) => e.currentTarget.matches(":focus-visible") && setHover(true)}
        onBlur={() => setHover(false)}
        onKeyDown={turnBy}
        onClick={() => go(focus ? "hall" : "topics")}
      >
        Merlin: all audit entries
      </button>
      <span id="orb-keys" hidden>Left and right arrow keys turn the orb.</span>
      <nav aria-label={layer === "topics" ? "Inside the orb" : "Entries"} className={styles.nodes} data-shown={gate === "shut" && !reading} inert={gate !== "shut"}>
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
      {reading && <Results key={reading} id={reading} still={still} news={news} onWait={busyWaiting} onBurn={burn} onClose={shut} onChanged={changed} />}
    </main>
  );
}
