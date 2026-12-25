"use client";

import { useState } from "react";
import { askGrok } from "@/components/audit";
import styles from "@/app/hall/hall.module.css";

/** On Grok's card: a question it looks up on the web. The answer becomes an entry, so nothing is lost when the card is closed. `busy`: the question it is at work on. */
export default function AskGrok({ busy, wrong, onAsk }: { busy: string; wrong: string; onAsk: (question: string) => void }) {
  const [text, setText] = useState(""), ready = text.trim().split(/\s+/).length > 2 && !busy;
  const send = () => { if (ready) { onAsk(text.trim()); setText(""); } };
  return (
    <form className={styles.look} onSubmit={(e) => { e.preventDefault(); send(); }}>
      <label htmlFor="ask-grok">Have Grok look something up</label>
      <textarea id="ask-grok" rows={3} maxLength={600} value={text} disabled={!!busy} placeholder="Best motors for a 25 kg VTOL?" onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }} />
      <button type="submit" disabled={!ready}>{busy ? "Searching…" : "Ask Grok"}</button>
      <p role="status">{busy ? `It takes about a minute: “${busy}”` : wrong || "Grok keeps what you send. Leave your own designs and money out."}</p>
    </form>
  );
}

/** Sends the question and tells how it went. A second one waits until the first is answered. */
export function useGrok(tell: (text: string) => void, onDone: () => void) {
  const [busy, setBusy] = useState(""), [wrong, setWrong] = useState("");
  const ask = async (question: string) => {
    if (busy) return tell("Grok is still busy with your last question.");
    setBusy(question); setWrong("");
    const got = await askGrok(question);
    setBusy("");
    if (got.why) { setWrong(got.why); tell(`Grok didn’t answer. ${got.why}`); } else { tell(got.notice || "Grok’s answer is in."); onDone(); }
  };
  return { busy, wrong, ask };
}
