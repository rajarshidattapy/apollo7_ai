"use client";

import { AuthedImage } from "@/components/characters/AuthedImage";
import { DirectorNotice } from "@/components/characters/DirectorNotice";
import { StudioButton } from "@/components/studio/StudioControls";
import {
  canConfirmDirectorLock,
  displayAssetUrl,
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
  const normalized = displayAssetUrl(draft, "normalized");
  const grid = displayAssetUrl(draft, "angle_grid");
  const source =
    displayAssetUrl(draft, "source") ?? draft.sourcePreviewUrl;

  return (
    <div className="mx-auto flex w-full max-w-4xl flex-col gap-6">
      <header>
        <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-arena-sun">
          Casting booth · Step 03
        </p>
        <h2 className="mt-2 font-display text-4xl text-arena-parchment md:text-5xl">
          Review lock
        </h2>
        <p className="mt-3 text-sm text-arena-sepia">
          Director locked identity DNA for{" "}
          <span className="text-arena-parchment">{draft.name || "this character"}</span>.
          Confirm the normalized plate and angle grid.
        </p>
      </header>

      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-arena-line-dark pb-4">
        <div>
          <p className="font-display text-3xl text-arena-parchment">{draft.name}</p>
          <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-arena-sepia">
            {draft.role || "No role set"}
            {draft.jobId ? ` · job ${draft.jobId.slice(0, 8)}` : ""}
          </p>
        </div>
        <div className="text-right">
          <p className="font-mono text-[9px] uppercase tracking-[0.16em] text-arena-sepia">
            Lock strength
          </p>
          <p className="font-display text-4xl text-arena-sun">
            {draft.lockStrength}%
          </p>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <figure className="border border-arena-line-dark bg-arena-charcoal">
          <div className="aspect-[3/4] overflow-hidden bg-arena-ink">
            {normalized ? (
              <AuthedImage
                src={normalized}
                alt="Normalized front"
                className="h-full w-full object-cover"
              />
            ) : (
              <div className="flex h-full items-center justify-center font-mono text-[9px] uppercase tracking-[0.14em] text-arena-sepia">
                Normalized plate pending
              </div>
            )}
          </div>
          <figcaption className="border-t border-arena-line-dark px-3 py-2 font-mono text-[9px] uppercase tracking-[0.14em] text-arena-sepia">
            Normalized · Director
          </figcaption>
        </figure>

        <figure className="border border-arena-line-dark bg-arena-charcoal">
          <div className="aspect-[3/4] overflow-hidden bg-arena-ink">
            {grid ? (
              <AuthedImage
                src={grid}
                alt="Angle grid"
                className="h-full w-full object-contain"
              />
            ) : (
              <div className="flex h-full items-center justify-center font-mono text-[9px] uppercase tracking-[0.14em] text-arena-sepia">
                Angle grid pending
              </div>
            )}
          </div>
          <figcaption className="border-t border-arena-line-dark px-3 py-2 font-mono text-[9px] uppercase tracking-[0.14em] text-arena-sepia">
            Eight-angle grid · Casting Agent
          </figcaption>
        </figure>
      </div>

      {source ? (
        <figure className="border border-arena-line-dark/60 bg-arena-charcoal/40">
          <div className="flex items-center gap-4 p-3">
            <div className="h-20 w-16 shrink-0 overflow-hidden bg-arena-ink">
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
            <figcaption className="font-mono text-[10px] uppercase tracking-[0.14em] text-arena-sepia">
              Source still retained for continuity
            </figcaption>
          </div>
        </figure>
      ) : null}

      {error ? (
        <DirectorNotice title="Director · interrupt" body={error} tone="alert" />
      ) : null}

      <div className="flex flex-wrap gap-3">
        <StudioButton
          type="button"
          variant="secondary"
          onClick={onBack}
          disabled={confirming}
        >
          Back
        </StudioButton>
        <StudioButton type="button" disabled={!canLock} onClick={onConfirm}>
          {confirming ? "Persisting lock…" : "Confirm character lock"}
        </StudioButton>
      </div>
    </div>
  );
}
