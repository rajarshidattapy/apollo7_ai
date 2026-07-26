/**
 * Orchestrate Backend Postman flow → session MockProduction with dynamic scenes.
 */

import {
  createProject,
  type GetToken,
  type ProjectCreateBody,
} from "@/lib/api";

export type { ProjectCreateBody };
import {
  saveProduction,
  type MockProduction,
  type MockScene,
} from "@/lib/mock/session-production";
import {
  addProjectSourceText,
  analyzeScreenplay,
  approveScreenplay,
  generateScreenplay,
  generateVideoGenPrompt,
  type ScreenplayPayload,
  type VideoGenPromptPackage,
} from "@/lib/screenplay-api";

export type IntakePhase =
  | "idle"
  | "project"
  | "source"
  | "analyze"
  | "generate"
  | "approve"
  | "video_prompt"
  | "done";

export const INTAKE_PHASE_LABEL: Record<IntakePhase, string> = {
  idle: "Standing by",
  project: "Creating Backend project…",
  source: "Ingesting story source…",
  analyze: "Director analysing script…",
  generate: "Story Architect writing screenplay…",
  approve: "Approving screenplay…",
  video_prompt: "Planning cinematic scene prompts…",
  done: "Genome ready",
};

function scriptFromScreenplayScene(
  scene: ScreenplayPayload["scenes"][number],
): string {
  const bits: string[] = [];
  if (scene.narrative_purpose) bits.push(scene.narrative_purpose);
  for (const line of scene.dialogue ?? []) {
    bits.push(`${line.character_name}: ${line.text}`);
  }
  for (const line of scene.narration ?? []) {
    bits.push(line.text);
  }
  if (scene.location) bits.push(`Location: ${scene.location}`);
  return bits.join("\n") || scene.title;
}

function scenesFromVideoPackage(
  pkg: VideoGenPromptPackage,
): MockScene[] {
  return pkg.scene_prompts
    .slice()
    .sort((a, b) => a.sequence_number - b.sequence_number)
    .map((s, i) => ({
      id: s.scene_id || `scene-${i + 1}`,
      number: s.sequence_number || i + 1,
      title: s.title || `Scene ${String(i + 1).padStart(2, "0")}`,
      script:
        [s.dialogue_excerpt, s.narration_excerpt, s.video_prompt]
          .filter(Boolean)
          .join("\n\n") || s.title,
      status: i === 0 ? ("queued" as const) : ("queued" as const),
      score: 0,
      duration: `${Math.round(s.duration_seconds)}s`,
      videoSceneId: s.scene_id,
    }));
}

function scenesFromScreenplay(screenplay: ScreenplayPayload): MockScene[] {
  return (screenplay.scenes ?? []).map((s, i) => ({
    id: `scene-${s.sequence_number || i + 1}`,
    number: s.sequence_number || i + 1,
    title: s.title || `Scene ${String(i + 1).padStart(2, "0")}`,
    script: scriptFromScreenplayScene(s),
    status: "queued" as const,
    score: 0,
    duration: "6s",
  }));
}

export function buildProductionFromBackend(args: {
  backendProjectId: string;
  sourceStory: string;
  screenplay: ScreenplayPayload;
  videoPackage?: VideoGenPromptPackage | null;
}): MockProduction {
  const scenes = args.videoPackage?.scene_prompts?.length
    ? scenesFromVideoPackage(args.videoPackage)
    : scenesFromScreenplay(args.screenplay);

  const title =
    args.videoPackage?.title ||
    args.screenplay.title ||
    args.sourceStory.split(/[\n.!?]/)[0]?.trim().slice(0, 42) ||
    "Untitled Production";

  return {
    id: `prod-${Date.now()}`,
    title: title.length > 42 ? `${title.slice(0, 40)}…` : title,
    sourceStory: args.sourceStory.trim(),
    createdAt: new Date().toISOString(),
    stage: "planning",
    genomeProgress: 0.45,
    currentSceneId: scenes[0]?.id ?? "scene-1",
    scenes,
    agents: [
      { id: "story", name: "Story Architect", state: "completed" },
      { id: "casting", name: "Casting Agent", state: "idle" },
      { id: "visual", name: "Visual Agent", state: "idle" },
      { id: "audio", name: "Audio Agent", state: "idle" },
      { id: "locale", name: "Localization Agent", state: "idle" },
      { id: "assembly", name: "Final Assembly", state: "idle" },
    ],
    director: {
      reasoning: args.videoPackage?.generation_notes
        ? String(args.videoPackage.generation_notes)
        : "Screenplay approved. Scene prompts locked into the genome. Cast and generate when ready.",
      confidence: 84,
      currentTask: "Awaiting cast lock + video job",
      delegatedAgent: "AI Director",
      expectedOutcome: "Approve boundary plates after Start video job",
      stream: [
        `Backend project ${args.backendProjectId.slice(0, 8)}`,
        `${scenes.length} dynamic scenes from ${args.videoPackage ? "video-gen-prompt" : "screenplay"}`,
      ],
    },
    exports: [],
    tick: 3,
    backendProjectId: args.backendProjectId,
    videoJobId: null,
    videoGenPrompt: (args.videoPackage as Record<string, unknown> | null) ?? null,
  };
}

export async function createBackendProject(
  getToken: GetToken,
  body: ProjectCreateBody,
): Promise<{ id: string; title: string }> {
  const title = body.title.trim();
  if (!title) throw new Error("Project title is required.");

  const project = await createProject(getToken, {
    ...body,
    title: title.slice(0, 255),
    source_language: body.source_language || "en",
    target_languages:
      body.target_languages?.filter(Boolean).length
        ? body.target_languages
        : ["en"],
    output_formats: body.output_formats?.length
      ? body.output_formats
      : ["video"],
  });

  return { id: project.id, title: project.title };
}

export async function startBackendProduction(
  getToken: GetToken,
  story: string,
  onPhase?: (phase: IntakePhase) => void,
  options?: {
    /** Existing Backend project from the Create step. */
    projectId?: string;
    /** Used when projectId is absent (legacy single-step intake). */
    create?: ProjectCreateBody;
  },
): Promise<MockProduction> {
  const text = story.trim();
  if (!text) throw new Error("Story premise is empty.");

  let projectId = options?.projectId?.trim() || "";

  if (!projectId) {
    onPhase?.("project");
    const inferredTitle =
      text
        .split(/[\n.!?]/)
        .map((s) => s.trim())
        .find((s) => s.length > 3) || "Untitled Production";
    const created = await createBackendProject(getToken, {
      source_language: "en",
      target_languages: ["en"],
      target_duration_seconds: Math.min(
        600,
        Math.max(60, Math.round(text.length / 12)),
      ),
      output_formats: ["video"],
      ...options?.create,
      title: (options?.create?.title || inferredTitle).slice(0, 80),
    });
    projectId = created.id;
  }

  onPhase?.("source");
  await addProjectSourceText(getToken, projectId, text);

  onPhase?.("analyze");
  await analyzeScreenplay(getToken, projectId);

  onPhase?.("generate");
  const generated = await generateScreenplay(getToken, projectId);
  const screenplay = generated.screenplay;
  if (!screenplay?.scenes?.length) {
    throw new Error("Screenplay generated with no scenes.");
  }

  onPhase?.("approve");
  await approveScreenplay(getToken, projectId);

  let videoPackage: VideoGenPromptPackage | null = null;
  onPhase?.("video_prompt");
  try {
    videoPackage = await generateVideoGenPrompt(getToken, projectId);
  } catch {
    // Screenplay scenes alone are enough to open Production; video prompts optional.
    videoPackage = null;
  }

  onPhase?.("done");
  const production = buildProductionFromBackend({
    backendProjectId: projectId,
    sourceStory: text,
    screenplay,
    videoPackage,
  });
  saveProduction(production);
  return production;
}
