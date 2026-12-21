"use client";

import { useEffect, useState } from "react";

const LINES = [
  "Lighting the torches...",
  "Setting the Round Table...",
  "Binding the orb to the hall...",
  "The knights are seated.",
];

// Short intro, once per browser session. Click or press a key to skip.
export default function BootSequence() {
  const [step, setStep] = useState(-1); // -1: not shown
  const [leaving, setLeaving] = useState(false);

  useEffect(() => {
    if (location.pathname.startsWith("/hall")) return; // the new hall opens straight onto the scene
    if (sessionStorage.getItem("merlin-boot") || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    sessionStorage.setItem("merlin-boot", "1");
    setStep(0);
  }, []);

  useEffect(() => {
    if (step < 0) return;
    if (step >= LINES.length) {
      setLeaving(true);
      const t = setTimeout(() => setStep(-1), 700);
      return () => clearTimeout(t);
    }
    const t = setTimeout(() => setStep((s) => s + 1), 480);
    return () => clearTimeout(t);
  }, [step]);

  useEffect(() => {
    if (step < 0) return;
    const skip = () => setStep(LINES.length);
    window.addEventListener("keydown", skip);
    return () => window.removeEventListener("keydown", skip);
  }, [step]);

  if (step < 0) return null;
  return (
    <div
      onClick={() => setStep(LINES.length)}
      className={`fixed inset-0 z-[100] flex flex-col items-center justify-center bg-[#050403] transition-opacity duration-700 ${leaving ? "opacity-0" : "opacity-100"}`}
    >
      <div className="boot-orb" />
      <p className="font-display mt-10 text-lg tracking-[0.5em] text-[#b98a4e]">M.E.R.L.I.N.</p>
      <div className="mt-5 h-20 text-center text-xs leading-6 text-stone-400">
        {LINES.slice(0, step + 1).map((l, i) => (
          <p key={l} className={i === step ? "text-stone-200" : ""}>{l}</p>
        ))}
      </div>
    </div>
  );
}
