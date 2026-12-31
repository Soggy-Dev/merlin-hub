"use client";

import { useEffect } from "react";
import css from "./undo.module.css";

/** Something that was just done, or that did not work. `undo` takes it back. `over`: it is also shown while a board is open. */
export interface Note { key: number; text: string; undo?: () => void; over?: boolean }

/** A strip of parchment at the bottom of the window. Its lower edge smoulders away; when that is over, so is the chance to undo. Pointing at it holds the fire. */
export default function Undo({ note, onGone, small = false }: { note: Note | null; onGone: () => void; small?: boolean }) {
  const undo = note?.undo;
  useEffect(() => {
    if (!undo) return;
    const key = (e: KeyboardEvent) => { if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === "z" && !(e.target as HTMLElement).closest?.("input, textarea")) { e.preventDefault(); undo(); } };
    window.addEventListener("keydown", key); return () => window.removeEventListener("keydown", key);
  }, [undo]);
  return (
    <div className={css.place} role="status">
      {note && <div key={note.key} className={css.strip} data-small={small}><p>{note.text}</p>{undo && <button type="button" onClick={undo}>Undo</button>}<i aria-hidden onAnimationEnd={onGone} /></div>}
    </div>
  );
}
