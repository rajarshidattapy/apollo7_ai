"use client";

import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import {
  StudioButton,
  StudioLabel,
  StudioLinkButton,
  StudioTextarea,
} from "@/components/studio/StudioControls";
import { useSessionProduction } from "@/lib/mock/use-session-production";
import {
  genomeLabel,
  storySynopsis,
  type MockProduction,
} from "@/lib/mock/session-production";
import {
  STUDIO_RAIL,
  STUDIO_RAIL_INDEX,
  STUDIO_RAIL_ITEM,
  STUDIO_RAIL_LABEL,
  STUDIO_RAIL_META,
  STUDIO_RAIL_TITLE,
} from "@/lib/studio-rail";

type CenterMode = "compose" | "overview";

export default function ProjectsPage() {
  const router = useRouter();
  const { production, projects, selectProject, startStory, reset } =
    useSessionProduction();
  const [mode, setMode] = useState<CenterMode>("compose");
  const [prompt, setPrompt] = useState("");
  const [loading, setLoading] = useState(false);
  const [viewingId, setViewingId] = useState<string | null>(null);

  const viewing = useMemo(() => {
    if (!viewingId) return null;
    return projects.find((p) => p.id === viewingId) ?? null;
  }, [projects, viewingId]);

  function openCompose() {
    setMode("compose");
    setViewingId(null);
    selectProject(null);
  }

  function openOverview(project: MockProduction) {
    setMode("overview");
    setViewingId(project.id);
    selectProject(project.id);
  }

  function handleStart(e: React.FormEvent) {
    e.preventDefault();
    if (!prompt.trim()) return;
    setLoading(true);
    const p = startStory(prompt);
    setPrompt("");
    window.setTimeout(() => {
      setLoading(false);
      setViewingId(p.id);
      setMode("overview");
      router.push("/production");
    }, 700);
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
      {/* Dark dossier rail */}
      <aside className={`relative ${STUDIO_RAIL} text-arena-parchment`}>
        <div className="px-6 pb-4 pt-8 md:px-8 md:pt-10">
          <p className={`${STUDIO_RAIL_LABEL} text-arena-sun`}>Projects</p>
          <h2 className={`mt-3 ${STUDIO_RAIL_TITLE} text-arena-parchment`}>
            Arena shelf
          </h2>
          <StudioButton type="button" onClick={openCompose} className="mt-8">
            + New story
          </StudioButton>
        </div>

        <div className="flex-1 overflow-y-auto px-2 pb-6 md:px-3">
          {projects.length === 0 ? (
            <p className="px-4 py-6 text-sm font-light leading-relaxed text-arena-sepia">
              No productions yet. Feed a story to open the arena.
            </p>
          ) : (
            <ul>
              {projects.map((p, i) => {
                const active = viewingId === p.id && mode === "overview";
                return (
                  <li key={p.id}>
                    <button
                      type="button"
                      onClick={() => openOverview(p)}
                      className={`grid w-full grid-cols-[2.5rem_1fr] gap-3 px-4 py-5 text-left transition md:px-5 ${
                        active
                          ? "bg-arena-parchment/[0.06]"
                          : "hover:bg-arena-parchment/[0.04]"
                      }`}
                    >
                      <span
                        className={`${STUDIO_RAIL_INDEX} text-arena-sepia`}
                      >
                        {String(i + 1).padStart(2, "0")}
                      </span>
                      <span className="min-w-0">
                        <span
                          className={`block truncate ${STUDIO_RAIL_ITEM} text-arena-parchment`}
                        >
                          {p.title}
                        </span>
                        <span
                          className={`mt-1 block ${STUDIO_RAIL_META} text-arena-sepia`}
                        >
                          {genomeLabel(p.stage)} · {p.scenes.length} scenes
                        </span>
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        {production ? (
          <div className="px-6 pb-8 md:px-8">
            <StudioButton
              type="button"
              variant="ghost"
              onClick={() => {
                reset();
                openCompose();
              }}
            >
              Clear active session
            </StudioButton>
          </div>
        ) : null}
      </aside>

      {/* Open stage — no boxes */}
      <section className="relative flex min-w-0 flex-1 flex-col bg-arena-charcoal">
        <div
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_50%_18%,rgba(212,114,42,0.14),transparent_52%)]"
          aria-hidden
        />
        {mode === "compose" || !viewing ? (
          <ComposePane
            prompt={prompt}
            setPrompt={setPrompt}
            loading={loading}
            onSubmit={handleStart}
          />
        ) : (
          <OverviewPane
            project={viewing}
            onBack={openCompose}
            onReset={() => {
              reset();
              openCompose();
            }}
          />
        )}
      </section>
    </div>
  );
}

function ComposePane({
  prompt,
  setPrompt,
  loading,
  onSubmit,
}: {
  prompt: string;
  setPrompt: (v: string) => void;
  loading: boolean;
  onSubmit: (e: React.FormEvent) => void;
}) {
  return (
    <div className="relative z-10 flex flex-1 flex-col items-center justify-center px-6 py-16 md:px-12">
      <div className="w-full max-w-2xl text-center">
        <p className="font-arena-sans text-[11px] font-normal uppercase tracking-[0.28em] text-arena-sun">
          Story intake
        </p>
        <h1 className="mt-5 font-arena-display text-[clamp(3rem,7vw,5rem)] font-medium leading-[0.92] tracking-[-0.03em] text-arena-parchment">
          Feed a story
        </h1>
        <p className="mx-auto mt-5 max-w-lg text-base font-light leading-relaxed text-arena-parchment/60">
          Describe a premise. The Director opens a production genome and
          assigns cohorts to earn the cut.
        </p>

        <form onSubmit={onSubmit} className="mt-14 text-left">
          <StudioLabel htmlFor="story-intake">Story premise</StudioLabel>
          <StudioTextarea
            id="story-intake"
            rows={5}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="A ferry crosses black water at midnight…"
            disabled={loading}
          />
          <div className="mt-5 flex flex-wrap items-center justify-between gap-4">
            <span className="font-arena-mono text-[9px] uppercase tracking-[0.18em] text-arena-parchment/35">
              Session mock
            </span>
            <StudioButton
              type="submit"
              disabled={loading || !prompt.trim()}
              className="px-8 py-3.5 text-[12px] tracking-[0.18em]"
            >
              {loading ? "Opening…" : "Start production"}
              {!loading ? <span aria-hidden>→</span> : null}
            </StudioButton>
          </div>
        </form>

        {loading ? (
          <div className="mt-10 flex items-center justify-center gap-3">
            <span className="relative flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full animate-pulse-ring rounded-full bg-arena-sun" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-arena-sun" />
            </span>
            <p className="font-arena-display text-xl font-medium text-arena-parchment">
              Director opening cortex…
            </p>
          </div>
        ) : null}
      </div>
    </div>
  );
}

function OverviewPane({
  project,
  onBack,
  onReset,
}: {
  project: MockProduction;
  onBack: () => void;
  onReset: () => void;
}) {
  const metas = [
    { label: "Stage", value: genomeLabel(project.stage) },
    {
      label: "Genome",
      value: `${Math.round(project.genomeProgress * 100)}%`,
    },
    { label: "Scenes", value: String(project.scenes.length) },
    {
      label: "Director",
      value: `${project.director.confidence}% conf.`,
    },
  ];

  return (
    <div className="relative z-10 flex flex-1 flex-col overflow-y-auto px-6 py-12 md:px-14 lg:px-16">
      <div className="mx-auto w-full max-w-3xl">
        <StudioButton type="button" variant="ghost" onClick={onBack}>
          ← New story
        </StudioButton>

        <p className="mt-10 font-arena-sans text-[11px] font-normal uppercase tracking-[0.28em] text-arena-sun">
          Project overview
        </p>
        <h1 className="mt-4 font-arena-display text-[clamp(2.5rem,5vw,4rem)] font-medium leading-[1.05] tracking-[-0.02em] text-arena-parchment">
          {project.title}
        </h1>

        <ul className="mt-10 flex flex-wrap gap-x-10 gap-y-4">
          {metas.map((m) => (
            <li key={m.label}>
              <p className="font-arena-mono text-[9px] uppercase tracking-[0.16em] text-arena-parchment/40">
                {m.label}
              </p>
              <p className="mt-1 font-arena-display text-xl font-medium text-arena-parchment">
                {m.value}
              </p>
            </li>
          ))}
        </ul>

        <div className="mt-12">
          <p className="font-arena-sans text-[11px] uppercase tracking-[0.2em] text-arena-sun">
            Story synopsis
          </p>
          <p className="mt-4 max-w-2xl text-base font-light leading-[1.75] text-arena-parchment/75">
            {storySynopsis(project, 320)}
          </p>
        </div>

        <div className="mt-14">
          <p className="font-arena-sans text-[11px] uppercase tracking-[0.2em] text-arena-sun">
            Screenplay beats
          </p>
          <ol className="mt-6">
            {project.scenes.map((s, i) => (
              <li
                key={s.id}
                className="grid grid-cols-[2.75rem_1fr] gap-4 py-6 first:pt-0"
              >
                <span className="font-arena-sans text-[11px] uppercase tracking-[0.14em] text-arena-sun">
                  {String(i + 1).padStart(2, "0")}
                </span>
                <div>
                  <div className="flex flex-wrap items-baseline justify-between gap-3">
                    <p className="font-arena-display text-2xl font-medium tracking-[-0.02em] text-arena-parchment">
                      {s.title}
                    </p>
                    <span className="font-arena-mono text-[9px] uppercase tracking-[0.12em] text-arena-parchment/40">
                      {s.status}
                      {s.score ? ` · ${s.score}` : ""}
                    </span>
                  </div>
                  <p className="mt-2 line-clamp-2 text-sm font-light leading-relaxed text-arena-parchment/55">
                    {s.script}
                  </p>
                </div>
              </li>
            ))}
          </ol>
        </div>

        <div className="mt-12 flex flex-wrap items-center gap-3">
          <StudioLinkButton href="/production" className="px-8 py-3.5">
            Open production
            <span aria-hidden>→</span>
          </StudioLinkButton>
          <StudioLinkButton href="/exports" variant="secondary">
            Exports
          </StudioLinkButton>
          <StudioButton type="button" variant="ghost" onClick={onReset}>
            Remove from session
          </StudioButton>
        </div>
      </div>
    </div>
  );
}
