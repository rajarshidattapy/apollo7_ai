"use client";

import type { ActivityCueModel } from "@/lib/mock/canvas-from-production";

export function ActivityCue({ cue }: { cue: ActivityCueModel }) {
  const isUser = cue.kind === "user";
  const isAgent = cue.kind === "agent";

  return (
    <div
      className={`pointer-events-auto absolute left-3 top-[4.75rem] z-20 w-[200px] border ${
        isUser
          ? "border-arena-sun bg-arena-sun/15"
          : isAgent
            ? "border-arena-line-dark bg-arena-charcoal/90"
            : "border-arena-line-dark bg-arena-charcoal/80"
      } p-2 backdrop-blur-sm cutout`}
      role="status"
      aria-live="polite"
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-1.5">
          {isAgent ? (
            <span className="relative flex h-1.5 w-1.5 shrink-0">
              <span className="absolute inline-flex h-full w-full animate-pulse-ring rounded-full bg-arena-sun" />
              <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-arena-sun" />
            </span>
          ) : isUser ? (
            <span className="h-1.5 w-1.5 shrink-0 bg-arena-sun" />
          ) : (
            <span className="h-1.5 w-1.5 shrink-0 bg-arena-sepia" />
          )}
          <p
            className={`truncate font-mono text-[8px] uppercase tracking-[0.14em] ${
              isUser ? "text-arena-sun" : "text-arena-sepia"
            }`}
          >
            {cue.label}
          </p>
        </div>
        <p className="shrink-0 font-display text-base leading-none text-arena-parchment">
          {cue.progress}
          <span className="text-[10px] text-arena-sepia">%</span>
        </p>
      </div>

      <p className="mt-1.5 line-clamp-2 text-[11px] leading-snug text-arena-parchment/90">
        {cue.detail}
      </p>

      <div className="mt-1.5 h-0.5 w-full overflow-hidden bg-arena-line-dark">
        <div
          className={`h-full transition-[width] duration-700 ease-out ${
            isUser ? "bg-arena-sun" : "bg-arena-parchment/70"
          }`}
          style={{ width: `${Math.max(4, Math.min(100, cue.progress))}%` }}
        />
      </div>

      {isUser ? (
        <p className="mt-1.5 font-mono text-[8px] uppercase tracking-[0.12em] text-arena-sun">
          Director panel below →
        </p>
      ) : null}
    </div>
  );
}
