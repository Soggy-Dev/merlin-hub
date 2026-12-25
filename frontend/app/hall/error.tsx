"use client";

import { useEffect, useState } from "react";
import { broke } from "@/components/hall/broke";
import styles from "./hall.module.css";

/** In place of the hall or of light mode when their page has failed. The first time it loads itself anew; after that the owner does. */
export default function Broken({ error }: { error: Error & { digest?: string } }) {
  const [asks, setAsks] = useState(false);
  useEffect(() => {
    let gone = false;
    void broke("error", `${error.name}: ${error.message} ${error.stack?.split("\n").slice(1, 4).join(" ") ?? ""}`).then((again) => { if (gone) return; if (again) location.reload(); else setAsks(true); });
    return () => { gone = true; };
  }, [error]);
  return (
    <main className={styles.broken} role="alert">
      <p>{asks ? "The hall has stopped on an error. Nothing is lost: your entries are kept by the hub." : "One moment, Sir. The hall is opening again."}</p>
      {asks && <button type="button" onClick={() => location.reload()}>Open the hall again</button>}
    </main>
  );
}
