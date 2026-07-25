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
  lastCharacterJobId,
  localPortraitFrom,
  portraitFrom,
  publicCastAssetUrls,
  rememberCharacterJobId,
  withDurableAssets,
  type MockCharacter,
} from "@/lib/mock/session-characters";

type Mode = "empty" | "detail" | "session";

/** Known completed Director jobs with assets under /public/cast-assets/{id}/ */
const PUBLIC_CAST_JOB_FALLBACK = "06f2bf6f-e8fa-441a-b44f-9a3c0264d785";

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

  // Attach public cast-assets (angle grid etc.) when shelf is missing them
  useEffect(() => {
    if (!ready) return;

    for (const character of characters) {
      if (character.assets.angle_grid) continue;
      if (seededPublic.current.has(character.id)) continue;
      seededPublic.current.add(character.id);

      const jobId =
        character.jobId ||
        lastCharacterJobId() ||
        PUBLIC_CAST_JOB_FALLBACK;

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
                jobStatus: "completed",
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

  // Prefer Backend/Databricks durable URLs when a real job is known
  useEffect(() => {
    if (!ready || !isSignedIn) return;

    for (const character of characters) {
      if (!character.jobId) continue;
      if (character.assets.angle_grid?.startsWith("/v1/")) continue;
      if (hydratedJobs.current.has(character.jobId)) continue;
      hydratedJobs.current.add(character.jobId);

      void (async () => {
        try {
          const status = await getCharacterJob(
            () => getToken(),
            character.jobId!,
          );
          if (!status.assets) return;
          const assets = {
            source: status.assets.source?.files_api_url ?? null,
            normalized: status.assets.normalized?.files_api_url ?? null,
            angle_grid: status.assets.angle_grid?.files_api_url ?? null,
          };
          if (!assets.normalized && !assets.angle_grid) return;
          rememberCharacterJobId(character.jobId!);
          upsert(
            withDurableAssets(
              {
                ...character,
                projectId: status.project_id ?? character.projectId,
                jobStatus:
                  status.status === "completed" ||
                  status.status === "completed_with_warnings"
                    ? status.status
                    : character.jobStatus,
              },
              assets,
            ),
          );
        } catch {
          hydratedJobs.current.delete(character.jobId!);
        }
      })();
    }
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

  return (
    <div className="flex min-h-0 flex-1">
      <aside className="flex w-[240px] shrink-0 flex-col border-r border-line bg-charcoal md:w-[280px]">
        <div className="border-b border-line p-3">
          <button
            type="button"
            onClick={() => startLock()}
            className="flex w-full items-center justify-center gap-2 border border-accent bg-accent px-3 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-paper transition hover:bg-accent-deep"
          >
            + Start character lock
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-2">
          <p className="px-2 py-2 font-mono text-[9px] uppercase tracking-[0.2em] text-muted">
            Cast
          </p>
          {!ready ? (
            <p className="px-2 py-4 text-sm text-muted">Loading…</p>
          ) : characters.length === 0 ? (
            <p className="px-2 py-4 text-sm text-muted">
              No locked characters yet.
            </p>
          ) : (
            <ul className="space-y-3">
              {characters.map((c) => {
                const active = selected?.id === c.id && mode === "detail";
                const thumb = portraitFrom(c);
                const localThumb = localPortraitFrom(c);
                return (
                  <li key={c.id} className="space-y-1.5">
                    <button
                      type="button"
                      onClick={() => selectCharacter(c.id)}
                      className={`flex w-full items-center gap-3 px-2 py-2.5 text-left transition ${
                        active
                          ? "bg-surface focus-frame"
                          : "hover:bg-surface/60"
                      }`}
                    >
                      <span className="h-10 w-10 shrink-0 overflow-hidden border border-line bg-ink">
                        {thumb || localThumb ? (
                          <AuthedImage
                            src={thumb}
                            fallbackSrc={localThumb}
                            alt=""
                            className="h-full w-full object-cover"
                          />
                        ) : null}
                      </span>
                      <span className="min-w-0">
                        <span className="block truncate font-display text-lg leading-none text-paper">
                          {c.name}
                        </span>
                        <span className="mt-1 block truncate font-mono text-[9px] uppercase tracking-[0.12em] text-muted">
                          {c.status} · {c.lockStrength}%
                          {c.assets.angle_grid ? " · grid" : ""}
                        </span>
                      </span>
                    </button>

                    {c.assets.angle_grid ? (
                      <button
                        type="button"
                        onClick={() => selectCharacter(c.id)}
                        className="block w-full overflow-hidden border border-line bg-ink text-left"
                        aria-label={`${c.name} angle grid`}
                      >
                        <AuthedImage
                          src={c.assets.angle_grid}
                          alt="Angle grid — 8 views"
                          className="aspect-[2/1] w-full object-contain object-center"
                        />
                        <span className="block border-t border-line px-2 py-1 font-mono text-[8px] uppercase tracking-[0.14em] text-muted">
                          Angle grid · 8 views
                        </span>
                      </button>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        {characters.length > 0 ? (
          <div className="border-t border-line p-3">
            <button
              type="button"
              onClick={clearAll}
              className="font-mono text-[9px] uppercase tracking-[0.14em] text-muted hover:text-accent"
            >
              Clear cast session
            </button>
          </div>
        ) : null}
      </aside>

      <main className="relative flex min-w-0 flex-1 flex-col bg-ink">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_80%_0%,rgba(225,6,0,0.08),transparent_40%)]" />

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
          />
        ) : null}

        {mode === "empty" ? (
          <div className="relative flex flex-1 flex-col justify-end px-8 pb-20 pt-28 md:px-16">
            <p className="font-mono text-[10px] uppercase tracking-[0.25em] text-accent">
              Casting booth
            </p>
            <h1 className="mt-3 max-w-2xl font-display text-5xl leading-none text-paper md:text-7xl">
              Lock a face into the genome
            </h1>
            <p className="mt-6 max-w-md text-sm leading-relaxed text-muted">
              Upload multi-angle plates or run the live booth. The Director uses
              this DNA for cross-scene consistency — not identity verification.
            </p>
            <div className="mt-10 h-px w-24 bg-accent" />
            <button
              type="button"
              onClick={() => startLock()}
              className="mt-8 inline-flex w-fit border border-accent bg-accent px-5 py-2.5 font-mono text-[11px] uppercase tracking-[0.16em] text-paper"
            >
              Start character lock
            </button>
          </div>
        ) : null}
      </main>
    </div>
  );
}
