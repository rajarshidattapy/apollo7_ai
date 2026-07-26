import type { Metadata } from "next";
import { arenaBody, arenaDisplay, arenaMono } from "@/lib/arena-fonts";
import "../(marketing)/arena.css";

export const metadata: Metadata = {
  title: "Apollo7 — Judges Briefing",
  description:
    "Problem, solution, and demo for the Apollo7 cinematic operating system.",
};

export default function SlidesLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div
      className={`arena ${arenaDisplay.variable} ${arenaBody.variable} ${arenaMono.variable} min-h-screen bg-arena-charcoal font-arena-sans font-light text-arena-parchment antialiased`}
    >
      {children}
    </div>
  );
}
