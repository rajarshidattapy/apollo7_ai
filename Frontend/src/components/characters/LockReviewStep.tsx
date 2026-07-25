"use client";

import {
  plateLabel,
  requiredPlatesComplete,
  type MockCharacter,
} from "@/lib/mock/session-characters";

export function LockReviewStep({
  draft,
  onBack,
  onConfirm,
}: {
  draft: MockCharacter;
  onBack: () => void;
  onConfirm: () => void;
}) {
  const canLock =
    requiredPlatesComplete(draft.plates) && draft.name.trim().length > 0;

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-6">
      <header>
        <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-accent">
          Casting booth · Step 03
        </p>
        <h2 className="mt-2 font-display text-4xl text-paper md:text-5xl">
          Review lock
        </h2>
        <p className="mt-3 text-sm text-muted">
          Confirm the plates. The Casting Agent will treat this as frozen DNA for{" "}
          <span className="text-paper">{draft.name || "this character"}</span>.
        </p>
      </header>

      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-line pb-4">
        <div>
          <p className="font-display text-3xl text-paper">{draft.name}</p>
          <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-muted">
            {draft.role || "No role set"}
          </p>
        </div>
        <div className="text-right">
          <p className="font-mono text-[9px] uppercase tracking-[0.16em] text-muted">
            Lock strength
          </p>
          <p className="font-display text-4xl text-accent">
            {draft.lockStrength}%
          </p>
        </div>
      </div>

      <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4">
        {draft.plates.map((p) => (
          <li
            key={p.angle}
            className={`border bg-ink ${
              p.dataUrl ? "border-line" : "border-dashed border-line/60"
            }`}
          >
            <div className="aspect-square overflow-hidden bg-charcoal">
              {p.dataUrl ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={p.dataUrl}
                  alt={plateLabel(p.angle)}
                  className="h-full w-full object-cover"
                />
              ) : (
                <div className="flex h-full items-center justify-center px-2 text-center font-mono text-[8px] uppercase tracking-[0.12em] text-muted">
                  {p.required ? "Missing" : "Optional"}
                </div>
              )}
            </div>
            <p className="border-t border-line px-2 py-1.5 font-mono text-[8px] uppercase tracking-[0.14em] text-muted">
              {plateLabel(p.angle)}
              {p.source ? ` · ${p.source}` : ""}
            </p>
          </li>
        ))}
      </ul>

      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          onClick={onBack}
          className="border border-line px-4 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-muted hover:border-paper hover:text-paper"
        >
          Back
        </button>
        <button
          type="button"
          disabled={!canLock}
          onClick={onConfirm}
          className="border border-accent bg-accent px-5 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-paper disabled:cursor-not-allowed disabled:opacity-30"
        >
          Confirm character lock
        </button>
      </div>
    </div>
  );
}
