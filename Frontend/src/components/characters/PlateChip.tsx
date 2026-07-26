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
          ? "border-arena-sun bg-arena-sun/15 text-arena-sun"
          : filled
            ? "border-arena-line-dark bg-arena-ink text-arena-parchment"
            : "border-arena-line-dark text-arena-sepia hover:border-arena-parchment hover:text-arena-parchment"
      }`}
    >
      {plateLabel(angle)}
      {required && !filled ? " ·" : filled ? " ✓" : ""}
    </button>
  );
}
