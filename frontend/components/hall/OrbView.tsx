"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { nameIn, type AgentInfo } from "../agents";
import { topicName, type Topic } from "../topics";
import { ago, askOf, RATINGS, toneOf, type Entry, type Rating, type Tone } from "./entry";
import { AWAY, awayOf, inOrb, inOrder, PER_PAGE, search, type Away, type Layer } from "./useNodes";
import css from "./orb.module.css";

const at = (x: number, y: number) => ({ "--x": Math.round(x), "--y": Math.round(y) }) as React.CSSProperties;
/** Two letters for who sent it: "Cl", "CC", "CG". */
const letters = (name: string) => { const caps = name.match(/[A-Z]/g) ?? []; return caps.length > 1 ? caps.slice(0, 2).join("") : name.slice(0, 2).replace(/^./, (c) => c.toUpperCase()); };

const SIGN: Record<Tone, string> = { green: "M5 12.5l4.5 4.5L19 7.5", red: "M12 5v9M12 18.4v.2", amber: "M8.6 9.2a3.5 3.5 0 1 1 5 3.2c-1.1.6-1.6 1.2-1.6 2.3M12 18.4v.2", grey: "M12 7v5.4l3.6 2.2" };
/** What the audit said, by shape as well as by colour. */
export const Badge = ({ tone }: { tone: Tone }) => <svg className={css.badge} data-tone={tone} viewBox="0 0 24 24" aria-hidden><path d={SIGN[tone]} /></svg>;

/** Who set it aside, and why, in the words that were kept with it. */
const reason = (e: Entry, why: Away) => why === "test" ? "Marked as a test, so it stays out of the orb." : why === "board" ? "Moved to the Great Board." : why === "archived" ? "Archived. Bring it back to open it." : why === "trash" ? "In the trash, where it stays for 30 days. Bring it back to open it."
  : `${e.rated_by === "you" ? "You" : e.rated_by === "gemma" ? "Gemma" : "A rule"} rated this noise${e.why ? `: ${e.why}` : "."} Rate it Result to put it in the orb.`;

function EntryNode({ e, i, who, topic, open, onOpen, onRate, why, onBack }: { why?: Away; onBack: (e: Entry, from: "archived" | "trash") => void; e: Entry; i: number; who: AgentInfo | undefined; topic: string | null; open: (id: string) => void; onOpen: (id: string) => void; onRate: (id: string, r: Rating) => void }) {
  const left = i % 2 === 0, row = Math.floor(i / 2), bow = [0, 50, 50, 0][row], tone = toneOf(e), name = who?.name ?? e.source_agent, ask = askOf(e), kept = why === "archived" || why === "trash" ? why : null;
  return (
    <li className={css.entry} data-side={left ? "left" : "right"} data-low={row > 1} style={{ ...at(left ? -400 - bow : 400 + bow, -283 + row * 165), "--c": who?.color ?? "#d9b98a", "--i": i } as React.CSSProperties} onPointerEnter={() => onOpen(e.id)}>
      <button type="button" className={css.name} data-no-snap aria-disabled={!!kept} onClick={() => !kept && open(e.id)}>
        <span className={css.disc}>{letters(name)}<Badge tone={tone.tone} /></span>
        <span className={css.words}><b>{e.short_title}</b><small>{name}, {ago(e.created_at)}{topic && `, ${topic}`}{e.on_board && ", on the Great Board"}</small>{why ? <small>{{ noise: "noise", test: "test", board: "on the Great Board", archived: "archived", trash: "in the trash" }[why]}</small> : e.rating === "needs_you" ? <em>needs you</em> : e.rating === "noise" ? <small>noise</small> : !e.rating && <small>not rated yet</small>}</span>
      </button>
      <div className={css.card}>
        <p>{e.preview || e.title}</p>
        <p className={css.ask}>{why ? reason(e, why) : <><strong>{tone.say}.</strong> {ask}</>}</p>
        {kept ? <div><button type="button" onClick={() => onBack(e, kept)}>Bring it back</button></div> : why === "test" ? null : <div role="group" aria-label={`Rating of ${e.short_title}`}>{RATINGS.map((r) => <button key={r.id} type="button" aria-pressed={e.rating === r.id} onClick={() => onRate(e.id, r.id)}>{r.name}</button>)}</div>}
      </div>
    </li>
  );
}

/** What lies over the open orb: how many entries it holds and where the others went, the entries of one division, or what a search found. Eight at most at a time. */
export default function OrbView({ layer, shown, records, all, archived, trashed, topics, agents, failed, ask, onAsk, onTopic, onEntry, onRate, onBack }: {
  layer: Layer; shown: boolean; records: Entry[] | null; all: Entry[] | null; archived: Entry[]; trashed: Entry[]; onBack: (e: Entry, from: "archived" | "trash") => void; topics: Topic[]; agents: AgentInfo[] | null; failed: boolean;
  ask: string; onAsk: (words: string) => void; onTopic: (id: Layer) => void; onEntry: (id: string) => void; onRate: (id: string, r: Rating) => void;
}) {
  const [page, setPage] = useState(0), [hot, setHot] = useState<string | null>(null), box = useRef<HTMLUListElement>(null), [only, setOnly] = useState<Away | null>(null);
  const words = ask.trim(), first = layer === "topics" && !words, aside = layer === "aside" && !words;
  useEffect(() => setPage(0), [layer, words, only]);
  useEffect(() => setOnly(null), [layer]);
  const away = useMemo(() => awayOf(all ?? [], archived, trashed), [all, archived, trashed]), whyOf = useMemo(() => new Map(away.map((x) => [x.e.id, x.why])), [away]);
  const kinds = AWAY.map((k) => ({ ...k, count: away.filter((x) => x.why === k.id).length })).filter((k) => k.count), inside = useMemo(() => inOrb(records ?? []), [records]);
  const noise = away.filter((x) => x.why === "noise" && x.e.domain === layer).length;
  const list = useMemo(() => (words ? search(all ?? [], words, topics, (id) => nameIn(agents, id)) : first ? [] : aside ? away.filter((x) => !only || x.why === only).map((x) => x.e).sort((a, b) => (b.created_at ?? "").localeCompare(a.created_at ?? "")) : inOrder(inOrb(records ?? []).filter((e) => e.domain === layer))), [words, first, aside, only, away, all, records, topics, agents, layer]);
  const pages = Math.max(1, Math.ceil(list.length / PER_PAGE)), here = Math.min(page, pages - 1), shownNow = list.slice(here * PER_PAGE, (here + 1) * PER_PAGE), left = list.length - (here + 1) * PER_PAGE;
  const waiting = list.filter((e) => e.rating === "needs_you").length;
  return (
    <section className={css.view} data-first={first} data-shown={shown} inert={!shown} aria-label={first ? "Inside the orb" : "Entries"}>
      <i className={css.dim} aria-hidden />
      <input className={css.search} type="search" value={ask} onChange={(e) => onAsk(e.target.value)} placeholder="Search all entries" aria-label="Search all entries, noise and tests included" autoComplete="off" spellCheck={false} />
      {first ? (
        all && <button type="button" className={css.aside} data-no-snap onClick={() => onTopic("aside")} disabled={!away.length}>
          {inside.length === 1 ? "1 entry" : `${inside.length} entries`} in the orb{away.length > 0 && <small>{away.length} set aside: {kinds.map((k) => (k.id === "noise" ? `${k.count} noise` : k.id === "test" ? (k.count === 1 ? "1 test" : `${k.count} tests`) : k.id === "board" ? `${k.count} on the Great Board` : k.id === "archived" ? `${k.count} archived` : `${k.count} in the trash`)).join(", ")}</small>}
        </button>
      ) : (
        <>
          <button type="button" className={css.back} onClick={() => (words ? onAsk("") : onTopic("topics"))}>All topics</button>
          <h2 className={css.title}>{words ? `${list.length} found` : aside ? "Set aside" : topicName(topics, layer)}<small>{words ? "noise and tests included" : aside ? "kept, but not in the orb" : `${list.length === 1 ? "1 entry" : `${list.length} entries`}${waiting ? `, ${waiting} need${waiting === 1 ? "s" : ""} you` : ""}${noise ? `, ${noise} more set aside as noise` : ""}`}</small></h2>
          {aside && <div className={css.kinds} role="group" aria-label="Which ones">{[{ id: null, name: "All", count: away.length }, ...kinds].map((k) => <button key={k.name} type="button" aria-pressed={only === k.id} onClick={() => setOnly(k.id)}>{k.name} {k.count}</button>)}</div>}
          <ul ref={box} key={`${layer}${words ? "?" : ""}${only ?? ""}${here}`} className={css.entries} data-hot={hot ?? undefined} onPointerLeave={() => setHot(null)}>
            {shownNow.map((e, i) => <EntryNode key={e.id} e={e} i={i} who={agents?.find((a) => a.id === e.source_agent)} why={aside ? whyOf.get(e.id) : undefined} onBack={onBack} topic={words || aside ? topicName(topics, e.domain) : null} open={onEntry} onOpen={setHot} onRate={onRate} />)}
          </ul>
          {pages > 1 && <button type="button" className={css.more} onClick={() => setPage(left > 0 ? here + 1 : 0)}>{left > 0 ? `${left} more` : "Back to the first ones"}</button>}
        </>
      )}
      {first && records && !inside.length && <p className={css.none}>No entries yet. The first one arrives here.</p>}
      {failed && <p className={css.none} role="alert">Can’t reach the hub, so its entries aren’t shown.</p>}
      {!first && <p className={css.key}><span><Badge tone="red" />Problem found</span><span><Badge tone="amber" />Check this</span><span><Badge tone="grey" />Not checked yet</span><span><Badge tone="green" />Checked</span><span>Ring and letters: who sent it</span></p>}
    </section>
  );
}
