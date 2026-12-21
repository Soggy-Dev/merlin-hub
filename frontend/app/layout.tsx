import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "M.E.R.L.I.N. — The Round Table",
  description: "Multi-agent Executive Reasoning, Logistics and Intelligence Network",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
