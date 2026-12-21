import { IM_Fell_Double_Pica } from "next/font/google";

// A 17th-century English book face: the hall's one typeface.
const fell = IM_Fell_Double_Pica({ subsets: ["latin"], weight: "400", style: ["normal", "italic"], variable: "--font-fell" });

export default function HallLayout({ children }: { children: React.ReactNode }) {
  return <div className={fell.variable}>{children}</div>;
}
