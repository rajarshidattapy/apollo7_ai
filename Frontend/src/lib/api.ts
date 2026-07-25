const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const GENAI_BASE = process.env.NEXT_PUBLIC_GENAI_URL ?? "http://localhost:8001";

export type GetToken = () => Promise<string | null>;

async function backendFetch(
  path: string,
  init: RequestInit = {},
  getToken?: GetToken,
): Promise<Response> {
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body) {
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

export async function createProject(
  getToken: GetToken,
  body: {
    title: string;
    source_language?: string;
    target_languages?: string[];
    genre?: string;
    target_audience?: string;
    target_duration_seconds?: number;
    output_formats?: string[];
  },
): Promise<{ id: string; owner_id: string; title: string; status: string }> {
  const res = await backendFetch(
    "/v1/projects",
    { method: "POST", body: JSON.stringify(body) },
    getToken,
  );
  if (!res.ok) throw new Error("Failed to create project");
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
