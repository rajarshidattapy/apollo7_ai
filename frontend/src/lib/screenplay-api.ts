/**
 * Backend screenplay + video-gen-prompt client (Postman "The Sunborn" flow).
 */

import { backendFetch, type GetToken } from "@/lib/api";

export interface ScreenplayScene {
  sequence_number: number;
  title: string;
  narrative_purpose: string;
  location?: string | null;
  emotional_arc?: string | null;
  dialogue?: Array<{ id: string; character_name: string; text: string }>;
  narration?: Array<{ id: string; text: string }>;
}

export interface ScreenplayPayload {
  version: number;
  title: string;
  scenes: ScreenplayScene[];
  generation_notes?: string | null;
}

export interface SceneVideoPrompt {
  scene_id: string;
  sequence_number: number;
  title: string;
  duration_seconds: number;
  start_seconds: number;
  end_seconds: number;
  start_frame: number;
  end_frame: number;
  location?: string | null;
  characters_present: string[];
  dialogue_excerpt?: string | null;
  narration_excerpt?: string | null;
  emotional_beat?: string | null;
  video_prompt: string;
  negative_prompt?: string;
  camera_angles?: Array<Record<string, unknown>>;
  start_frame_description: string;
  end_frame_description: string;
}

export interface CharacterVideoPrompt {
  character_id: string;
  name: string;
  role?: string | null;
  consistency_prompt: string;
  appearance: string;
}

export interface VideoGenPromptPackage {
  project_id: string;
  title: string;
  fps: number;
  total_duration_seconds: number;
  total_frames: number;
  scene_prompts: SceneVideoPrompt[];
  character_prompts: CharacterVideoPrompt[];
  screenplay: ScreenplayPayload | Record<string, unknown>;
  generation_notes?: string | null;
}

async function readError(res: Response, fallback: string): Promise<string> {
  const text = await res.text().catch(() => "");
  try {
    const json = JSON.parse(text) as {
      error?: { message?: string; code?: string };
      detail?: string;
    };
    if (json.error?.message) {
      return json.error.code
        ? `${json.error.code}: ${json.error.message}`
        : json.error.message;
    }
    if (typeof json.detail === "string") return json.detail;
  } catch {
    /* raw */
  }
  return text || fallback;
}

export async function addProjectSourceText(
  getToken: GetToken,
  projectId: string,
  text: string,
): Promise<unknown> {
  const res = await backendFetch(
    `/v1/projects/${projectId}/sources`,
    { method: "POST", body: JSON.stringify({ text }) },
    getToken,
  );
  if (!res.ok) throw new Error(await readError(res, "Failed to add source text"));
  return res.json();
}

export async function analyzeScreenplay(
  getToken: GetToken,
  projectId: string,
): Promise<unknown> {
  const res = await backendFetch(
    `/v1/projects/${projectId}/screenplay/analyze`,
    { method: "POST" },
    getToken,
  );
  if (!res.ok) throw new Error(await readError(res, "Screenplay analyze failed"));
  return res.json();
}

export async function generateScreenplay(
  getToken: GetToken,
  projectId: string,
): Promise<{ screenplay: ScreenplayPayload; warnings?: string[] }> {
  const res = await backendFetch(
    `/v1/projects/${projectId}/screenplay/generate`,
    { method: "POST" },
    getToken,
  );
  if (!res.ok) throw new Error(await readError(res, "Screenplay generate failed"));
  return res.json();
}

export async function approveScreenplay(
  getToken: GetToken,
  projectId: string,
): Promise<unknown> {
  const res = await backendFetch(
    `/v1/projects/${projectId}/screenplay/approve`,
    { method: "POST" },
    getToken,
  );
  if (!res.ok) throw new Error(await readError(res, "Screenplay approve failed"));
  return res.json();
}

export async function generateVideoGenPrompt(
  getToken: GetToken,
  projectId: string,
): Promise<VideoGenPromptPackage> {
  const res = await backendFetch(
    `/v1/projects/${projectId}/video-gen-prompt`,
    { method: "POST" },
    getToken,
  );
  if (!res.ok) {
    throw new Error(await readError(res, "Video gen prompt failed"));
  }
  return res.json();
}

export async function getVideoGenPrompt(
  getToken: GetToken,
  projectId: string,
): Promise<VideoGenPromptPackage> {
  const res = await backendFetch(
    `/v1/projects/${projectId}/video-gen-prompt`,
    {},
    getToken,
  );
  if (!res.ok) {
    throw new Error(await readError(res, "No cached video gen prompt"));
  }
  return res.json();
}
