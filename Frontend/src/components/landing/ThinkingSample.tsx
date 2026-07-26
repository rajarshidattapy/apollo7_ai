"use client";

import { useEffect, useState } from "react";

const lines = [
  "Analysing screenplay structure…",
  "Checking emotional continuity across Scene 4–6…",
  "Delegating visual correction to Visual Agent…",
  "Evaluating pacing against Director score 91…",
  "Confidence on character consistency: 98%.",
];

/** Director thinking stream sample — replaces spinner narrative. */
export function ThinkingSample() {
  const [index, setIndex] = useState(0);

  useEffect(() => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce) return;
    const id = window.setInterval(
      () => setIndex((i) => (i + 1) % lines.length),
      2800,
    );
    return () => window.clearInterval(id);
  }, []);

  return (
    <div className="border border-line bg-charcoal p-5 cutout">
      <div className="flex items-center justify-between gap-3">
        <p className="font-mono text-[9px] uppercase tracking-[0.2em] text-arena-sun">
          Director stream
        </p>
        <span className="relative flex h-2 w-2">
          <span className="absolute inline-flex h-full w-full animate-pulse-ring rounded-full bg-arena-sun" />
          <span className="relative inline-flex h-2 w-2 rounded-full bg-arena-sun" />
        </span>
      </div>
      <p
        key={lines[index]}
        className="mt-5 min-h-[4.5rem] animate-think-fade font-display text-2xl leading-snug text-paper md:text-3xl"
      >
        {lines[index]}
      </p>
      <div className="mt-6 flex items-end justify-between border-t border-line pt-4">
        <div>
          <p className="font-mono text-[9px] uppercase tracking-[0.16em] text-muted">
            Confidence
          </p>
          <p className="font-display text-3xl text-paper">89%</p>
        </div>
        <svg width="56" height="56" viewBox="0 0 56 56" aria-hidden>
          <circle
            cx="28"
            cy="28"
            r="22"
            fill="none"
            stroke="#2a2a2a"
            strokeWidth="3"
          />
          <circle
            cx="28"
            cy="28"
            r="22"
            fill="none"
            stroke="#d4722a"
            strokeWidth="3"
            strokeDasharray={`${2 * Math.PI * 22}`}
            strokeDashoffset={`${2 * Math.PI * 22 * (1 - 0.89)}`}
            transform="rotate(-90 28 28)"
            className="animate-heartbeat"
          />
        </svg>
      </div>
    </div>
  );
}
