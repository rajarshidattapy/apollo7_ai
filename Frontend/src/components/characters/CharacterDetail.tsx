"use client";

import { AuthedImage } from "@/components/characters/AuthedImage";
import {
  StudioButton,
  StudioLinkButton,
} from "@/components/studio/StudioControls";
import {
  localPortraitFrom,
  portraitFrom,
  type MockCharacter,
} from "@/lib/mock/session-characters";

export function CharacterDetail({
  character,
  onDelete,
  onRelock,
}: {
  character: MockCharacter;
  onDelete: () => void;
  onRelock: () => void;
}) {
  const portrait = portraitFrom(character);
  const localPortrait = localPortraitFrom(character);

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto px-6 py-8 md:px-10">
      <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-arena-sun">
        Character lock
      </p>
      <div className="mt-4 flex flex-col gap-8 lg:flex-row">
        <div className="w-full max-w-sm shrink-0">
          <div className="aspect-[3/4] overflow-hidden border border-arena-line-dark bg-arena-ink cutout">
            {portrait || localPortrait ? (
              <AuthedImage
                src={portrait}
                fallbackSrc={localPortrait}
                alt={character.name}
                className="h-full w-full object-cover"
              />
            ) : (
              <div className="flex h-full items-center justify-center font-mono text-[10px] uppercase tracking-[0.16em] text-arena-sepia">
                No portrait
              </div>
            )}
          </div>
        </div>

        <div className="min-w-0 flex-1">
          <h1 className="font-display text-5xl text-arena-parchment md:text-6xl">
            {character.name}
          </h1>
          <p className="mt-2 font-mono text-[11px] uppercase tracking-[0.16em] text-arena-sepia">
            {character.role || "Unassigned role"} · {character.status}
          </p>

          <dl className="mt-8 grid gap-4 border-t border-arena-line-dark pt-6 font-mono text-[10px] uppercase tracking-[0.14em] sm:grid-cols-2">
            <div>
              <dt className="text-arena-sepia">Consistency</dt>
              <dd className="mt-1 font-display text-3xl normal-case tracking-normal text-arena-sun">
                {character.lockStrength}%
              </dd>
            </div>
            <div>
              <dt className="text-arena-sepia">Plates locked</dt>
              <dd className="mt-1 font-display text-3xl normal-case tracking-normal text-arena-parchment">
                {character.assets.angle_grid ? "Grid ready" : "—"}
              </dd>
            </div>
            <div>
              <dt className="text-arena-sepia">Created</dt>
              <dd className="mt-1 text-arena-parchment">
                {new Date(character.createdAt).toLocaleString()}
              </dd>
            </div>
            <div>
              <dt className="text-arena-sepia">Scenes</dt>
              <dd className="mt-1 text-arena-parchment">— placeholder</dd>
            </div>
          </dl>

          {character.notes ? (
            <div className="mt-6">
              <p className="font-mono text-[9px] uppercase tracking-[0.16em] text-arena-sepia">
                Notes
              </p>
              <p className="mt-2 text-sm leading-relaxed text-arena-parchment/90">
                {character.notes}
              </p>
            </div>
          ) : null}

          <div className="mt-8">
            <p className="font-mono text-[9px] uppercase tracking-[0.16em] text-arena-sepia">
              Director assets
            </p>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <div className="border border-arena-line-dark bg-arena-charcoal">
                <div className="aspect-[3/4] overflow-hidden bg-arena-ink">
                  {character.assets.normalized || portrait || localPortrait ? (
                    <AuthedImage
                      src={character.assets.normalized ?? portrait}
                      fallbackSrc={localPortrait}
                      alt="Normalized"
                      className="h-full w-full object-cover"
                    />
                  ) : (
                    <div className="flex h-full items-center justify-center font-mono text-[7px] uppercase text-arena-sepia">
                      —
                    </div>
                  )}
                </div>
                <p className="border-t border-arena-line-dark px-2 py-1.5 font-mono text-[8px] uppercase tracking-[0.12em] text-arena-sepia">
                  Normalized
                </p>
              </div>
              <div className="border border-arena-line-dark bg-arena-charcoal">
                <div className="aspect-[3/4] overflow-hidden bg-arena-ink">
                  {character.assets.angle_grid ? (
                    <AuthedImage
                      src={character.assets.angle_grid}
                      alt="Angle grid"
                      className="h-full w-full object-contain"
                    />
                  ) : (
                    <div className="flex h-full items-center justify-center px-3 text-center font-mono text-[7px] uppercase tracking-[0.12em] text-arena-sepia">
                      {character.jobId ? "Pulling angle grid…" : "No grid"}
                    </div>
                  )}
                </div>
                <p className="border-t border-arena-line-dark px-2 py-1.5 font-mono text-[8px] uppercase tracking-[0.12em] text-arena-sepia">
                  Angle grid
                </p>
              </div>
            </div>
          </div>

          <div className="mt-10 flex flex-wrap gap-3">
            <StudioButton type="button" variant="secondary" onClick={onRelock}>
              Re-open lock session
            </StudioButton>
            <StudioButton type="button" variant="ghost" onClick={onDelete}>
              Remove from cast
            </StudioButton>
            <StudioLinkButton href="/production">Open production</StudioLinkButton>
          </div>
        </div>
      </div>
    </div>
  );
}
