"use client";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useMemo, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { CharacterDetail } from "@/components/characters/CharacterDetail";
import { CharacterLockWizard } from "@/components/characters/CharacterLockWizard";
import { AuthedImage } from "@/components/characters/AuthedImage";
import { getCharacterJob } from "@/lib/api";
import { useSessionCharacters } from "@/lib/mock/use-session-characters";
import { useSessionProduction } from "@/lib/mock/use-session-production";
import {
  createDraftCharacter,
  isBackendLocked,
  lastCharacterJobId,
  localPortraitFrom,
  portraitFrom,
  publicCastAssetUrls,
  rememberCharacterJobId,
  withDurableAssets,
  type MockCharacter,
} from "@/lib/mock/session-characters";
import {
  STUDIO_RAIL,
  STUDIO_RAIL_ITEM,
  STUDIO_RAIL_LABEL,
  STUDIO_RAIL_META,
} from "@/lib/studio-rail";
import { StudioButton } from "@/components/studio/StudioControls";

type Mode = "empty" | "detail" | "session";

export function CharacterLibrary() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { getToken, isSignedIn } = useAuth();
  const { characters, ready, upsert, remove, clearAll } =
    useSessionCharacters();
  const { production } = useSessionProduction();

  const paramId = searchParams.get("id");
  const wantsSession = searchParams.get("session") === "new";

  const [draft, setDraft] = useState<MockCharacter | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(paramId);
  const [blockHydrate, setBlockHydrate] = useState(false);
  const hydratedJobs = useRef<Set<string>>(new Set());
  const seededPublic = useRef<Set<string>>(new Set());

  useEffect(() => {
    if (paramId) setSelectedId(paramId);
  }, [paramId]);

  useEffect(() => {
    if (!wantsSession) {
      setBlockHydrate(false);
      return;
    }
    if (draft || blockHydrate) return;
    setDraft(createDraftCharacter(production?.id ?? null));
  }, [wantsSession, draft, blockHydrate, production?.id]);

  // Open the first cast member when landing on /characters with no selection
  useEffect(() => {
    if (!ready || wantsSession || draft || paramId) return;
    if (selectedId) return;
    const first = characters[0];
    if (!first) return;
    setSelectedId(first.id);
    router.replace(`/characters?id=${first.id}`);
  }, [
    ready,
    wantsSession,
    draft,
    paramId,
    selectedId,
    characters,
    router,
  ]);

  // Attach public cast-assets for display only — never invent a lockable jobId
  useEffect(() => {
    if (!ready) return;

    for (const character of characters) {
      if (character.assets.angle_grid) continue;
      if (seededPublic.current.has(character.id)) continue;
      seededPublic.current.add(character.id);

      // Only hydrate public files for jobs we already know; don't assign fallback job ids
      const jobId = character.jobId || lastCharacterJobId();
      if (!jobId) {
        seededPublic.current.delete(character.id);
        continue;
      }

      void (async () => {
        try {
          const probe = await fetch(
            `/cast-assets/${jobId}/angle_grid.png`,
            { method: "HEAD" },
          );
          if (!probe.ok) {
            seededPublic.current.delete(character.id);
            return;
          }
          rememberCharacterJobId(jobId);
          upsert(
            withDurableAssets(
              {
                ...character,
                jobId: character.jobId ?? jobId,
                jobStatus: character.jobStatus === "idle" ? "completed" : character.jobStatus,
              },
              publicCastAssetUrls(jobId),
            ),
          );
        } catch {
          seededPublic.current.delete(character.id);
        }
      })();
    }
  }, [ready, characters, upsert]);

  // Pull Backend status + trigger ingest until durable /v1 media URLs exist.
  // Do not mark a job "hydrated" while still running — that used to skip DB ingest.
  useEffect(() => {
    if (!ready || !isSignedIn) return;

    let cancelled = false;
    const inFlight = new Set<string>();

    const syncJob = async (character: MockCharacter) => {
      const jobId = character.jobId;
      if (!jobId || inFlight.has(jobId)) return;
      // Durable Backend media or job-proxy paths are display-ready.
      const grid = character.assets.angle_grid;
      const durable =
        Boolean(grid?.startsWith("/v1/")) ||
        Boolean(grid?.startsWith("/cast-assets/"));
      if (durable && character.jobStatus === "completed") {
        hydratedJobs.current.add(jobId);
        return;
      }
      if (hydratedJobs.current.has(jobId)) return;

      inFlight.add(jobId);
      try {
        const status = await getCharacterJob(() => getToken(), jobId);
        if (cancelled) return;

        const assets = {
          source: status.assets?.source?.files_api_url ?? null,
          normalized: status.assets?.normalized?.files_api_url ?? null,
          angle_grid: status.assets?.angle_grid?.files_api_url ?? null,
        };
        const done =
          status.status === "completed" ||
          status.status === "completed_with_warnings";
        const failed =
          status.status === "failed" ||
          status.status === "cancelled" ||
          status.status === "deleted";
        const hasAssets = Boolean(assets.normalized || assets.angle_grid);

        if (done && hasAssets) {
          rememberCharacterJobId(jobId);
          hydratedJobs.current.add(jobId);
          upsert(
            withDurableAssets(
              {
                ...character,
                projectId: status.project_id ?? character.projectId,
                jobStatus:
                  status.status === "completed_with_warnings"
                    ? "completed_with_warnings"
                    : "completed",
              },
              assets,
            ),
          );
          return;
        }

        if (failed) {
          hydratedJobs.current.add(jobId);
          upsert({
            ...character,
            projectId: status.project_id ?? character.projectId,
            jobStatus: status.status === "failed" ? "failed" : "cancelled",
          });
          return;
        }

        // Still generating — keep jobStatus fresh; retry on next tick.
        if (status.status !== character.jobStatus) {
          upsert({
            ...character,
            projectId: status.project_id ?? character.projectId,
            jobStatus:
              status.status === "deleted" ? "cancelled" : status.status,
          });
        }
      } catch {
        // Allow retry on the next interval.
      } finally {
        inFlight.delete(jobId);
      }
    };

    const tick = () => {
      for (const character of characters) {
        if (!character.jobId) continue;
        void syncJob(character);
      }
    };

    tick();
    const id = window.setInterval(tick, 4000);
    return () => {
      cancelled = true;
      window.clearInterval(id);
    };
  }, [ready, isSignedIn, characters, getToken, upsert]);

  const selected = useMemo(() => {
    const id = selectedId;
    if (!id) return null;
    return characters.find((c) => c.id === id) ?? null;
  }, [characters, selectedId]);

  const mode: Mode = draft ? "session" : selected ? "detail" : "empty";

  function startLock(existing?: MockCharacter) {
    setBlockHydrate(false);
    const next = existing ?? createDraftCharacter(production?.id ?? null);
    setDraft(next);
    setSelectedId(null);
    router.replace("/characters?session=new");
  }

  function selectCharacter(id: string) {
    setBlockHydrate(true);
    setDraft(null);
    setSelectedId(id);
    router.replace(`/characters?id=${id}`);
  }

  function cancelSession() {
    setBlockHydrate(true);
    setDraft(null);
    router.replace("/characters");
  }

  function completeSession(locked: MockCharacter) {
    upsert(locked);
    setDraft(null);
    setSelectedId(locked.id);
    router.replace(`/characters?id=${locked.id}`);
  }

  function persistFromDetail(locked: MockCharacter) {
    // Replace shelf entry (id may change from char-* → Backend UUID)
    if (selected && selected.id !== locked.id) {
      remove(selected.id);
    }
    upsert(locked);
    setSelectedId(locked.id);
    router.replace(`/characters?id=${locked.id}`);
  }

  return (
    <div className="flex min-h-0 flex-1">
      <aside className={STUDIO_RAIL}>
        <div className="px-6 pb-4 pt-8 md:px-8 md:pt-10">
          <p className={`${STUDIO_RAIL_LABEL} text-arena-sun`}>Cast</p>
          <StudioButton type="button" onClick={() => startLock()} className="mt-8">
            + Lock new character
          </StudioButton>
        </div>

        <div className="flex-1 overflow-y-auto px-2 pb-6 md:px-3">
          {!ready ? (
            <p className="px-4 py-6 text-sm font-light text-arena-sepia">
              Loading…
            </p>
          ) : characters.length === 0 ? (
            <p className="px-4 py-6 text-sm font-light leading-relaxed text-arena-sepia">
              No cast yet. Lock a face before starting a video job.
            </p>
          ) : (
            <ul>
              {characters.map((c, i) => {
                const active = selected?.id === c.id && mode === "detail";
                const thumb = portraitFrom(c);
                const localThumb = localPortraitFrom(c);
                const locked = isBackendLocked(c);
                return (
                  <li key={c.id}>
                    <button
                      type="button"
                      onClick={() => selectCharacter(c.id)}
                      className={`grid w-full grid-cols-[2.5rem_1fr] items-center gap-3 px-4 py-5 text-left transition md:px-5 ${
                        active
                          ? "bg-arena-charcoal/40"
                          : "hover:bg-arena-charcoal/25"
                      }`}
                    >
                      <span className="relative h-10 w-10 shrink-0 overflow-hidden bg-arena-charcoal">
                        {thumb || localThumb ? (
                          <AuthedImage
                            src={thumb}
                            fallbackSrc={localThumb}
                            alt=""
                            className="h-full w-full object-cover"
                          />
                        ) : (
                          <span className="flex h-full w-full items-center justify-center font-arena-sans text-[11px] text-arena-sepia">
                            {String(i + 1).padStart(2, "0")}
                          </span>
                        )}
                      </span>
                      <span className="min-w-0">
                        <span
                          className={`block truncate ${STUDIO_RAIL_ITEM} text-arena-parchment`}
                        >
                          {c.name || "Unnamed"}
                        </span>
                        <span
                          className={`mt-1 block truncate ${STUDIO_RAIL_META} ${
                            locked ? "text-heat-ok" : "text-arena-sun"
                          }`}
                        >
                          {locked ? "locked" : "needs lock"} · {c.lockStrength}%
                          {c.assets.angle_grid ? " · grid" : ""}
                        </span>
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        {characters.length > 0 ? (
          <div className="px-6 pb-8 md:px-8">
            <StudioButton type="button" variant="ghost" onClick={clearAll}>
              Clear cast session
            </StudioButton>
          </div>
        ) : null}
      </aside>

      <main className="relative flex min-w-0 flex-1 flex-col bg-arena-charcoal">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_80%_0%,rgba(212,114,42,0.08),transparent_40%)]" />

        {mode === "session" && draft ? (
          <CharacterLockWizard
            draft={draft}
            onChange={setDraft}
            onCancel={cancelSession}
            onComplete={completeSession}
          />
        ) : null}

        {mode === "detail" && selected ? (
          <CharacterDetail
            character={selected}
            onDelete={() => {
              remove(selected.id);
              setSelectedId(null);
              router.replace("/characters");
            }}
            onRelock={() => startLock({ ...selected, status: "locking" })}
            onLocked={persistFromDetail}
          />
        ) : null}

        {mode === "empty" ? (
          <div className="relative flex flex-1 flex-col justify-end px-8 pb-20 pt-28 md:px-16">
            <p className="font-sans text-[11px] font-normal uppercase tracking-[0.28em] text-arena-sun">
              Casting booth
            </p>
            <h1 className="mt-4 max-w-2xl font-display text-[clamp(2.75rem,7vw,4.75rem)] font-medium leading-[0.95] tracking-[-0.03em] text-arena-parchment">
              Lock a face into the genome
            </h1>
            <p className="mt-6 max-w-md text-base font-light leading-relaxed text-arena-sepia">
              Upload a clear front still. Confirm the Director lock here before
              starting a video job on Production.
            </p>
            <div className="mt-10 h-px w-24 bg-arena-sun" />
            <StudioButton
              type="button"
              onClick={() => startLock()}
              className="mt-8"
            >
              Lock new character
            </StudioButton>
          </div>
        ) : null}
      </main>
    </div>
  );
}
