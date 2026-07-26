"use client";

import Image from "next/image";
import { useAuth } from "@clerk/nextjs";
import {
  FormEvent,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  type ApprovalGate,
  type CinematicProject,
  type CreateCinematicProject,
  type ProviderCapability,
  type ProductionArtifact,
  createCinematicProject,
  decideProductionGate,
  downloadCinematicAsset,
  downloadCinematicMaster,
  listCinematicProjects,
  listCinematicProviders,
  retryCinematicProduction,
  reviseProviderSceneAsset,
  reviseProductionArtifact,
  syncCinematicProject,
} from "@/lib/cinematic-api";

interface ProviderAnchorSelection {
  sceneId: string;
  sceneTitle: string;
  sceneVersion: number;
  assetId: string;
  assetKind: string;
  assetVersion: number;
}

const STAGES = [
  ["brief_review", "Brief"],
  ["script_review", "Script"],
  ["world_review", "Cast & world"],
  ["voice_review", "Voices"],
  ["storyboard_review", "Storyboard"],
  ["preview_generation", "Previews"],
  ["final_generation", "Final footage"],
  ["edit_assembly", "Assembly"],
  ["final_cut_review", "Final cut"],
  ["completed", "Delivered"],
] as const;

const GATE_LABEL: Record<ApprovalGate, string> = {
  brief: "Approve brief",
  script: "Approve script",
  world: "Approve cast & world",
  voice: "Approve voices",
  storyboard: "Approve storyboard & generate",
  final_cut: "Approve final cut",
};

const REVIEW_KINDS: Record<ApprovalGate, string[]> = {
  brief: ["creative_brief"],
  script: ["script"],
  world: ["character", "location", "prop", "visual_bible"],
  voice: ["voice"],
  storyboard: ["shot", "storyboard"],
  final_cut: ["audio", "captions", "final_clip", "edit_timeline", "delivery"],
};

function field(
  payload: Record<string, unknown>,
  key: string,
  fallback = "Not specified",
): string {
  const value = payload[key];
  if (Array.isArray(value)) return value.map(String).join(" · ");
  if (typeof value === "string" || typeof value === "number") return String(value);
  return fallback;
}

function values(
  payload: Record<string, unknown>,
  key: string,
): string[] {
  const value = payload[key];
  return Array.isArray(value) ? value.map(String) : [];
}

function stageIndex(project: CinematicProject): number {
  if (project.stage === "completed") return STAGES.length - 1;
  const index = STAGES.findIndex(([value]) => value === project.stage);
  return index < 0 ? 0 : index;
}

function ArtifactState({ state }: { state: ProductionArtifact["state"] }) {
  return (
    <span
      className={`font-mono text-[11px] uppercase tracking-[0.14em] ${
        state === "approved" || state === "locked"
          ? "text-heat-ok"
          : state === "rejected"
            ? "text-accent"
            : "text-muted"
      }`}
    >
      {state}
    </span>
  );
}

function BriefReview({ artifact }: { artifact: ProductionArtifact }) {
  const p = artifact.payload;
  return (
    <article className="max-w-4xl">
      <p className="font-mono text-xs uppercase tracking-[0.18em] text-accent">
        Creative contract
      </p>
      <h2 className="mt-3 font-display text-4xl leading-none text-paper md:text-6xl">
        {field(p, "title")}
      </h2>
      <p className="mt-6 max-w-prose text-base leading-relaxed text-paper">
        {field(p, "logline")}
      </p>
      <ol className="mt-8 grid border border-line md:grid-cols-3">
        {values(p, "story_spine").map((line, index) => (
          <li
            key={`${index}-${line}`}
            className="border-b border-line p-5 last:border-b-0 md:border-b-0 md:border-r md:last:border-r-0"
          >
            <span className="font-mono text-xs text-accent">0{index + 1}</span>
            <p className="mt-3 text-sm leading-relaxed text-paper">{line}</p>
          </li>
        ))}
      </ol>
      <dl className="mt-8 grid gap-x-8 gap-y-5 border-t border-line pt-6 sm:grid-cols-2">
        {[
          ["Protagonist", field(p, "protagonist")],
          ["Objective", field(p, "objective")],
          ["Obstacle", field(p, "obstacle")],
          ["Emotional change", field(p, "emotional_change")],
          ["Tone", field(p, "tone")],
          ["Narration", field(p, "narration_mode").replace("_", " ")],
        ].map(([label, value]) => (
          <div key={label}>
            <dt className="font-mono text-xs uppercase tracking-[0.16em] text-muted">
              {label}
            </dt>
            <dd className="mt-1 text-sm leading-relaxed text-paper">{value}</dd>
          </div>
        ))}
      </dl>
    </article>
  );
}

function ScriptReview({ artifact }: { artifact: ProductionArtifact }) {
  const beats = Array.isArray(artifact.payload.beats)
    ? (artifact.payload.beats as Array<Record<string, unknown>>)
    : [];
  return (
    <div className="space-y-4">
      <div className="max-w-3xl">
        <p className="font-mono text-xs uppercase tracking-[0.18em] text-accent">
          Timed screenplay
        </p>
        <h2 className="mt-2 font-display text-4xl text-paper">
          {field(artifact.payload, "title")}
        </h2>
        <p className="mt-3 text-sm leading-relaxed text-muted">
          {field(artifact.payload, "logline")}
        </p>
      </div>
      <ol className="border-t border-line">
        {beats.map((beat, index) => (
          <li
            key={String(beat.title ?? index)}
            className="grid gap-3 border-b border-line py-5 md:grid-cols-[5rem_1fr_9rem]"
          >
            <div className="font-mono text-xs text-accent">
              {String(index + 1).padStart(2, "0")}
            </div>
            <div>
              <h3 className="font-display text-2xl text-paper">
                {String(beat.title ?? "Untitled beat")}
              </h3>
              <p className="mt-1 text-sm text-muted">
                {String(beat.story_function ?? "")}
              </p>
              <p className="mt-3 max-w-prose text-sm leading-relaxed text-paper">
                {String(beat.action ?? "")}
              </p>
            </div>
            <div className="font-mono text-xs uppercase tracking-[0.12em] text-muted md:text-right">
              <p>{Number(beat.duration_seconds ?? 0).toFixed(1)} sec</p>
              <p className="mt-2 text-paper">{String(beat.emotional_state ?? "")}</p>
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}

function AuthenticatedMedia({
  assetUrl,
  alt,
  className,
}: {
  assetUrl: string;
  alt: string;
  className: string;
}) {
  const { getToken, isSignedIn } = useAuth();
  const authToken = useCallback(() => getToken(), [getToken]);
  const [objectUrl, setObjectUrl] = useState<string | null>(null);

  useEffect(() => {
    if (!isSignedIn) {
      setObjectUrl(null);
      return;
    }
    let active = true;
    let nextUrl: string | null = null;
    void downloadCinematicAsset(authToken, assetUrl)
      .then((blob) => {
        if (!active) return;
        nextUrl = URL.createObjectURL(blob);
        setObjectUrl(nextUrl);
      })
      .catch(() => {
        if (active) setObjectUrl(null);
      });
    return () => {
      active = false;
      if (nextUrl) URL.revokeObjectURL(nextUrl);
    };
  }, [assetUrl, authToken, isSignedIn]);

  if (!objectUrl) {
    return (
      <div
        className={`${className} flex items-center justify-center bg-ink`}
        aria-label={`${alt} loading`}
      >
        <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-muted">
          Preparing reference
        </span>
      </div>
    );
  }
  return (
    <Image
      src={objectUrl}
      alt={alt}
      width={1280}
      height={720}
      unoptimized
      className={className}
    />
  );
}

function AssetBoard({
  artifacts,
  selectedId,
  onSelect,
}: {
  artifacts: ProductionArtifact[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const sections = [
    ["character", "Characters"],
    ["location", "Locations"],
    ["prop", "Props"],
    ["visual_bible", "Look / color"],
    ["voice", "Voices"],
  ];
  return (
    <div className="space-y-8">
      {sections.map(([kind, title]) => {
        const cards = artifacts.filter((item) => item.kind === kind);
        if (!cards.length) return null;
        return (
          <section key={kind}>
            <div className="mb-3 flex items-baseline justify-between gap-4">
              <h2 className="font-display text-3xl text-paper">{title}</h2>
              <p className="font-mono text-xs uppercase tracking-[0.16em] text-muted">
                {cards.length} approval {cards.length === 1 ? "object" : "objects"}
              </p>
            </div>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {cards.map((artifact) => {
                const selected = artifact.id === selectedId;
                const previewUrl =
                  typeof artifact.payload.preview_url === "string"
                    ? artifact.payload.preview_url
                    : null;
                const angleGridUrl =
                  typeof artifact.payload.angle_grid_url === "string"
                    ? artifact.payload.angle_grid_url
                    : null;
                const characterSheetUrl =
                  typeof artifact.payload.character_sheet_url === "string"
                    ? artifact.payload.character_sheet_url
                    : typeof artifact.payload.sheet_url === "string"
                      ? artifact.payload.sheet_url
                      : null;
                const title = field(
                  artifact.payload,
                  "name",
                  field(artifact.payload, "character_name", "Project look"),
                );
                return (
                  <button
                    key={artifact.id}
                    type="button"
                    onClick={() => onSelect(artifact.id)}
                    aria-pressed={selected}
                    className={`min-h-48 border p-5 text-left transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent ${
                      selected
                        ? "border-accent bg-surface focus-frame"
                        : "border-line bg-charcoal hover:border-muted"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-4">
                      <span className="font-mono text-xs uppercase tracking-[0.14em] text-accent">
                        {kind.replace("_", " ")}
                      </span>
                      <ArtifactState state={artifact.state} />
                    </div>
                    {previewUrl && (
                      <AuthenticatedMedia
                        assetUrl={previewUrl}
                        alt={`${title} production reference`}
                        className="mt-4 aspect-video w-full border border-line object-cover"
                      />
                    )}
                    {angleGridUrl && (
                      <AuthenticatedMedia
                        assetUrl={angleGridUrl}
                        alt={`${title} approved angle grid`}
                        className="mt-2 aspect-video w-full border border-line object-cover"
                      />
                    )}
                    {characterSheetUrl && characterSheetUrl !== previewUrl && (
                      <AuthenticatedMedia
                        assetUrl={characterSheetUrl}
                        alt={`${title} approved reference sheet`}
                        className="mt-2 aspect-video w-full border border-line object-cover"
                      />
                    )}
                    <h3 className="mt-6 font-display text-2xl text-paper">
                      {title}
                    </h3>
                    <p className="mt-3 line-clamp-4 text-sm leading-relaxed text-muted">
                      {field(
                        artifact.payload,
                        "identity_description",
                        field(
                          artifact.payload,
                          "geography",
                          field(
                            artifact.payload,
                            "story_function",
                            field(
                              artifact.payload,
                              "description",
                              field(artifact.payload, "medium"),
                            ),
                          ),
                        ),
                      )}
                    </p>
                    <p className="mt-5 font-mono text-xs uppercase tracking-[0.12em] text-paper">
                      Revision {artifact.revision} · select to revise
                    </p>
                  </button>
                );
              })}
            </div>
          </section>
        );
      })}
    </div>
  );
}

function StoryboardReview({
  artifacts,
  selectedId,
  onSelect,
  selectedProviderAsset,
  onSelectProviderAsset,
}: {
  artifacts: ProductionArtifact[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  selectedProviderAsset: ProviderAnchorSelection | null;
  onSelectProviderAsset: (value: ProviderAnchorSelection) => void;
}) {
  const shots = artifacts
    .filter((item) => item.kind === "shot")
    .sort(
      (a, b) =>
        Number(a.payload.sequence ?? 0) - Number(b.payload.sequence ?? 0),
    );
  const generatedAnchors = artifacts.find(
    (item) => item.kind === "storyboard" && item.entity_id === "provider_anchors",
  );
  const anchorScenes =
    generatedAnchors && Array.isArray(generatedAnchors.payload.scenes)
      ? (generatedAnchors.payload.scenes as Array<Record<string, unknown>>)
      : [];
  return (
    <div>
      <div className="flex flex-col justify-between gap-3 md:flex-row md:items-end">
        <div>
          <p className="font-mono text-xs uppercase tracking-[0.18em] text-accent">
            {generatedAnchors ? "Generated keyframe review" : "Shot compiler"}
          </p>
          <h2 className="mt-2 font-display text-4xl text-paper">
            {generatedAnchors
              ? "Approve the motion anchors"
              : "Storyboard & continuity"}
          </h2>
        </div>
        <p className="max-w-md text-sm leading-relaxed text-muted">
          {generatedAnchors
            ? "Check identity, geography, prop state, and screen direction. Approval releases final motion generation."
            : "Approving this board starts keyframe generation and continuity checks."}
        </p>
      </div>
      {generatedAnchors && (
        <ol className="mt-8 grid gap-4">
          {anchorScenes.map((scene, sceneIndex) => {
            const assets = Array.isArray(scene.assets)
              ? (scene.assets as Array<Record<string, unknown>>)
              : [];
            return (
              <li
                key={String(scene.scene_id ?? sceneIndex)}
                className="border border-line bg-charcoal p-4"
              >
                <div className="flex items-baseline justify-between gap-4">
                  <h3 className="font-display text-2xl text-paper">
                    {String(scene.title ?? `Scene ${sceneIndex + 1}`)}
                  </h3>
                  <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-accent">
                    Scene {String(scene.sequence ?? sceneIndex + 1).padStart(2, "0")}
                  </span>
                </div>
                <div className="mt-4 grid gap-3 sm:grid-cols-2">
                  {assets.map((asset, assetIndex) => {
                    const previewUrl =
                      typeof asset.preview_url === "string"
                        ? asset.preview_url
                        : null;
                    const kind = String(asset.kind ?? `anchor ${assetIndex + 1}`);
                    const assetId = String(asset.asset_id ?? assetIndex);
                    const selected =
                      selectedProviderAsset?.sceneId === String(scene.scene_id) &&
                      selectedProviderAsset.assetId === assetId;
                    return (
                      <button
                        key={assetId}
                        type="button"
                        onClick={() =>
                          onSelectProviderAsset({
                            sceneId: String(scene.scene_id),
                            sceneTitle: String(
                              scene.title ?? `Scene ${sceneIndex + 1}`,
                            ),
                            sceneVersion: Number(scene.scene_version ?? 1),
                            assetId,
                            assetKind: kind,
                            assetVersion: Number(asset.version ?? 1),
                          })
                        }
                        aria-pressed={selected}
                        className={`border bg-ink p-2 text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent ${
                          selected
                            ? "border-accent focus-frame"
                            : "border-line hover:border-muted"
                        }`}
                      >
                        {previewUrl && (
                          <AuthenticatedMedia
                            assetUrl={previewUrl}
                            alt={`${String(scene.title ?? "Scene")} ${kind}`}
                            className="aspect-video w-full object-cover"
                          />
                        )}
                        <p className="mt-2 font-mono text-[10px] uppercase tracking-[0.14em] text-muted">
                          {kind.replace("_", " ")} · v{String(asset.version ?? 1)}
                          {selected ? " · selected" : ""}
                        </p>
                      </button>
                    );
                  })}
                </div>
              </li>
            );
          })}
        </ol>
      )}
      {!generatedAnchors && <ol className="mt-8 grid gap-3 md:grid-cols-2">
        {shots.map((shot) => {
          const selected = shot.id === selectedId;
          return (
            <li key={shot.id}>
              <button
                type="button"
                onClick={() => onSelect(shot.id)}
                aria-pressed={selected}
                className={`h-full min-h-60 w-full border p-5 text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent ${
                  selected
                    ? "border-accent bg-surface focus-frame"
                    : "border-line bg-charcoal hover:border-muted"
                }`}
              >
                <div className="flex justify-between gap-4 font-mono text-xs uppercase tracking-[0.14em]">
                  <span className="text-accent">
                    Shot {String(shot.payload.sequence ?? "").padStart(2, "0")}
                  </span>
                  <span className="text-muted">
                    {Number(shot.payload.duration_seconds ?? 0).toFixed(1)} sec
                  </span>
                </div>
                <h3 className="mt-5 font-display text-3xl text-paper">
                  {field(shot.payload, "title")}
                </h3>
                <p className="mt-2 text-sm leading-relaxed text-muted">
                  {field(shot.payload, "story_function")}
                </p>
                <dl className="mt-6 grid grid-cols-2 gap-4 border-t border-line pt-4 font-mono text-xs uppercase tracking-[0.1em]">
                  <div>
                    <dt className="text-muted">Camera</dt>
                    <dd className="mt-1 text-paper">
                      {field(shot.payload, "shot_size")}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-muted">Lens</dt>
                    <dd className="mt-1 text-paper">
                      {field(shot.payload, "lens_mm")}mm
                    </dd>
                  </div>
                  <div className="col-span-2">
                    <dt className="text-muted">Movement</dt>
                    <dd className="mt-1 text-paper">
                      {field(shot.payload, "camera_movement")}
                    </dd>
                  </div>
                </dl>
              </button>
            </li>
          );
        })}
      </ol>}
    </div>
  );
}

function FinalCut({
  project,
  masterUrl,
}: {
  project: CinematicProject;
  masterUrl: string | null;
}) {
  const delivery = project.artifacts.find((item) => item.kind === "delivery");
  const provenance =
    delivery &&
    delivery.payload.provenance !== null &&
    typeof delivery.payload.provenance === "object"
      ? (delivery.payload.provenance as Record<string, unknown>)
      : null;
  const providerMaster = provenance?.mode === "provider_cinematic_render";
  return (
    <div className="grid gap-8 xl:grid-cols-[minmax(0,1fr)_20rem]">
      <section>
        <p className="font-mono text-xs uppercase tracking-[0.18em] text-accent">
          Final-cut review
        </p>
        <h2 className="mt-2 font-display text-4xl text-paper md:text-5xl">
          {project.title}
        </h2>
        <div className="mt-6 aspect-video overflow-hidden border border-line bg-charcoal cutout">
          {masterUrl ? (
            <video
              src={masterUrl}
              className="h-full w-full object-cover"
              controls
              playsInline
              aria-label={`${project.title} cinematic master`}
            />
          ) : (
            <div className="flex h-full items-center justify-center p-8 text-center">
              <p className="max-w-md font-mono text-xs uppercase tracking-[0.16em] text-muted">
                Preparing the review master…
              </p>
            </div>
          )}
        </div>
        {provenance && (
            <p className="mt-3 text-xs leading-relaxed text-muted">
              {providerMaster
                ? "Provider-generated motion conformed to the approved timeline, exact runtime, 1080p delivery profile, and final audio mix."
                : "Local validation render. Paid cinematic providers use the same approved timeline contract."}
            </p>
        )}
      </section>
      <aside className="border border-line bg-surface p-5">
        <p className="font-mono text-xs uppercase tracking-[0.16em] text-accent">
          Delivery manifest
        </p>
        <dl className="mt-5 space-y-4 text-sm">
          {[
            ["Runtime", `${project.target_duration_seconds} sec`],
            ["Master", `${project.aspect_ratio} · ${project.output_resolution}`],
            ["Tasks", String(project.tasks.length)],
            [
              "Checks",
              project.tasks.every((task) => task.status === "completed")
                ? "All passed"
                : "Needs attention",
            ],
            ["Estimated provider spend", `$${project.estimated_cost_usd.toFixed(2)}`],
          ].map(([label, value]) => (
            <div key={label} className="border-b border-line pb-3 last:border-b-0">
              <dt className="font-mono text-xs uppercase tracking-[0.12em] text-muted">
                {label}
              </dt>
              <dd className="mt-1 text-paper">{value}</dd>
            </div>
          ))}
        </dl>
        {masterUrl && (
          <a
            href={masterUrl}
            download={`${project.title.replace(/\s+/g, "-").toLowerCase()}-master.mp4`}
            className="mt-6 inline-flex min-h-11 w-full items-center justify-center border border-line px-4 py-3 text-center font-mono text-xs uppercase tracking-[0.14em] text-paper hover:border-accent focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
          >
            Download review master
          </a>
        )}
      </aside>
    </div>
  );
}

function ProjectForm({
  onCreated,
  providers,
}: {
  onCreated: (project: CinematicProject) => void;
  providers: ProviderCapability[];
}) {
  const { getToken } = useAuth();
  const authToken = useCallback(() => getToken(), [getToken]);
  const [title, setTitle] = useState("");
  const [story, setStory] = useState("");
  const [genre, setGenre] = useState("cinematic drama");
  const [duration, setDuration] = useState("45");
  const [narration, setNarration] =
    useState<CreateCinematicProject["narration_mode"]>("voice_over");
  const [productionMode, setProductionMode] =
    useState<CreateCinematicProject["autopilot_mode"]>("supervised");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const productionProviders = [
    "openai_director",
    "gpt_image_2",
    "character_service",
    "veo_3_1",
    "elevenlabs",
  ];
  const productionReady = productionProviders.every((providerId) =>
    providers.some(
      (provider) => provider.provider_id === providerId && provider.configured,
    ),
  );

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (story.trim().length < 40) {
      setError("Give Orpheus at least a few sentences so it can shape a film.");
      return;
    }
    setSubmitting(true);
    try {
      const project = await createCinematicProject(authToken, {
        title: title.trim() || "Untitled cinematic short",
        story: story.trim(),
        genre: genre.trim() || "cinematic drama",
        tone: ["dramatic", "grounded"],
        target_duration_seconds: Number(duration),
        narration_mode: narration,
        autopilot_mode: productionMode,
      });
      onCreated(project);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not start the film.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-1 items-center px-4 py-12 md:px-8">
      <div className="grid w-full gap-12 lg:grid-cols-[minmax(0,0.8fr)_minmax(28rem,1.2fr)] lg:items-start">
        <header>
          <p className="font-mono text-xs uppercase tracking-[0.22em] text-accent">
            New cinematic short
          </p>
          <h1 className="mt-4 max-w-xl text-balance font-display text-5xl leading-[0.95] text-paper md:text-7xl">
            Begin with the story. Direct the decisions.
          </h1>
          <p className="mt-6 max-w-prose text-base leading-relaxed text-muted">
            Orpheus shapes a brief, screenplay, cast, world, voices, shots, and
            finished cut. You approve the creative locks before expensive work.
          </p>
          <div className="mt-6 border-l-2 border-accent bg-surface p-4">
            <p className="font-mono text-xs uppercase tracking-[0.14em] text-paper">
              {productionReady
                ? "Production media connected"
                : "Local validation studio"}
            </p>
            <p className="mt-2 text-sm leading-relaxed text-muted">
              {productionReady
                ? "Approved assets can be handed to the character and cinematic motion services."
                : "The full approval flow and review master work now. Publication-quality image, motion, and audio services still need credentials."}
            </p>
          </div>
          <dl className="mt-8 grid grid-cols-3 border-y border-line py-4 font-mono text-xs uppercase tracking-[0.12em]">
            <div>
              <dt className="text-muted">Master</dt>
              <dd className="mt-1 text-paper">16:9</dd>
            </div>
            <div>
              <dt className="text-muted">Frame rate</dt>
              <dd className="mt-1 text-paper">24 fps</dd>
            </div>
            <div>
              <dt className="text-muted">Mode</dt>
              <dd className="mt-1 text-paper">
                {productionMode === "autopilot" ? "Autopilot" : "Supervised"}
              </dd>
            </div>
          </dl>
        </header>
        <form
          onSubmit={submit}
          className="border border-line bg-surface p-5 md:p-8"
          aria-busy={submitting}
        >
          {error && (
            <div
              role="alert"
              className="mb-6 border-l-2 border-accent bg-ink p-4 text-sm text-paper"
            >
              <p className="font-medium">Couldn&apos;t start the production</p>
              <p className="mt-1 text-muted">{error}</p>
            </div>
          )}
          <div>
            <label
              htmlFor="film-title"
              className="font-mono text-xs uppercase tracking-[0.16em] text-paper"
            >
              Working title
            </label>
            <input
              id="film-title"
              type="text"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              autoComplete="off"
              placeholder="The Last Signal"
              className="mt-2 min-h-11 w-full border border-line bg-ink px-3 py-2 text-paper placeholder:text-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
            />
          </div>
          <div className="mt-5">
            <label
              htmlFor="film-story"
              className="font-mono text-xs uppercase tracking-[0.16em] text-paper"
            >
              Story idea <span className="text-accent">*</span>
            </label>
            <textarea
              id="film-story"
              required
              value={story}
              onChange={(event) => setStory(event.target.value)}
              aria-invalid={error && story.trim().length < 40 ? "true" : undefined}
              aria-describedby="film-story-help"
              placeholder="A signal keeper discovers the last beacon is failing…"
              className="mt-2 min-h-56 w-full resize-y border border-line bg-ink px-3 py-3 leading-relaxed text-paper placeholder:text-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
            />
            <p id="film-story-help" className="mt-2 text-xs text-muted">
              A paragraph is enough. Include the desire, obstacle, and change if
              you already know them.
            </p>
          </div>
          <fieldset className="mt-5 grid gap-4 border-t border-line pt-5 sm:grid-cols-2 xl:grid-cols-4">
            <legend className="sr-only">Production settings</legend>
            <div>
              <label
                htmlFor="film-genre"
                className="font-mono text-xs uppercase tracking-[0.12em] text-muted"
              >
                Genre
              </label>
              <input
                id="film-genre"
                type="text"
                value={genre}
                onChange={(event) => setGenre(event.target.value)}
                autoComplete="off"
                className="mt-2 min-h-11 w-full border border-line bg-ink px-3 py-2 text-paper focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
              />
            </div>
            <div>
              <label
                htmlFor="film-duration"
                className="font-mono text-xs uppercase tracking-[0.12em] text-muted"
              >
                Runtime
              </label>
              <select
                id="film-duration"
                value={duration}
                onChange={(event) => setDuration(event.target.value)}
                className="mt-2 min-h-11 w-full border border-line bg-ink px-3 py-2 text-paper focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
              >
                <option value="30">30 seconds</option>
                <option value="45">45 seconds</option>
                <option value="60">60 seconds</option>
              </select>
            </div>
            <div>
              <label
                htmlFor="film-narration"
                className="font-mono text-xs uppercase tracking-[0.12em] text-muted"
              >
                Performance
              </label>
              <select
                id="film-narration"
                value={narration}
                onChange={(event) =>
                  setNarration(
                    event.target.value as CreateCinematicProject["narration_mode"],
                  )
                }
                className="mt-2 min-h-11 w-full border border-line bg-ink px-3 py-2 text-paper focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
              >
                <option value="voice_over">Voice-over</option>
                <option value="light_dialogue">Light dialogue</option>
                <option value="silent">Silent visual</option>
              </select>
            </div>
            <div>
              <label
                htmlFor="film-mode"
                className="font-mono text-xs uppercase tracking-[0.12em] text-muted"
              >
                Direction
              </label>
              <select
                id="film-mode"
                value={productionMode}
                onChange={(event) =>
                  setProductionMode(
                    event.target
                      .value as CreateCinematicProject["autopilot_mode"],
                  )
                }
                className="mt-2 min-h-11 w-full border border-line bg-ink px-3 py-2 text-paper focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
              >
                <option value="supervised">Review creative locks</option>
                <option value="autopilot">Make the full film</option>
              </select>
            </div>
          </fieldset>
          <button
            type="submit"
            disabled={submitting}
            className="mt-7 inline-flex min-h-12 w-full items-center justify-center border border-accent bg-accent px-5 py-3 font-mono text-xs uppercase tracking-[0.16em] text-paper hover:bg-accent-deep focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-wait disabled:opacity-60"
          >
            {submitting ? "Director is shaping the brief…" : "Start production"}
          </button>
        </form>
      </div>
    </div>
  );
}

function LoadingWorkspace() {
  return (
    <div className="flex flex-1 flex-col px-4 py-8 md:px-8" aria-label="Loading production">
      <div className="h-4 w-40 bg-line motion-safe:animate-pulse" />
      <div className="mt-5 h-14 max-w-xl bg-surface motion-safe:animate-pulse" />
      <div className="mt-10 grid flex-1 gap-4 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="min-h-96 border border-line bg-charcoal motion-safe:animate-pulse" />
        <div className="min-h-64 border border-line bg-surface motion-safe:animate-pulse" />
      </div>
    </div>
  );
}

export function ProductionWorkspace() {
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const authToken = useCallback(() => getToken(), [getToken]);
  const [projects, setProjects] = useState<CinematicProject[]>([]);
  const [providers, setProviders] = useState<ProviderCapability[]>([]);
  const [project, setProject] = useState<CinematicProject | null>(null);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedArtifactId, setSelectedArtifactId] = useState<string | null>(null);
  const [selectedProviderAsset, setSelectedProviderAsset] =
    useState<ProviderAnchorSelection | null>(null);
  const [revisionInstruction, setRevisionInstruction] = useState("");
  const [masterUrl, setMasterUrl] = useState<string | null>(null);
  const syncingRef = useRef(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [available, capabilities] = await Promise.all([
        listCinematicProjects(authToken),
        listCinematicProviders(authToken),
      ]);
      setProjects(available);
      setProviders(capabilities);
      setProject((current) => {
        if (current) {
          return available.find((item) => item.id === current.id) ?? available[0] ?? null;
        }
        return available[0] ?? null;
      });
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not load productions.");
    } finally {
      setLoading(false);
    }
  }, [authToken]);

  useEffect(() => {
    if (!isLoaded) return;
    if (!isSignedIn) {
      setLoading(false);
      setError("Sign in to open the production studio.");
      return;
    }
    void load();
  }, [isLoaded, isSignedIn, load]);

  const shouldPoll =
    Boolean(project) &&
    (["preview_generation", "final_generation", "edit_assembly"].includes(
      project?.stage ?? "",
    ) ||
      project?.tasks.some((task) =>
        ["queued", "running"].includes(task.status),
      ) === true);
  const activeProjectId = project?.id ?? null;

  useEffect(() => {
    if (!activeProjectId || !shouldPoll) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout> | null = null;
    const projectId = activeProjectId;

    const schedule = () => {
      if (active) timer = setTimeout(() => void poll(), 2500);
    };
    const poll = async () => {
      if (syncingRef.current) {
        schedule();
        return;
      }
      syncingRef.current = true;
      try {
        const snapshot = await syncCinematicProject(authToken, projectId);
        if (!active) return;
        setProject(snapshot);
        setProjects((current) =>
          current.map((item) => (item.id === snapshot.id ? snapshot : item)),
        );
        setError(null);
      } catch (cause) {
        if (active) {
          setError(
            cause instanceof Error
              ? cause.message
              : "Could not refresh generation progress.",
          );
        }
      } finally {
        syncingRef.current = false;
        schedule();
      }
    };

    schedule();
    return () => {
      active = false;
      if (timer) clearTimeout(timer);
    };
  }, [activeProjectId, authToken, shouldPoll]);

  useEffect(() => {
    if (!project?.pending_gate) {
      setSelectedArtifactId(null);
      return;
    }
    const kinds = REVIEW_KINDS[project.pending_gate];
    const reviewable = project.artifacts.filter((item) => kinds.includes(item.kind));
    setSelectedArtifactId((current) =>
      reviewable.some((item) => item.id === current)
        ? current
        : (reviewable[0]?.id ?? null),
    );
  }, [project?.id, project?.pending_gate, project?.artifacts]);

  useEffect(() => {
    const anchors = project?.artifacts.find(
      (item) =>
        item.kind === "storyboard" && item.entity_id === "provider_anchors",
    );
    if (project?.stage !== "storyboard_review" || !anchors) {
      setSelectedProviderAsset(null);
      return;
    }
    const scenes = Array.isArray(anchors.payload.scenes)
      ? (anchors.payload.scenes as Array<Record<string, unknown>>)
      : [];
    const stillExists = scenes.some((scene) => {
      const assets = Array.isArray(scene.assets)
        ? (scene.assets as Array<Record<string, unknown>>)
        : [];
      return assets.some(
        (asset) =>
          String(scene.scene_id) === selectedProviderAsset?.sceneId &&
          String(asset.asset_id) === selectedProviderAsset?.assetId &&
          Number(asset.version ?? 1) === selectedProviderAsset?.assetVersion,
      );
    });
    if (stillExists) return;
    const firstScene = scenes[0];
    const firstAsset =
      firstScene && Array.isArray(firstScene.assets)
        ? (firstScene.assets as Array<Record<string, unknown>>)[0]
        : null;
    setSelectedProviderAsset(
      firstScene && firstAsset
        ? {
            sceneId: String(firstScene.scene_id),
            sceneTitle: String(firstScene.title ?? "Scene 1"),
            sceneVersion: Number(firstScene.scene_version ?? 1),
            assetId: String(firstAsset.asset_id),
            assetKind: String(firstAsset.kind ?? "keyframe"),
            assetVersion: Number(firstAsset.version ?? 1),
          }
        : null,
    );
  }, [project, selectedProviderAsset]);

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;
    if (
      project &&
      (project.stage === "final_cut_review" || project.stage === "completed")
    ) {
      void downloadCinematicMaster(authToken, project.id)
        .then((blob) => {
          if (!active) return;
          objectUrl = URL.createObjectURL(blob);
          setMasterUrl(objectUrl);
        })
        .catch((cause) => {
          if (active) {
            setError(
              cause instanceof Error ? cause.message : "Could not load the master.",
            );
          }
        });
    } else {
      setMasterUrl(null);
    }
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [authToken, project]);

  const selectedArtifact = useMemo(
    () =>
      project?.artifacts.find((item) => item.id === selectedArtifactId) ?? null,
    [project, selectedArtifactId],
  );

  function acceptCreated(created: CinematicProject) {
    setProjects((current) => [created, ...current]);
    setProject(created);
    setError(null);
  }

  async function approveGate() {
    if (!project?.pending_gate) return;
    setWorking(true);
    setError(null);
    try {
      const result = await decideProductionGate(
        authToken,
        project.id,
        project.pending_gate,
        "approved",
      );
      setProject(result.project);
      setProjects((current) =>
        current.map((item) => (item.id === result.project.id ? result.project : item)),
      );
      setRevisionInstruction("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Approval failed.");
    } finally {
      setWorking(false);
    }
  }

  async function requestRevision() {
    if (!project || !selectedArtifact || revisionInstruction.trim().length < 3) {
      setError("Select an approval object and describe the change.");
      return;
    }
    setWorking(true);
    setError(null);
    try {
      const result = await reviseProductionArtifact(
        authToken,
        project.id,
        selectedArtifact.id,
        revisionInstruction.trim(),
      );
      setProject(result.project);
      setProjects((current) =>
        current.map((item) => (item.id === result.project.id ? result.project : item)),
      );
      setRevisionInstruction("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Revision failed.");
    } finally {
      setWorking(false);
    }
  }

  async function requestProviderRevision() {
    if (
      !project ||
      !selectedProviderAsset ||
      revisionInstruction.trim().length < 3
    ) {
      setError("Select a generated keyframe and describe the change.");
      return;
    }
    setWorking(true);
    setError(null);
    try {
      const result = await reviseProviderSceneAsset(
        authToken,
        project.id,
        selectedProviderAsset.sceneId,
        selectedProviderAsset.assetId,
        revisionInstruction.trim(),
        selectedProviderAsset.sceneVersion,
        selectedProviderAsset.assetVersion,
      );
      setProject(result.project);
      setProjects((current) =>
        current.map((item) =>
          item.id === result.project.id ? result.project : item,
        ),
      );
      setRevisionInstruction("");
      setSelectedProviderAsset(null);
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Keyframe revision failed.",
      );
    } finally {
      setWorking(false);
    }
  }

  async function refreshProduction() {
    if (!project) return;
    setWorking(true);
    setError(null);
    try {
      const snapshot = await syncCinematicProject(authToken, project.id);
      setProject(snapshot);
      setProjects((current) =>
        current.map((item) => (item.id === snapshot.id ? snapshot : item)),
      );
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Could not refresh provider status.",
      );
    } finally {
      setWorking(false);
    }
  }

  async function retryProduction() {
    if (!project) return;
    setWorking(true);
    setError(null);
    try {
      const result = await retryCinematicProduction(authToken, project.id);
      setProject(result.project);
      setProjects((current) =>
        current.map((item) =>
          item.id === result.project.id ? result.project : item,
        ),
      );
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Could not restart the failed production step.",
      );
    } finally {
      setWorking(false);
    }
  }

  if (loading) return <LoadingWorkspace />;

  if (error && !project) {
    return (
      <div className="mx-auto flex w-full max-w-2xl flex-1 flex-col justify-center px-4 py-16">
        <p className="font-mono text-xs uppercase tracking-[0.18em] text-accent">
          Production connection
        </p>
        <h1 className="mt-3 font-display text-5xl text-paper">
          Couldn&apos;t open the studio
        </h1>
        <p className="mt-4 max-w-prose text-muted">{error}</p>
        <button
          type="button"
          onClick={() => void load()}
          className="mt-7 min-h-11 w-fit border border-line px-5 py-3 font-mono text-xs uppercase tracking-[0.14em] text-paper hover:border-accent focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
        >
          Retry connection
        </button>
      </div>
    );
  }

  if (!project) {
    return <ProjectForm onCreated={acceptCreated} providers={providers} />;
  }

  const currentIndex = stageIndex(project);
  const worldArtifacts = project.artifacts.filter((item) =>
    ["character", "location", "prop", "visual_bible", "voice"].includes(item.kind),
  );
  const brief = project.artifacts.find((item) => item.kind === "creative_brief");
  const script = project.artifacts.find((item) => item.kind === "script");
  const reviewingGeneratedAnchors = project.artifacts.some(
    (item) => item.kind === "storyboard" && item.entity_id === "provider_anchors",
  );
  const attentionTasks = project.tasks.filter((task) =>
    ["failed", "needs_attention"].includes(task.status),
  );

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <header className="border-b border-line bg-ink px-4 py-4 md:px-8">
        <div className="mx-auto flex max-w-7xl flex-col gap-4">
          <div className="flex flex-col justify-between gap-3 md:flex-row md:items-end">
            <div>
              <div className="flex flex-wrap items-center gap-3">
                <p className="font-mono text-xs uppercase tracking-[0.2em] text-accent">
                  Cinematic short
                </p>
                <span className="font-mono text-xs uppercase tracking-[0.12em] text-muted">
                  {project.aspect_ratio} · {project.output_resolution} ·{" "}
                  {project.target_duration_seconds}s
                </span>
              </div>
              <h1 className="mt-2 font-display text-4xl leading-none text-paper md:text-5xl">
                {project.title}
              </h1>
            </div>
            <div className="flex w-full gap-2 md:w-auto">
              <label className="min-w-0 flex-1 md:w-64">
                <span className="sr-only">Open production</span>
                <select
                  value={project.id}
                  onChange={(event) => {
                    const next = projects.find(
                      (item) => item.id === event.target.value,
                    );
                    if (next) setProject(next);
                  }}
                  className="min-h-11 w-full border border-line bg-surface px-3 py-2 font-mono text-xs uppercase tracking-[0.1em] text-paper focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
                >
                  {projects.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.title}
                    </option>
                  ))}
                </select>
              </label>
              <button
                type="button"
                onClick={() => {
                  setProject(null);
                  setError(null);
                }}
                className="min-h-11 shrink-0 border border-line px-4 py-2 font-mono text-xs uppercase tracking-[0.1em] text-paper hover:border-accent focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
              >
                New production
              </button>
            </div>
          </div>
          <nav aria-label="Production stages" className="overflow-x-auto">
            <ol className="flex min-w-max border-t border-line">
              {STAGES.map(([value, label], index) => {
                const active = project.stage === value;
                const complete =
                  index < currentIndex || project.stage === "completed";
                return (
                  <li
                    key={value}
                    aria-current={active ? "step" : undefined}
                    className={`min-w-36 border-r border-line px-3 py-3 last:border-r-0 ${
                      active ? "bg-surface focus-frame" : ""
                    }`}
                  >
                    <p
                      className={`font-mono text-[11px] uppercase tracking-[0.12em] ${
                        active
                          ? "text-accent"
                          : complete
                            ? "text-paper"
                            : "text-muted"
                      }`}
                    >
                      {String(index + 1).padStart(2, "0")} · {label}
                    </p>
                  </li>
                );
              })}
            </ol>
          </nav>
        </div>
      </header>

      <div className="mx-auto grid w-full max-w-7xl flex-1 gap-0 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <main className="min-w-0 border-line px-4 py-8 md:px-8 lg:border-r lg:py-10">
          {project.stage === "brief_review" && brief && (
            <BriefReview artifact={brief} />
          )}
          {project.stage === "script_review" && script && (
            <ScriptReview artifact={script} />
          )}
          {(project.stage === "world_review" || project.stage === "voice_review") && (
            <AssetBoard
              artifacts={worldArtifacts}
              selectedId={selectedArtifactId}
              onSelect={setSelectedArtifactId}
            />
          )}
          {project.stage === "storyboard_review" && (
            <StoryboardReview
              artifacts={project.artifacts}
              selectedId={selectedArtifactId}
              onSelect={setSelectedArtifactId}
              selectedProviderAsset={selectedProviderAsset}
              onSelectProviderAsset={setSelectedProviderAsset}
            />
          )}
          {(project.stage === "preview_generation" ||
            project.stage === "final_generation" ||
            project.stage === "edit_assembly") && (
            <div className="flex min-h-96 flex-col justify-center">
              <p className="font-mono text-xs uppercase tracking-[0.18em] text-accent">
                Director thinking
              </p>
              <h2 className="mt-3 max-w-3xl font-display text-5xl text-paper">
                {project.next_action}
              </h2>
              <div className="mt-8 h-px w-full overflow-hidden bg-line">
                <div
                  className="h-full bg-accent transition-[width] duration-300"
                  style={{ width: `${Math.round(project.progress * 100)}%` }}
                />
              </div>
            </div>
          )}
          {(project.stage === "final_cut_review" ||
            project.stage === "completed") && (
            <FinalCut project={project} masterUrl={masterUrl} />
          )}
          {project.stage === "needs_attention" && (
            <div className="flex min-h-96 flex-col justify-center">
              <p className="font-mono text-xs uppercase tracking-[0.18em] text-accent">
                Production paused
              </p>
              <h2 className="mt-3 max-w-3xl font-display text-5xl text-paper">
                A provider needs a human decision.
              </h2>
              <p className="mt-5 max-w-2xl text-sm leading-relaxed text-muted">
                No approved work was discarded. Review the failed task below,
                correct the provider issue, then refresh this production.
              </p>
              {attentionTasks.map((task) => (
                <div
                  key={task.id}
                  className="mt-6 max-w-2xl border-l-2 border-accent bg-surface p-5"
                >
                  <p className="font-mono text-xs uppercase tracking-[0.14em] text-paper">
                    {task.operation.replaceAll("_", " ")}
                  </p>
                  <p className="mt-2 text-sm leading-relaxed text-muted">
                    {task.error ?? "The provider returned a needs-attention state."}
                  </p>
                </div>
              ))}
            </div>
          )}
        </main>

        <aside className="bg-surface px-4 py-7 md:px-6 lg:sticky lg:top-0 lg:h-[calc(100vh-4rem)] lg:overflow-y-auto">
          <p className="font-mono text-xs uppercase tracking-[0.18em] text-accent">
            Director decision
          </p>
          <h2 className="mt-3 font-display text-3xl text-paper">
            {project.next_action}
          </h2>
          <dl className="mt-6 space-y-3 border-y border-line py-5 font-mono text-xs uppercase tracking-[0.1em]">
            <div className="flex justify-between gap-4">
              <dt className="text-muted">Progress</dt>
              <dd className="text-paper">{Math.round(project.progress * 100)}%</dd>
            </div>
            <div className="flex justify-between gap-4">
              <dt className="text-muted">Mode</dt>
              <dd className="text-paper">{project.autopilot_mode}</dd>
            </div>
            <div className="flex justify-between gap-4">
              <dt className="text-muted">Estimate</dt>
              <dd className="text-paper">${project.estimated_cost_usd.toFixed(2)}</dd>
            </div>
          </dl>

          {error && (
            <div role="alert" className="mt-5 border-l-2 border-accent bg-ink p-4">
              <p className="text-sm font-medium text-paper">Action needs attention</p>
              <p className="mt-1 text-sm leading-relaxed text-muted">{error}</p>
            </div>
          )}

          {project.pending_gate ? (
            <>
              <button
                type="button"
                onClick={() => void approveGate()}
                disabled={working}
                className="mt-6 inline-flex min-h-12 w-full items-center justify-center border border-accent bg-accent px-4 py-3 text-center font-mono text-xs uppercase tracking-[0.14em] text-paper hover:bg-accent-deep focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-wait disabled:opacity-60"
              >
                {working
                  ? project.pending_gate === "storyboard"
                    ? reviewingGeneratedAnchors
                      ? "Releasing final motion…"
                      : "Starting keyframe generation…"
                    : "Locking decision…"
                  : project.pending_gate === "storyboard" &&
                      reviewingGeneratedAnchors
                    ? "Approve generated keyframes"
                    : GATE_LABEL[project.pending_gate]}
              </button>

              {reviewingGeneratedAnchors &&
                selectedProviderAsset &&
                project.pending_gate === "storyboard" && (
                  <div className="mt-7 border-t border-line pt-6">
                    <label
                      htmlFor="provider-revision-instruction"
                      className="font-mono text-xs uppercase tracking-[0.14em] text-paper"
                    >
                      Revise selected keyframe
                    </label>
                    <p className="mt-2 text-xs leading-relaxed text-muted">
                      {selectedProviderAsset.sceneTitle} ·{" "}
                      {selectedProviderAsset.assetKind.replace("_", " ")} · v
                      {selectedProviderAsset.assetVersion}
                    </p>
                    <textarea
                      id="provider-revision-instruction"
                      value={revisionInstruction}
                      onChange={(event) =>
                        setRevisionInstruction(event.target.value)
                      }
                      placeholder="Keep the composition; move the doorway to frame-left."
                      className="mt-3 min-h-28 w-full resize-y border border-line bg-ink px-3 py-3 text-sm leading-relaxed text-paper placeholder:text-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
                    />
                    <button
                      type="button"
                      onClick={() => void requestProviderRevision()}
                      disabled={
                        working || revisionInstruction.trim().length < 3
                      }
                      className="mt-3 inline-flex min-h-11 w-full items-center justify-center border border-line px-4 py-3 font-mono text-xs uppercase tracking-[0.12em] text-paper hover:border-accent focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-not-allowed disabled:opacity-40"
                    >
                      Regenerate this frame
                    </button>
                  </div>
                )}

              {selectedArtifact &&
                !reviewingGeneratedAnchors &&
                project.pending_gate !== "final_cut" && (
                <div className="mt-7 border-t border-line pt-6">
                  <label
                    htmlFor="revision-instruction"
                    className="font-mono text-xs uppercase tracking-[0.14em] text-paper"
                  >
                    Request a focused change
                  </label>
                  <p className="mt-2 text-xs leading-relaxed text-muted">
                    Selected: {selectedArtifact.kind.replace("_", " ")} · revision{" "}
                    {selectedArtifact.revision}
                  </p>
                  <textarea
                    id="revision-instruction"
                    value={revisionInstruction}
                    onChange={(event) => setRevisionInstruction(event.target.value)}
                    placeholder="Keep the identity; make the wardrobe less ceremonial."
                    className="mt-3 min-h-28 w-full resize-y border border-line bg-ink px-3 py-3 text-sm leading-relaxed text-paper placeholder:text-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent"
                  />
                  <button
                    type="button"
                    onClick={() => void requestRevision()}
                    disabled={working || revisionInstruction.trim().length < 3}
                    className="mt-3 inline-flex min-h-11 w-full items-center justify-center border border-line px-4 py-3 font-mono text-xs uppercase tracking-[0.12em] text-paper hover:border-accent focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    Generate revision
                  </button>
                </div>
              )}
            </>
          ) : project.stage === "needs_attention" ? (
            <div className="mt-6 border border-accent bg-ink p-5">
              <p className="font-display text-2xl text-paper">Production paused</p>
              <p className="mt-2 text-sm leading-relaxed text-muted">
                Approved artifacts remain locked to their exact versions. Resolve
                the provider issue before continuing.
              </p>
              <button
                type="button"
                onClick={() => void retryProduction()}
                disabled={working}
                className="mt-4 inline-flex min-h-11 w-full items-center justify-center border border-line px-4 py-3 font-mono text-xs uppercase tracking-[0.12em] text-paper hover:border-accent focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-wait disabled:opacity-60"
              >
                {working ? "Restarting failed work…" : "Retry failed work"}
              </button>
              <button
                type="button"
                onClick={() => void refreshProduction()}
                disabled={working}
                className="mt-2 inline-flex min-h-11 w-full items-center justify-center px-4 py-3 font-mono text-xs uppercase tracking-[0.12em] text-muted hover:text-paper focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent disabled:cursor-wait disabled:opacity-60"
              >
                Check status only
              </button>
            </div>
          ) : (
            <div className="mt-6 border border-line bg-ink p-5">
              <p className="font-display text-2xl text-paper">Production locked</p>
              <p className="mt-2 text-sm leading-relaxed text-muted">
                The approved master and production lineage are ready.
              </p>
            </div>
          )}

          <div className="mt-8 border-t border-line pt-5">
            <p className="font-mono text-xs uppercase tracking-[0.14em] text-muted">
              Recent production tasks
            </p>
            {project.tasks.length ? (
              <ol className="mt-3 space-y-3">
                {project.tasks.slice(0, 5).map((task) => (
                  <li key={task.id} className="flex items-start justify-between gap-3">
                    <span className="text-xs leading-relaxed text-paper">
                      {task.operation.replaceAll("_", " ")}
                    </span>
                    <span
                      className={`font-mono text-[11px] uppercase tracking-[0.1em] ${
                        task.status === "completed"
                          ? "text-heat-ok"
                          : ["failed", "needs_attention"].includes(task.status)
                            ? "text-accent"
                            : "text-muted"
                      }`}
                    >
                      {task.status}
                    </span>
                  </li>
                ))}
              </ol>
            ) : (
              <p className="mt-3 text-xs leading-relaxed text-muted">
                No media spend yet. Approval gates are still shaping production.
              </p>
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}
