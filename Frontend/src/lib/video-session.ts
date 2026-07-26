/**
 * Bridge session mock production + locked cast → Video App create body,
 * and merge polled VideoJob state back into MockProduction.
 */

import type { MockCharacter } from "@/lib/mock/session-characters";
import { isBackendLocked } from "@/lib/mock/session-characters";
import type { MockProduction, MockScene } from "@/lib/mock/session-production";
import {
  mapVideoSceneStatus,
  type CreateVideoJobRequest,
  type VideoJob,
} from "@/lib/video-api";

const FPS = 24;
const DEFAULT_DURATION = 6;

function partitionDuration(seconds: number): number {
  // Snap to nearest valid Veo partition (4 / 6 / 8).
  const allowed = [4, 6, 8];
  let best = 6;
  let bestDiff = Infinity;
  for (const value of allowed) {
    const diff = Math.abs(value - seconds);
    if (diff < bestDiff) {
      best = value;
      bestDiff = diff;
    }
  }
  return best;
}

/** Normalize speaker labels for fuzzy cast matching. */
function normalizeSpeakerKey(name: string): string {
  return name
    .toLowerCase()
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[''`´’]/g, "")
    .replace(/[^a-z0-9]+/g, " ")
    .replace(
      /\b(voice|on phone|phone|offscreen|os|vo|narrator|interior|exterior)\b/g,
      " ",
    )
    .replace(/\s+/g, " ")
    .trim();
}

/**
 * Map a screenplay / scene name onto a locked cast name.
 * Video validation requires exact string equality with binding names, and
 * unique character_job_id — so story names (RIYA) must become cast names.
 */
function resolveToLockedName(
  storyName: string,
  lockedNames: string[],
): string {
  if (lockedNames.length === 0) return storyName;
  if (lockedNames.length === 1) return lockedNames[0];

  const trimmed = storyName.trim();
  if (!trimmed) return lockedNames[0];

  const exact = lockedNames.find(
    (n) => n.toLowerCase() === trimmed.toLowerCase(),
  );
  if (exact) return exact;

  const key = normalizeSpeakerKey(trimmed);
  if (!key) return lockedNames[0];

  for (const locked of lockedNames) {
    const lk = normalizeSpeakerKey(locked);
    if (!lk) continue;
    if (key === lk) return locked;
    if (key.startsWith(lk) || lk.startsWith(key)) return locked;
    const keyFirst = key.split(" ")[0];
    const lockedFirst = lk.split(" ")[0];
    if (keyFirst && lockedFirst && keyFirst === lockedFirst) return locked;
  }

  return lockedNames[0];
}

function uniqueLockedCast(characters: MockCharacter[]): MockCharacter[] {
  const seenJobs = new Set<string>();
  const out: MockCharacter[] = [];
  for (const c of characters) {
    const jobId = c.jobId?.trim();
    if (!jobId || seenJobs.has(jobId)) continue;
    seenJobs.add(jobId);
    out.push(c);
  }
  return out;
}

function remapScreenplaySpeakers(
  screenplay: Record<string, unknown>,
  lockedNames: string[],
): Record<string, unknown> {
  const scenesRaw = Array.isArray(screenplay.scenes) ? screenplay.scenes : [];
  const scenes = scenesRaw.map((scene) => {
    if (!scene || typeof scene !== "object") return scene;
    const s = scene as Record<string, unknown>;
    const dialogueRaw = Array.isArray(s.dialogue) ? s.dialogue : [];
    const dialogue = dialogueRaw.map((line) => {
      if (!line || typeof line !== "object") return line;
      const d = line as Record<string, unknown>;
      const speaker = String(d.character_name || "");
      if (!speaker) return d;
      return {
        ...d,
        character_name: resolveToLockedName(speaker, lockedNames),
      };
    });
    return { ...s, dialogue };
  });
  return { ...screenplay, scenes };
}

/** Prefer cached video-gen-prompt package + locked cast job IDs. */
export function buildCreateBodyFromVideoPackage(args: {
  backendProjectId: string;
  package: Record<string, unknown>;
  characters: MockCharacter[];
}): CreateVideoJobRequest {
  const locked = uniqueLockedCast(
    args.characters.filter(
      (c) => isBackendLocked(c) || (c.status === "locked" && c.jobId),
    ),
  );
  if (locked.length === 0) {
    throw new Error(
      "Lock at least one completed character before starting a video job.",
    );
  }

  // Bindings are owned by locked cast only — never invent one binding per
  // screenplay role with the same job_id (video App rejects duplicates).
  const bindings = locked.map((c, index) => ({
    character_id: `char_${index + 1}`,
    name: c.name,
    character_job_id: c.jobId as string,
  }));
  const lockedNames = bindings.map((b) => b.name);
  const character_prompts = bindings.map((b) => ({
    character_id: b.character_id,
    name: b.name,
  }));

  const pkg = args.package;
  const rawScenes = Array.isArray(pkg.scene_prompts)
    ? (pkg.scene_prompts as Array<Record<string, unknown>>)
    : [];
  if (rawScenes.length === 0) {
    throw new Error("Video gen prompt has no scene_prompts.");
  }

  const fps =
    typeof pkg.fps === "number" && pkg.fps > 0 ? pkg.fps : FPS;

  let cursor = 0;
  let frameCursor = 0;
  const scene_prompts = rawScenes.map((scene, index) => {
    const rawDur = Number(scene.duration_seconds) || DEFAULT_DURATION;
    const duration = partitionDuration(rawDur);
    const end = cursor + duration;
    const endFrame = frameCursor + duration * fps;
    const presentRaw = Array.isArray(scene.characters_present)
      ? (scene.characters_present as string[])
      : lockedNames;
    const present = [
      ...new Set(
        presentRaw
          .map((n) => resolveToLockedName(String(n), lockedNames))
          .filter(Boolean),
      ),
    ];
    const next = {
      ...scene,
      scene_id: String(scene.scene_id || `scene_${index + 1}`),
      sequence_number: index + 1,
      duration_seconds: duration,
      start_seconds: cursor,
      end_seconds: end,
      start_frame: frameCursor,
      end_frame: endFrame,
      characters_present: present.length ? present : [...lockedNames],
    };
    cursor = end;
    frameCursor = endFrame;
    return next;
  });

  const rawScreenplay =
    (pkg.screenplay as Record<string, unknown>) || {
      version: 1,
      title: String(pkg.title || "Untitled"),
      scenes: [],
    };
  const screenplay = remapScreenplaySpeakers(rawScreenplay, lockedNames);

  return {
    project: {
      project_id: args.backendProjectId,
      title: String(pkg.title || "Untitled"),
      fps,
      total_duration_seconds: cursor,
      total_frames: frameCursor,
      character_prompts,
      screenplay,
      scene_prompts,
    },
    character_bindings: bindings,
    output: { aspect_ratio: "16:9", resolution: "1080p" },
  };
}

export function buildCreateBodyFromSession(args: {
  backendProjectId: string;
  production: MockProduction;
  characters: MockCharacter[];
}): CreateVideoJobRequest {
  const locked = uniqueLockedCast(
    args.characters.filter(
      (c) => c.status === "locked" && c.jobId && characterJobReady(c),
    ),
  );
  if (locked.length === 0) {
    throw new Error(
      "Lock at least one completed character before starting a video job.",
    );
  }

  const bindings = locked.map((c, index) => ({
    character_id: `char_${index + 1}`,
    name: c.name,
    character_job_id: c.jobId as string,
  }));
  const character_prompts = bindings.map((b) => ({
    character_id: b.character_id,
    name: b.name,
  }));
  const lockedNames = bindings.map((b) => b.name);

  const scenes = args.production.scenes;
  if (scenes.length === 0) {
    throw new Error("Production has no scenes.");
  }

  let cursor = 0;
  let frameCursor = 0;
  const scene_prompts = scenes.map((scene, index) => {
    const duration = partitionDuration(parseDurationSeconds(scene.duration));
    const end = cursor + duration;
    const endFrame = frameCursor + duration * FPS;
    const present = [...lockedNames];

    const prompt = {
      scene_id: `scene_${index + 1}`,
      sequence_number: index + 1,
      title: scene.title,
      duration_seconds: duration,
      start_seconds: cursor,
      end_seconds: end,
      start_frame: frameCursor,
      end_frame: endFrame,
      location: "Story world",
      characters_present: present,
      dialogue_excerpt: scene.script.slice(0, 160),
      narration_excerpt: "",
      emotional_beat: "dramatic",
      video_prompt: scene.script.slice(0, 280) || scene.title,
      negative_prompt: "No text overlays, no watermarks, no identity drift.",
      camera_angles: [
        {
          shot_size: "medium",
          camera_angle: "eye_level",
          movement: "static",
          lens_mm: 35,
        },
      ],
      start_frame_description: `Opening of ${scene.title}`,
      end_frame_description: `Closing of ${scene.title}`,
    };
    cursor = end;
    frameCursor = endFrame;
    return prompt;
  });

  return {
    project: {
      project_id: args.backendProjectId,
      title: args.production.title,
      fps: FPS,
      total_duration_seconds: cursor,
      total_frames: frameCursor,
      character_prompts,
      screenplay: {
        version: 1,
        title: args.production.title,
        scenes: scenes.map((s) => ({
          title: s.title,
          dialogue: [],
          narration: [{ id: `n-${s.id}`, text: s.script }],
        })),
      },
      scene_prompts,
    },
    character_bindings: bindings,
    output: { aspect_ratio: "16:9", resolution: "1080p" },
  };
}

function characterJobReady(c: MockCharacter): boolean {
  return (
    c.jobStatus === "completed" || c.jobStatus === "completed_with_warnings"
  );
}

function parseDurationSeconds(label: string): number {
  const match = label.match(/(\d+(?:\.\d+)?)\s*s/i);
  if (match) return Number(match[1]);
  const asNum = Number(label);
  return Number.isFinite(asNum) && asNum > 0 ? asNum : DEFAULT_DURATION;
}

export function mergeVideoJobIntoProduction(
  production: MockProduction,
  job: VideoJob,
): MockProduction {
  const byTitle = new Map(
    job.scenes.map((s) => [s.title.toLowerCase(), s] as const),
  );
  const byIndex = job.scenes;

  const scenes: MockScene[] = production.scenes.map((scene, index) => {
    const upstream =
      byTitle.get(scene.title.toLowerCase()) ?? byIndex[index] ?? null;
    if (!upstream) return scene;

    const previewAssetId =
      upstream.completed_video_asset_id ??
      upstream.asset_ids.find((id) => {
        const asset = job.assets[id];
        return (
          asset?.kind === "start_frame" ||
          asset?.kind === "end_frame" ||
          asset?.kind === "scene_video"
        );
      }) ??
      null;

    let previewUrl: string | null = scene.previewUrl ?? null;
    if (previewAssetId && job.assets[previewAssetId]) {
      const asset = job.assets[previewAssetId];
      const version = asset.versions.find(
        (v) => v.version === asset.current_version,
      );
      // content_url is Backend-relative (/v1/video-jobs/...) — viewer loads via auth blob
      previewUrl = version?.content_url
        ? `${process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"}${version.content_url.startsWith("/") ? "" : "/"}${version.content_url.replace(/^https?:\/\/[^/]+/, "")}`
        : previewUrl;
      // Prefer relative path for AuthedImage pattern
      if (version?.content_url?.startsWith("/")) {
        previewUrl = version.content_url;
      }
    }

    return {
      ...scene,
      status: mapVideoSceneStatus(upstream.status),
      videoSceneId: upstream.scene_id,
      previewUrl,
      score:
        upstream.status === "completed"
          ? Math.max(scene.score, 8.2)
          : scene.score,
    };
  });

  const awaiting = job.scenes.find((s) => s.status === "awaiting_approval");
  const generating = job.scenes.find((s) =>
    [
      "images_generating",
      "video_queued",
      "video_generating",
      "critic_evaluating",
      "video_retrying",
    ].includes(s.status),
  );
  const focus =
    generating?.scene_id ??
    awaiting?.scene_id ??
    production.currentSceneId;

  const focusMock =
    scenes.find((s) => s.videoSceneId === focus) ??
    scenes.find((s) => s.status === "generating" || s.status === "review") ??
    scenes[0];

  let stage = production.stage;
  if (job.status === "completed") stage = "complete";
  else if (job.status === "assembling") stage = "assembly";
  else if (
    job.status === "awaiting_scene_approval" ||
    job.status === "generating_videos" ||
    job.status === "needs_attention"
  ) {
    stage = "review";
  } else if (
    job.status === "preprocessing" ||
    job.status === "generating_scene_images" ||
    job.status === "accepted"
  ) {
    stage = "generation";
  } else if (job.status === "blocked_characters") {
    stage = "planning";
  }

  return {
    ...production,
    videoJobId: job.job_id,
    backendProjectId: job.project_id,
    stage,
    genomeProgress: Math.max(
      production.genomeProgress,
      Math.round(job.progress?.percent ?? 0),
    ),
    currentSceneId: focusMock?.id ?? production.currentSceneId,
    scenes,
    director: {
      ...production.director,
      currentTask:
        job.status === "blocked_characters"
          ? "Character plates blocked — resume after cast is ready"
          : job.status === "awaiting_scene_approval"
            ? "Boundary plates ready — approve the cut"
            : production.director.currentTask,
      reasoning:
        job.error && typeof job.error === "object"
          ? String(
              (job.error as { message?: string }).message ??
                "Director hit a generation fault — check scene attention.",
            )
          : production.director.reasoning,
      stream: [
        `Video job ${job.job_id.slice(0, 8)} · ${job.status}`,
        ...production.director.stream.slice(0, 4),
      ],
    },
    tick: production.tick + 1,
  };
}
