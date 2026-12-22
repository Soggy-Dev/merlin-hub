import { Caveat, EB_Garamond, IM_Fell_Double_Pica } from "next/font/google";

// A 17th-century English book face: the hall's one typeface.
const fell = IM_Fell_Double_Pica({ subsets: ["latin"], weight: "400", style: ["normal", "italic"], variable: "--font-fell" });
/** For figures and longer reading: its numerals line up and a 1 cannot be taken for an I. */
const garamond = EB_Garamond({ subsets: ["latin", "latin-ext"], weight: ["400", "500"], style: ["normal", "italic"], variable: "--font-garamond" });

/** What is written by hand: the boards. */
const hand = Caveat({ subsets: ["latin", "latin-ext"], weight: ["500", "600"], variable: "--font-hand" });

export default function HallLayout({ children }: { children: React.ReactNode }) {
  return <div className={`${fell.variable} ${garamond.variable} ${hand.variable}`}>{children}</div>;
}
