"use client";

import { AuthedImage } from "@/components/characters/AuthedImage";
import {
  canConfirmDirectorLock,
  type MockCharacter,
} from "@/lib/mock/session-characters";

export function LockReviewStep({
  draft,
  onBack,
  onConfirm,
  confirming = false,
  error = null,
}: {
  draft: MockCharacter;
  onBack: () => void;
  onConfirm: () => void;
  confirming?: boolean;
  error?: string | null;
}) {
  const canLock = canConfirmDirectorLock(draft) && !confirming;
  const normalized = draft.assets.normalized;
  const grid = draft.assets.angle_grid;
  const source = draft.assets.source ?? draft.sourcePreviewUrl;

  return (
    <div className="mx-auto flex w-full max-w-4xl flex-col gap-6">
      <header>
        <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-accent">
          Casting booth · Step 03
        </p>
        <h2 className="mt-2 font-display text-4xl text-paper md:text-5xl">
          Review lock
        </h2>
        <p className="mt-3 text-sm text-muted">
          Director locked identity DNA for{" "}
          <span className="text-paper">{draft.name || "this character"}</span>.
          Confirm the normalized plate and angle grid.
        </p>
      </header>

      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-line pb-4">
        <div>
          <p className="font-display text-3xl text-paper">{draft.name}</p>
          <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-muted">
            {draft.role || "No role set"}
            {draft.jobId ? ` · job ${draft.jobId.slice(0, 8)}` : ""}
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

      <div className="grid gap-4 md:grid-cols-2">
        <figure className="border border-line bg-ink">
          <div className="aspect-[3/4] overflow-hidden bg-charcoal">
            {normalized ? (
              <AuthedImage
                src={normalized}
                alt="Normalized front"
                className="h-full w-full object-cover"
              />
            ) : (
              <div className="flex h-full items-center justify-center font-mono text-[9px] uppercase tracking-[0.14em] text-muted">
                Normalized plate pending
              </div>
            )}
          </div>
          <figcaption className="border-t border-line px-3 py-2 font-mono text-[9px] uppercase tracking-[0.14em] text-muted">
            Normalized · Director
          </figcaption>
        </figure>

        <figure className="border border-line bg-ink">
          <div className="aspect-[3/4] overflow-hidden bg-charcoal">
            {grid ? (
              <AuthedImage
                src={grid}
                alt="Angle grid"
                className="h-full w-full object-contain"
              />
            ) : (
              <div className="flex h-full items-center justify-center font-mono text-[9px] uppercase tracking-[0.14em] text-muted">
                Angle grid pending
              </div>
            )}
          </div>
          <figcaption className="border-t border-line px-3 py-2 font-mono text-[9px] uppercase tracking-[0.14em] text-muted">
            Eight-angle grid · Casting Agent
          </figcaption>
        </figure>
      </div>

      {source ? (
        <figure className="border border-line/60 bg-ink/40">
          <div className="flex items-center gap-4 p-3">
            <div className="h-20 w-16 shrink-0 overflow-hidden bg-charcoal">
              {source.startsWith("data:") ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={source}
                  alt="Source still"
                  className="h-full w-full object-cover"
                />
              ) : (
                <AuthedImage
                  src={source}
                  alt="Source still"
                  className="h-full w-full object-cover"
                />
              )}
            </div>
            <figcaption className="font-mono text-[10px] uppercase tracking-[0.14em] text-muted">
              Source still retained for continuity
            </figcaption>
          </div>
        </figure>
      ) : null}

      {error ? <p className="text-sm text-red-300">{error}</p> : null}

      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          onClick={onBack}
          disabled={confirming}
          className="border border-line px-4 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-muted hover:border-paper hover:text-paper disabled:opacity-40"
        >
          Back
        </button>
        <button
          type="button"
          disabled={!canLock}
          onClick={onConfirm}
          className="border border-accent bg-accent px-5 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-paper disabled:cursor-not-allowed disabled:opacity-30"
        >
          {confirming ? "Persisting lock…" : "Confirm character lock"}
        </button>
      </div>
    </div>
  );
}
