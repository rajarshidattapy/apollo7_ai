"use client";

import type { ActivityCueModel } from "@/lib/mock/canvas-from-production";

export function ActivityCue({ cue }: { cue: ActivityCueModel }) {
  const isUser = cue.kind === "user";
  const isAgent = cue.kind === "agent";

  return (
    <div
      className={`pointer-events-auto absolute left-3 top-[4.75rem] z-20 w-[200px] border ${
        isUser
          ? "border-accent bg-accent/15"
          : isAgent
            ? "border-line bg-ink/90"
            : "border-line bg-ink/80"
      } p-2 backdrop-blur-sm cutout`}
      role="status"
      aria-live="polite"
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-1.5">
          {isAgent ? (
            <span className="relative flex h-1.5 w-1.5 shrink-0">
              <span className="absolute inline-flex h-full w-full animate-pulse-ring rounded-full bg-accent" />
              <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-accent" />
            </span>
          ) : isUser ? (
            <span className="h-1.5 w-1.5 shrink-0 bg-accent" />
          ) : (
            <span className="h-1.5 w-1.5 shrink-0 bg-muted" />
          )}
          <p
            className={`truncate font-mono text-[8px] uppercase tracking-[0.14em] ${
              isUser ? "text-accent" : "text-muted"
            }`}
          >
            {cue.label}
          </p>
        </div>
        <p className="shrink-0 font-display text-base leading-none text-paper">
          {cue.progress}
          <span className="text-[10px] text-muted">%</span>
        </p>
      </div>

      <p className="mt-1.5 line-clamp-2 text-[11px] leading-snug text-paper/90">
        {cue.detail}
      </p>

      <div className="mt-1.5 h-0.5 w-full overflow-hidden bg-line">
        <div
          className={`h-full transition-[width] duration-700 ease-out ${
            isUser ? "bg-accent" : "bg-paper/70"
          }`}
          style={{ width: `${Math.max(4, Math.min(100, cue.progress))}%` }}
        />
      </div>

      {isUser ? (
        <p className="mt-1.5 font-mono text-[8px] uppercase tracking-[0.12em] text-accent">
          Director panel below →
        </p>
      ) : null}
    </div>
  );
}
