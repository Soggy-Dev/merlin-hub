import { Caveat, IM_Fell_Double_Pica } from "next/font/google";
import localFont from "next/font/local";

// A 17th-century English book face: the hall's one typeface.
const fell = IM_Fell_Double_Pica({ subsets: ["latin"], weight: "400", style: ["normal", "italic"], variable: "--font-fell" });
/** For figures and longer reading: its numerals line up and a 1 cannot be taken for an I. */
// Its files lie beside this one (EB Garamond, variable from 400 to 500, OFL), so nothing has to be fetched for it. Three parts, as Google cuts them: a browser only loads the letters it needs.
const latin = localFont({ src: [{ path: "./fonts/eb-garamond-latin.woff2", weight: "400 500", style: "normal" }, { path: "./fonts/eb-garamond-latin-italic.woff2", weight: "400 500", style: "italic" }], adjustFontFallback: false, declarations: [{ prop: "unicode-range", value: "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD" }] });
const more = localFont({ src: [{ path: "./fonts/eb-garamond-latin-ext.woff2", weight: "400 500", style: "normal" }, { path: "./fonts/eb-garamond-latin-ext-italic.woff2", weight: "400 500", style: "italic" }], adjustFontFallback: false, preload: false, declarations: [{ prop: "unicode-range", value: "U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C4,U+2113,U+2C60-2C7F,U+A720-A7FF" }] });
const greek = localFont({ src: [{ path: "./fonts/eb-garamond-greek.woff2", weight: "400 500", style: "normal" }, { path: "./fonts/eb-garamond-greek-italic.woff2", weight: "400 500", style: "italic" }], adjustFontFallback: false, preload: false, declarations: [{ prop: "unicode-range", value: "U+0370-0377,U+037A-037F,U+0384-038A,U+038C,U+038E-03A1,U+03A3-03FF" }] });
const garamond = { "--font-garamond": [latin, more, greek].map((f) => f.style.fontFamily).join(", ") } as React.CSSProperties;

/** What is written by hand: the boards. */
const hand = Caveat({ subsets: ["latin", "latin-ext"], weight: ["500", "600"], variable: "--font-hand" });

export default function HallLayout({ children }: { children: React.ReactNode }) {
  return <div className={`${fell.variable} ${hand.variable}`} style={garamond}>{children}</div>;
}
