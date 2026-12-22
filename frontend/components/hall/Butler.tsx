"use client";

import { useEffect, useRef } from "react";
import { speak, stop, tune, useVoice } from "./voice";
import css from "./vault/vault.module.css";

function Manner() {
  const { manner: m, speaking } = useVoice();
  if (!m) return <p className={css.missing}>The briefing program isn’t answering. Start M.E.R.L.I.N from its desktop icon.</p>;
  if (!m.here) return <p className={css.missing}>The voice isn’t installed on this computer, so everything stays in writing.</p>;
  return (
    <div className={css.rules}>
      <fieldset className={css.voices}><legend>Who speaks</legend>{m.choices.map((c) => <div key={c.id}><label><input type="radio" name="voice" checked={m.voice === c.id} onChange={() => void tune({ voice: c.id })} />{c.name}</label><button type="button" onClick={() => (speaking === `sample-${c.id}` ? stop() : void speak(`sample-${c.id}`, "", { voice: c.id, sample: true }))}>{speaking === `sample-${c.id}` ? "Stop" : "Listen"}</button></div>)}</fieldset>
      <label><input type="checkbox" role="switch" checked={m.muted} onChange={(e) => void tune({ muted: e.target.checked })} />Mute the voice</label>
      <label>Volume <input type="range" min={0} max={100} step={5} value={m.volume} onChange={(e) => void tune({ volume: Number(e.target.value) })} /> {m.volume}%</label>
      <label><input type="checkbox" checked={m.quiet} onChange={(e) => void tune({ quiet: e.target.checked })} />Quiet hours</label>
      {m.quiet && <label>from <input type="time" value={m.from} onChange={(e) => e.target.value && void tune({ from: e.target.value })} /> to <input type="time" value={m.to} onChange={(e) => e.target.value && void tune({ to: e.target.value })} /></label>}
      <small>In quiet hours nothing is said unless you ask. Escape stops the voice.</small>
    </div>
  );
}

/** What the bell brings. */
export default function Butler({ onLeave }: { onLeave: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null), { trouble, speaking } = useVoice();
  useEffect(() => { const d = dialog.current!; if (!d.open) d.showModal(); document.body.dataset.reading = "1"; return () => { delete document.body.dataset.reading; }; }, []);
  return (
    <dialog ref={dialog} className={css.view} aria-labelledby="butler-title" onCancel={(e) => { e.preventDefault(); onLeave(); }} onKeyDown={(e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); onLeave(); } }}>
      <article className={css.slate}>
        <header className={css.head}><h2 id="butler-title">The butler</h2><nav />{speaking && <button type="button" onClick={stop}>Stop speaking</button>}<button type="button" onClick={onLeave}>Close</button></header>
        <div className={css.body} tabIndex={-1}>{trouble && <p role="alert" className={css.missing}>{trouble}</p>}<section><h3>The voice</h3><Manner /></section></div>
      </article>
    </dialog>
  );
}
