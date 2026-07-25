"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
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

const WorkflowCanvas = dynamic(
  () =>
    import("@/components/dashboard/WorkflowCanvas").then(
      (m) => m.WorkflowCanvas,
    ),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-[min(42vh,420px)] items-center justify-center bg-charcoal">
        <p className="font-mono text-[10px] uppercase tracking-[0.2em] text-muted">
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
        <p className="font-mono text-[11px] uppercase tracking-[0.18em] text-muted">
          Loading session…
        </p>
      </div>
    );
  }

  if (!production || !scene || !briefing) {
    return (
      <div className="flex flex-1 flex-col justify-center px-8 py-20 md:px-16">
        <p className="font-mono text-[10px] uppercase tracking-[0.22em] text-accent">
          Production
        </p>
        <h1 className="mt-3 font-display text-5xl text-paper">No project open</h1>
        <p className="mt-4 max-w-md text-muted">
          The genome visualizer is project-scoped. Feed a story to open a
          production session.
        </p>
        <Link
          href="/projects"
          className="mt-8 inline-flex w-fit border border-accent bg-accent px-5 py-2.5 font-mono text-[11px] uppercase tracking-[0.16em] text-paper"
        >
          Feed a story on Projects
        </Link>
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

      <div className="relative h-[min(56vh,600px)] shrink-0 border-b border-line">
        <WorkflowCanvas />
      </div>

      <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
        <aside className="border-b border-line lg:w-56 lg:shrink-0 lg:border-b-0 lg:border-r">
          <div className="border-b border-line px-4 py-4">
            <p className="font-mono text-[9px] uppercase tracking-[0.2em] text-accent">
              Timeline
            </p>
            <p className="mt-1 font-display text-xl text-paper">
              {production.title}
            </p>
            <p className="font-mono text-[9px] uppercase tracking-[0.14em] text-muted">
              {genomeLabel(production.stage)}
            </p>
          </div>
          <ul className="flex overflow-x-auto lg:block lg:overflow-visible">
            {production.scenes.map((s) => {
              const active = s.id === scene.id;
              return (
                <li key={s.id}>
                  <button
                    type="button"
                    onClick={() => selectScene(s.id)}
                    aria-pressed={active}
                    className={`flex w-full min-w-[140px] flex-col border-r border-line px-4 py-4 text-left transition hover:bg-surface lg:border-r-0 lg:border-b ${
                      active ? "bg-surface focus-frame" : ""
                    }`}
                  >
                    <span className="font-mono text-[9px] text-muted">
                      {s.duration}
                    </span>
                    <span className="font-display text-lg text-paper">
                      {s.title}
                    </span>
                    <span
                      className={`mt-1 font-mono text-[9px] uppercase tracking-[0.14em] ${
                        s.status === "approved"
                          ? "text-heat-ok"
                          : s.status === "review"
                            ? "text-accent"
                            : "text-muted"
                      }`}
                    >
                      {s.status}
                      {s.score ? ` · ${s.score}` : ""}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        </aside>

        <section className="flex min-w-0 flex-1 flex-col" key={scene.id}>
          <div className="relative flex min-h-[240px] flex-1 items-center justify-center bg-charcoal">
            <div className="absolute inset-4 overflow-hidden border border-line cutout md:inset-6">
              {scene.status === "queued" ? (
                <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center">
                  <p className="font-mono text-[9px] uppercase tracking-[0.22em] text-accent">
                    Scene viewer · {scene.status}
                  </p>
                  <p className="font-display text-3xl text-paper md:text-4xl">
                    {scene.title}
                  </p>
                  <p className="max-w-md text-sm text-muted">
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
                    <p className="font-mono text-[9px] uppercase tracking-[0.2em] text-accent">
                      Scene viewer · {scene.status} · demo stock
                    </p>
                    <p className="font-display text-2xl text-paper">
                      {scene.title}
                    </p>
                  </div>
                </>
              )}
            </div>
          </div>

          <div className="grid gap-0 border-t border-line lg:grid-cols-2">
            <div className="border-b border-line p-5 lg:border-b-0 lg:border-r lg:p-6">
              <p className="font-mono text-[9px] uppercase tracking-[0.18em] text-muted">
                Script · {scene.title}
              </p>
              <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed text-paper">
                {scene.script}
              </p>
            </div>

            <div className="p-5 lg:p-6">
              <p className="font-mono text-[9px] uppercase tracking-[0.18em] text-accent">
                Director panel · {scene.title}
              </p>
              <h2 className="mt-2 font-display text-2xl text-paper">
                {briefing.task}
              </h2>
              <p className="mt-3 text-sm leading-relaxed text-muted">
                {briefing.reasoning}
              </p>
              <dl className="mt-5 space-y-2 border-t border-line pt-4 font-mono text-[10px] uppercase tracking-[0.14em]">
                <div className="flex justify-between gap-4">
                  <dt className="text-muted">Confidence</dt>
                  <dd className="text-paper">{briefing.confidence}%</dd>
                </div>
                <div className="flex justify-between gap-4">
                  <dt className="text-muted">Delegated</dt>
                  <dd className="text-paper">{briefing.delegatedAgent}</dd>
                </div>
                <div className="flex justify-between gap-4">
                  <dt className="text-muted">Scene score</dt>
                  <dd className="text-accent">{scene.score || "—"}</dd>
                </div>
                <div className="flex justify-between gap-4">
                  <dt className="text-muted">Outcome</dt>
                  <dd className="text-right text-paper">
                    {briefing.expectedOutcome}
                  </dd>
                </div>
              </dl>

              <div className="mt-6 flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={!canApprove}
                  onClick={() => update(approveScene(production, scene.id))}
                  className="border border-accent bg-accent px-4 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-paper disabled:cursor-not-allowed disabled:opacity-30"
                >
                  Approve scene
                </button>
                <button
                  type="button"
                  disabled={!canRegen || scene.status === "regenerating"}
                  onClick={() =>
                    update(regenerateScene(production, scene.id, "visual"))
                  }
                  className="border border-line px-4 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-paper hover:border-accent disabled:cursor-not-allowed disabled:opacity-30"
                >
                  Regenerate visual
                </button>
                <button
                  type="button"
                  disabled={!canExport}
                  onClick={() => update(queueExport(production, "Movie"))}
                  className="border border-line px-4 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-paper hover:border-accent disabled:cursor-not-allowed disabled:opacity-30"
                >
                  Export movie
                </button>
              </div>

              <button
                type="button"
                onClick={reset}
                className="mt-6 block font-mono text-[10px] uppercase tracking-[0.16em] text-muted hover:text-accent"
              >
                Reset session
              </button>
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
