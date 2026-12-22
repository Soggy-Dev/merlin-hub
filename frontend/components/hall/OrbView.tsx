"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { nameIn, type AgentInfo } from "../agents";
import { topicName, type Topic } from "../topics";
import { ago, askOf, RATINGS, toneOf, type Entry, type Rating, type Tone } from "./entry";
import { groupsOf, inOrb, inOrder, PER_PAGE, search, type Layer } from "./useNodes";
import css from "./orb.module.css";

const at = (x: number, y: number) => ({ "--x": Math.round(x), "--y": Math.round(y) }) as React.CSSProperties;
/** Two letters for who sent it: "Cl", "CC", "CG". */
const letters = (name: string) => { const caps = name.match(/[A-Z]/g) ?? []; return caps.length > 1 ? caps.slice(0, 2).join("") : name.slice(0, 2).replace(/^./, (c) => c.toUpperCase()); };

const SIGN: Record<Tone, string> = { green: "M5 12.5l4.5 4.5L19 7.5", red: "M12 5v9M12 18.4v.2", amber: "M8.6 9.2a3.5 3.5 0 1 1 5 3.2c-1.1.6-1.6 1.2-1.6 2.3M12 18.4v.2", grey: "M12 7v5.4l3.6 2.2" };
/** What the audit said, by shape as well as by colour. */
export const Badge = ({ tone }: { tone: Tone }) => <svg className={css.badge} data-tone={tone} viewBox="0 0 24 24" aria-hidden><path d={SIGN[tone]} /></svg>;

function EntryNode({ e, i, who, topic, open, onOpen, onRate }: { e: Entry; i: number; who: AgentInfo | undefined; topic: string | null; open: (id: string) => void; onOpen: (id: string) => void; onRate: (id: string, r: Rating) => void }) {
  const left = i % 2 === 0, row = Math.floor(i / 2), bow = [0, 50, 50, 0][row], tone = toneOf(e), name = who?.name ?? e.source_agent, ask = askOf(e);
  return (
    <li className={css.entry} data-side={left ? "left" : "right"} data-low={row > 1} style={{ ...at(left ? -400 - bow : 400 + bow, -283 + row * 165), "--c": who?.color ?? "#d9b98a", "--i": i } as React.CSSProperties} onPointerEnter={() => onOpen(e.id)}>
      <button type="button" className={css.name} data-no-snap onClick={() => open(e.id)}>
        <span className={css.disc}>{letters(name)}<Badge tone={tone.tone} /></span>
        <span className={css.words}><b>{e.short_title}</b><small>{name}, {ago(e.created_at)}{topic && `, ${topic}`}{e.on_board && ", on the Great Board"}</small>{e.rating === "needs_you" ? <em>needs you</em> : e.rating === "noise" ? <small>noise</small> : !e.rating && <small>not rated yet</small>}</span>
      </button>
      <div className={css.card}>
        <p>{e.preview || e.title}</p>
        <p className={css.ask}><strong>{tone.say}.</strong> {ask}</p>
        <div role="group" aria-label={`Rating of ${e.short_title}`}>{RATINGS.map((r) => <button key={r.id} type="button" aria-pressed={e.rating === r.id} onClick={() => onRate(e.id, r.id)}>{r.name}</button>)}</div>
      </div>
    </li>
  );
}

/** What is inside the open orb: the topics, the entries of one, or what a search found. Eight at most at a time. */
export default function OrbView({ layer, shown, records, all, topics, agents, failed, ask, onAsk, onTopic, onEntry, onRate }: {
  layer: Layer; shown: boolean; records: Entry[] | null; all: Entry[] | null; topics: Topic[]; agents: AgentInfo[] | null; failed: boolean;
  ask: string; onAsk: (words: string) => void; onTopic: (id: Layer) => void; onEntry: (id: string) => void; onRate: (id: string, r: Rating) => void;
}) {
  const [page, setPage] = useState(0), [hot, setHot] = useState<string | null>(null), box = useRef<HTMLUListElement>(null);
  const words = ask.trim(), first = layer === "topics" && !words;
  useEffect(() => setPage(0), [layer, words]);
  const groups = useMemo(() => groupsOf(records ?? [], topics), [records, topics]);
  const list = useMemo(() => (words ? search(all ?? [], words, topics, (id) => nameIn(agents, id)) : first ? [] : inOrder(inOrb(records ?? []).filter((e) => e.domain === layer))), [words, first, all, records, topics, agents, layer]);
  const pages = Math.max(1, Math.ceil(list.length / PER_PAGE)), here = Math.min(page, pages - 1), shownNow = list.slice(here * PER_PAGE, (here + 1) * PER_PAGE), left = list.length - (here + 1) * PER_PAGE;
  const waiting = list.filter((e) => e.rating === "needs_you").length;
  return (
    <section className={css.view} data-first={first} data-shown={shown} inert={!shown} aria-label={first ? "Inside the orb" : "Entries"}>
      <i className={css.dim} aria-hidden />
      <input className={css.search} type="search" value={ask} onChange={(e) => onAsk(e.target.value)} placeholder="Search all entries" aria-label="Search all entries, noise and tests included" autoComplete="off" spellCheck={false} />
      {first ? (
        <ul className={css.topics}>
          {groups.map((g, i) => {
            const a = Math.PI * (1 + (i + 0.5) / groups.length);
            return <li key={g.id} style={{ ...at(470 * Math.cos(a), 122 + 330 * Math.sin(a)), "--i": i } as React.CSSProperties}><button type="button" className={css.topic} data-no-snap onClick={() => onTopic(g.id)}><span className={css.disc}>{g.count}</span><b>{g.name}</b>{g.waiting ? <em>{g.waiting} need{g.waiting === 1 ? "s" : ""} you</em> : <small>nothing needs you</small>}</button></li>;
          })}
        </ul>
      ) : (
        <>
          <button type="button" className={css.back} onClick={() => (words ? onAsk("") : onTopic("topics"))}>All topics</button>
          <h2 className={css.title}>{words ? `${list.length} found` : topicName(topics, layer)}<small>{words ? "noise and tests included" : `${list.length === 1 ? "1 entry" : `${list.length} entries`}${waiting ? `, ${waiting} need${waiting === 1 ? "s" : ""} you` : ""}`}</small></h2>
          <ul ref={box} key={`${layer}${words ? "?" : ""}${here}`} className={css.entries} data-hot={hot ?? undefined} onPointerLeave={() => setHot(null)}>
            {shownNow.map((e, i) => <EntryNode key={e.id} e={e} i={i} who={agents?.find((a) => a.id === e.source_agent)} topic={words ? topicName(topics, e.domain) : null} open={onEntry} onOpen={setHot} onRate={onRate} />)}
          </ul>
          {pages > 1 && <button type="button" className={css.more} onClick={() => setPage(left > 0 ? here + 1 : 0)}>{left > 0 ? `${left} more` : "Back to the first ones"}</button>}
        </>
      )}
      {first && records && !groups.length && <p className={css.none}>No entries yet. The first one arrives here.</p>}
      {failed && <p className={css.none} role="alert">Can’t reach the hub, so its entries aren’t shown.</p>}
      {!first && <p className={css.key}><span><Badge tone="red" />Problem found</span><span><Badge tone="amber" />Check this</span><span><Badge tone="grey" />Not checked yet</span><span><Badge tone="green" />Checked</span><span>Ring and letters: who sent it</span></p>}
    </section>
  );
}
