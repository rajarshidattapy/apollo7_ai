"use client";

import { useSessionProduction } from "@/lib/mock/use-session-production";
import { thinkingStream } from "@/lib/mock/dashboard";
import { useEffect, useState } from "react";

export function DirectorStrip() {
  const { production } = useSessionProduction();
  const [index, setIndex] = useState(0);

  const lines =
    production?.director.stream?.length
      ? production.director.stream
      : thinkingStream.map((t) => t.text);

  useEffect(() => {
    setIndex(0);
  }, [production?.id, production?.tick, production?.stage]);

  useEffect(() => {
    const reduce =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce) return;

    const id = window.setInterval(() => {
      setIndex((i) => (i + 1) % lines.length);
    }, 3200);
    return () => window.clearInterval(id);
  }, [lines.length]);

  const line = lines[index % lines.length] ?? lines[0];

  return (
    <div className="flex items-center gap-4 border-y border-arena-line-dark bg-arena-charcoal px-6 py-4 md:px-10">
      <div className="flex items-center gap-2">
        <span className="relative flex h-2 w-2">
          <span className="absolute inline-flex h-full w-full animate-pulse-ring rounded-full bg-arena-sun opacity-60" />
          <span className="relative inline-flex h-2 w-2 rounded-full bg-arena-sun" />
        </span>
        <span className="font-mono text-[10px] uppercase tracking-[0.2em] text-arena-sun">
          Director thinking
        </span>
      </div>
      <div className="h-4 w-px bg-arena-line-dark" />
      <p
        key={`${production?.tick}-${line}`}
        className="animate-think-fade flex-1 truncate font-display text-lg text-arena-parchment md:text-xl"
      >
        {line}
      </p>
      {production ? (
        <span className="hidden font-mono text-[10px] uppercase tracking-[0.16em] text-arena-sepia sm:inline">
          {production.director.confidence}% confidence
        </span>
      ) : (
        <span className="hidden font-mono text-[10px] uppercase tracking-[0.16em] text-arena-sepia sm:inline">
          Idle
        </span>
      )}
    </div>
  );
}
