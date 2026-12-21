import type { Metadata } from "next";
import { Cinzel } from "next/font/google";
import "./globals.css";
import Cursor from "@/components/Cursor";
import BootSequence from "@/components/BootSequence";

const display = Cinzel({ subsets: ["latin"], weight: ["500", "700"], variable: "--font-display" });

export const metadata: Metadata = {
  title: "M.E.R.L.I.N. — The Round Table",
  description: "Multi-agent Executive Reasoning, Logistics and Intelligence Network",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={display.variable}>
      <body className="min-h-screen antialiased">
        <BootSequence />
        <Cursor />
        {children}
      </body>
    </html>
  );
}
