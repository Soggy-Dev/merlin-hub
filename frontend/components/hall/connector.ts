import { useEffect, useState } from "react";

const SOON = 12_000, LATER = 120_000;
/** True once the public address has failed twice in a row, so neither a start still under way nor one lost request raises the alarm. */
export function useConnectorDown(ready: boolean): boolean {
  const [down, setDown] = useState(false);
  useEffect(() => {
    if (!ready) return;
    let gone = false, misses = 0, timer: ReturnType<typeof setTimeout>;
    const look = async () => {
      let starting = false, state = "";
      try {
        const boot = await (await fetch("/hall/boot", { cache: "no-store" })).json(); starting = !!boot.step && boot.step !== "Ready" && !boot.error;
        if (!starting) state = (await (await fetch("/hall/connector", { cache: "no-store" })).json()).state;
      } catch { /* the hall's own server is away: that says nothing about the connector */ }
      if (gone || state === "none") return;
      if (state) misses = state === "offline" ? misses + 1 : 0;
      setDown(misses > 1);
      timer = setTimeout(look, starting || misses ? SOON : LATER);
    };
    timer = setTimeout(look, 3000);
    return () => { gone = true; clearTimeout(timer); };
  }, [ready]);
  return down;
}
