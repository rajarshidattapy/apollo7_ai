const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const GENAI_BASE = process.env.NEXT_PUBLIC_GENAI_URL ?? "http://localhost:8001";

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

export async function generateStory(prompt: string): Promise<{ story: string; id: string }> {
  const res = await fetch(`${API_BASE}/api/stories/generate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ prompt }),
  });
  if (!res.ok) throw new Error("Failed to generate story");
  return res.json();
}

export async function listStories(): Promise<{ stories: Story[] }> {
  const res = await fetch(`${API_BASE}/api/stories`, { cache: "no-store" });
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
