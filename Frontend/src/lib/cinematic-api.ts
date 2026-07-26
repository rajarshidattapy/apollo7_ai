const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const USER_ID =
  process.env.NEXT_PUBLIC_ORPHEUS_USER_ID ??
  "11111111-1111-4111-8111-111111111111";

export type ProductionStage =
  | "idea"
  | "brief_review"
  | "script_review"
  | "world_review"
  | "voice_review"
  | "storyboard_review"
  | "preview_generation"
  | "final_generation"
  | "edit_assembly"
  | "final_cut_review"
  | "completed"
  | "needs_attention";

export type ApprovalGate =
  | "brief"
  | "script"
  | "world"
  | "voice"
  | "storyboard"
  | "final_cut";

export interface ProductionArtifact {
  id: string;
  project_id: string;
  kind: string;
  entity_id: string;
  revision: number;
  state: "draft" | "candidate" | "approved" | "rejected" | "superseded" | "locked";
  payload: Record<string, unknown>;
  content_hash: string;
  parent_revision_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProductionTask {
  id: string;
  project_id: string;
  stage: ProductionStage;
  operation: string;
  status: string;
  provider: string | null;
  purpose: string | null;
  input_payload: Record<string, unknown>;
  output_payload: Record<string, unknown>;
  estimated_cost_usd: number;
  actual_cost_usd: number;
  error: string | null;
  created_at: string;
  updated_at: string;
}

export interface CinematicProject {
  id: string;
  title: string;
  status: string;
  stage: ProductionStage;
  pending_gate: ApprovalGate | null;
  next_action: string;
  progress: number;
  target_duration_seconds: number;
  aspect_ratio: string;
  output_resolution: string;
  autopilot_mode: string;
  budget_limit_usd: number | null;
  estimated_cost_usd: number;
  actual_cost_usd: number;
  artifacts: ProductionArtifact[];
  tasks: ProductionTask[];
  created_at: string;
  updated_at: string;
}

export interface CreateCinematicProject {
  title: string;
  story: string;
  genre: string;
  tone: string[];
  target_duration_seconds: number;
  narration_mode: "voice_over" | "light_dialogue" | "silent";
  autopilot_mode: "supervised" | "autopilot";
  budget_limit_usd?: number;
}

export interface ProviderCapability {
  provider_id: string;
  display_name: string;
  configured: boolean;
  input_modalities: string[];
  role: string;
  missing_resources: string[];
}

interface CommandResponse {
  project: CinematicProject;
  message: string;
}

export class CinematicApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "CinematicApiError";
    this.status = status;
  }
}

function headers(includeJson = true): HeadersInit {
  return {
    "X-User-Id": USER_ID,
    ...(includeJson ? { "Content-Type": "application/json" } : {}),
  };
}

async function parse<T>(response: Response): Promise<T> {
  if (response.ok) return response.json() as Promise<T>;
  let message = "Orpheus could not complete that production action.";
  try {
    const body = (await response.json()) as {
      error?: { message?: string };
      detail?: string;
    };
    message = body.error?.message ?? body.detail ?? message;
  } catch {
    // Keep the human-readable fallback for non-JSON gateway failures.
  }
  throw new CinematicApiError(message, response.status);
}

export async function listCinematicProjects(): Promise<CinematicProject[]> {
  const response = await fetch(`${API_BASE}/v1/cinematic/projects`, {
    headers: headers(false),
    cache: "no-store",
  });
  return parse<CinematicProject[]>(response);
}

export async function listCinematicProviders(): Promise<ProviderCapability[]> {
  const response = await fetch(`${API_BASE}/v1/cinematic/providers`, {
    headers: headers(false),
    cache: "no-store",
  });
  return parse<ProviderCapability[]>(response);
}

export async function getCinematicProject(
  projectId: string,
): Promise<CinematicProject> {
  const response = await fetch(
    `${API_BASE}/v1/cinematic/projects/${projectId}`,
    {
      headers: headers(false),
      cache: "no-store",
    },
  );
  return parse<CinematicProject>(response);
}

export async function syncCinematicProject(
  projectId: string,
): Promise<CinematicProject> {
  const response = await fetch(
    `${API_BASE}/v1/cinematic/projects/${projectId}/sync`,
    {
      method: "POST",
      headers: headers(false),
      cache: "no-store",
    },
  );
  return parse<CinematicProject>(response);
}

export async function createCinematicProject(
  input: CreateCinematicProject,
): Promise<CinematicProject> {
  const response = await fetch(`${API_BASE}/v1/cinematic/projects`, {
    method: "POST",
    headers: headers(),
    body: JSON.stringify(input),
  });
  return parse<CinematicProject>(response);
}

export async function decideProductionGate(
  projectId: string,
  gate: ApprovalGate,
  decision: "approved" | "rejected",
  notes?: string,
): Promise<CommandResponse> {
  const response = await fetch(
    `${API_BASE}/v1/cinematic/projects/${projectId}/gates/${gate}`,
    {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({ decision, notes: notes || undefined }),
    },
  );
  return parse<CommandResponse>(response);
}

export async function reviseProductionArtifact(
  projectId: string,
  artifactId: string,
  instruction: string,
): Promise<CommandResponse> {
  const response = await fetch(
    `${API_BASE}/v1/cinematic/projects/${projectId}/artifacts/${artifactId}/revisions`,
    {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({
        instruction,
        preserve: ["all approved production facts not named in the instruction"],
      }),
    },
  );
  return parse<CommandResponse>(response);
}

export async function reviseProviderSceneAsset(
  projectId: string,
  sceneId: string,
  assetId: string,
  instruction: string,
  expectedSceneVersion: number,
  expectedAssetVersion: number,
): Promise<CommandResponse> {
  const response = await fetch(
    `${API_BASE}/v1/cinematic/projects/${projectId}/provider-scenes/${sceneId}/assets/${assetId}/revisions`,
    {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({
        instruction,
        expected_scene_version: expectedSceneVersion,
        expected_asset_version: expectedAssetVersion,
      }),
    },
  );
  return parse<CommandResponse>(response);
}

export async function retryCinematicProduction(
  projectId: string,
  instruction?: string,
): Promise<CommandResponse> {
  const response = await fetch(
    `${API_BASE}/v1/cinematic/projects/${projectId}/retry`,
    {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({ instruction: instruction || undefined }),
    },
  );
  return parse<CommandResponse>(response);
}

export async function downloadCinematicMaster(
  projectId: string,
): Promise<Blob> {
  const response = await fetch(
    `${API_BASE}/v1/cinematic/projects/${projectId}/master`,
    { headers: headers(false), cache: "no-store" },
  );
  if (!response.ok) {
    await parse<never>(response);
  }
  return response.blob();
}

export async function downloadCinematicAsset(assetUrl: string): Promise<Blob> {
  if (!assetUrl.startsWith("/v1/cinematic/")) {
    throw new CinematicApiError("Production asset URL is invalid.", 400);
  }
  const response = await fetch(`${API_BASE}${assetUrl}`, {
    headers: headers(false),
    cache: "no-store",
  });
  if (!response.ok) {
    await parse<never>(response);
  }
  return response.blob();
}
