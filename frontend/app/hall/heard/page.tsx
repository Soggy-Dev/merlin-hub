import type { Metadata } from "next";
import { Lately } from "@/components/hall/Lately";
import css from "@/components/hall/mic.module.css";

export const metadata: Metadata = { title: "Last heard" };

/** What he heard last, on its own page. The same list is under the gear. */
export default function Heard() {
  return (
    <main style={{ minHeight: "100vh", background: "#140b06", display: "grid", justifyItems: "center", alignContent: "start", padding: 24 }}>
      <div className={css.panel} style={{ position: "static", width: "min(760px, 100%)", maxHeight: "none", transform: "none", color: "#ffe0ad", fontFamily: "var(--font-garamond), Georgia, serif", fontSize: 18 }}>
        <h1 style={{ fontSize: 28, margin: "0 0 8px" }}>Last heard</h1>
        <Lately />
      </div>
    </main>
  );
}
