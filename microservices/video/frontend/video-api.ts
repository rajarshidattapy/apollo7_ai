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

export type SceneStatus =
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

export interface CharacterDependency {
  character_id: string;
  name: string;
  character_job_id: string;
  status: string;
  ready: boolean;
  reason_code?: string | null;
  angle_grid_sha256?: string | null;
  normalized_sha256?: string | null;
}

export interface AssetVersion {
  version: number;
  sha256: string;
  bytes: number;
  mime_type: string;
  content_url: string;
  created_at: string;
  prompt?: string | null;
  reference_sha256?: string | null;
  review_state: "pending" | "approved" | "superseded";
}

export interface AssetRecord {
  asset_id: string;
  scene_id: string;
  shot_id?: string | null;
  kind:
    | "start_frame"
    | "end_frame"
    | "scene_audio"
    | "shot_video"
    | "scene_video"
    | "project_video"
    | "critic_frame";
  current_version: number;
  versions: AssetVersion[];
  shared_by: string[];
}

export interface CriticIssue {
  code: string;
  severity: "info" | "warning" | "critical";
  shot_id?: string | null;
  timestamp_seconds?: number | null;
  message: string;
  correction: string;
}

export interface CriticReport {
  passed: boolean;
  attempt: number;
  identity_score: number;
  anchor_score: number;
  continuity_score: number;
  action_score: number;
  camera_score: number;
  dialogue_score?: number | null;
  overall_score: number;
  issues: CriticIssue[];
  retry_prompt?: string | null;
  model: string;
  created_at: string;
}

export interface ProviderEvent {
  event_id: string;
  provider: "openai" | "gemini" | "databricks";
  operation: string;
  model: string;
  request_id?: string | null;
  scene_id?: string | null;
  shot_id?: string | null;
  attempt: number;
  status: "completed" | "failed" | "unknown";
  started_at: string;
  finished_at: string;
  usage?: Record<string, unknown> | null;
  artifact_sha256?: string | null;
  cost_usd?: number | null;
  cost_status: string;
  error?: Record<string, unknown> | null;
}

export interface PendingSubmission {
  submission_id: string;
  operation: string;
  run_key: string;
  success_stage: string;
  unknown_stage: string;
  created_at: string;
}

export interface SceneRecord {
  scene_id: string;
  sequence_number: number;
  title: string;
  status: SceneStatus;
  scene_version: number;
  shot_ids: string[];
  asset_ids: string[];
  audio_asset_id?: string | null;
  approval?: {
    actor_id: string;
    approved_at: string;
    scene_version: number;
    assets: Array<{ asset_id: string; version: number; sha256: string }>;
    audio_version?: number | null;
  } | null;
  video_attempts: Array<{
    attempt: number;
    status: string;
    critic?: CriticReport | null;
    scene_asset_id?: string | null;
  }>;
  completed_video_asset_id?: string | null;
  error?: Record<string, unknown> | null;
}

export interface VideoJob {
  job_id: string;
  project_id: string;
  project_revision: number;
  source_hash: string;
  state_version: number;
  status: VideoJobStatus;
  stage: string;
  prompt_version: string;
  model_versions: Record<string, string>;
  created_at: string;
  updated_at: string;
  character_dependencies: CharacterDependency[];
  validation: Array<{
    code: string;
    path: string;
    message: string;
    severity: "error" | "warning";
  }>;
  normalized_plan?: Record<string, unknown> | null;
  scenes: SceneRecord[];
  assets: Record<string, AssetRecord>;
  final_video_asset_id?: string | null;
  provider_events: ProviderEvent[];
  run_ids: Record<string, number>;
  pending_submissions: Record<string, PendingSubmission>;
  costs: {
    openai_estimated_usd?: number | null;
    gemini_estimated_usd?: number | null;
    databricks_job_list_cost_usd?: number | null;
    cost_status: string;
    total_observed_usd: number;
    currency: "USD";
    provider_usage_events: number;
  };
  progress: {
    scenes_total: number;
    scenes_completed: number;
    scenes_awaiting_approval: number;
    percent: number;
  };
  error?: Record<string, unknown> | null;
}

export interface PollResult {
  changed: boolean;
  job?: VideoJob;
  etag?: string;
  retryAfterMs: number;
}

export class VideoApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    message: string,
    public readonly retryable: boolean,
    public readonly details: Record<string, unknown>,
  ) {
    super(message);
  }
}

type TokenProvider = () => Promise<string> | string;

export class VideoApiClient {
  constructor(
    private readonly baseUrl: string,
    private readonly token: TokenProvider,
    private readonly actorId = "trusted-backend",
  ) {}

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const bearer = await this.token();
    const response = await fetch(`${this.baseUrl.replace(/\/$/, "")}${path}`, {
      ...init,
      headers: {
        Authorization: `Bearer ${bearer}`,
        ...init.headers,
      },
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      const error = body?.error ?? {};
      throw new VideoApiError(
        response.status,
        error.code ?? "video_api_error",
        error.message ?? `Video API returned ${response.status}`,
        Boolean(error.retryable),
        error.details ?? {},
      );
    }
    return (await response.json()) as T;
  }

  create(
    body: CreateVideoJobRequest,
    idempotencyKey: string,
  ): Promise<{
    job_id: string;
    project_id: string;
    project_revision: number;
    status: VideoJobStatus;
    status_url: string;
    character_dependencies: CharacterDependency[];
  }> {
    return this.request("/v1/video-jobs", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "Idempotency-Key": idempotencyKey,
      },
      body: JSON.stringify(body),
    });
  }

  async poll(jobId: string, etag?: string): Promise<PollResult> {
    const bearer = await this.token();
    const response = await fetch(
      `${this.baseUrl.replace(/\/$/, "")}/v1/video-jobs/${jobId}`,
      {
        headers: {
          Authorization: `Bearer ${bearer}`,
          ...(etag ? { "If-None-Match": etag } : {}),
        },
      },
    );
    const retryAfterMs =
      Number(response.headers.get("Retry-After") ?? "3") * 1000;
    if (response.status === 304) {
      return { changed: false, etag, retryAfterMs };
    }
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      const error = body?.error ?? {};
      throw new VideoApiError(
        response.status,
        error.code ?? "video_api_error",
        error.message ?? `Video API returned ${response.status}`,
        Boolean(error.retryable),
        error.details ?? {},
      );
    }
    return {
      changed: true,
      job: (await response.json()) as VideoJob,
      etag: response.headers.get("ETag") ?? undefined,
      retryAfterMs,
    };
  }

  resume(jobId: string, idempotencyKey: string): Promise<unknown> {
    return this.request(`/v1/video-jobs/${jobId}/resume`, {
      method: "POST",
      headers: { "Idempotency-Key": idempotencyKey },
    });
  }

  reviseAsset(args: {
    jobId: string;
    sceneId: string;
    assetId: string;
    instruction: string;
    expectedSceneVersion: number;
    expectedAssetVersion: number;
    idempotencyKey: string;
    referenceImage?: Blob;
  }): Promise<unknown> {
    const form = new FormData();
    form.set("instruction", args.instruction);
    form.set("expected_scene_version", String(args.expectedSceneVersion));
    form.set("expected_asset_version", String(args.expectedAssetVersion));
    if (args.referenceImage) {
      form.set("reference_image", args.referenceImage, "reference.png");
    }
    return this.request(
      `/v1/video-jobs/${args.jobId}/scenes/${args.sceneId}/assets/${args.assetId}/revisions`,
      {
        method: "POST",
        headers: { "Idempotency-Key": args.idempotencyKey },
        body: form,
      },
    );
  }

  uploadAudio(args: {
    jobId: string;
    sceneId: string;
    audio: Blob;
    filename: string;
    idempotencyKey: string;
  }): Promise<unknown> {
    const form = new FormData();
    form.set("audio", args.audio, args.filename);
    return this.request(
      `/v1/video-jobs/${args.jobId}/scenes/${args.sceneId}/audio`,
      {
        method: "POST",
        headers: { "Idempotency-Key": args.idempotencyKey },
        body: form,
      },
    );
  }

  approve(args: {
    jobId: string;
    sceneId: string;
    sceneVersion: number;
    assets: Array<{ asset_id: string; version: number; sha256: string }>;
    audioVersion?: number | null;
    idempotencyKey: string;
  }): Promise<unknown> {
    return this.request(
      `/v1/video-jobs/${args.jobId}/scenes/${args.sceneId}/approve`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Idempotency-Key": args.idempotencyKey,
          "X-Orpheus-Actor-Id": this.actorId,
        },
        body: JSON.stringify({
          scene_version: args.sceneVersion,
          assets: args.assets,
          audio_version: args.audioVersion ?? null,
        }),
      },
    );
  }

  retryVideo(
    jobId: string,
    sceneId: string,
    idempotencyKey: string,
    instruction?: string,
  ): Promise<unknown> {
    return this.request(
      `/v1/video-jobs/${jobId}/scenes/${sceneId}/video/retry`,
      {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Idempotency-Key": idempotencyKey,
        },
        body: JSON.stringify({ instruction: instruction ?? null }),
      },
    );
  }

  cancel(jobId: string, idempotencyKey: string): Promise<unknown> {
    return this.request(`/v1/video-jobs/${jobId}/cancel`, {
      method: "POST",
      headers: { "Idempotency-Key": idempotencyKey },
    });
  }

  assetUrl(jobId: string, assetId: string, version?: number): string {
    const query = version ? `?version=${version}` : "";
    return `${this.baseUrl.replace(/\/$/, "")}/v1/video-jobs/${jobId}/assets/${assetId}${query}`;
  }
}
