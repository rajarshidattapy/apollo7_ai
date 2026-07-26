import { Cormorant_Garamond, DM_Sans, Azeret_Mono } from "next/font/google";

/** Shared marketing typefaces — import only from server layouts. */
export const arenaDisplay = Cormorant_Garamond({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-arena-display",
  display: "swap",
  fallback: ["Georgia", "Times New Roman", "serif"],
});

export const arenaBody = DM_Sans({
  subsets: ["latin"],
  weight: ["300", "400", "500", "600"],
  variable: "--font-arena-body",
  display: "swap",
  fallback: ["Helvetica Neue", "Arial", "sans-serif"],
});

export const arenaMono = Azeret_Mono({
  subsets: ["latin"],
  weight: ["400", "500"],
  variable: "--font-arena-mono",
  display: "swap",
  fallback: ["ui-monospace", "monospace"],
});
