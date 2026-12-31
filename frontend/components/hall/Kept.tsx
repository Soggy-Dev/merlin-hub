"use client";

import { useEffect, useState } from "react";
import { readKept, setExportTopic, setHold, type Kept as State } from "../guard";
import { useTopics } from "../topics";
import css from "./mic.module.css";

/** In Settings: which topics stay on this computer, and whether entries are held back by their words. All of it is off until the owner switches it on. */
export default function Kept() {
  const topics = useTopics(), [now, setNow] = useState<State | null>(null), [wrong, setWrong] = useState("");
  const go = async (what: Promise<Partial<State>>) => { try { const got = await what; setWrong(""); setNow((n) => ({ topics: [], hold: false, ...n, ...got })); } catch (e) { setWrong((e as Error).message); } };
  useEffect(() => { void go(readKept()); }, []);
  const on = now ? topics.filter((t) => now.topics.includes(t.id)).map((t) => t.name) : [];
  return (
    <section><h3>Export controlled</h3>
      {now && <>
        <small>{on.length ? `On for ${on.join(", ")}. Claude, ChatGPT and the others can’t open anything there.` : "Off for every topic. Claude, ChatGPT and the others can open all of it, except a single entry you switch on yourself."}</small>
        {topics.map((t) => <label key={t.id} className={css.tick}><input type="checkbox" role="switch" checked={now.topics.includes(t.id)} onChange={(e) => void go(setExportTopic(t.id, e.target.checked))} />Keep all of {t.name} on this computer</label>)}
        <label className={css.tick}><input type="checkbox" role="switch" checked={now.hold} onChange={(e) => void go(setHold(e.target.checked))} />Ask me about entries that mention ITAR, EAR or the military</label>
      </>}
      {wrong && <p role="alert" className={css.note}>{wrong}</p>}
    </section>
  );
}
