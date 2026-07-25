"use client";

import dynamic from "next/dynamic";
import { useEffect, useMemo, useState } from "react";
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
  STUDIO_RAIL,
  STUDIO_RAIL_ITEM,
  STUDIO_RAIL_LABEL,
  STUDIO_RAIL_META,
} from "@/lib/studio-rail";
import { StudioButton, StudioLinkButton } from "@/components/studio/StudioControls";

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

function viewerCopy(scene: MockScene): string {
  switch (scene.status) {
    case "generating":
    case "regenerating":
      return "Neural activity — agents rewriting this frame…";
    case "queued":
      return "Waiting in the genome queue. Script ready; plates not generated yet.";
    case "approved":
      return "Approved plate locked in the cut. Preview stands in for picture + sound.";
    case "review":
      return "Preview placeholder for generated picture + sound. Decide below.";
    default:
      return "Preview placeholder for generated picture + sound.";
  }
}

export function ProductionWorkspace() {
  const { production, ready, update, reset } = useSessionProduction();
  const [selectedSceneId, setSelectedSceneId] = useState<string | null>(null);

  // Bind selection to the open project; keep user's pick while browsing scenes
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

  // When pipeline advances focus (approve → next), follow unless user is browsing another scene
  useEffect(() => {
    if (!production) return;
    setSelectedSceneId((prev) => {
      if (!prev) return production.currentSceneId;
      const prevScene = production.scenes.find((s) => s.id === prev);
      // Stay on a scene the user is inspecting if it's not the live focus and still exists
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

  const canApprove = scene.status === "review";
  const canRegen =
    scene.status === "review" || scene.status === "regenerating";
  const canExport =
    production.stage === "export" ||
    production.stage === "complete" ||
    production.scenes.every((s) => s.status === "approved");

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
              {scene.status === "queued" ? (
                <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center">
                  <p className="font-mono text-[9px] uppercase tracking-[0.22em] text-arena-sun">
                    Scene viewer · {scene.status}
                  </p>
                  <p className="font-display text-3xl text-arena-parchment md:text-4xl">
                    {scene.title}
                  </p>
                  <p className="max-w-md text-sm text-arena-sepia">
                    {viewerCopy(scene)}
                  </p>
                </div>
              ) : (
                <>
                  <video
                    key={scene.id}
                    className="h-full w-full object-cover"
                    src="/demo/orpheus-demo.mp4"
                    autoPlay
                    muted
                    loop
                    playsInline
                    controls
                  />
                  <div className="pointer-events-none absolute inset-x-0 bottom-0 bg-gradient-to-t from-ink/90 to-transparent px-5 py-4">
                    <p className="font-mono text-[9px] uppercase tracking-[0.2em] text-arena-sun">
                      Scene viewer · {scene.status} · demo stock
                    </p>
                    <p className="font-display text-2xl text-arena-parchment">
                      {scene.title}
                    </p>
                  </div>
                </>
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
                <StudioButton
                  type="button"
                  disabled={!canApprove}
                  onClick={() => update(approveScene(production, scene.id))}
                >
                  Approve scene
                </StudioButton>
                <StudioButton
                  type="button"
                  variant="secondary"
                  disabled={!canRegen || scene.status === "regenerating"}
                  onClick={() =>
                    update(regenerateScene(production, scene.id, "visual"))
                  }
                >
                  Regenerate visual
                </StudioButton>
                <StudioButton
                  type="button"
                  variant="secondary"
                  disabled={!canExport}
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
