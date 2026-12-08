"use client";

import { useAuth } from "@clerk/nextjs";
import { useState } from "react";
import { AuthedImage } from "@/components/characters/AuthedImage";
import { DirectorNotice } from "@/components/characters/DirectorNotice";
import {
  StudioButton,
  StudioLinkButton,
} from "@/components/studio/StudioControls";
import {
  ensureCastingProjectId,
  formatApiError,
  lockCharacter,
  preferredBackendProjectId,
} from "@/lib/api";
import {
  canConfirmDirectorLock,
  displayAssetUrl,
  isBackendLocked,
  localPortraitFrom,
  portraitFrom,
  type MockCharacter,
} from "@/lib/mock/session-characters";

export function CharacterDetail({
  character,
  onDelete,
  onRelock,
  onLocked,
}: {
  character: MockCharacter;
  onDelete: () => void;
  onRelock: () => void;
  onLocked: (locked: MockCharacter) => void;
}) {
  const { getToken, isSignedIn } = useAuth();
  const [locking, setLocking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const portrait = portraitFrom(character);
  const localPortrait = localPortraitFrom(character);
  const normalized = displayAssetUrl(character, "normalized") ?? portrait;
  const angleGrid = displayAssetUrl(character, "angle_grid");
  const publicNormalized = character.jobId
    ? `/cast-assets/${character.jobId}/normalized.png`
    : null;
  const publicGrid = character.jobId
    ? `/cast-assets/${character.jobId}/angle_grid.png`
    : null;
  const backendLocked = isBackendLocked(character);
  const canLock =
    canConfirmDirectorLock(character) && Boolean(character.jobId) && !backendLocked;

  async function persistLock() {
    if (!character.jobId || !character.name.trim()) return;
    if (!isSignedIn) {
      setError("Sign in to lock this character on the Backend.");
      return;
    }
    setLocking(true);
    setError(null);
    try {
      const projectId = await ensureCastingProjectId(
        () => getToken(),
        preferredBackendProjectId(character.projectId),
      );
      const result = await lockCharacter(() => getToken(), projectId, {
        job_id: character.jobId,
        name: character.name.trim(),
        role: character.role.trim() || "Unassigned",
        notes: character.notes || undefined,
      });
      onLocked({
        ...character,
        id: result.character_id,
        projectId: result.project_id,
        status: "locked",
        lockStrength: 100,
        assets: {
          source: result.assets.source ?? character.assets.source,
          normalized: result.assets.normalized ?? character.assets.normalized,
          angle_grid: result.assets.angle_grid ?? character.assets.angle_grid,
        },
      });
    } catch (err) {
      const raw = err instanceof Error ? err.message : "Lock failed";
      if (raw.includes("JOB_NOT_FOUND") || raw.includes("Character job not found")) {
        setError(
          "This face has no Backend character job. Click “Re-open lock session”, upload a still, wait for completion, then Confirm character lock.",
        );
      } else {
        setError(formatApiError(raw, "Lock failed"));
      }
    } finally {
      setLocking(false);
    }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto px-6 py-8 md:px-10">
      <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-arena-sun">
        Character lock
      </p>
      <div className="mt-4 flex flex-col gap-8 lg:flex-row">
        <div className="w-full max-w-sm shrink-0">
          <div className="aspect-[3/4] overflow-hidden border border-arena-line-dark bg-arena-ink cutout">
            {portrait || localPortrait || publicNormalized ? (
              <AuthedImage
                src={portrait}
                fallbackSrc={localPortrait ?? publicNormalized}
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
            {character.name || "Unnamed"}
          </h1>
          <p className="mt-2 font-mono text-[11px] uppercase tracking-[0.16em] text-arena-sepia">
            {character.role || "Unassigned role"} ·{" "}
            {backendLocked ? "backend locked" : character.status}
          </p>

          {!backendLocked ? (
            <p className="mt-4 max-w-lg text-sm leading-relaxed text-arena-sepia">
              Video jobs need a Backend lock. Run{" "}
              <span className="text-arena-parchment">Confirm character lock</span>{" "}
              here (or finish the lock wizard) before{" "}
              <span className="text-arena-parchment">Start video job</span>.
            </p>
          ) : (
            <p className="mt-4 max-w-lg text-sm leading-relaxed text-arena-sepia">
              Identity is persisted on the casting project. Safe to start a video
              job from Production.
            </p>
          )}

          {error ? (
            <DirectorNotice title="Director · interrupt" body={error} tone="alert" />
          ) : null}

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
                {character.assets.angle_grid || angleGrid ? "Grid ready" : "—"}
              </dd>
            </div>
            <div>
              <dt className="text-arena-sepia">Created</dt>
              <dd className="mt-1 text-arena-parchment">
                {new Date(character.createdAt).toLocaleString()}
              </dd>
            </div>
            <div>
              <dt className="text-arena-sepia">Job</dt>
              <dd className="mt-1 truncate text-arena-parchment">
                {character.jobId?.slice(0, 8) ?? "—"}
              </dd>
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
                  {normalized || localPortrait || publicNormalized ? (
                    <AuthedImage
                      src={normalized}
                      fallbackSrc={localPortrait ?? publicNormalized}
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
                  {angleGrid || publicGrid ? (
                    <AuthedImage
                      src={angleGrid}
                      fallbackSrc={publicGrid}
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
            {canLock ? (
              <StudioButton
                type="button"
                disabled={locking || !isSignedIn}
                onClick={() => void persistLock()}
              >
                {locking ? "Locking…" : "Confirm character lock"}
              </StudioButton>
            ) : null}
            {!canLock && !backendLocked ? (
              <StudioButton type="button" onClick={onRelock}>
                Start lock session
              </StudioButton>
            ) : null}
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
