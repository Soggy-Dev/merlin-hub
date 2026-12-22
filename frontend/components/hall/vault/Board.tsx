"use client";

import { Component, useEffect, useRef, useState, type ReactNode } from "react";
import css from "./vault.module.css";

export function Broken({ why, onRetry, children }: { why?: string; onRetry: () => unknown; children?: ReactNode }) {
  const [busy, setBusy] = useState(false), here = useRef(true);
  useEffect(() => { here.current = true; return () => { here.current = false; }; }, []);
  const retry = async () => { setBusy(true); try { await onRetry(); } finally { if (here.current) setBusy(false); } };
  return <section role="alert" className={css.missing}><h3>This board couldn’t load</h3><p>{why || "Something in it went wrong. Your accounts and connections are not affected."}</p><p className={css.does}><button type="button" className={css.main} disabled={busy} onClick={retry}>{busy ? "Trying…" : "Retry"}</button>{children}</p></section>;
}

/** In place of a whole page that broke: the same words, in a window that can be left. */
function Fallen({ name, onRetry, onLeave }: { name: string; onRetry: () => unknown; onLeave: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => { const d = dialog.current!; if (!d.open) d.showModal(); }, []);
  return <dialog ref={dialog} className={css.view} aria-label={name} onCancel={(e) => { e.preventDefault(); onLeave(); }}><article className={css.slate}><header className={css.head}><h2>{name}</h2></header><div className={css.body}><Broken onRetry={onRetry}><button type="button" onClick={onLeave}>Leave</button></Broken></div></article></dialog>;
}

/** Whatever breaks inside stays inside: the rest of the vault, and the hall, go on. With `onLeave` it stands for a whole page. */
export class Board extends Component<{ children: ReactNode; name: string; onRetry?: () => unknown; onLeave?: () => void }, { broken: Error | null }> {
  state = { broken: null as Error | null };
  static getDerivedStateFromError(broken: Error) { return { broken }; }
  retry = async () => {
    if (this.state.broken?.name === "ChunkLoadError") return location.reload(); // the page's code itself didn't arrive, and only a new page asks for it again
    await this.props.onRetry?.(); this.setState({ broken: null });
  };
  render() {
    if (!this.state.broken) return this.props.children;
    return this.props.onLeave ? <Fallen name={this.props.name} onRetry={this.retry} onLeave={this.props.onLeave} /> : <Broken onRetry={this.retry} />;
  }
}
