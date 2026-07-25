import type { AgentState, InspectorPayload } from "@/lib/mock/dashboard";
import type { MockProduction } from "@/lib/mock/session-production";
import type { OrpheusNodeData } from "@/components/dashboard/nodes/OrpheusWorkflowNode";

export type CueKind = "agent" | "user" | "idle";

export interface ActivityCueModel {
  kind: CueKind;
  label: string;
  detail: string;
  /** 0–100 progress of current beat */
  progress: number;
  focusNodeIds: string[];
}

const NODE_ORDER = [
  "story",
  "screenplay",
  "planning",
  "visual",
  "audio",
  "casting",
  "localization",
  "director",
  "correction",
  "assembly",
  "export",
] as const;

export type CanvasNodeId = (typeof NODE_ORDER)[number];

function agentState(
  production: MockProduction | null,
  id: string,
): AgentState {
  if (!production) return "idle";
  return production.agents.find((a) => a.id === id)?.state ?? "idle";
}

/** Map session production → per-node visual states */
export function nodeStatesFromProduction(
  production: MockProduction | null,
): Record<CanvasNodeId, AgentState> {
  if (!production) {
    return {
      story: "completed",
      screenplay: "completed",
      planning: "completed",
      visual: "running",
      audio: "running",
      casting: "waiting",
      localization: "idle",
      director: "reviewing",
      correction: "waiting",
      assembly: "idle",
      export: "idle",
    };
  }

  const stage = production.stage;
  const reviewScene = production.scenes.some((s) => s.status === "review");
  const regenerating = production.scenes.some(
    (s) => s.status === "regenerating",
  );

  const states: Record<CanvasNodeId, AgentState> = {
    story: stage === "ingest" ? "running" : "completed",
    screenplay:
      stage === "ingest"
        ? "waiting"
        : stage === "screenplay"
          ? "running"
          : "completed",
    planning:
      stage === "screenplay"
        ? "waiting"
        : stage === "planning" ||
            (stage === "generation" && production.tick <= 2)
          ? agentState(production, "casting") === "running"
            ? "running"
            : "completed"
          : production.tick >= 2
            ? "completed"
            : "idle",
    visual: agentState(production, "visual"),
    audio: agentState(production, "audio"),
    casting: agentState(production, "casting"),
    localization: agentState(production, "locale"),
    director: reviewScene
      ? "reviewing"
      : stage === "review"
        ? "reviewing"
        : regenerating
          ? "waiting"
          : stage === "complete"
            ? "completed"
            : "idle",
    correction: regenerating ? "running" : "idle",
    assembly: agentState(production, "assembly"),
    export:
      stage === "export" || stage === "complete"
        ? stage === "complete"
          ? "completed"
          : "waiting"
        : "idle",
  };

  // Stage-based overrides for early genome
  if (stage === "ingest") {
    states.story = "running";
  }
  if (stage === "screenplay") {
    states.story = "completed";
    states.screenplay = "running";
  }
  if (production.tick >= 1 && stage !== "ingest") {
    states.story = "completed";
  }
  if (production.tick >= 2) {
    states.screenplay = "completed";
    states.planning = "completed";
  }

  return states;
}

export function buildActivityCue(
  production: MockProduction | null,
): ActivityCueModel {
  if (!production) {
    return {
      kind: "idle",
      label: "Studio idle",
      detail: "Feed a story to wake the Director.",
      progress: 0,
      focusNodeIds: ["director"],
    };
  }

  const states = nodeStatesFromProduction(production);
  const runningIds = NODE_ORDER.filter(
    (id) => states[id] === "running" || states[id] === "reviewing",
  );

  const reviewScene = production.scenes.find((s) => s.status === "review");
  const regenerating = production.scenes.find(
    (s) => s.status === "regenerating",
  );
  const generating = production.scenes.find((s) => s.status === "generating");

  if (reviewScene) {
    return {
      kind: "user",
      label: "User action needed",
      detail: `Approve or regenerate ${reviewScene.title} — Director waiting.`,
      progress: Math.round(production.genomeProgress * 100),
      focusNodeIds: ["director", "visual", "audio"].filter((id) =>
        runningIds.includes(id as CanvasNodeId) || id === "director",
      ),
    };
  }

  if (regenerating) {
    return {
      kind: "agent",
      label: "Agent in progress",
      detail: `Regenerating visual strand · ${regenerating.title}`,
      progress: Math.min(
        95,
        Math.round(production.genomeProgress * 100) + 8,
      ),
      focusNodeIds: ["correction", "visual"],
    };
  }

  if (generating || production.stage === "generation") {
    const active = runningIds.length
      ? runningIds
      : (["visual", "audio"] as string[]);
    return {
      kind: "agent",
      label: "Agent in progress",
      detail: production.director.currentTask,
      progress: Math.round(production.genomeProgress * 100),
      focusNodeIds: active,
    };
  }

  if (production.stage === "export") {
    return {
      kind: "user",
      label: "User action needed",
      detail: "Assembly ready — choose an export format.",
      progress: Math.round(production.genomeProgress * 100),
      focusNodeIds: ["export", "assembly"],
    };
  }

  if (production.stage === "complete") {
    return {
      kind: "idle",
      label: "Production complete",
      detail: "Deliverable ready in Exports.",
      progress: 100,
      focusNodeIds: ["export"],
    };
  }

  if (runningIds.length) {
    return {
      kind: "agent",
      label: "Agent in progress",
      detail: production.director.currentTask,
      progress: Math.round(production.genomeProgress * 100),
      focusNodeIds: runningIds,
    };
  }

  return {
    kind: "agent",
    label: "Director thinking",
    detail: production.director.stream[0] ?? production.director.currentTask,
    progress: Math.round(production.genomeProgress * 100),
    focusNodeIds: ["director"],
  };
}

export function inspectorForNode(
  nodeId: string,
  production: MockProduction | null,
  fallback: InspectorPayload | null,
): InspectorPayload | null {
  if (!production) return fallback;

  const states = nodeStatesFromProduction(production);
  const state = states[nodeId as CanvasNodeId] ?? "idle";

  const labels: Record<string, string> = {
    story: "Story",
    screenplay: "Screenplay",
    planning: "Planning",
    visual: "Visual Agent",
    audio: "Audio Agent",
    casting: "Casting Agent",
    localization: "Localization",
    director: "AI Director",
    correction: "Correction",
    assembly: "Assembly",
    export: "Export",
  };

  if (nodeId === "director") {
    return {
      title: "AI Director",
      reasoning: production.director.reasoning,
      confidence: production.director.confidence,
      currentTask: production.director.currentTask,
      delegatedAgent: production.director.delegatedAgent,
      expectedOutcome: production.director.expectedOutcome,
      state: states.director,
    };
  }

  return {
    title: labels[nodeId] ?? nodeId,
    reasoning: production.director.reasoning,
    confidence: production.director.confidence,
    currentTask: production.director.currentTask,
    delegatedAgent:
      production.agents.find((a) => a.id === nodeId)?.name ??
      production.director.delegatedAgent,
    expectedOutcome: production.director.expectedOutcome,
    state,
  };
}

/** Genome layout sized to stay readable inside the production strip. */
export function baseNodeLayout(): {
  id: CanvasNodeId;
  position: { x: number; y: number };
  data: Omit<OrpheusNodeData, "state"> & { state: AgentState };
}[] {
  return [
    {
      id: "story",
      position: { x: 0, y: 110 },
      data: { label: "Story", kind: "story", state: "idle", subtitle: "Source" },
    },
    {
      id: "screenplay",
      position: { x: 190, y: 110 },
      data: {
        label: "Screenplay",
        kind: "screenplay",
        state: "idle",
        subtitle: "Architect",
      },
    },
    {
      id: "planning",
      position: { x: 380, y: 110 },
      data: {
        label: "Planning",
        kind: "planning",
        state: "idle",
        subtitle: "Casting",
      },
    },
    {
      id: "visual",
      position: { x: 600, y: 0 },
      data: { label: "Visual", kind: "agent", state: "idle", subtitle: "Agent" },
    },
    {
      id: "audio",
      position: { x: 600, y: 100 },
      data: { label: "Audio", kind: "agent", state: "idle", subtitle: "Agent" },
    },
    {
      id: "casting",
      position: { x: 600, y: 200 },
      data: {
        label: "Casting",
        kind: "agent",
        state: "idle",
        subtitle: "Agent",
      },
    },
    {
      id: "localization",
      position: { x: 600, y: 300 },
      data: {
        label: "Locale",
        kind: "agent",
        state: "idle",
        subtitle: "Agent",
      },
    },
    {
      id: "director",
      position: { x: 860, y: 110 },
      data: {
        label: "Director",
        kind: "director",
        state: "idle",
        subtitle: "Control",
      },
    },
    {
      id: "correction",
      position: { x: 1080, y: 30 },
      data: {
        label: "Correction",
        kind: "correction",
        state: "idle",
        subtitle: "Selective",
      },
    },
    {
      id: "assembly",
      position: { x: 1080, y: 200 },
      data: {
        label: "Assembly",
        kind: "assembly",
        state: "idle",
        subtitle: "Compile",
      },
    },
    {
      id: "export",
      position: { x: 1280, y: 110 },
      data: {
        label: "Export",
        kind: "export",
        state: "idle",
        subtitle: "Deliver",
      },
    },
  ];
}
