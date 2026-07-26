const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const GENAI_BASE = process.env.NEXT_PUBLIC_GENAI_URL ?? "http://localhost:8001";

export type GetToken = () => Promise<string | null>;

/** Turn Backend JSON / HTML error bodies into a short Director-facing line. */
export function formatApiError(
  raw: string,
  fallback = "Something went wrong. Try again.",
): string {
  const text = (raw || "").trim();
  if (!text) return fallback;

  try {
    const parsed = JSON.parse(text) as {
      error?: { code?: string; message?: string; details?: { upstream_status?: number } };
      message?: string;
      detail?: string;
    };
    const code = parsed.error?.code;
    const message = parsed.error?.message || parsed.message || parsed.detail;
    if (code === "CHARACTER_APP_UNAVAILABLE" && message) return message;
    if (
      message &&
      (code === "CHARACTER_SERVICE_ERROR" ||
        text.includes("Databricks App Not Available") ||
        parsed.error?.details?.upstream_status === 503)
    ) {
      if (
        text.includes("Databricks App Not Available") ||
        parsed.error?.details?.upstream_status === 503
      ) {
        return (
          "Character App is stopped on Databricks (Free Edition auto-stops after 24h). " +
          "Open Apps → start orpheus-character-dev, wait until Running, then retry."
        );
      }
      return message;
    }
    if (message && message.length < 280 && !message.includes("<!DOCTYPE")) {
      return message;
    }
  } catch {
    /* not JSON */
  }

  if (text.includes("Databricks App Not Available")) {
    return (
      "Character App is stopped on Databricks. Start orpheus-character-dev in the " +
      "Apps UI, then retry."
    );
  }
  if (text.length > 220 || text.includes("<!DOCTYPE")) return fallback;
  return text;
}

export async function backendFetch(
  path: string,
  init: RequestInit = {},
  getToken?: GetToken,
): Promise<Response> {
  const headers = new Headers(init.headers);
  const isFormData =
    typeof FormData !== "undefined" && init.body instanceof FormData;
  if (!headers.has("Content-Type") && init.body && !isFormData) {
    headers.set("Content-Type", "application/json");
  }

  if (getToken) {
    const token = await getToken();
    if (!token) {
      throw new Error("Not authenticated — sign in to continue.");
    }
    headers.set("Authorization", `Bearer ${token}`);
  }

  return fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    cache: init.cache ?? "no-store",
  });
}

export async function checkBackendHealth(): Promise<{ status: string }> {
  const res = await fetch(`${API_BASE}/health`, { cache: "no-store" });
  if (!res.ok) throw new Error("Backend unavailable");
  return res.json();
}

export async function checkGenAIHealth(): Promise<{ status: string }> {
  const res = await fetch(`${GENAI_BASE}/health`, { cache: "no-store" });
  if (!res.ok) throw new Error("GenAI unavailable");
  return res.json();
}

/** Verify Clerk session against the Backend (`GET /v1/auth/me`). */
export async function fetchBackendMe(getToken: GetToken): Promise<{
  user_id: string;
  session_id: string | null;
}> {
  const res = await backendFetch("/v1/auth/me", {}, getToken);
  if (!res.ok) throw new Error("Backend auth failed");
  return res.json();
}

export type ProjectCreateBody = {
  title: string;
  source_language?: string;
  target_languages?: string[];
  genre?: string;
  target_audience?: string;
  target_duration_seconds?: number;
  output_formats?: Array<"audio" | "video" | "both">;
  creative_preferences?: {
    tone?: string[];
    visual_style?: string | null;
    music_style?: string | null;
    pacing?: string | null;
    narration_style?: string | null;
  };
};

export async function createProject(
  getToken: GetToken,
  body: ProjectCreateBody,
): Promise<{ id: string; owner_id: string; title: string; status: string }> {
  const res = await backendFetch(
    "/v1/projects",
    { method: "POST", body: JSON.stringify(body) },
    getToken,
  );
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(detail || "Failed to create project");
  }
  return res.json();
}

export async function getProject(
  getToken: GetToken,
  projectId: string,
): Promise<Record<string, unknown>> {
  const res = await backendFetch(`/v1/projects/${projectId}`, {}, getToken);
  if (!res.ok) throw new Error("Failed to fetch project");
  return res.json();
}

export type CharacterJobStatusValue =
  | "queued"
  | "running"
  | "completed"
  | "completed_with_warnings"
  | "failed"
  | "cancelled"
  | "deleted";

export interface CharacterJobAsset {
  volume_uri: string;
  files_api_url: string;
  mime_type: string;
  bytes: number;
  sha256: string;
}

export interface CharacterJobAccepted {
  job_id: string;
  run_id: number;
  status: "queued";
  status_url: string;
  costs_url: string;
  idempotent_replay?: boolean;
}

export interface CharacterJobStatusResponse {
  job_id: string;
  run_id: number | null;
  status: CharacterJobStatusValue;
  stage: string;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  missing_angles: string[];
  error: { message?: string; code?: string } | null;
  assets: Record<string, CharacterJobAsset> | null;
}

export async function createCharacterJob(
  getToken: GetToken,
  file: File,
  projectId: string,
  idempotencyKey?: string,
): Promise<CharacterJobAccepted & { project_id?: string }> {
  const form = new FormData();
  form.append("image", file, file.name || "character.png");
  form.append("project_id", projectId);
  const headers: HeadersInit = {};
  if (idempotencyKey) {
    headers["Idempotency-Key"] = idempotencyKey;
  }
  const res = await backendFetch(
    "/v1/character-jobs",
    { method: "POST", body: form, headers },
    getToken,
  );
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(
      formatApiError(detail, "Failed to start character lock job"),
    );
  }
  return res.json();
}

export async function getCharacterJob(
  getToken: GetToken,
  jobId: string,
): Promise<
  CharacterJobStatusResponse & {
    project_id?: string;
    ingested?: boolean;
    asset_ids?: Record<string, string>;
    character_id?: string;
  }
> {
  const res = await backendFetch(`/v1/character-jobs/${jobId}`, {}, getToken);
  if (!res.ok) throw new Error("Failed to fetch character job status");
  return res.json();
}

export interface CharacterLockResponse {
  character: Record<string, unknown>;
  character_id: string;
  project_id: string;
  job_id: string;
  approved: boolean;
  assets: Record<string, string>;
  asset_ids: Record<string, string>;
}

export async function lockCharacter(
  getToken: GetToken,
  projectId: string,
  body: { job_id: string; name: string; role: string; notes?: string },
): Promise<CharacterLockResponse> {
  const res = await backendFetch(
    `/v1/projects/${projectId}/characters/lock`,
    { method: "POST", body: JSON.stringify(body) },
    getToken,
  );
  if (!res.ok) {
    const detail = await res.text().catch(() => "");
    throw new Error(formatApiError(detail, "Failed to lock character"));
  }
  return res.json();
}

const CASTING_PROJECT_KEY = "orpheus.castingProjectId";

/** Reuse or create a Backend project for the casting booth. */
export async function ensureCastingProjectId(
  getToken: GetToken,
  preferredProjectId?: string | null,
): Promise<string> {
  if (preferredProjectId && looksLikeUuid(preferredProjectId)) {
    try {
      await getProject(getToken, preferredProjectId);
      if (typeof window !== "undefined") {
        window.localStorage.setItem(CASTING_PROJECT_KEY, preferredProjectId);
      }
      return preferredProjectId;
    } catch {
      // fall through — mock prod ids are not Backend UUIDs
    }
  }

  if (typeof window !== "undefined") {
    const cached = window.localStorage.getItem(CASTING_PROJECT_KEY);
    if (cached && looksLikeUuid(cached)) {
      try {
        await getProject(getToken, cached);
        return cached;
      } catch {
        window.localStorage.removeItem(CASTING_PROJECT_KEY);
      }
    }
  }

  const project = await createProject(getToken, { title: "Casting booth" });
  if (typeof window !== "undefined") {
    window.localStorage.setItem(CASTING_PROJECT_KEY, project.id);
  }
  return project.id;
}

function looksLikeUuid(value: string): boolean {
  return /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(
    value,
  );
}

/**
 * Prefer an existing character project, else the active production's Backend UUID
 * so cast locks onto the same project as screenplay / video-gen-prompt.
 */
export function preferredBackendProjectId(
  characterProjectId?: string | null,
): string | null {
  if (characterProjectId && looksLikeUuid(characterProjectId)) {
    return characterProjectId;
  }
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem("orpheus.mockProduction");
    if (!raw) return null;
    const p = JSON.parse(raw) as { backendProjectId?: string | null };
    if (p.backendProjectId && looksLikeUuid(p.backendProjectId)) {
      return p.backendProjectId;
    }
  } catch {
    /* ignore */
  }
  return null;
}

/** Fetch an authenticated asset and return an object URL for img tags. */
export async function fetchCharacterAssetObjectUrl(
  getToken: GetToken,
  filesApiUrl: string,
): Promise<string> {
  let path = filesApiUrl;
  if (filesApiUrl.startsWith("http")) {
    const url = new URL(filesApiUrl);
    // Databricks Files API is not served by Backend — callers should pass
    // /v1/character-jobs/.../assets/... or /v1/projects/.../media-assets/...
    path = url.pathname + url.search;
    if (path.includes("/api/2.0/fs/files")) {
      throw new Error(
        "Databricks Files API URLs cannot be loaded in the browser. Use Backend /v1 asset paths.",
      );
    }
  }
  const res = await backendFetch(path, {}, getToken);
  if (!res.ok) throw new Error("Failed to load character asset");
  const blob = await res.blob();
  return URL.createObjectURL(blob);
}

/** @deprecated Legacy GenAI story helper — prefer /v1/projects + sources */
export async function generateStory(
  prompt: string,
  getToken?: GetToken,
): Promise<{ story: string; id: string }> {
  const res = await backendFetch(
    "/api/stories/generate",
    {
      method: "POST",
      body: JSON.stringify({ prompt }),
    },
    getToken,
  );
  if (!res.ok) throw new Error("Failed to generate story");
  return res.json();
}

/** @deprecated Legacy list helper — prefer /v1/projects */
export async function listStories(
  getToken?: GetToken,
): Promise<{ stories: Story[] }> {
  const res = await backendFetch("/api/stories", {}, getToken);
  if (!res.ok) throw new Error("Failed to fetch stories");
  return res.json();
}

export interface Story {
  id: string;
  title: string;
  prompt: string;
  content: string;
  created_at: string;
}
