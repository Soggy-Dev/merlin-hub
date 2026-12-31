"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { MathUtils } from "three";
import { useAgents } from "@/components/agents";
import { useTopics } from "@/components/topics";
import type { Agent } from "@/components/hall/HallCharacters";
import GodsEye from "@/components/hall/GodsEye";
import BoardView, { aloud, type Open } from "@/components/hall/BoardView";
import Allowance from "@/components/hall/Allowance";
import AskGrok, { useGrok } from "@/components/hall/AskGrok";
import Drop from "@/components/hall/Drop";
import Mic, { type Deed } from "@/components/hall/Mic";
import { SCREEN } from "@/components/hall/screen";
import Undo, { type Note } from "@/components/Undo";
import OrbView from "@/components/hall/OrbView";
import { mapOf, NO_DOTS, NO_NODES, type Layer } from "@/components/hall/useNodes";
import type { Gate } from "@/components/hall/Portal";
import { useLive } from "@/components/hall/live";
import { useMusic } from "@/components/hall/music";
import { useSound } from "@/components/hall/sound";
import { speak, stop, useDaily, useHush, useVoice } from "@/components/hall/voice";
import { BOARDS, boardFor, isBoard } from "@/components/hall/board";
import { useDrone } from "@/components/hall/Drone";
import { markOpened } from "@/components/hall/fresh";
import { ago, verdictOf, type Entry } from "@/components/hall/entry";
import type { Act, Door } from "@/components/hall/Opening";
import { useAway, useRecords } from "@/components/hall/records";
import { progress, TAGS } from "@/components/hall/stage";
import { now } from "@/components/hall/live";
import { useSteady } from "@/components/steady";
import { useConnectorDown } from "@/components/hall/connector";
import { Board } from "@/components/hall/vault/Board";
import { forget, roomFits, SAFE, type Way } from "@/components/hall/vault/safe";
import { useRoom } from "./room";
import styles from "./hall.module.css";

const HallScene = dynamic(() => import("@/components/hall/HallScene"), { ssr: false });
const Vault = dynamic(() => import("@/components/hall/vault/Vault"), { ssr: false }); // fetched when its door is opened, not before
const Room = dynamic(() => import("@/components/hall/vault/room/Room"), { ssr: false });
const Bell = dynamic(() => import("@/components/hall/Bell"), { ssr: false });
const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const NONE: Entry[] = [];
const tag = (id: string) => (el: HTMLElement | null) => { if (el) TAGS.set(id, el); else TAGS.delete(id); };

/** Follows the hub and the desktop launcher until the opening is over. */
function useBoot(act: Act, door: React.RefObject<Door>) {
  const [boot, setBoot] = useState<{ step: string; error: string; part: number; alone: boolean }>({ step: "", error: "", part: 0, alone: false });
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
      const { hub } = door.current, part = Math.floor(progress() * 100) / 100;
      setBoot((was) => { const next = { step: part < 1 ? "Preparing the hall" : hub ? "Opening the hall" : launcher.step || "Waiting for the hub", error: hub ? "" : launcher.error ?? "", part, alone: !hub && !launcher.step && performance.now() - since > 15_000 }; return JSON.stringify(was) === JSON.stringify(next) ? was : next; });
      timer = setTimeout(look, 320);
    };
    void look();
    return () => { gone = true; clearTimeout(timer); };
  }, [act, door]);
  return boot;
}

export default function HallPage() {
  const [over, setHover] = useState(false);
  const [layer, setLayer] = useState<Layer>("hall");
  const [gate, setGate] = useState<Gate>("shut");
  const [hotNode, setHotNode] = useState<string | null>(null);
  const focus = layer !== "hall";
  const topics = useTopics(), [ask, setAsk] = useState("");
  const [open, setOpen] = useState<Open | null>(null), [there, setThere] = useState<string | null>(null); // a board being read, and the one the viewer has reached
  const show = useCallback((to: Open | null) => { if (to?.entry) markOpened(to.entry); setOpen(to); setHotNode(null); setAgent(null); if (to) setCard(null); setThere((was) => (to && was === to.board ? was : null)); }, []);
  const shut = useCallback(() => show(null), [show]);
  // The vault: its round door and the room behind it, or the flat page where the room can't be.
  const [vault, setVault] = useState<Way>("shut"), [flat, setFlat] = useState(false), beyondDoor = vault !== "shut";
  const lock = useCallback(() => { setFlat(false); setVault((v) => (v === "shut" ? v : "leaving")); }, []), unlock = useCallback(() => { if (roomFits(window.innerWidth, window.innerHeight)) setVault("opening"); else setFlat(true); }, []);
  const onInside = useCallback(() => setVault("inside"), []), onShut = useCallback(() => { forget(); setVault("shut"); }, []), plain = useCallback(() => { setFlat(true); setVault((v) => (v === "shut" ? v : "leaving")); }, []);
  useEffect(() => {
    if (vault !== "opening" && vault !== "leaving") return;
    const skip = (e: Event) => { if (e instanceof KeyboardEvent && e.key !== "Escape") return; e.preventDefault(); SAFE.skip = true; }, soon = setTimeout(() => { window.addEventListener("pointerdown", skip); window.addEventListener("keydown", skip, true); }, 150);
    return () => { clearTimeout(soon); window.removeEventListener("pointerdown", skip); window.removeEventListener("keydown", skip, true); };
  }, [vault]);
  const [bell, setBell] = useState(false), unbell = useCallback(() => setBell(false), []), { speaking } = useVoice(); useHush();
  const buttons = useRef(new Map<string, HTMLElement>());
  const nodeButton = useCallback((id: string) => buttons.current.get(id), []);
  const go = useCallback((to: Layer) => { setHotNode(null); setAsk(""); setLayer(to); }, []);
  const back = useSteady(() => {
    setGate((g) => (g === "open" || g === "opening" ? "closing" : g));
    if (gate === "shut") go(layer === "hall" || layer === "topics" ? "hall" : "topics");
  });
  const agents = useAgents();
  const [under, setAgent] = useState<Agent | null>(null); // whoever the pointer is on
  const [act, setAct] = useState<Act>("loading"), ready = act === "open", [veil, setVeil] = useState(true), door = useRef<Door>({ hub: false }), beyond = useRef(false);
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

  useEffect(() => { if (!ready) return; const t = setTimeout(() => setVeil(false), 1200); return () => clearTimeout(t); }, [ready]); // the loading page has faded by then
  // No name appears before the mouse has really moved: a browser reports a pointer that merely lies there too, whenever something under it changes.
  const [moved, setMoved] = useState(false), lay = useRef<[number, number] | null>(null);
  useEffect(() => {
    if (moved) return;
    const move = (e: PointerEvent) => { const was = lay.current; if (!was || !ready) lay.current = [e.screenX, e.screenY]; else if (Math.hypot(e.screenX - was[0], e.screenY - was[1]) > 3) setMoved(true); }, key = (e: KeyboardEvent) => { if (ready && e.key === "Tab") setMoved(true); };
    window.addEventListener("pointermove", move, true); window.addEventListener("keydown", key, true);
    return () => { window.removeEventListener("pointermove", move, true); window.removeEventListener("keydown", key, true); };
  }, [ready, moved]);
  const hover = over && moved, agent = moved ? under : null;

  useEffect(() => {
    const key = (e: KeyboardEvent) => e.key === "Escape" && !e.defaultPrevented && !beyondDoor && (open ? shut() : ask ? setAsk("") : card || closeUp ? (setCard(null), setCloseUp(null)) : back()); // a board that is open closes first
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [back, open, shut, ask, card, closeUp, beyondDoor]);

  const [dot, setDot] = useState<string | null>(null);
  useEffect(() => {
    const hot = focus ? !!dot : hover || !!agent;
    if (hot) document.body.dataset.sceneHot = "1";
    else delete document.body.dataset.sceneHot;
    document.body.classList.toggle("cursor-hot", hot);
  }, [hover, agent, focus, dot]);

  const onAgent = useCallback((id: Agent, over: boolean) => setAgent((now) => (over ? id : now === id ? null : now)), []);
  const { off, toggle } = useSound(), { music, toggleMusic } = useMusic(ready && !still);
  const { live, status, news } = useLive(ready, agents);
  useDaily(ready);
  const cut = useConnectorDown(ready);
  const lighten = useRoom(ready, open?.entry ?? null);
  const [filed, setFiled] = useState(0);
  useEffect(() => { if (!news) return; const t = setTimeout(() => setFiled(news), 8000); return () => clearTimeout(t); }, [news]); // the boards change once the letter has gone into the orb
  const { records, all, failed, rate, reload } = useRecords(!!agents, filed);
  const changed = useCallback(() => { void reload(); }, [reload]);
  const { archived, trashed } = useAway(focus, all);
  const inside = layer === "topics" && !ask.trim() && !open, map = useMemo(() => mapOf(records ?? [], topics), [records, topics]), nodes = inside ? map.nodes : NO_NODES, dots = inside ? map.dots : NO_DOTS;
  const pointed = dot && inside ? all?.find((e) => e.id === dot) : undefined;
  const onEntry = useSteady((id: string) => { const e = all?.find((x) => x.id === id); if (e) show({ board: boardFor(e), entry: id }); });
  // Archived or deleted: its scroll burns at once, and for a few seconds that can be undone. Nothing is asked first, since both can be restored.
  const [note, setNote] = useState<Note | null>(null), noted = useRef(0), [burning, setBurning] = useState(false), cleared = useRef<ReturnType<typeof setTimeout>>(undefined); // while a scroll burns, everything else keeps out of its way
  const away = useCallback((e: Entry, how: "archive" | "trash") => {
    const name = e.short_title || e.title, tell = (text: string, undo?: () => void) => setNote({ key: ++noted.current, text, undo });
    const send = async (action: string) => { const r = await fetch(`${API_URL}/api/submissions/many`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ids: [e.id], action }) }); if (!r.ok) throw new Error(String(r.status)); };
    const by = `${agents?.find((a) => a.id === e.source_agent)?.name ?? e.source_agent}, ${new Date(e.created_at ?? Date.now()).toLocaleDateString(undefined, { dateStyle: "long" })}`, words = { title: name, by, text: e.preview || e.executive_summary || e.summary || "" };
    const burn = (way: "away" | "back", after = 0) => setTimeout(() => { live.current.burns.push({ ...words, back: way === "back" }); clearTimeout(cleared.current); setBurning(true); cleared.current = setTimeout(() => setBurning(false), 4300); }, after);
    shut(); burn("away", 380);
    const saved = send(how).then(() => true, () => { burn("back", 400); tell(`“${name}” is still here: the hub didn’t save that. Try again.`); return false; }).finally(reload);
    tell(how === "archive" ? "Archived" : "In the trash for 30 days", async () => {
      setNote(null); if (!(await saved)) return;
      try { await send(how === "archive" ? "unarchive" : "restore"); burn("back"); tell(`“${name}” is back.`); } catch { tell(`“${name}” couldn’t be brought back just now. You can restore it on the dashboard.`); }
      void reload();
    });
  }, [live, reload, shut, agents]);
  const bringBack = useCallback(async (e: Entry, from: "archived" | "trash") => {
    const name = e.short_title || e.title, tell = (text: string) => setNote({ key: ++noted.current, text });
    try { const r = await fetch(`${API_URL}/api/submissions/many`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ids: [e.id], action: from === "trash" ? "restore" : "unarchive" }) }); if (!r.ok) throw new Error(String(r.status)); tell(`“${name}” is back.`); }
    catch { tell(`“${name}” couldn’t be brought back just now. Try again.`); }
    void reload();
  }, [reload]);
  const onMember = useSteady((id: Agent) => { if (layer !== "hall" || open || beyondDoor) return; live.current.poke[id] = now(); setCloseUp(null); setCard((c) => (c === id ? null : id)); });
  const onBoard = useSteady((id: string) => {
    if (beyondDoor) return;
    if (id === "GEMMA") return onMember(id);
    if (layer !== "hall" && !open && isBoard(id)) return onAway(); // the boards at the sides are not there while the orb is open
    if (layer !== "hall" || open) return;
    setCard(null);
    if (id === "VAULT") { setCloseUp(null); setAgent(null); unlock(); return; }
    if (isBoard(id)) { setCloseUp(null); show({ board: id, entry: null }); } else setCloseUp((c) => (c === id ? null : id));
  });
  // What Merlin was told to do: open, read or close, and nothing else. What lies behind the vault's door has to wait until it is shut.
  const [next, setNext] = useState<Deed | null>(null), inVault = beyondDoor || flat;
  useEffect(() => { Object.assign(SCREEN, { entry: open?.entry ?? "", board: open?.board ?? "", vault: inVault, list: bell || !!open?.brief }); }, [open, inVault, bell]);
  const say = useCallback((text: string) => setNote({ key: ++noted.current, text }), []), sayOver = useCallback((text: string) => setNote({ key: ++noted.current, text, over: true }), []), grok = useGrok(say, changed), opened = open?.entry ? all?.find((e) => e.id === open.entry) : undefined;
  const onDo = useSteady((d: Deed) => {
    if (d.research) return void grok.ask(d.research);
    if (d.close) return open ? shut() : bell ? unbell() : inVault ? lock() : back();
    if (d.read) { const e = all?.find((x) => x.id === d.read); if (!e) return; if (!inVault && !bell) onEntry(e.id); setTimeout(() => void speak(e.id, aloud(e)), inVault || bell ? 0 : 350); return; } // the board that opens silences whatever was being read before
    if (d.open === "vault") { if (inVault) return; shut(); unbell(); setCard(null); setCloseUp(null); if (layer !== "hall") go("hall"); return unlock(); }
    if (inVault && d.open !== "bell") { setNext(d); return lock(); }
    if (d.entry) { unbell(); return onEntry(d.entry); }
    if (d.open === "bell") return setBell(true);
    unbell(); if (d.open === "topics") { shut(); return go("topics"); }
    if (d.open === "brief") { go("hall"); return show({ board: "needs", entry: null, brief: true }); }
    if (d.open && isBoard(d.open)) { go("hall"); show({ board: d.open, entry: null }); }
  });
  useEffect(() => { if (next && !inVault) { setNext(null); onDo(next); } }, [next, inVault, onDo]);
  const onThrough = useCallback(() => setGate("open"), []), onBack = useCallback(() => setGate("shut"), []);
  const came = useRef(false);
  useEffect(() => { // back on the node we left through
    if (gate === "shut" && came.current) buttons.current.get("eye")?.focus({ preventScroll: true });
    came.current = gate !== "shut";
  }, [gate]);
  const onPick = useSteady(() => { if (beyondDoor) return; if (pointed) return onEntry(pointed.id); if (layer === "hall" && !open) { setCard(null); setCloseUp(null); go("topics"); } });
  const onAway = useSteady(() => { if (beyondDoor) return; if (pointed) onEntry(pointed.id); else if (open) shut(); else if (card || closeUp) { setCard(null); setCloseUp(null); } else if (gate === "shut") back(); });
  const turnBy = (e: React.KeyboardEvent) => {
    const step = MathUtils.degToRad(10), max = MathUtils.degToRad(40);
    const dir = e.key === "ArrowLeft" ? -1 : e.key === "ArrowRight" ? 1 : 0;
    if (!dir) return;
    e.preventDefault();
    turn.current.yaw = MathUtils.clamp(turn.current.yaw + dir * step, -max, max);
  };

  const nameOf = (id: string | null) => (id === "GEMMA" ? "Gemma" : id === "DRONE" ? "Your newest aircraft" : id === "VAULT" ? "The vault" : BOARDS.find((b) => b.id === id)?.label ?? agents?.find((c) => c.id === id)?.name);
  const spots = [...(agents ?? []).filter((a) => a.model !== "none").map((a) => a.id), "GEMMA", ...(drone ? ["DRONE"] : []), "VAULT", ...BOARDS.map((b) => b.id)];
  const theirs = card ? (records ?? []).filter((e) => e.source_agent === card) : [];

  return (
    <main ref={root} className={styles.hall} data-ready={ready} data-act={act} data-gate={gate} data-reading={!!open} data-burning={burning} data-vault={vault}>
      <GodsEye gate={gate} wanted={hotNode === "eye"} beyond={beyond} onLeave={back} />
      {prepared && <HallScene hover={hover} focus={focus} turn={turn} still={still} live={live} agents={agents} agent={agent} onAgent={onAgent} onHover={setHover} onPick={onPick} onAway={onAway} nodes={nodes} dots={dots} onDot={setDot} hotNode={hotNode} nodeButton={nodeButton} gate={gate} onThrough={onThrough} onBack={onBack} labels={root} records={records} failed={failed} drone={drone} closeUp={open?.board ?? closeUp} onThere={setThere} door={door} beyond={beyond} onAct={setAct} onMember={onMember} onBoard={onBoard} vault={vault} onInside={onInside} onShut={onShut} onFail={plain} />}
      <h1 className={styles.title}>Merlin</h1>
      <div ref={tag("name")} className={styles.tag}><span className={styles.agentName} data-shown={!!agent && ready && !card && !closeUp && !open && !focus}>{nameOf(agent)}</span></div>
      {card && !focus && (
        <div ref={tag(`card-${card}`)} className={styles.tag} key={card}>
          <section className={styles.card} aria-label={nameOf(card)}>
            <h2>{nameOf(card)}</h2>
            {card === "GEMMA" ? <p>Reads every new entry on this computer and files it under a topic{records ? `: ${new Set(records.map((e) => e.domain)).size} in use, ${records.length} entries` : ""}. Also keeps the boards up to date.</p>
              : !records ? <p>The hub hasn’t answered yet, so their entries aren’t known.</p>
              : !theirs.length ? <p>No entries yet.</p>
              : <><p>{theirs.length === 1 ? "1 entry" : `${theirs.length} entries`}, {theirs.filter((e) => verdictOf(e.audit_status).audited).length} audited. The latest:</p><button type="button" onClick={() => onEntry(theirs[0].id)}>{theirs[0].short_title || theirs[0].title}</button></>}
            <Allowance of={card} />
            {card === "GROK" && <AskGrok busy={grok.busy} wrong={grok.wrong} onAsk={(q) => void grok.ask(q)} />}
          </section>
        </div>
      )}
      {drone && drone.parts.map((p) => <div key={p.name} ref={tag(`part-${p.name}`)} className={styles.tag}><span className={styles.part} data-shown={closeUp === "DRONE"}>{p.name}</span></div>)}
      {drone && <p className={styles.plate} data-shown={closeUp === "DRONE"}>{drone.file.replace(/\.(step|stp)$/i, "").replace(/_/g, " ")}<small>{drone.size_mm.map((n) => n.toLocaleString("en-US")).join(" × ")} mm, saved {new Date(drone.saved * 1000).toLocaleDateString(undefined, { dateStyle: "long" })}</small></p>}
      {!ready && (
        <>
          <div className={styles.nodesRehearsal} aria-hidden inert>
            <span className={styles.node} data-kind="eye" data-hot><span className={styles.nodeName}>Example<small>Example</small></span></span>
            <span className={styles.orbName} data-shown>Example</span><span className={styles.agentName} data-shown>Example</span><span className={styles.part} data-shown>Example</span>
            <p className={styles.status} data-shown>Example</p><section className={styles.card}><h2>Example</h2><p>Example</p><button type="button">Example</button></section>
          </div>
        </>
      )}
      {veil && (
        <div className={styles.loading} data-gone={ready}>
          <p className={styles.sign} aria-hidden>M.E.R.L.I.N.</p>
          {boot.error || boot.alone ? (
            <div className={styles.trouble} role="alert">
              <h2>{boot.error ? "MERLIN couldn’t start" : "The hub isn’t answering"}</h2>
              <p>{boot.error || "The hall can open without it, but there will be no entries until it runs."}</p>
              <button type="button" onClick={() => { door.current.hub = true; }}>Open the hall anyway</button>
            </div>
          ) : <><div className={styles.bar} aria-hidden><i style={{ transform: `scaleX(${boot.part})` }} /></div><p className={styles.step} role="status">{boot.step}</p></>}
        </div>
      )}
      <nav aria-label="In the hall" className={styles.spots} inert={!ready || focus || gate !== "shut" || !!open || beyondDoor}>
        {spots.map((id) => <button key={id} type="button" onFocus={(e) => e.currentTarget.matches(":focus-visible") && setAgent(id)} onBlur={() => setAgent((a) => (a === id ? null : a))} onClick={() => (isBoard(id) || id === "DRONE" || id === "VAULT" ? onBoard(id) : onMember(id))}>{nameOf(id)}</button>)}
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
      {focus && <OrbView layer={layer} shown={gate === "shut" && !open && !burning} records={records} all={all} archived={archived} trashed={trashed} onBack={bringBack} topics={topics} agents={agents} failed={failed} ask={ask} onAsk={setAsk} onTopic={go} onEntry={onEntry} onRate={rate} />}
      {layer === "topics" && !ask.trim() && (
        <div className={styles.nodes} data-shown={gate === "shut" && !open && !burning} inert={gate !== "shut" || !!open}>
          {map.nodes.map((n) => (
            <button key={n.id} ref={(el) => { if (el) buttons.current.set(n.id, el); else buttons.current.delete(n.id); }} type="button" className={styles.node} data-kind={n.kind} data-hot={hotNode === n.id} data-no-snap
              onPointerEnter={() => setHotNode(n.id)} onPointerLeave={() => setHotNode(null)} onFocus={() => setHotNode(n.id)} onBlur={() => setHotNode(null)} onClick={() => { setHotNode(null); if (n.kind === "eye") setGate("opening"); else go(n.id); }}>
              {n.count !== undefined && <span className={styles.nodeCount}>{n.count}</span>}
              <span className={styles.nodeName}>{n.label}<small data-waiting={!!n.waiting}>{n.note}</small></span>
            </button>
          ))}
        </div>
      )}
      <div ref={tag("entry")} className={styles.tag}><p className={styles.dot} data-shown={!!pointed && gate === "shut"}>{pointed && <><b>{pointed.short_title || pointed.title}</b><small>{agents?.find((a) => a.id === pointed.source_agent)?.name ?? pointed.source_agent}, {ago(pointed.created_at)}{pointed.rating === "needs_you" && <em>, needs you</em>}</small></>}</p></div>
      {cut && !open && gate === "shut" && <p className={styles.cut} role="alert"><strong>Connector offline</strong>ChatGPT, Claude and other apps can’t reach the hub. To fix it, double-click the M.E.R.L.I.N icon on your desktop.</p>}
      <p className={styles.status} role="status" data-shown={!!status && !focus && !open && !note}>{status}</p>
      <button type="button" className={styles.sound} aria-label={off ? "Turn sound on" : "Mute sound"} data-tip={off ? "Turn sound on" : "Mute sound"} data-off={off} data-away={gate !== "shut" || !!open} onClick={toggle}>
        <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="M4 9.5v5h3.4L12 18.6V5.4L7.4 9.5z" />
          {off ? <path d="M16 9.6l4.8 4.8M20.8 9.6L16 14.4" /> : <path d="M15.4 9.2a4 4 0 0 1 0 5.6M18 6.8a7.4 7.4 0 0 1 0 10.4" />}
        </svg>
      </button>
      <button type="button" className={`${styles.sound} ${styles.feather}`} aria-label="Light mode: close the 3D hall and keep receiving entries" data-tip="Light mode: close the 3D hall and keep receiving entries" data-away={gate !== "shut" || !!open} onClick={() => lighten(false)}>
        <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M20 4c-7 0-13 4-14 12l-2 4M6 16c6 1 12-2 14-12M9 13l6-4" /></svg>
      </button>
      <button type="button" className={`${styles.sound} ${styles.sun}`} aria-label="Morning brief, and questions for Merlin" data-tip="Morning brief, and questions for Merlin" data-away={gate !== "shut" || !!open || !ready} onClick={() => { if (focus) go("hall"); show({ board: "needs", entry: null, brief: true }); }}>
        <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M3 18h18M7 18a5 5 0 0 1 10 0M12 6.5v3M4.8 10.8l2 1.6M19.2 10.8l-2 1.6" /></svg>
      </button>
      <button type="button" className={`${styles.sound} ${styles.bell}`} aria-pressed={!!speaking} aria-label={speaking ? "Stop Merlin" : "Merlin: your day, saved articles and voices"} data-tip={speaking ? "Stop Merlin" : "Merlin: your day, saved articles and voices"} data-away={gate !== "shut" || !!open || !ready} onClick={() => (speaking ? stop() : setBell(true))}>
        <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M4 17.5h16M5.5 17.5a6.5 6.5 0 0 1 13 0M12 11V8M10 8h4" /></svg>
      </button>
      {music !== null && <button type="button" className={`${styles.sound} ${styles.note}`} aria-pressed={music} aria-label="The orb moves to the music on this computer" data-tip={music ? "The orb is moving to your music. Click to stop." : "Let the orb move to the music on this computer"} data-off={!music} data-away={gate !== "shut" || !!open} onClick={toggleMusic}>
        <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M9 17.5V6l10-2v11.5" /><circle cx="6.6" cy="17.5" r="2.4" /><circle cx="16.6" cy="15.5" r="2.4" />{!music && <path d="M4 4l16 16" />}</svg>
      </button>}
      {open && <BoardView open={open} there={there === open.board} records={records ?? NONE} all={all} agents={agents} topics={topics} still={still} onOpen={show} onClose={shut} onRate={rate} onChanged={changed} onAway={away} />}
      {beyondDoor && !flat && <Board name="The vault" onLeave={lock}><Room way={vault} onLeave={lock} onFlat={plain} /></Board>}
      {flat && <Board name="The vault" onLeave={lock}><Vault onLeave={lock} /></Board>}
      {bell && <Board name="Merlin" onLeave={unbell}><Bell onLeave={unbell} /></Board>}
      {ready && <Mic away={gate !== "shut" || burning || vault === "opening" || vault === "leaving"} onDo={onDo} onEntry={(id) => onDo({ entry: id })} />}
      {ready && <Drop entry={opened ? { id: opened.id, name: opened.short_title || opened.title } : null} away={inVault} onSay={sayOver} onDone={changed} />}
      {(!open || note?.over) && <Undo small note={note} onGone={() => setNote(null)} />}
    </main>
  );
}
