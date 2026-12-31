"use client";

import { useEffect, useRef, useState } from "react";
import { useSteady } from "../steady";
import { sizeOf } from "./entry";
import css from "./drop.module.css";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
type Busy = { name: string; at: number; of: number; part: number };

/** Sends one file as it is, and says how far it is. Answers with the entry it went to. */
function send(file: File, to: string, title: string, onPart: (part: number) => void): Promise<string> {
  return new Promise((done, fail) => {
    const r = new XMLHttpRequest(), q = new URLSearchParams({ name: file.name, ...(to ? { submission_id: to } : { title }) });
    r.open("POST", `${API_URL}/api/files?${q}`);
    r.setRequestHeader("Content-Type", "application/octet-stream");
    r.upload.onprogress = (e) => e.lengthComputable && onPart(e.loaded / e.total);
    r.onerror = () => fail(new Error("the hub can’t be reached"));
    r.onload = () => {
      let said: { submission_id?: string; detail?: unknown } = {};
      try { said = JSON.parse(r.responseText); } catch { /* not the hub's own words */ }
      if (r.status < 300 && said.submission_id) done(said.submission_id); else fail(new Error(typeof said.detail === "string" ? said.detail : `the hub answered ${r.status}`));
    };
    r.send(file);
  });
}

/** Files dragged onto the window go to M.E.R.L.I.N.: to the entry that is open, or into a new one. A file dropped anywhere never replaces the page, as it would by itself. */
export default function Drop({ entry, away, onSay, onDone }: { entry: { id: string; name: string } | null; away: boolean; onSay: (text: string) => void; onDone: () => void }) {
  const [over, setOver] = useState(false), [busy, setBusy] = useState<Busy | null>(null), deep = useRef(0), working = useRef(false);
  const take = useSteady(async (files: File[], folders: number) => {
    if (working.current) return onSay("The last files are still on their way. Drop these again in a moment.");
    if (!files.length) return onSay(folders ? "A folder can’t be added as it is. Make a ZIP of it first." : "There was no file in that.");
    working.current = true;
    const wrong: string[] = [], title = files.length === 1 ? "" : `${files.length} files: ${files.map((f) => f.name).join(", ")}`.slice(0, 180);
    let to = entry?.id ?? "", sent = 0;
    for (const [i, f] of files.entries()) {
      setBusy({ name: f.name, at: i + 1, of: files.length, part: 0 });
      try { to = await send(f, to, title, (part) => setBusy({ name: f.name, at: i + 1, of: files.length, part })); sent++; } catch (e) { wrong.push(`${f.name}: ${(e as Error).message}`); }
    }
    working.current = false; setBusy(null); onDone();
    const what = sent === 1 && files.length === 1 ? `${files[0].name} (${sizeOf(files[0].size)}) is` : `${sent} of ${files.length} files are`;
    onSay(`${sent ? `${what} with Merlin now. Your AIs can open ${sent === 1 ? "it" : "them"}.` : ""}${wrong.length ? ` Not added: ${wrong.join("; ")}` : ""}`.trim());
  });
  useEffect(() => {
    const has = (e: DragEvent) => !!e.dataTransfer?.types.includes("Files");
    const enter = (e: DragEvent) => { if (!has(e)) return; e.preventDefault(); deep.current++; setOver(true); };
    const move = (e: DragEvent) => { if (!has(e)) return; e.preventDefault(); e.dataTransfer!.dropEffect = away ? "none" : "copy"; };
    const leave = (e: DragEvent) => { if (has(e) && --deep.current <= 0) { deep.current = 0; setOver(false); } };
    const drop = (e: DragEvent) => {
      if (!has(e)) return;
      e.preventDefault(); deep.current = 0; setOver(false);
      if (away) return;
      const items = [...e.dataTransfer!.items].filter((i) => i.kind === "file"), folders = items.filter((i) => i.webkitGetAsEntry?.()?.isDirectory).length;
      void take(items.filter((i) => !i.webkitGetAsEntry?.()?.isDirectory).flatMap((i) => i.getAsFile() ?? []), folders);
    };
    window.addEventListener("dragenter", enter); window.addEventListener("dragover", move); window.addEventListener("dragleave", leave); window.addEventListener("drop", drop);
    return () => { window.removeEventListener("dragenter", enter); window.removeEventListener("dragover", move); window.removeEventListener("dragleave", leave); window.removeEventListener("drop", drop); };
  }, [away, take]);
  return (
    <>
      {over && !away && <div className={css.over} aria-hidden><p>Drop it for Merlin<small>{entry ? `It is added to “${entry.name}”` : "It becomes a new entry"}</small></p></div>}
      {busy && <div className={css.busy} role="status"><p>{busy.part < 1 ? "Adding" : "Checking"} {busy.name}{busy.of > 1 && ` (${busy.at} of ${busy.of})`}</p><i aria-hidden><b style={{ transform: `scaleX(${busy.part})` }} /></i></div>}
    </>
  );
}
