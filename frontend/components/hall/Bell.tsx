"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { cardLine, readCard, switchCard, type Card } from "../guard";
import { readManner, speak, stop, tune, useVoice, type Who } from "./voice";
import { get, post, when } from "./vault/api";
import css from "./vault/vault.module.css";

interface News { title: string; url: string; at: number; from: string; topic?: string }
interface Around {
  place: { area: string; how: "windows" | "approximate" | "city"; at: number; zone: string; country: string } | null; city: string | null; looking: boolean; topics: string[]; calendar: boolean;
  weather: { text: string; name: string; short: string; degrees: number; low?: number; unit: string; rain: number | null; wind: string; day: boolean; by?: string }[]; warnings: { title: string; text: string }[]; near: News[]; mine: News[];
  events: { title: string; at: number; until: number; whole: boolean; where: string }[]; read: Record<"weather" | "warnings" | "near_news" | "topics" | "calendar", { ok: number | null; down: boolean }>;
}
export interface Spoken { day: string; text: string; lines: { part: string; text: string }[]; said: boolean; waiting: boolean }

/** How Merlin and the banker speak, and whether Merlin listens for his name. The same page is in the vault's ledger. */
export function Manner() {
  const { manner: m, speaking, trouble } = useVoice();
  useEffect(() => { void readManner(); }, []);
  if (!m) return <p className={css.missing}>The briefing program isn’t answering. Start M.E.R.L.I.N from its desktop icon.</p>;
  if (!m.here) return <p className={css.missing}>The voice isn’t installed on this computer, so everything stays in writing.</p>;
  const one = (who: Who, name: string, note: string, voice: string, choices: { id: string; name: string }[], put: (voice: string) => void) => (
    <fieldset className={css.voices}><legend>{name}<small>{note}</small></legend>
      {choices.map((c) => <div key={c.id}><label><input type="radio" name={`voice-${who}`} checked={voice === c.id} onChange={() => put(c.id)} />{c.name}</label><button type="button" onClick={() => (speaking === `sample-${c.id}` ? stop() : void speak(`sample-${c.id}`, "", { who, voice: c.id, sample: true }))}>{speaking === `sample-${c.id}` ? "Stop" : "Listen"}</button></div>)}</fieldset>);
  return (
    <div className={css.rules}>
      {one("merlin", "Merlin", "your butler, in the hall", m.voice, m.choices, (voice) => void tune({ voice }))}
      {one("banker", "The banker", "in the vault, or when you ask for him", m.banker, m.banker_choices, (banker) => void tune({ banker }))}
      <small>{m.hears ? "Microphone, speaker, volume, speed, the talk key and the word “Merlin”: the small gear beside the talk button, at the bottom left." : "Speech recognition isn’t installed on this computer, so you can only ask in writing."}</small>
      <label><input type="checkbox" role="switch" checked={m.muted} onChange={(e) => void tune({ muted: e.target.checked })} />Mute both voices</label>
      <label><input type="checkbox" checked={m.quiet} onChange={(e) => void tune({ quiet: e.target.checked })} />Quiet hours</label>
      {m.quiet && <label>from <input type="time" value={m.from} onChange={(e) => e.target.value && void tune({ from: e.target.value })} /> to <input type="time" value={m.to} onChange={(e) => e.target.value && void tune({ to: e.target.value })} /></label>}
      <small>In quiet hours nothing is said unless you ask. Escape stops the voice.</small>
      {trouble && <p role="alert" className={css.missing}>{trouble}</p>}
    </div>
  );
}

/** What was kept with "save that for later". Only a hand takes something off it. */
function Later({ onDone }: { onDone: (s: string) => void }) {
  const [rows, setRows] = useState<News[] | null>(null);
  const read = useCallback(async () => { try { setRows((await get<{ rows: News[] }>("later")).rows ?? []); } catch { setRows([]); } }, []);
  useEffect(() => { void read(); const t = setInterval(read, 5000); return () => clearInterval(t); }, [read]);
  const off = async (url: string) => { try { onDone((await post("later", { url })).said ?? ""); } catch (e) { onDone((e as Error).message); } void read(); };
  if (!rows?.length) return <p className={css.quiet}>Empty. Say “Save that for later” about an article.</p>;
  return <ul className={css.list}>{rows.map((n) => <li key={n.url} className={css.saved}><span><a href={n.url} target="_blank" rel="noopener noreferrer">{n.title}</a><small>{n.from}, saved {when(n.at)}</small></span><button type="button" aria-label={`Take “${n.title}” off the list`} onClick={() => off(n.url)}>Remove</button></li>)}</ul>;
}

/** The graphics card: games and solvers go before the local models by themselves, and this is the switch by hand. */
function GraphicsCard() {
  const [card, setCard] = useState<Card | null>(null), [why, setWhy] = useState("");
  const read = useCallback(async () => { try { setCard(await readCard()); setWhy(""); } catch (e) { setWhy((e as Error).message); } }, []);
  useEffect(() => { void read(); const t = setInterval(read, 5000); return () => clearInterval(t); }, [read]);
  const put = async (paused: boolean) => { try { setCard(await switchCard(paused ? "paused" : "auto")); setWhy(""); } catch (e) { setWhy((e as Error).message); } };
  return (
    <div className={css.rules}>
      <p role={why ? "alert" : undefined}>{why || (card ? cardLine(card) : "One moment…")}</p>
      <label><input type="checkbox" role="switch" checked={card?.manual === "paused"} disabled={!card} onChange={(e) => void put(e.target.checked)} />Pause the local models</label>
      <small>Games, full-screen 3D programs and simulations pause them without this. Work that needs them waits, and goes on two minutes after you close the game.</small>
    </div>
  );
}

function Where({ a, onDone }: { a: Around; onDone: (s: string) => void }) {
  const [name, setName] = useState(""), [found, setFound] = useState<string[] | null>(null), [topics, setTopics] = useState(a.topics.join("\n"));
  const send = async (path: string, body: unknown) => { try { const r = await post<{ said?: string; found?: string[] }>(path, body); if (r.found) setFound(r.found); else { setFound(null); setName(""); onDone(r.said ?? ""); } } catch (e) { onDone((e as Error).message); } };
  return (
    <div className={css.rules}>
      <p>{a.place ? <>{a.place.area || "A place without a name"}{a.place.how === "approximate" ? " (approximate)" : ""}<small>{{ windows: "from Windows’ location service", approximate: "approximate, from your internet address", city: "the city you chose" }[a.place.how]}, {when(a.place.at)}. Only this one place is kept, encrypted.</small></> : a.looking ? "Finding out where you are…" : "I don’t know where you are. Turn on location in Windows, or enter a city."}</p>
      <form onSubmit={(e) => { e.preventDefault(); void send("city", { name }); }}><input type="search" value={name} onChange={(e) => { setName(e.target.value); setFound(null); }} placeholder="Another city" aria-label="Another city" autoComplete="off" /> <button type="submit">Find it</button> {a.city && <button type="button" onClick={() => void send("city", { auto: true })}>Use my location again</button>}</form>
      {found && (found.length ? <div className={css.does}>{found.map((f) => <button key={f} type="button" onClick={() => void send("city", { name, pick: f })}>{f}</button>)}</div> : <small>No city has that name.</small>)}
      <label className={css.topics}>Your topics, one on each line<textarea rows={5} value={topics} onChange={(e) => setTopics(e.target.value)} /></label>
      <button type="button" onClick={() => void send("topics", { topics: topics.split("\n") })}>Save topics</button>
    </div>
  );
}

const Stories = ({ rows, down, none }: { rows: News[]; down: boolean; none: string }) => <>{down && <p className={css.quiet}>The news didn’t answer just now; I’ll try again.</p>}{rows.length ? <ul className={css.list}>{rows.slice(0, 8).map((n) => <li key={n.url}><a href={n.url} target="_blank" rel="noopener noreferrer">{n.title}</a><small>{n.from}, {when(n.at)}</small></li>)}</ul> : !down && <p className={css.quiet}>{none}</p>}</>;

/** What the bell brings: today's briefing, what it rests on, and how it is given. All of it is read from this computer when the page is opened. */
export default function Bell({ onLeave }: { onLeave: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null), { trouble, speaking } = useVoice(), [a, setA] = useState<Around | null>(null), [day, setDay] = useState<Spoken | null>(null), [why, setWhy] = useState(""), [said, setSaid] = useState("");
  const read = useCallback(async () => { try { const [x, d] = await Promise.all([get<Around>("place"), get<Spoken>("spoken")]); setA(x); setDay(d); setWhy(""); } catch (e) { setWhy((e as Error).message); } }, []);
  const waiting = !!day?.waiting || !!a?.looking;
  useEffect(() => { const d = dialog.current!; if (!d.open) d.showModal(); document.body.dataset.reading = "1"; void read(); return () => { delete document.body.dataset.reading; }; }, [read]);
  useEffect(() => { const t = setInterval(read, waiting ? 2500 : 60_000); return () => clearInterval(t); }, [read, waiting]);
  useEffect(() => { if (!said) return; const t = setTimeout(() => setSaid(""), 8000); return () => clearTimeout(t); }, [said]);
  const brief = () => { void speak("daily", day!.text); void post("spoken", { day: day!.day }).catch(() => {}); }; // told, so that "that article" can mean one of its headlines
  const amounts = async () => { if (speaking === "amounts") return stop(); try { void speak("amounts", (await post<{ text: string }>("amounts", {})).text); } catch (e) { setSaid((e as Error).message); } };
  const time = (at: number) => new Date(at * 1000).toLocaleString("en-US", { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZone: a?.place?.zone || undefined }), only = (at: number) => new Date(at * 1000).toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric", timeZone: a?.place?.zone || undefined });
  return (
    <dialog ref={dialog} className={css.view} aria-labelledby="bell-title" onCancel={(e) => { e.preventDefault(); onLeave(); }} onKeyDown={(e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); onLeave(); } }}>
      <article className={css.slate}>
        <header className={css.head}><h2 id="bell-title">Merlin</h2><nav />{speaking && <button type="button" onClick={stop}>Stop speaking</button>}<button type="button" onClick={onLeave}>Close</button></header>
        <div className={css.body} tabIndex={-1}>
          {(why || trouble) && <p role="alert" className={css.missing}>{why || trouble}</p>}
          <section className={css.wide}><h3>Today</h3>{day ? day.lines.map((l, i) => <p key={i} className={css.words}>{l.text}</p>) : !why && <p className={css.quiet}>One moment…</p>}{waiting && <p className={css.busy}>I’m still reading the weather and the news…</p>}
            <div className={css.does}><button type="button" className={css.main} disabled={!day} onClick={() => (speaking === "daily" ? stop() : brief())}>{speaking === "daily" ? "Stop" : "Brief me"}</button><button type="button" onClick={amounts}>{speaking === "amounts" ? "Stop" : "Read the amounts aloud"}</button></div></section>
          {a && <div className={css.two}>
            <section><h3>Weather</h3>{a.warnings.map((w) => <details key={w.title} className={css.missing}><summary>{w.title}</summary><p>{w.text}</p></details>)}{a.read.weather.down && <p className={css.quiet}>The weather service didn’t answer just now; I’ll try again.</p>}
              {a.weather.length > 0 ? <><table><tbody>{a.weather.map((w) => <tr key={w.name}><th scope="row">{w.name}<small>{w.short}, wind {w.wind}{w.rain ? `, ${w.rain}% chance of rain` : ""}</small></th><td>{w.low != null && `${w.low} to `}{w.degrees}°{w.unit}</td></tr>)}</tbody></table><p className={css.quiet}>{a.weather[0].by}, read {when(a.read.weather.ok)}.{a.place && a.place.country !== "US" && " Weather warnings are only known in the United States."}</p></> : !a.read.weather.down && <p className={css.quiet}>None yet.</p>}</section>
            <section><h3>Your calendar</h3>{!a.calendar ? <p className={css.quiet}>Not connected. In Google Calendar on a computer, open Settings, pick your calendar, then “Integrate calendar”, and copy the “Secret address in iCal format”. Paste it in the vault (the steel door on the right wall), under Settings.</p> : <>{a.read.calendar.down && <p className={css.quiet}>Google didn’t answer, or the address is no longer right.</p>}{a.events.length ? <table><tbody>{a.events.slice(0, 10).map((e, i) => <tr key={i}><th scope="row">{e.title}{e.where && <small>{e.where}</small>}</th><td>{e.whole ? `${only(e.at)}, all day` : time(e.at)}</td></tr>)}</tbody></table> : !a.read.calendar.down && <p className={css.quiet}>Nothing in the next two weeks.</p>}<p className={css.quiet}>Read {when(a.read.calendar.ok)}{a.place?.zone && `, in the time of ${a.place.zone.split("/").pop()!.replace(/_/g, " ")}`}. Google can take a few hours to pass on a change.</p></>}</section>
            <section><h3>News near you</h3><Stories rows={a.near} down={a.read.near_news.down} none={a.place?.area ? "Nothing in the last 24 hours." : "I need to know where you are first."} /></section>
            <section><h3>Your topics</h3><Stories rows={a.mine} down={a.read.topics.down} none="Nothing in the last 24 hours." /></section>
            <section><h3>Where you are, and your topics</h3><Where key={a.topics.join()} a={a} onDone={(s) => { setSaid(s); void read(); }} /></section>
            <section><h3>Saved for later</h3><Later onDone={setSaid} /></section>
            <section><h3>How they talk</h3><Manner /></section>
            <section><h3>Graphics card</h3><GraphicsCard /></section>
          </div>}
          {!a && <><section><h3>How they talk</h3><Manner /></section><section><h3>Graphics card</h3><GraphicsCard /></section></>}
        </div>
        <p role="status" className={css.said} data-shown={!!said}>{said}</p>
      </article>
    </dialog>
  );
}
