"use client";

import { useEffect, useRef, useState } from "react";
import { Reading } from "@/components/hall/Gear";
import { loudness, open, useHearing, verdict, weigh, which, type Ear } from "@/components/hall/ears";
import css from "@/components/hall/mic.module.css";

/** The recorder on its own: fifteen sentences, through the microphone and the filters the hall itself uses. They go to the briefing program on this computer and nowhere else. */
export default function Recorder() {
  const mic = which(useHearing()), taken = useRef<Float32Array[] | null>(null), bar = useRef<HTMLElement>(null);
  const [name, setName] = useState(""), [why, setWhy] = useState(""), [level, setLevel] = useState(""), [again, setAgain] = useState(0);
  useEffect(() => {
    let shut = false, ear: Ear | null = null; const lately: Float32Array[] = [];
    void open((f) => {
      lately.push(f); if (lately.length > 70) lately.shift();
      if (taken.current && taken.current.length < 600) taken.current.push(f);
      if (bar.current) bar.current.style.transform = `scaleX(${Math.max(0, Math.min(1, (20 * Math.log10(Math.max(1e-6, loudness(f))) + 60) / 60)).toFixed(3)})`;
      const w = weigh(lately); setLevel(w.silent ? "Silent" : verdict(w));
    }, () => { if (!shut) setAgain((n) => n + 1); }).then((e) => { if (shut) return e.close(); ear = e; setName(e.name); setWhy(""); }, (e: Error) => { if (!shut) setWhy(e.message); });
    return () => { shut = true; ear?.close(); };
  }, [mic, again]);
  return (
    <main style={{ minHeight: "100vh", background: "#140b06", display: "grid", justifyItems: "center", padding: 24 }}>
      <div className={css.panel} style={{ position: "static", width: "min(760px, 100%)", maxHeight: "none", transform: "none" }}>
        <h1 style={{ fontSize: 28, margin: "0 0 8px" }}>Your voice</h1>
        {why ? <p role="alert">{why}</p> : <div className={css.row}><span>{name || "Opening the microphone"}</span><div className={css.meter}><i ref={bar} /></div><b className={css.verdict}>{level}</b></div>}
        {name && <Reading again={mic} record={(on) => { const had = taken.current ?? []; taken.current = on ? [] : null; return had; }} />}
      </div>
    </main>
  );
}
