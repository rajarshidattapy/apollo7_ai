"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { useSessionProduction } from "@/lib/mock/use-session-production";
import {
  genomeLabel,
  storySynopsis,
  type MockProduction,
} from "@/lib/mock/session-production";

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
    <div className="flex min-h-0 flex-1">
      {/* Left sidebar — ChatGPT-style */}
      <aside className="flex w-[260px] shrink-0 flex-col border-r border-line bg-charcoal md:w-[280px]">
        <div className="border-b border-line p-3">
          <button
            type="button"
            onClick={openCompose}
            className="flex w-full items-center justify-center gap-2 border border-line bg-ink px-3 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-paper transition hover:border-accent hover:text-accent"
          >
            + New story
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-2">
          <p className="px-2 py-2 font-mono text-[9px] uppercase tracking-[0.2em] text-muted">
            Projects
          </p>
          {projects.length === 0 ? (
            <p className="px-2 py-4 text-sm text-muted">No projects yet.</p>
          ) : (
            <ul className="space-y-1">
              {projects.map((p) => {
                const active = viewingId === p.id && mode === "overview";
                return (
                  <li key={p.id}>
                    <button
                      type="button"
                      onClick={() => openOverview(p)}
                      className={`w-full rounded-sm px-3 py-2.5 text-left transition ${
                        active
                          ? "bg-surface focus-frame"
                          : "hover:bg-surface/60"
                      }`}
                    >
                      <p className="truncate font-display text-base text-paper">
                        {p.title}
                      </p>
                      <p className="mt-1 font-mono text-[9px] uppercase tracking-[0.12em] text-muted">
                        {genomeLabel(p.stage)} · {p.scenes.length} scenes
                      </p>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        {production ? (
          <div className="border-t border-line p-3">
            <button
              type="button"
              onClick={() => {
                reset();
                openCompose();
              }}
              className="w-full font-mono text-[10px] uppercase tracking-[0.14em] text-muted hover:text-accent"
            >
              Clear active session
            </button>
          </div>
        ) : null}
      </aside>

      {/* Main pane */}
      <section className="relative flex min-w-0 flex-1 flex-col bg-ink">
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
    <div className="flex flex-1 flex-col items-center justify-center px-6 py-12">
      <div className="w-full max-w-2xl">
        <h1 className="text-center font-display text-4xl text-paper md:text-5xl">
          Feed a story
        </h1>
        <p className="mx-auto mt-3 max-w-md text-center text-sm text-muted">
          Describe a premise. The Director will open a production genome from
          it.
        </p>

        <form onSubmit={onSubmit} className="mt-10">
          <div className="border border-line bg-charcoal focus-within:focus-frame">
            <textarea
              rows={5}
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="A ferry crosses black water at midnight…"
              className="w-full resize-none bg-transparent px-4 py-4 text-base text-paper outline-none placeholder:text-muted/50"
              disabled={loading}
            />
            <div className="flex items-center justify-between border-t border-line px-3 py-2">
              <span className="font-mono text-[9px] uppercase tracking-[0.16em] text-muted">
                Session mock
              </span>
              <button
                type="submit"
                disabled={loading || !prompt.trim()}
                className="border border-accent bg-accent px-4 py-2 font-mono text-[11px] uppercase tracking-[0.14em] text-paper disabled:opacity-40"
              >
                {loading ? "Starting…" : "Start production"}
              </button>
            </div>
          </div>
        </form>

        {loading ? (
          <div className="mt-6 flex items-center justify-center gap-3">
            <span className="relative flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full animate-pulse-ring rounded-full bg-accent" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-accent" />
            </span>
            <p className="font-display text-lg text-paper">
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
  return (
    <div className="flex flex-1 flex-col overflow-y-auto px-6 py-10 md:px-12">
      <div className="mx-auto w-full max-w-2xl">
        <button
          type="button"
          onClick={onBack}
          className="font-mono text-[10px] uppercase tracking-[0.16em] text-muted hover:text-accent"
        >
          ← New story
        </button>

        <p className="mt-6 font-mono text-[9px] uppercase tracking-[0.2em] text-accent">
          Project overview
        </p>
        <h1 className="mt-2 font-display text-4xl leading-tight text-paper md:text-5xl">
          {project.title}
        </h1>

        <dl className="mt-6 grid gap-3 border border-line bg-charcoal p-4 sm:grid-cols-3">
          <Meta label="Stage" value={genomeLabel(project.stage)} />
          <Meta
            label="Genome"
            value={`${Math.round(project.genomeProgress * 100)}%`}
          />
          <Meta label="Scenes" value={String(project.scenes.length)} />
          <Meta
            label="Created"
            value={new Date(project.createdAt).toLocaleString()}
          />
          <Meta
            label="Director"
            value={`${project.director.confidence}% conf.`}
          />
          <Meta
            label="Exports"
            value={String(project.exports.length)}
          />
        </dl>

        <div className="mt-8">
          <p className="font-mono text-[9px] uppercase tracking-[0.18em] text-muted">
            Story synopsis
          </p>
          <p className="mt-2 text-base leading-relaxed text-paper/85">
            {storySynopsis(project, 320)}
          </p>
        </div>

        <div className="mt-8">
          <p className="font-mono text-[9px] uppercase tracking-[0.18em] text-muted">
            Screenplay beats
          </p>
          <ul className="mt-3 divide-y divide-line border border-line">
            {project.scenes.map((s) => (
              <li key={s.id} className="bg-surface px-4 py-3">
                <div className="flex items-baseline justify-between gap-3">
                  <p className="font-display text-lg text-paper">{s.title}</p>
                  <span className="font-mono text-[9px] uppercase tracking-[0.12em] text-muted">
                    {s.status}
                    {s.score ? ` · ${s.score}` : ""}
                  </span>
                </div>
                <p className="mt-1 line-clamp-2 text-sm text-muted">
                  {s.script}
                </p>
              </li>
            ))}
          </ul>
        </div>

        <div className="mt-8 flex flex-wrap gap-2">
          <Link
            href="/production"
            className="border border-accent bg-accent px-5 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-paper"
          >
            Open production
          </Link>
          <Link
            href="/exports"
            className="border border-line px-5 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-paper"
          >
            Exports
          </Link>
          <button
            type="button"
            onClick={onReset}
            className="px-4 py-2.5 font-mono text-[11px] uppercase tracking-[0.14em] text-muted hover:text-accent"
          >
            Remove from session
          </button>
        </div>
      </div>
    </div>
  );
}

function Meta({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="font-mono text-[9px] uppercase tracking-[0.14em] text-muted">
        {label}
      </dt>
      <dd className="mt-1 text-sm text-paper">{value}</dd>
    </div>
  );
}
