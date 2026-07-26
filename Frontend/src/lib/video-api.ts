/**
 * Video job client — talks to Backend BFF (/v1/video-jobs*), not Databricks directly.
 * Types adapted from GenAI_Microservice/video/frontend/video-api.ts
 */

import type { GetToken } from "@/lib/api";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type VideoJobStatus =
  | "accepted"
  | "blocked_characters"
  | "preprocessing"
  | "generating_scene_images"
  | "awaiting_scene_approval"
  | "generating_videos"
  | "needs_attention"
  | "assembling"
  | "completed"
  | "failed"
  | "cancelled";

export type VideoSceneStatus =
  | "planned"
  | "images_generating"
  | "awaiting_approval"
  | "video_queued"
  | "video_generating"
  | "critic_evaluating"
  | "video_retrying"
  | "completed"
  | "needs_attention"
  | "failed";

export interface CharacterBinding {
  character_id: string;
  name: string;
  character_job_id: string;
}

export interface CreateVideoJobRequest {
  project: Record<string, unknown>;
  character_bindings: CharacterBinding[];
  output?: { aspect_ratio: "16:9"; resolution: "1080p" };
}

export interface AssetVersion {
  version: number;
  sha256: string;
  bytes: number;
  mime_type: string;
  content_url: string;
  created_at: string;
  review_state: "pending" | "approved" | "superseded";
}

export interface AssetRecord {
  asset_id: string;
  scene_id: string;
  kind: string;
  current_version: number;
  versions: AssetVersion[];
}

export interface SceneRecord {
  scene_id: string;
  sequence_number: number;
  title: string;
  status: VideoSceneStatus;
  scene_version: number;
  asset_ids: string[];
  audio_asset_id?: string | null;
  completed_video_asset_id?: string | null;
  error?: Record<string, unknown> | null;
}

export interface VideoJob {
  job_id: string;
  project_id: string;
  status: VideoJobStatus;
  stage: string;
  scenes: SceneRecord[];
  assets: Record<string, AssetRecord>;
  final_video_asset_id?: string | null;
  progress: {
    scenes_total: number;
    scenes_completed: number;
    scenes_awaiting_approval: number;
    percent: number;
  };
  character_dependencies?: Array<{
    character_id: string;
    name: string;
    character_job_id: string;
    status: string;
    ready: boolean;
    reason_code?: string | null;
  }>;
  error?: Record<string, unknown> | null;
}

export interface VideoJobAccepted {
  job_id: string;
  project_id: string;
  status: VideoJobStatus;
  status_url: string;
  character_dependencies?: VideoJob["character_dependencies"];
}

export interface PollResult {
  changed: boolean;
  job?: VideoJob;
  etag?: string;
  retryAfterMs: number;
}

async function authHeaders(
  getToken: GetToken,
  extra?: HeadersInit,
): Promise<Headers> {
  const headers = new Headers(extra);
  const token = await getToken();
  if (!token) throw new Error("Not authenticated — sign in to continue.");
  headers.set("Authorization", `Bearer ${token}`);
  return headers;
}

export async function createVideoJobFromProject(
  getToken: GetToken,
  projectId: string,
  idempotencyKey?: string,
): Promise<VideoJobAccepted> {
  const headers = await authHeaders(getToken, {
    "Idempotency-Key": idempotencyKey ?? crypto.randomUUID(),
  });
  const res = await fetch(`${API_BASE}/v1/projects/${projectId}/video-jobs`, {
    method: "POST",
    headers,
    cache: "no-store",
  });
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(detail || "Failed to create video job from project");
  }
  return res.json();
}

export async function createVideoJob(
  getToken: GetToken,
  body: CreateVideoJobRequest,
  idempotencyKey?: string,
): Promise<VideoJobAccepted> {
  const headers = await authHeaders(getToken, {
    "Content-Type": "application/json",
    "Idempotency-Key": idempotencyKey ?? crypto.randomUUID(),
  });
  const res = await fetch(`${API_BASE}/v1/video-jobs`, {
    method: "POST",
    headers,
    body: JSON.stringify(body),
    cache: "no-store",
  });
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(detail || "Failed to create video job");
  }
  return res.json();
}

export async function pollVideoJob(
  getToken: GetToken,
  jobId: string,
  etag?: string,
): Promise<PollResult> {
  const headers = await authHeaders(getToken);
  if (etag) headers.set("If-None-Match", etag);
  const res = await fetch(`${API_BASE}/v1/video-jobs/${jobId}`, {
    headers,
    cache: "no-store",
  });
  const retryAfterMs = Number(res.headers.get("Retry-After") ?? "3") * 1000;
  if (res.status === 304) {
    return { changed: false, etag, retryAfterMs };
  }
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(detail || "Failed to poll video job");
  }
  return {
    changed: true,
    job: (await res.json()) as VideoJob,
    etag: res.headers.get("ETag") ?? undefined,
    retryAfterMs,
  };
}

export async function resumeVideoJob(
  getToken: GetToken,
  jobId: string,
  idempotencyKey?: string,
): Promise<unknown> {
  const headers = await authHeaders(getToken, {
    "Idempotency-Key": idempotencyKey ?? crypto.randomUUID(),
  });
  const res = await fetch(`${API_BASE}/v1/video-jobs/${jobId}/resume`, {
    method: "POST",
    headers,
    cache: "no-store",
  });
  if (!res.ok) throw new Error("Failed to resume video job");
  return res.json();
}

export async function approveVideoScene(
  getToken: GetToken,
  args: {
    jobId: string;
    sceneId: string;
    sceneVersion: number;
    assets: Array<{ asset_id: string; version: number; sha256: string }>;
    audioVersion?: number | null;
    actorId?: string;
    idempotencyKey?: string;
  },
): Promise<unknown> {
  const headers = await authHeaders(getToken, {
    "Content-Type": "application/json",
    "Idempotency-Key": args.idempotencyKey ?? crypto.randomUUID(),
    "X-Orpheus-Actor-Id": args.actorId ?? "frontend",
  });
  const res = await fetch(
    `${API_BASE}/v1/video-jobs/${args.jobId}/scenes/${args.sceneId}/approve`,
    {
      method: "POST",
      headers,
      body: JSON.stringify({
        scene_version: args.sceneVersion,
        assets: args.assets,
        audio_version: args.audioVersion ?? null,
      }),
      cache: "no-store",
    },
  );
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(detail || "Failed to approve scene");
  }
  return res.json();
}

export async function reviseVideoAsset(
  getToken: GetToken,
  args: {
    jobId: string;
    sceneId: string;
    assetId: string;
    instruction: string;
    expectedSceneVersion: number;
    expectedAssetVersion: number;
    idempotencyKey?: string;
  },
): Promise<unknown> {
  const form = new FormData();
  form.set("instruction", args.instruction);
  form.set("expected_scene_version", String(args.expectedSceneVersion));
  form.set("expected_asset_version", String(args.expectedAssetVersion));
  const headers = await authHeaders(getToken, {
    "Idempotency-Key": args.idempotencyKey ?? crypto.randomUUID(),
  });
  const res = await fetch(
    `${API_BASE}/v1/video-jobs/${args.jobId}/scenes/${args.sceneId}/assets/${args.assetId}/revisions`,
    {
      method: "POST",
      headers,
      body: form,
      cache: "no-store",
    },
  );
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(detail || "Failed to revise asset");
  }
  return res.json();
}

export async function retryVideoScene(
  getToken: GetToken,
  jobId: string,
  sceneId: string,
  instruction?: string,
  idempotencyKey?: string,
): Promise<unknown> {
  const headers = await authHeaders(getToken, {
    "Content-Type": "application/json",
    "Idempotency-Key": idempotencyKey ?? crypto.randomUUID(),
  });
  const res = await fetch(
    `${API_BASE}/v1/video-jobs/${jobId}/scenes/${sceneId}/video/retry`,
    {
      method: "POST",
      headers,
      body: JSON.stringify({ instruction: instruction ?? null }),
      cache: "no-store",
    },
  );
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(detail || "Failed to retry scene video");
  }
  return res.json();
}

/** Build approve body from the latest job snapshot (checksum-exact). */
export function buildSceneApprovalBody(
  job: VideoJob,
  sceneId: string,
): {
  sceneVersion: number;
  assets: Array<{ asset_id: string; version: number; sha256: string }>;
  audioVersion: number | null;
} {
  const scene = job.scenes.find((s) => s.scene_id === sceneId);
  if (!scene) throw new Error(`Scene ${sceneId} not found on job`);

  const assets = scene.asset_ids.map((assetId) => {
    const asset = job.assets[assetId];
    if (!asset) throw new Error(`Asset ${assetId} missing from job`);
    const version =
      asset.versions.find((v) => v.version === asset.current_version) ??
      asset.versions[asset.versions.length - 1];
    if (!version) throw new Error(`No version for asset ${assetId}`);
    return {
      asset_id: assetId,
      version: version.version,
      sha256: version.sha256,
    };
  });

  let audioVersion: number | null = null;
  if (scene.audio_asset_id) {
    const audio = job.assets[scene.audio_asset_id];
    audioVersion = audio?.current_version ?? null;
  }

  return {
    sceneVersion: scene.scene_version,
    assets,
    audioVersion,
  };
}

export function videoAssetProxyUrl(
  jobId: string,
  assetId: string,
  version?: number,
): string {
  const query = version != null ? `?version=${version}` : "";
  return `${API_BASE}/v1/video-jobs/${jobId}/assets/${assetId}${query}`;
}

/** Map upstream scene status onto the mock production scene status vocabulary. */
export function mapVideoSceneStatus(
  status: VideoSceneStatus,
): "queued" | "generating" | "review" | "approved" | "regenerating" {
  switch (status) {
    case "planned":
      return "queued";
    case "images_generating":
    case "video_queued":
    case "video_generating":
    case "critic_evaluating":
      return "generating";
    case "video_retrying":
      return "regenerating";
    case "awaiting_approval":
    case "needs_attention":
    case "failed":
      return "review";
    case "completed":
      return "approved";
    default:
      return "queued";
  }
}

export async function fetchVideoAssetObjectUrl(
  getToken: GetToken,
  jobId: string,
  assetId: string,
  version?: number,
): Promise<string> {
  const headers = await authHeaders(getToken);
  const res = await fetch(videoAssetProxyUrl(jobId, assetId, version), {
    headers,
    cache: "no-store",
  });
  if (!res.ok) throw new Error("Failed to load video asset");
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}
