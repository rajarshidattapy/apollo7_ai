"use client";

import dynamic from "next/dynamic";
import { useAuth } from "@clerk/nextjs";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { DirectorStrip } from "@/components/dashboard/DirectorStrip";
import { useSessionProduction } from "@/lib/mock/use-session-production";
import {
  approveScene,
  briefingForScene,
  genomeLabel,
  queueExport,
  regenerateScene,
  type MockScene,
} from "@/lib/mock/session-production";
import {
  isBackendLocked,
  loadCharacters,
} from "@/lib/mock/session-characters";
import {
  STUDIO_RAIL,
  STUDIO_RAIL_ITEM,
  STUDIO_RAIL_LABEL,
  STUDIO_RAIL_META,
} from "@/lib/studio-rail";
import { StudioButton, StudioLinkButton } from "@/components/studio/StudioControls";
import { ensureCastingProjectId, fetchCharacterAssetObjectUrl } from "@/lib/api";
import {
  approveVideoScene,
  buildSceneApprovalBody,
  createVideoJob,
  createVideoJobFromProject,
  pollVideoJob,
  resumeVideoJob,
  reviseVideoAsset,
  retryVideoScene,
  type VideoJob,
} from "@/lib/video-api";
import {
  buildCreateBodyFromSession,
  buildCreateBodyFromVideoPackage,
  mergeVideoJobIntoProduction,
} from "@/lib/video-session";

const WorkflowCanvas = dynamic(
  () =>
    import("@/components/dashboard/WorkflowCanvas").then(
      (m) => m.WorkflowCanvas,
    ),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-[min(42vh,420px)] items-center justify-center bg-arena-ink">
        <p className="font-mono text-[10px] uppercase tracking-[0.2em] text-arena-sepia">
          Loading genome…
        </p>
      </div>
    ),
  },
);

function viewerCopy(scene: MockScene, live: boolean): string {
  switch (scene.status) {
    case "generating":
    case "regenerating":
      return live
        ? "Neural activity — video agents generating plates / motion…"
        : "Neural activity — agents rewriting this frame…";
    case "queued":
      return live
        ? "Waiting in the video genome queue."
        : "Waiting in the genome queue. Script ready; plates not generated yet.";
    case "approved":
      return live
        ? "Approved plate locked. Live asset below."
        : "Approved plate locked in the cut. Preview stands in for picture + sound.";
    case "review":
      return live
        ? "Boundary plates ready — approve or revise."
        : "Preview placeholder for generated picture + sound. Decide below.";
    default:
      return "Preview placeholder for generated picture + sound.";
  }
}

function AuthedMedia({
  src,
  kind,
  className,
  posterLabel,
}: {
  src: string | null | undefined;
  kind: "image" | "video";
  className?: string;
  posterLabel: string;
}) {
  const { getToken, isSignedIn } = useAuth();
  const [resolved, setResolved] = useState<string | null>(null);

  useEffect(() => {
    if (!src) {
      setResolved(null);
      return;
    }
    if (!src.startsWith("/v1/")) {
      setResolved(src);
      return;
    }
    if (!isSignedIn) return;
    let cancelled = false;
    let objectUrl: string | null = null;
    void (async () => {
      try {
        objectUrl = await fetchCharacterAssetObjectUrl(() => getToken(), src);
        if (!cancelled) setResolved(objectUrl);
      } catch {
        if (!cancelled) setResolved(null);
      }
    })();
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [src, isSignedIn, getToken]);

  if (!resolved) {
    return (
      <div className={`flex items-center justify-center bg-arena-ink ${className ?? ""}`}>
        <p className="font-mono text-[9px] uppercase tracking-[0.2em] text-arena-sepia">
          {posterLabel}
        </p>
      </div>
    );
  }

  if (kind === "video") {
    return (
      <video
        className={className}
        src={resolved}
        autoPlay
        muted
        loop
        playsInline
        controls
      />
    );
  }

  // eslint-disable-next-line @next/next/no-img-element
  return <img src={resolved} alt={posterLabel} className={className} />;
}

export function ProductionWorkspace() {
  const { production, ready, update, reset } = useSessionProduction();
  const { getToken, isSignedIn } = useAuth();
  const [selectedSceneId, setSelectedSceneId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [liveJob, setLiveJob] = useState<VideoJob | null>(null);
  const etagRef = useRef<string | undefined>(undefined);
  const productionRef = useRef(production);
  productionRef.current = production;

  useEffect(() => {
    if (!production) {
      setSelectedSceneId(null);
      return;
    }
    setSelectedSceneId((prev) => {
      if (prev && production.scenes.some((s) => s.id === prev)) return prev;
      return production.currentSceneId;
    });
  }, [production?.id]);

  useEffect(() => {
    if (!production) return;
    setSelectedSceneId((prev) => {
      if (!prev) return production.currentSceneId;
      const prevScene = production.scenes.find((s) => s.id === prev);
      if (
        prev !== production.currentSceneId &&
        prevScene &&
        prevScene.status !== "generating" &&
        prevScene.status !== "regenerating"
      ) {
        return prev;
      }
      return production.currentSceneId;
    });
  }, [production?.currentSceneId, production?.tick]);

  const scene = useMemo(() => {
    if (!production) return null;
    return (
      production.scenes.find((s) => s.id === selectedSceneId) ??
      production.scenes.find((s) => s.id === production.currentSceneId) ??
      production.scenes[0] ??
      null
    );
  }, [production, selectedSceneId]);

  const briefing = useMemo(() => {
    if (!production || !scene) return null;
    return briefingForScene(production, scene);
  }, [production, scene]);

  const applyJob = useCallback(
    (job: VideoJob) => {
      const current = productionRef.current;
      if (!current) return;
      setLiveJob(job);
      update(mergeVideoJobIntoProduction(current, job));
    },
    [update],
  );

  // Poll attached video job
  useEffect(() => {
    if (!production?.videoJobId || !isSignedIn) return;
    const jobId = production.videoJobId;
    let cancelled = false;
    let timer: number | undefined;

    const tick = async () => {
      try {
        const result = await pollVideoJob(() => getToken(), jobId, etagRef.current);
        if (cancelled) return;
        if (result.etag) etagRef.current = result.etag;
        if (result.changed && result.job) {
          applyJob(result.job);
        }
        timer = window.setTimeout(tick, result.retryAfterMs || 3000);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Video poll failed");
          timer = window.setTimeout(tick, 5000);
        }
      }
    };

    void tick();
    return () => {
      cancelled = true;
      if (timer) window.clearTimeout(timer);
    };
  }, [production?.videoJobId, isSignedIn, getToken, applyJob]);

  const startVideoJob = async () => {
    if (!production || !isSignedIn) return;
    setBusy(true);
    setError(null);
    try {
      const cast = loadCharacters().filter((c) => isBackendLocked(c));
      if (cast.length === 0) {
        setError(
          "Lock at least one character on /characters (Confirm character lock) before starting a video job.",
        );
        return;
      }

      // Prefer the Backend project that owns the screenplay / video-gen-prompt
      const backendProjectId =
        production.backendProjectId ||
        (await ensureCastingProjectId(
          () => getToken(),
          cast[0].projectId,
        ));

      let accepted;
      if (production.videoGenPrompt) {
        const body = buildCreateBodyFromVideoPackage({
          backendProjectId,
          package: production.videoGenPrompt,
          characters: cast,
        });
        accepted = await createVideoJob(() => getToken(), body);
      } else {
        try {
          accepted = await createVideoJobFromProject(
            () => getToken(),
            backendProjectId,
          );
        } catch {
          const body = buildCreateBodyFromSession({
            backendProjectId,
            production,
            characters: cast,
          });
          accepted = await createVideoJob(() => getToken(), body);
        }
      }

      etagRef.current = undefined;
      update({
        ...production,
        videoJobId: accepted.job_id,
        backendProjectId,
        stage: "generation",
        director: {
          ...production.director,
          currentTask: "Video job accepted — polling neural pipeline",
          stream: [
            `Video job ${accepted.job_id.slice(0, 8)} accepted`,
            ...production.director.stream,
          ],
        },
        tick: production.tick + 1,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start video job");
    } finally {
      setBusy(false);
    }
  };

  const onApprove = async () => {
    if (!production || !scene) return;
    if (!production.videoJobId || !scene.videoSceneId || !liveJob) {
      update(approveScene(production, scene.id));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const body = buildSceneApprovalBody(liveJob, scene.videoSceneId);
      await approveVideoScene(() => getToken(), {
        jobId: production.videoJobId,
        sceneId: scene.videoSceneId,
        sceneVersion: body.sceneVersion,
        assets: body.assets,
        audioVersion: body.audioVersion,
      });
      const polled = await pollVideoJob(
        () => getToken(),
        production.videoJobId,
      );
      if (polled.job) applyJob(polled.job);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approve failed");
    } finally {
      setBusy(false);
    }
  };

  const onRegen = async () => {
    if (!production || !scene) return;
    if (!production.videoJobId || !scene.videoSceneId || !liveJob) {
      update(regenerateScene(production, scene.id, "visual"));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const upstream = liveJob.scenes.find(
        (s) => s.scene_id === scene.videoSceneId,
      );
      if (upstream?.status === "needs_attention") {
        await retryVideoScene(
          () => getToken(),
          production.videoJobId,
          scene.videoSceneId,
          "Keep identity locked and hold the final composition.",
        );
      } else {
        const assetId = upstream?.asset_ids[0];
        if (!assetId) throw new Error("No revisable asset on this scene yet.");
        const asset = liveJob.assets[assetId];
        await reviseVideoAsset(() => getToken(), {
          jobId: production.videoJobId,
          sceneId: scene.videoSceneId,
          assetId,
          instruction:
            "Refine lighting and keep wardrobe, identity, and blocking intact.",
          expectedSceneVersion: upstream?.scene_version ?? 1,
          expectedAssetVersion: asset?.current_version ?? 1,
        });
      }
      const polled = await pollVideoJob(
        () => getToken(),
        production.videoJobId,
      );
      if (polled.job) applyJob(polled.job);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Regenerate failed");
    } finally {
      setBusy(false);
    }
  };

  const onResume = async () => {
    if (!production?.videoJobId) return;
    setBusy(true);
    setError(null);
    try {
      await resumeVideoJob(() => getToken(), production.videoJobId);
      const polled = await pollVideoJob(
        () => getToken(),
        production.videoJobId,
      );
      if (polled.job) applyJob(polled.job);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Resume failed");
    } finally {
      setBusy(false);
    }
  };

  if (!ready) {
    return (
      <div className="flex flex-1 items-center justify-center p-10">
        <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-arena-sepia">
          Loading session…
        </p>
      </div>
    );
  }

  if (!production || !scene || !briefing) {
    return (
      <div className="flex flex-1 flex-col justify-center px-8 py-20 md:px-16">
        <p className="font-sans text-[11px] font-normal uppercase tracking-[0.28em] text-arena-sun">
          Production
        </p>
        <h1 className="mt-4 font-display text-[clamp(2.75rem,6vw,4.5rem)] font-medium leading-[0.95] tracking-[-0.03em] text-arena-parchment">
          No project open
        </h1>
        <p className="mt-5 max-w-md text-base font-light leading-relaxed text-arena-sepia">
          The genome visualizer is project-scoped. Feed a story to open a
          production session.
        </p>
        <StudioLinkButton href="/projects" className="mt-10 px-6 py-3">
          Feed a story on Projects
        </StudioLinkButton>
      </div>
    );
  }

  const live = Boolean(production.videoJobId);
  const canApprove = scene.status === "review";
  const canRegen =
    scene.status === "review" || scene.status === "regenerating";
  const canExport =
    production.stage === "export" ||
    production.stage === "complete" ||
    production.scenes.every((s) => s.status === "approved");
  const blocked = liveJob?.status === "blocked_characters";
  const previewIsVideo =
    Boolean(scene.previewUrl?.includes("scene_video")) ||
    Boolean(scene.previewUrl?.includes("project_video")) ||
    scene.status === "approved";

  const selectScene = (id: string) => {
    setSelectedSceneId(id);
    if (id !== production.currentSceneId) {
      update({ ...production, currentSceneId: id });
    }
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <DirectorStrip />

      <div className="relative h-[min(56vh,600px)] shrink-0 border-b border-arena-line-dark">
        <WorkflowCanvas />
      </div>

      <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
        <aside className={STUDIO_RAIL}>
          <div className="px-6 pb-4 pt-8 md:px-8 md:pt-10">
            <p className={`${STUDIO_RAIL_LABEL} text-arena-sun`}>Timeline</p>
            <p className={`mt-3 ${STUDIO_RAIL_ITEM} text-arena-parchment`}>
              {production.title}
            </p>
            <p className={`mt-1 ${STUDIO_RAIL_META} text-arena-sepia`}>
              {genomeLabel(production.stage)}
              {live ? ` · job ${production.videoJobId?.slice(0, 8)}` : ""}
            </p>
          </div>
          <ul className="flex flex-1 overflow-x-auto px-2 pb-6 md:px-3 lg:block lg:overflow-y-auto">
            {production.scenes.map((s, i) => {
              const active = s.id === scene.id;
              return (
                <li key={s.id} className="min-w-[11rem] lg:min-w-0">
                  <button
                    type="button"
                    onClick={() => selectScene(s.id)}
                    aria-pressed={active}
                    className={`grid w-full grid-cols-[2.5rem_1fr] gap-3 px-4 py-5 text-left transition md:px-5 ${
                      active ? "bg-arena-ink" : "hover:bg-arena-ink/60"
                    }`}
                  >
                    <span className={`${STUDIO_RAIL_META} text-arena-sepia`}>
                      {String(i + 1).padStart(2, "0")}
                    </span>
                    <span className="min-w-0">
                      <span
                        className={`block truncate ${STUDIO_RAIL_ITEM} text-arena-parchment`}
                      >
                        {s.title}
                      </span>
                      <span
                        className={`mt-1 block ${STUDIO_RAIL_META} ${
                          s.status === "approved"
                            ? "text-heat-ok"
                            : s.status === "review"
                              ? "text-arena-sun"
                              : "text-arena-sepia"
                        }`}
                      >
                        {s.duration} · {s.status}
                        {s.score ? ` · ${s.score}` : ""}
                      </span>
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        </aside>

        <section className="flex min-w-0 flex-1 flex-col" key={scene.id}>
          <div className="relative flex min-h-[240px] flex-1 items-center justify-center bg-arena-ink">
            <div className="absolute inset-4 overflow-hidden border border-arena-line-dark cutout md:inset-6">
              {scene.previewUrl ? (
                <>
                  <AuthedMedia
                    src={scene.previewUrl}
                    kind={previewIsVideo ? "video" : "image"}
                    className="h-full w-full object-cover"
                    posterLabel={scene.title}
                  />
                  <div className="pointer-events-none absolute inset-x-0 bottom-0 bg-gradient-to-t from-ink/90 to-transparent px-5 py-4">
                    <p className="font-mono text-[9px] uppercase tracking-[0.2em] text-arena-sun">
                      Scene viewer · {scene.status}
                      {live ? " · live job" : ""}
                    </p>
                    <p className="font-display text-2xl text-arena-parchment">
                      {scene.title}
                    </p>
                  </div>
                </>
              ) : (
                <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center">
                  <p className="font-mono text-[9px] uppercase tracking-[0.22em] text-arena-sun">
                    Scene viewer · {scene.status}
                    {live ? " · live job" : " · awaiting plates"}
                  </p>
                  <p className="font-display text-3xl text-arena-parchment md:text-4xl">
                    {scene.title}
                  </p>
                  <p className="max-w-md text-sm text-arena-sepia">
                    {viewerCopy(scene, live)}
                  </p>
                </div>
              )}
            </div>
          </div>

          <div className="grid gap-0 border-t border-arena-line-dark lg:grid-cols-2">
            <div className="border-b border-arena-line-dark p-5 lg:border-b-0 lg:border-r lg:p-6">
              <p className="font-mono text-[9px] uppercase tracking-[0.18em] text-arena-sepia">
                Script · {scene.title}
              </p>
              <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed text-arena-parchment">
                {scene.script}
              </p>
            </div>

            <div className="p-5 lg:p-6">
              <p className="font-mono text-[9px] uppercase tracking-[0.18em] text-arena-sun">
                Director panel · {scene.title}
              </p>
              <h2 className="mt-2 font-display text-2xl text-arena-parchment">
                {briefing.task}
              </h2>
              <p className="mt-3 text-sm leading-relaxed text-arena-sepia">
                {briefing.reasoning}
              </p>
              {error ? (
                <div className="mt-3 space-y-2">
                  <p className="text-sm text-arena-sun">{error}</p>
                  {error.toLowerCase().includes("character") ? (
                    <StudioLinkButton href="/characters" variant="secondary">
                      Open characters
                    </StudioLinkButton>
                  ) : null}
                </div>
              ) : null}
              <dl className="mt-5 space-y-2 border-t border-arena-line-dark pt-4 font-mono text-[10px] uppercase tracking-[0.14em]">
                <div className="flex justify-between gap-4">
                  <dt className="text-arena-sepia">Confidence</dt>
                  <dd className="text-arena-parchment">{briefing.confidence}%</dd>
                </div>
                <div className="flex justify-between gap-4">
                  <dt className="text-arena-sepia">Delegated</dt>
                  <dd className="text-arena-parchment">{briefing.delegatedAgent}</dd>
                </div>
                <div className="flex justify-between gap-4">
                  <dt className="text-arena-sepia">Scene score</dt>
                  <dd className="text-arena-sun">{scene.score || "—"}</dd>
                </div>
                <div className="flex justify-between gap-4">
                  <dt className="text-arena-sepia">Outcome</dt>
                  <dd className="text-right text-arena-parchment">
                    {briefing.expectedOutcome}
                  </dd>
                </div>
              </dl>

              <div className="mt-6 flex flex-wrap gap-2">
                {!live ? (
                  <StudioButton
                    type="button"
                    disabled={busy || !isSignedIn}
                    onClick={() => void startVideoJob()}
                  >
                    {busy ? "Starting…" : "Start video job"}
                  </StudioButton>
                ) : null}
                {blocked ? (
                  <StudioButton
                    type="button"
                    disabled={busy}
                    onClick={() => void onResume()}
                  >
                    Resume cast check
                  </StudioButton>
                ) : null}
                <StudioButton
                  type="button"
                  disabled={!canApprove || busy}
                  onClick={() => void onApprove()}
                >
                  Approve scene
                </StudioButton>
                <StudioButton
                  type="button"
                  variant="secondary"
                  disabled={!canRegen || scene.status === "regenerating" || busy}
                  onClick={() => void onRegen()}
                >
                  Regenerate visual
                </StudioButton>
                <StudioButton
                  type="button"
                  variant="secondary"
                  disabled={!canExport || busy}
                  onClick={() => update(queueExport(production, "Movie"))}
                >
                  Export movie
                </StudioButton>
              </div>

              <StudioButton
                type="button"
                variant="ghost"
                onClick={reset}
                className="mt-6"
              >
                Reset session
              </StudioButton>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
