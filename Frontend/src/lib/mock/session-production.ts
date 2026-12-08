import type { AgentState } from "@/lib/mock/dashboard";

export type ProductionStage =
  | "ingest"
  | "screenplay"
  | "planning"
  | "generation"
  | "review"
  | "assembly"
  | "export"
  | "complete";

export type SceneStatus =
  | "queued"
  | "generating"
  | "review"
  | "approved"
  | "regenerating";

export interface MockScene {
  id: string;
  number: number;
  title: string;
  script: string;
  status: SceneStatus;
  score: number;
  duration: string;
  /** Upstream video App scene_id when a real job is attached */
  videoSceneId?: string | null;
  /** Backend-relative asset path or object URL for the viewer */
  previewUrl?: string | null;
}

export interface MockAgent {
  id: string;
  name: string;
  state: AgentState;
}

export interface MockExport {
  id: string;
  title: string;
  format: "Movie" | "Trailer" | "Reel" | "Podcast";
  status: "queued" | "ready";
  createdAt: string;
}

export interface MockProduction {
  id: string;
  title: string;
  sourceStory: string;
  createdAt: string;
  stage: ProductionStage;
  genomeProgress: number;
  currentSceneId: string;
  scenes: MockScene[];
  agents: MockAgent[];
  director: {
    reasoning: string;
    confidence: number;
    currentTask: string;
    delegatedAgent: string;
    expectedOutcome: string;
    stream: string[];
  };
  exports: MockExport[];
  tick: number;
  /** Attached backend/Databricks video job */
  videoJobId?: string | null;
  /** Backend project UUID used for cast + video */
  backendProjectId?: string | null;
  /** Cached POST /video-gen-prompt package for create-job */
  videoGenPrompt?: Record<string, unknown> | null;
}

const STORAGE_KEY = "orpheus.mockProduction";
const SHELF_KEY = "orpheus.mockShelf";

export interface ProjectShelf {
  activeId: string | null;
  projects: MockProduction[];
}

function emit() {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new Event("orpheus:production"));
}

function readShelf(): ProjectShelf {
  if (typeof window === "undefined") return { activeId: null, projects: [] };
  try {
    const shelfRaw = sessionStorage.getItem(SHELF_KEY);
    if (shelfRaw) {
      return JSON.parse(shelfRaw) as ProjectShelf;
    }
    // Migrate legacy single production
    const legacy = sessionStorage.getItem(STORAGE_KEY);
    if (legacy) {
      const p = JSON.parse(legacy) as MockProduction;
      const shelf: ProjectShelf = { activeId: p.id, projects: [p] };
      sessionStorage.setItem(SHELF_KEY, JSON.stringify(shelf));
      return shelf;
    }
  } catch {
    /* ignore */
  }
  return { activeId: null, projects: [] };
}

function writeShelf(shelf: ProjectShelf) {
  if (typeof window === "undefined") return;
  sessionStorage.setItem(SHELF_KEY, JSON.stringify(shelf));
  const active = shelf.projects.find((p) => p.id === shelf.activeId) ?? null;
  if (active) {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(active));
  } else {
    sessionStorage.removeItem(STORAGE_KEY);
  }
  emit();
}

export function loadShelf(): ProjectShelf {
  return readShelf();
}

export function loadProduction(): MockProduction | null {
  const shelf = readShelf();
  if (!shelf.activeId) return null;
  return shelf.projects.find((p) => p.id === shelf.activeId) ?? null;
}

export function saveProduction(production: MockProduction): void {
  const shelf = readShelf();
  const idx = shelf.projects.findIndex((p) => p.id === production.id);
  const projects =
    idx >= 0
      ? shelf.projects.map((p) => (p.id === production.id ? production : p))
      : [production, ...shelf.projects];
  writeShelf({ activeId: production.id, projects });
}

export function setActiveProject(id: string | null): void {
  const shelf = readShelf();
  writeShelf({ ...shelf, activeId: id });
}

export function startProjectFromStory(story: string): MockProduction {
  const production = createProductionFromStory(story);
  const shelf = readShelf();
  writeShelf({
    activeId: production.id,
    projects: [production, ...shelf.projects],
  });
  return production;
}

export function clearProduction(): void {
  const shelf = readShelf();
  if (!shelf.activeId) {
    writeShelf({ activeId: null, projects: [] });
    return;
  }
  writeShelf({
    activeId: null,
    projects: shelf.projects.filter((p) => p.id !== shelf.activeId),
  });
}

export function clearAllProjects(): void {
  writeShelf({ activeId: null, projects: [] });
}

export function storySynopsis(production: MockProduction, max = 220): string {
  const text = production.sourceStory.replace(/\s+/g, " ").trim();
  if (text.length <= max) return text;
  return `${text.slice(0, max)}…`;
}

function titleFromStory(story: string): string {
  const line =
    story
      .split(/[\n.!?]/)
      .map((s) => s.trim())
      .find((s) => s.length > 3) ?? "Untitled Production";
  return line.length > 42 ? `${line.slice(0, 40)}…` : line;
}

function splitScenes(story: string): MockScene[] {
  const paragraphs = story
    .split(/\n\n+/)
    .map((c) => c.trim())
    .filter(Boolean);

  let parts: string[];
  if (paragraphs.length >= 3) {
    parts = paragraphs.slice(0, 5);
  } else {
    const sentences = story
      .split(/(?<=[.!?])\s+/)
      .map((s) => s.trim())
      .filter((s) => s.length > 0);
    if (sentences.length >= 3) {
      const n = Math.min(5, sentences.length);
      const size = Math.ceil(sentences.length / n);
      parts = Array.from({ length: n }, (_, i) =>
        sentences.slice(i * size, i * size + size).join(" "),
      ).filter(Boolean);
    } else {
      const third = Math.max(1, Math.ceil(story.length / 3));
      parts = [
        story.slice(0, third) || "Opening beat.",
        story.slice(third, third * 2) || "Rising action.",
        story.slice(third * 2) || "Resolution.",
      ];
    }
  }

  while (parts.length < 3) {
    parts.push(`Continuation of the story — beat ${parts.length + 1}.`);
  }

  return parts.slice(0, 5).map((script, i) => ({
    id: `scene-${i + 1}`,
    number: i + 1,
    title: `Scene ${String(i + 1).padStart(2, "0")}`,
    script: script.trim(),
    status: i === 0 ? ("generating" as const) : ("queued" as const),
    score: 0,
    duration: `0${i + 1}:${String(12 + i * 7).padStart(2, "0")}`,
  }));
}

/** Scene-scoped director briefing for the detail panel. */
export function briefingForScene(
  production: MockProduction,
  scene: MockScene,
): {
  task: string;
  reasoning: string;
  confidence: number;
  delegatedAgent: string;
  expectedOutcome: string;
} {
  const isLiveFocus = production.currentSceneId === scene.id;
  switch (scene.status) {
    case "review":
      return {
        task: `Review ${scene.title}`,
        reasoning: isLiveFocus
          ? production.director.reasoning
          : `${scene.title} is reviewable. Open the viewer, check narrative vs plates, then approve or regenerate a strand.`,
        confidence: isLiveFocus
          ? production.director.confidence
          : Math.max(70, scene.score || 78),
        delegatedAgent: "AI Director",
        expectedOutcome: "Approve or regenerate selective strand",
      };
    case "generating":
    case "regenerating":
      return {
        task:
          scene.status === "regenerating"
            ? `Regenerating ${scene.title}`
            : `Generating ${scene.title}`,
        reasoning: `${scene.title} is in the genome right now. Visual + Audio are writing picture and sound for this beat.`,
        confidence: production.director.confidence,
        delegatedAgent: production.director.delegatedAgent,
        expectedOutcome: `${scene.title} ready for Director review`,
      };
    case "approved":
      return {
        task: `${scene.title} locked`,
        reasoning: `${scene.title} is approved and frozen in the cut. Score ${scene.score}. Downstream assembly will use this DNA strand.`,
        confidence: Math.max(production.director.confidence, 90),
        delegatedAgent: "Final Assembly",
        expectedOutcome: "Included in continuous cut",
      };
    case "queued":
    default:
      return {
        task: `${scene.title} queued`,
        reasoning: `${scene.title} is waiting behind earlier beats. Script is locked; generation has not opened this window yet.`,
        confidence: 55,
        delegatedAgent: "Planning",
        expectedOutcome: "Enter generation when prior scenes clear",
      };
  }
}

export function createProductionFromStory(story: string): MockProduction {
  const scenes = splitScenes(story.trim());
  return {
    id: `prod-${Date.now()}`,
    title: titleFromStory(story),
    sourceStory: story.trim(),
    createdAt: new Date().toISOString(),
    stage: "ingest",
    genomeProgress: 0.08,
    currentSceneId: scenes[0].id,
    scenes,
    agents: [
      { id: "story", name: "Story Architect", state: "running" },
      { id: "casting", name: "Casting Agent", state: "idle" },
      { id: "visual", name: "Visual Agent", state: "idle" },
      { id: "audio", name: "Audio Agent", state: "idle" },
      { id: "locale", name: "Localization Agent", state: "idle" },
      { id: "assembly", name: "Final Assembly", state: "idle" },
    ],
    director: {
      reasoning:
        "Source material received. Opening the neural cortex and extracting narrative spine.",
      confidence: 72,
      currentTask: "Ingest story and draft screenplay beats",
      delegatedAgent: "Story Architect",
      expectedOutcome: "Scene map ready for generation",
      stream: [
        "Ingesting story into Memory…",
        "Extracting characters and emotional turns…",
        "Drafting screenplay boundaries…",
      ],
    },
    exports: [],
    tick: 0,
  };
}

function setAgent(
  production: MockProduction,
  id: string,
  state: AgentState,
): MockProduction {
  return {
    ...production,
    agents: production.agents.map((a) =>
      a.id === id ? { ...a, state } : a,
    ),
  };
}

/** Advance mock pipeline one tick (call on interval or button). */
export function advanceProduction(prev: MockProduction): MockProduction {
  const tick = prev.tick + 1;
  let p: MockProduction = { ...prev, tick };

  if (tick === 1) {
    p = {
      ...setAgent(p, "story", "completed"),
      stage: "screenplay",
      genomeProgress: 0.22,
      director: {
        ...p.director,
        reasoning:
          "Screenplay beats locked from source. Emotional turns mapped to scenes.",
        confidence: 88,
        currentTask: "Hand off to planning and casting",
        delegatedAgent: "Casting Agent",
        expectedOutcome: "Cast locks + generation slots",
        stream: [
          "Screenplay structure complete.",
          "Assigning casting locks…",
          "Opening generation windows…",
        ],
      },
    };
    p = setAgent(p, "casting", "running");
  } else if (tick === 2) {
    p = {
      ...setAgent(p, "casting", "completed"),
      stage: "generation",
      genomeProgress: 0.4,
      scenes: p.scenes.map((s, i) =>
        i === 0 ? { ...s, status: "generating" } : s,
      ),
      director: {
        ...p.director,
        reasoning:
          "Cast consistency secure. Delegating Visual and Audio for Scene 01.",
        confidence: 84,
        currentTask: "Generate Scene 01 audio + visual",
        delegatedAgent: "Visual Agent",
        expectedOutcome: "Scene 01 ready for Director review",
        stream: [
          "Visual Agent generating Scene 01…",
          "Audio Agent mixing dialogue bed…",
          "Checking lip sync draft…",
        ],
      },
    };
    p = setAgent(p, "visual", "running");
    p = setAgent(p, "audio", "running");
  } else if (tick === 3) {
    p = {
      ...setAgent(setAgent(p, "visual", "completed"), "audio", "completed"),
      stage: "review",
      genomeProgress: 0.58,
      scenes: p.scenes.map((s, i) =>
        i === 0
          ? { ...s, status: "review", score: 78 + Math.floor(Math.random() * 8) }
          : s,
      ),
      director: {
        ...p.director,
        reasoning:
          "Scene 01 is reviewable. Narrative holds; visual pass may need a selective strand.",
        confidence: 81,
        currentTask: "Review Scene 01",
        delegatedAgent: "AI Director",
        expectedOutcome: "Approve or regenerate Visual strand",
        stream: [
          "Evaluating narrative accuracy…",
          "Scoring visual quality…",
          "Awaiting your decision on Scene 01…",
        ],
      },
    };
    p = setAgent(p, "story", "idle");
  } else if (p.stage === "assembly") {
    p = {
      ...setAgent(p, "assembly", "completed"),
      stage: "export",
      genomeProgress: 0.92,
      director: {
        ...p.director,
        reasoning: "Continuous cut assembled. Export presets are ready.",
        confidence: 94,
        currentTask: "Await export configuration",
        delegatedAgent: "Final Assembly",
        expectedOutcome: "Queued deliverable",
        stream: [
          "Assembly complete.",
          "Export pipeline standing by…",
          "Choose Movie, Trailer, Reel, or Podcast.",
        ],
      },
    };
  }

  return p;
}

export function approveScene(
  prev: MockProduction,
  sceneId: string,
): MockProduction {
  const scenes = prev.scenes.map((s) =>
    s.id === sceneId
      ? {
          ...s,
          status: "approved" as const,
          score: Math.max(s.score, 88),
        }
      : s,
  );
  const idx = scenes.findIndex((s) => s.id === sceneId);
  const next = scenes[idx + 1];

  if (next) {
    const updated = scenes.map((s) =>
      s.id === next.id ? { ...s, status: "generating" as const } : s,
    );
    let p: MockProduction = {
      ...prev,
      scenes: updated,
      currentSceneId: next.id,
      stage: "generation",
      genomeProgress: Math.min(0.85, 0.5 + ((idx + 1) / scenes.length) * 0.35),
      director: {
        ...prev.director,
        reasoning: `Scene ${idx + 1} approved. Moving generation focus to ${next.title}.`,
        confidence: 86,
        currentTask: `Generate ${next.title}`,
        delegatedAgent: "Visual Agent",
        expectedOutcome: `${next.title} ready for review`,
        stream: [
          `${scenes[idx].title} approved.`,
          `Delegating ${next.title} to Visual + Audio…`,
          "Continuing production genome…",
        ],
      },
      tick: prev.tick + 1,
    };
    p = setAgent(p, "visual", "running");
    p = setAgent(p, "audio", "running");

    // Auto-complete next scene into review shortly via caller tick — mark review state on next advance
    return p;
  }

  // All approved → assembly
  let p: MockProduction = {
    ...prev,
    scenes,
    stage: "assembly",
    genomeProgress: 0.88,
    director: {
      ...prev.director,
      reasoning: "All scenes approved. Final Assembly is compiling the cut.",
      confidence: 93,
      currentTask: "Assemble continuous cut",
      delegatedAgent: "Final Assembly",
      expectedOutcome: "Export-ready master",
      stream: [
        "All scenes illuminated.",
        "Final Assembly compiling…",
        "Preparing export stage…",
      ],
    },
    tick: prev.tick + 1,
  };
  p = setAgent(p, "visual", "completed");
  p = setAgent(p, "audio", "completed");
  p = setAgent(p, "assembly", "running");
  return p;
}

/** After approve kicked off generating next scene, flip it to review. */
export function completeActiveGeneration(prev: MockProduction): MockProduction {
  const active = prev.scenes.find((s) => s.status === "generating");
  if (!active) {
    if (prev.stage === "assembly" && prev.tick > 0) {
      return advanceProduction(prev);
    }
    return prev;
  }

  let p: MockProduction = {
    ...prev,
    stage: "review",
    scenes: prev.scenes.map((s) =>
      s.id === active.id
        ? {
            ...s,
            status: "review",
            score: 76 + Math.floor(Math.random() * 12),
          }
        : s,
    ),
    currentSceneId: active.id,
    genomeProgress: Math.min(0.9, prev.genomeProgress + 0.06),
    director: {
      ...prev.director,
      reasoning: `${active.title} is ready for Director review.`,
      confidence: 80 + Math.floor(Math.random() * 10),
      currentTask: `Review ${active.title}`,
      delegatedAgent: "AI Director",
      expectedOutcome: "Approve or regenerate selective strand",
      stream: [
        `${active.title} plates returned.`,
        "Scoring narrative and visual quality…",
        "Awaiting your decision…",
      ],
    },
  };
  p = setAgent(p, "visual", "completed");
  p = setAgent(p, "audio", "completed");
  return p;
}

export function regenerateScene(
  prev: MockProduction,
  sceneId: string,
  strand: "visual" | "audio" | "dialogue" | "entire" = "visual",
): MockProduction {
  let p: MockProduction = {
    ...prev,
    stage: "generation",
    scenes: prev.scenes.map((s) =>
      s.id === sceneId
        ? { ...s, status: "regenerating", score: Math.max(0, s.score - 4) }
        : s,
    ),
    currentSceneId: sceneId,
    director: {
      ...prev.director,
      reasoning: `Selective regenerate on ${strand} strand only. Other Scene DNA strands stay frozen.`,
      confidence: 77,
      currentTask: `Regenerate ${strand} for scene`,
      delegatedAgent: strand === "audio" ? "Audio Agent" : "Visual Agent",
      expectedOutcome: "Improved score without full-scene rebuild",
      stream: [
        `Director requested ${strand} correction…`,
        "Rewriting affected strand…",
        "Re-scoring after regen…",
      ],
    },
    tick: prev.tick + 1,
  };
  if (strand === "audio") {
    p = setAgent(p, "audio", "running");
  } else {
    p = setAgent(p, "visual", "running");
  }
  return p;
}

export function finishRegeneration(prev: MockProduction): MockProduction {
  const regen = prev.scenes.find((s) => s.status === "regenerating");
  if (!regen) return prev;

  let p: MockProduction = {
    ...prev,
    stage: "review",
    scenes: prev.scenes.map((s) =>
      s.id === regen.id
        ? {
            ...s,
            status: "review",
            score: Math.min(98, s.score + 8 + Math.floor(Math.random() * 6)),
          }
        : s,
    ),
    director: {
      ...prev.director,
      reasoning: `${regen.title} returned with an improved strand. Ready for re-review.`,
      confidence: 89,
      currentTask: `Re-review ${regen.title}`,
      delegatedAgent: "AI Director",
      expectedOutcome: "Approve improved scene",
      stream: [
        "Regeneration complete.",
        "Confidence rings updated…",
        "Awaiting approval…",
      ],
    },
  };
  p = setAgent(p, "visual", "completed");
  p = setAgent(p, "audio", "completed");
  return p;
}

export function queueExport(
  prev: MockProduction,
  format: MockExport["format"] = "Movie",
): MockProduction {
  const item: MockExport = {
    id: `exp-${Date.now()}`,
    title: `${prev.title} — ${format}`,
    format,
    status: "ready",
    createdAt: new Date().toISOString(),
  };
  return {
    ...prev,
    stage: "complete",
    genomeProgress: 1,
    exports: [item, ...prev.exports],
    director: {
      ...prev.director,
      reasoning: `${format} export packaged. Download from Exports when ready.`,
      confidence: 97,
      currentTask: "Export complete",
      delegatedAgent: "Final Assembly",
      expectedOutcome: "Deliverable available",
      stream: [
        `${format} export queued…`,
        "Packaging stems and picture…",
        "Export ready.",
      ],
    },
  };
}

export function genomeLabel(stage: ProductionStage): string {
  const map: Record<ProductionStage, string> = {
    ingest: "Story ingest",
    screenplay: "Screenplay",
    planning: "Planning",
    generation: "Generation",
    review: "Director Review",
    assembly: "Assembly",
    export: "Export",
    complete: "Complete",
  };
  return map[stage];
}

export function agentsActive(production: MockProduction): number {
  return production.agents.filter(
    (a) => a.state === "running" || a.state === "reviewing",
  ).length;
}
