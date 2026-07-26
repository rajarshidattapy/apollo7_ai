"use client";

import { useAuth } from "@clerk/nextjs";
import { useRouter } from "next/navigation";
import {
  useMemo,
  useState,
  type Dispatch,
  type FormEvent,
  type SetStateAction,
} from "react";
import {
  StudioButton,
  StudioInput,
  StudioLabel,
  StudioLinkButton,
  StudioSelect,
  StudioTextarea,
} from "@/components/studio/StudioControls";
import { useSessionProduction } from "@/lib/mock/use-session-production";
import {
  genomeLabel,
  storySynopsis,
  type MockProduction,
} from "@/lib/mock/session-production";
import {
  createBackendProject,
  INTAKE_PHASE_LABEL,
  startBackendProduction,
  type IntakePhase,
  type ProjectCreateBody,
} from "@/lib/start-backend-production";
import {
  STUDIO_RAIL,
  STUDIO_RAIL_ITEM,
  STUDIO_RAIL_LABEL,
  STUDIO_RAIL_META,
  STUDIO_RAIL_TITLE,
} from "@/lib/studio-rail";

type CenterMode = "create" | "compose" | "overview";

type OutputFormatOption = "audio" | "video" | "both";

const GENRE_OPTIONS = [
  "comedy",
  "tragedy",
  "thriller",
  "horror",
  "drama",
  "romance",
  "action",
  "mystery",
  "fantasy",
  "sci-fi",
] as const;

const LANGUAGE_OPTIONS = [
  { value: "en", label: "English" },
  { value: "hi", label: "Hindi" },
  { value: "es", label: "Spanish" },
  { value: "fr", label: "French" },
  { value: "de", label: "German" },
  { value: "ja", label: "Japanese" },
  { value: "ko", label: "Korean" },
  { value: "zh", label: "Chinese" },
] as const;

const PACING_OPTIONS = ["slow", "moderate", "fast"] as const;

type CreateFormState = {
  title: string;
  source_language: string;
  target_languages: string;
  genre: string;
  target_audience: string;
  target_duration_seconds: string;
  output_formats: OutputFormatOption[];
  tone: string;
  visual_style: string;
  music_style: string;
  pacing: string;
  narration_style: string;
};

const EMPTY_CREATE_FORM: CreateFormState = {
  title: "",
  source_language: "en",
  target_languages: "en",
  genre: "drama",
  target_audience: "general",
  target_duration_seconds: "120",
  output_formats: ["video"],
  tone: "",
  visual_style: "",
  music_style: "",
  pacing: "moderate",
  narration_style: "cinematic",
};

type DraftProject = {
  id: string;
  title: string;
};

function parseLanguages(raw: string): string[] {
  return raw
    .split(/[,\s]+/)
    .map((s) => s.trim().toLowerCase())
    .filter(Boolean);
}

function formToCreateBody(form: CreateFormState): ProjectCreateBody {
  const targetLanguages = parseLanguages(form.target_languages);
  const tone = form.tone
    .split(/[,]+/)
    .map((s) => s.trim())
    .filter(Boolean);
  const duration = Number(form.target_duration_seconds);

  return {
    title: form.title.trim(),
    source_language: form.source_language || "en",
    target_languages: targetLanguages.length ? targetLanguages : ["en"],
    genre: form.genre || undefined,
    target_audience: form.target_audience.trim() || undefined,
    target_duration_seconds:
      Number.isFinite(duration) && duration >= 30
        ? Math.min(3600, Math.round(duration))
        : undefined,
    output_formats: form.output_formats.length
      ? form.output_formats
      : ["video"],
    creative_preferences: {
      tone,
      visual_style: form.visual_style.trim() || null,
      music_style: form.music_style.trim() || null,
      pacing: form.pacing || null,
      narration_style: form.narration_style.trim() || null,
    },
  };
}

export default function ProjectsPage() {
  const router = useRouter();
  const { getToken, isSignedIn } = useAuth();
  const { production, projects, selectProject, adoptProduction, reset } =
    useSessionProduction();
  const [mode, setMode] = useState<CenterMode>("create");
  const [createForm, setCreateForm] =
    useState<CreateFormState>(EMPTY_CREATE_FORM);
  const [draftProject, setDraftProject] = useState<DraftProject | null>(null);
  const [prompt, setPrompt] = useState("");
  const [loading, setLoading] = useState(false);
  const [phase, setPhase] = useState<IntakePhase>("idle");
  const [error, setError] = useState<string | null>(null);
  const [viewingId, setViewingId] = useState<string | null>(null);

  const viewing = useMemo(() => {
    if (!viewingId) return null;
    return projects.find((p) => p.id === viewingId) ?? null;
  }, [projects, viewingId]);

  function openCreate() {
    setMode("create");
    setViewingId(null);
    selectProject(null);
    setDraftProject(null);
    setCreateForm(EMPTY_CREATE_FORM);
    setPrompt("");
    setError(null);
    setPhase("idle");
  }

  function openOverview(project: MockProduction) {
    setMode("overview");
    setViewingId(project.id);
    selectProject(project.id);
  }

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    if (!createForm.title.trim()) return;
    if (!isSignedIn) {
      setError("Sign in so the Director can call the Backend.");
      return;
    }

    // Already created — return to story intake without a second POST.
    if (draftProject?.id) {
      setDraftProject({
        ...draftProject,
        title: createForm.title.trim(),
      });
      setMode("compose");
      setError(null);
      return;
    }

    setLoading(true);
    setError(null);
    setPhase("project");
    try {
      const created = await createBackendProject(
        () => getToken(),
        formToCreateBody(createForm),
      );
      setDraftProject(created);
      setMode("compose");
      setPhase("idle");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create project");
      setPhase("idle");
    } finally {
      setLoading(false);
    }
  }

  async function handleStart(e: FormEvent) {
    e.preventDefault();
    if (!prompt.trim()) return;
    if (!isSignedIn) {
      setError("Sign in so the Director can call the Backend.");
      return;
    }
    if (!draftProject?.id) {
      setError("Create a project before feeding the story.");
      setMode("create");
      return;
    }

    setLoading(true);
    setError(null);
    setPhase("source");
    try {
      const p = await startBackendProduction(
        () => getToken(),
        prompt,
        setPhase,
        { projectId: draftProject.id },
      );
      adoptProduction(p);
      setPrompt("");
      setDraftProject(null);
      setCreateForm(EMPTY_CREATE_FORM);
      setViewingId(p.id);
      setMode("overview");
      router.push("/production");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start production");
      setPhase("idle");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
      <aside className={`relative ${STUDIO_RAIL} text-arena-parchment`}>
        <div className="px-6 pb-4 pt-8 md:px-8 md:pt-10">
          <p className={`${STUDIO_RAIL_LABEL} text-arena-sun`}>Projects</p>
          <h2 className={`mt-3 ${STUDIO_RAIL_TITLE} text-arena-parchment`}>
            Arena shelf
          </h2>
          <StudioButton type="button" onClick={openCreate} className="mt-8">
            + New production
          </StudioButton>
        </div>

        <div className="flex-1 overflow-y-auto px-2 pb-6 md:px-3">
          {projects.length === 0 ? (
            <p className="px-4 py-6 text-sm font-light leading-relaxed text-arena-sepia">
              No productions yet. Create a project, then feed a story to open
              the arena.
            </p>
          ) : (
            <ul>
              {projects.map((p) => {
                const active = viewingId === p.id && mode === "overview";
                return (
                  <li key={p.id}>
                    <button
                      type="button"
                      onClick={() => openOverview(p)}
                      className={`w-full px-4 py-5 text-left transition md:px-5 ${
                        active
                          ? "bg-arena-parchment/[0.06]"
                          : "hover:bg-arena-parchment/[0.04]"
                      }`}
                    >
                      <span className="min-w-0 block">
                        <span
                          className={`block truncate ${STUDIO_RAIL_ITEM} text-arena-parchment`}
                        >
                          {p.title}
                        </span>
                        <span
                          className={`mt-1 block ${STUDIO_RAIL_META} text-arena-sepia`}
                        >
                          {genomeLabel(p.stage)} · {p.scenes.length} scenes
                          {p.backendProjectId ? " · live" : ""}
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
                openCreate();
              }}
            >
              Clear active session
            </StudioButton>
          </div>
        ) : null}
      </aside>

      <section className="relative flex min-w-0 flex-1 flex-col bg-arena-charcoal">
        <div
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_50%_18%,rgba(212,114,42,0.14),transparent_52%)]"
          aria-hidden
        />
        {mode === "create" ? (
          <CreatePane
            form={createForm}
            setForm={setCreateForm}
            loading={loading}
            phase={phase}
            error={error}
            signedIn={Boolean(isSignedIn)}
            onSubmit={(ev) => void handleCreate(ev)}
          />
        ) : mode === "compose" || !viewing ? (
          <ComposePane
            projectTitle={draftProject?.title ?? createForm.title}
            prompt={prompt}
            setPrompt={setPrompt}
            loading={loading}
            phase={phase}
            error={error}
            signedIn={Boolean(isSignedIn)}
            onBack={() => {
              setMode("create");
              setError(null);
              setPhase("idle");
            }}
            onSubmit={(ev) => void handleStart(ev)}
          />
        ) : (
          <OverviewPane
            project={viewing}
            onBack={openCreate}
            onReset={() => {
              reset();
              openCreate();
            }}
          />
        )}
      </section>
    </div>
  );
}

function IntakeSteps({ current }: { current: "create" | "story" }) {
  const steps = [
    { id: "create" as const, label: "01 Create" },
    { id: "story" as const, label: "02 Feed story" },
  ];

  return (
    <ol className="flex flex-wrap items-center gap-x-6 gap-y-2">
      {steps.map((step) => {
        const active = step.id === current;
        const done = current === "story" && step.id === "create";
        return (
          <li key={step.id} className="flex items-center gap-2">
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                active || done ? "bg-arena-sun" : "bg-arena-parchment/25"
              }`}
              aria-hidden
            />
            <span
              className={`font-arena-sans text-[11px] uppercase tracking-[0.22em] ${
                active
                  ? "text-arena-sun"
                  : done
                    ? "text-arena-parchment/55"
                    : "text-arena-parchment/30"
              }`}
            >
              {step.label}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

function CreatePane({
  form,
  setForm,
  loading,
  phase,
  error,
  signedIn,
  onSubmit,
}: {
  form: CreateFormState;
  setForm: Dispatch<SetStateAction<CreateFormState>>;
  loading: boolean;
  phase: IntakePhase;
  error: string | null;
  signedIn: boolean;
  onSubmit: (e: FormEvent) => void;
}) {
  function patch<K extends keyof CreateFormState>(
    key: K,
    value: CreateFormState[K],
  ) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  function toggleFormat(format: OutputFormatOption) {
    setForm((prev) => {
      const has = prev.output_formats.includes(format);
      const next = has
        ? prev.output_formats.filter((f) => f !== format)
        : [...prev.output_formats, format];
      return {
        ...prev,
        output_formats: next.length ? next : prev.output_formats,
      };
    });
  }

  return (
    <div className="relative z-10 flex flex-1 flex-col overflow-y-auto px-6 py-12 md:px-12 lg:px-16">
      <div className="mx-auto grid w-full max-w-6xl gap-12 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,0.9fr)] lg:items-start">
        <div>
          <IntakeSteps current="create" />
          <p className="mt-10 font-arena-sans text-[11px] font-normal uppercase tracking-[0.28em] text-arena-sun">
            Create project
          </p>
          <h1 className="mt-5 font-arena-display text-[clamp(2.75rem,6vw,4.5rem)] font-medium leading-[0.94] tracking-[-0.03em] text-arena-parchment">
            Open a production
          </h1>
          <p className="mt-5 max-w-md text-base font-light leading-relaxed text-arena-parchment/60">
            Set the Director&apos;s brief — title, language, format, and
            creative preferences — before the story enters the arena.
          </p>

          <div className="mt-12 hidden lg:block">
            <p className="font-arena-mono text-[9px] uppercase tracking-[0.18em] text-arena-parchment/35">
              Next
            </p>
            <p className="mt-2 font-arena-display text-2xl font-medium text-arena-parchment/80">
              Feed the story source
            </p>
          </div>
        </div>

        <form onSubmit={onSubmit} className="min-w-0 space-y-6">
          <div>
            <StudioLabel htmlFor="project-title">Story title</StudioLabel>
            <StudioInput
              id="project-title"
              value={form.title}
              onChange={(e) => patch("title", e.target.value)}
              placeholder="The Sunborn"
              disabled={loading}
              required
              autoFocus
            />
          </div>

          <div className="grid gap-5 sm:grid-cols-2">
            <div>
              <StudioLabel htmlFor="source-language">Primary language</StudioLabel>
              <StudioSelect
                id="source-language"
                value={form.source_language}
                onChange={(e) => patch("source_language", e.target.value)}
                disabled={loading}
              >
                {LANGUAGE_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </StudioSelect>
            </div>
            <div>
              <StudioLabel htmlFor="target-languages">
                Target languages
              </StudioLabel>
              <StudioInput
                id="target-languages"
                value={form.target_languages}
                onChange={(e) => patch("target_languages", e.target.value)}
                placeholder="en, hi"
                disabled={loading}
              />
            </div>
          </div>

          <div className="grid gap-5 sm:grid-cols-2">
            <div>
              <StudioLabel htmlFor="genre">Genre</StudioLabel>
              <StudioSelect
                id="genre"
                value={form.genre}
                onChange={(e) => patch("genre", e.target.value)}
                disabled={loading}
              >
                {GENRE_OPTIONS.map((g) => (
                  <option key={g} value={g}>
                    {g}
                  </option>
                ))}
              </StudioSelect>
            </div>
            <div>
              <StudioLabel htmlFor="target-audience">Target audience</StudioLabel>
              <StudioInput
                id="target-audience"
                value={form.target_audience}
                onChange={(e) => patch("target_audience", e.target.value)}
                placeholder="general"
                disabled={loading}
              />
            </div>
          </div>

          <div className="grid gap-5 sm:grid-cols-2">
            <div>
              <StudioLabel htmlFor="duration">
                Target duration (seconds)
              </StudioLabel>
              <StudioInput
                id="duration"
                type="number"
                min={30}
                max={3600}
                value={form.target_duration_seconds}
                onChange={(e) =>
                  patch("target_duration_seconds", e.target.value)
                }
                disabled={loading}
              />
            </div>
            <div>
              <StudioLabel>Output formats</StudioLabel>
              <div className="flex flex-wrap gap-2 pt-1">
                {(["audio", "video", "both"] as const).map((format) => {
                  const selected = form.output_formats.includes(format);
                  return (
                    <button
                      key={format}
                      type="button"
                      disabled={loading}
                      onClick={() => toggleFormat(format)}
                      className={`border px-3 py-2 font-arena-sans text-[11px] uppercase tracking-[0.14em] transition ${
                        selected
                          ? "border-arena-sun bg-arena-sun/15 text-arena-sun"
                          : "border-arena-parchment/20 text-arena-parchment/55 hover:border-arena-parchment/40"
                      }`}
                    >
                      {format}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          <div>
            <StudioLabel htmlFor="tone">Tone</StudioLabel>
            <StudioInput
              id="tone"
              value={form.tone}
              onChange={(e) => patch("tone", e.target.value)}
              placeholder="epic, dystopian, mythic"
              disabled={loading}
            />
          </div>

          <div className="grid gap-5 sm:grid-cols-2">
            <div>
              <StudioLabel htmlFor="pacing">Pacing</StudioLabel>
              <StudioSelect
                id="pacing"
                value={form.pacing}
                onChange={(e) => patch("pacing", e.target.value)}
                disabled={loading}
              >
                {PACING_OPTIONS.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </StudioSelect>
            </div>
            <div>
              <StudioLabel htmlFor="narration-style">Narration style</StudioLabel>
              <StudioInput
                id="narration-style"
                value={form.narration_style}
                onChange={(e) => patch("narration_style", e.target.value)}
                placeholder="cinematic"
                disabled={loading}
              />
            </div>
          </div>

          <div>
            <StudioLabel htmlFor="visual-style">Visual style</StudioLabel>
            <StudioInput
              id="visual-style"
              value={form.visual_style}
              onChange={(e) => patch("visual_style", e.target.value)}
              placeholder="ruined Greco-Gothic dystopia at sunrise"
              disabled={loading}
            />
          </div>

          <div>
            <StudioLabel htmlFor="music-style">Music style</StudioLabel>
            <StudioInput
              id="music-style"
              value={form.music_style}
              onChange={(e) => patch("music_style", e.target.value)}
              placeholder="orchestral, sparse percussion"
              disabled={loading}
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-4 pt-2">
            <span className="font-arena-mono text-[9px] uppercase tracking-[0.18em] text-arena-parchment/35">
              {signedIn ? "POST /v1/projects" : "Sign in required"}
            </span>
            <StudioButton
              type="submit"
              disabled={loading || !form.title.trim() || !signedIn}
              className="px-8 py-3.5 text-[12px] tracking-[0.18em]"
            >
              {loading ? "Creating…" : "Continue to story"}
              {!loading ? <span aria-hidden>→</span> : null}
            </StudioButton>
          </div>

          {error ? (
            <p className="text-sm text-arena-sun">{error}</p>
          ) : null}

          {loading ? (
            <div className="flex items-center gap-3">
              <span className="relative flex h-2 w-2">
                <span className="absolute inline-flex h-full w-full animate-pulse-ring rounded-full bg-arena-sun" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-arena-sun" />
              </span>
              <p className="font-arena-display text-lg font-medium text-arena-parchment">
                {INTAKE_PHASE_LABEL[phase]}
              </p>
            </div>
          ) : null}
        </form>
      </div>
    </div>
  );
}

function ComposePane({
  projectTitle,
  prompt,
  setPrompt,
  loading,
  phase,
  error,
  signedIn,
  onBack,
  onSubmit,
}: {
  projectTitle: string;
  prompt: string;
  setPrompt: (v: string) => void;
  loading: boolean;
  phase: IntakePhase;
  error: string | null;
  signedIn: boolean;
  onBack: () => void;
  onSubmit: (e: FormEvent) => void;
}) {
  return (
    <div className="relative z-10 flex flex-1 flex-col items-center justify-center px-6 py-16 md:px-12">
      <div className="w-full max-w-2xl text-center">
        <IntakeSteps current="story" />
        <div className="mt-8 flex justify-center">
          <StudioButton type="button" variant="ghost" onClick={onBack}>
            ← Edit project
          </StudioButton>
        </div>
        <p className="mt-8 font-arena-sans text-[11px] font-normal uppercase tracking-[0.28em] text-arena-sun">
          Story intake
        </p>
        <h1 className="mt-5 font-arena-display text-[clamp(3rem,7vw,5rem)] font-medium leading-[0.92] tracking-[-0.03em] text-arena-parchment">
          Feed a story
        </h1>
        <p className="mx-auto mt-5 max-w-lg text-base font-light leading-relaxed text-arena-parchment/60">
          {projectTitle ? (
            <>
              Source for{" "}
              <span className="text-arena-parchment">{projectTitle}</span>. The
              Director writes a screenplay and unlocks dynamic scene prompts.
            </>
          ) : (
            <>
              Describe a premise. The Director writes a screenplay and unlocks
              dynamic scene prompts.
            </>
          )}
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
              {signedIn ? "Backend screenplay" : "Sign in required"}
            </span>
            <StudioButton
              type="submit"
              disabled={loading || !prompt.trim() || !signedIn}
              className="px-8 py-3.5 text-[12px] tracking-[0.18em]"
            >
              {loading ? "Opening…" : "Start production"}
              {!loading ? <span aria-hidden>→</span> : null}
            </StudioButton>
          </div>
        </form>

        {error ? (
          <p className="mt-6 text-left text-sm text-arena-sun">{error}</p>
        ) : null}

        {loading ? (
          <div className="mt-10 flex flex-col items-center justify-center gap-3">
            <div className="flex items-center gap-3">
              <span className="relative flex h-2 w-2">
                <span className="absolute inline-flex h-full w-full animate-pulse-ring rounded-full bg-arena-sun" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-arena-sun" />
              </span>
              <p className="font-arena-display text-xl font-medium text-arena-parchment">
                {INTAKE_PHASE_LABEL[phase]}
              </p>
            </div>
            <p className="max-w-md font-arena-mono text-[9px] uppercase tracking-[0.16em] text-arena-parchment/40">
              Analyze / generate can take 1–3 minutes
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
          ← New production
        </StudioButton>

        <p className="mt-10 font-arena-sans text-[11px] font-normal uppercase tracking-[0.28em] text-arena-sun">
          Project overview
          {project.backendProjectId ? " · backend" : ""}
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
                      {s.duration} · {s.status}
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
          <StudioLinkButton href="/characters" variant="secondary">
            Lock cast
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
