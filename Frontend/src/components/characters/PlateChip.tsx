"use client";

import {
  plateLabel,
  type PlateAngle,
} from "@/lib/mock/session-characters";

export function PlateChip({
  angle,
  filled,
  active,
  required,
  onClick,
}: {
  angle: PlateAngle;
  filled: boolean;
  active: boolean;
  required: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`border px-2.5 py-1.5 font-mono text-[9px] uppercase tracking-[0.12em] transition ${
        active
          ? "border-accent bg-accent/15 text-accent"
          : filled
            ? "border-line bg-surface text-paper"
            : "border-line text-muted hover:border-paper hover:text-paper"
      }`}
    >
      {plateLabel(angle)}
      {required && !filled ? " ·" : filled ? " ✓" : ""}
    </button>
  );
}
