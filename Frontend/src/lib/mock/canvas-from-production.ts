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
  "critic",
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
      critic: "completed",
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
    // Critic gate finishes before Director review / Correction — “AI Critic done”
    critic:
      regenerating || reviewScene || stage === "review"
        ? "completed"
        : stage === "complete" ||
            stage === "assembly" ||
            stage === "export"
          ? "completed"
          : stage === "generation"
            ? "waiting"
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
      detail: `Approve or regenerate ${reviewScene.title} — Critic done, Director waiting.`,
      progress: Math.round(production.genomeProgress * 100),
      focusNodeIds: ["director", "critic", "visual", "audio"].filter((id) =>
        runningIds.includes(id as CanvasNodeId) ||
        id === "director" ||
        id === "critic",
      ),
    };
  }

  if (regenerating) {
    return {
      kind: "agent",
      label: "Agent in progress",
      detail: `Critic closed · regenerating visual strand · ${regenerating.title}`,
      progress: Math.min(
        95,
        Math.round(production.genomeProgress * 100) + 8,
      ),
      focusNodeIds: ["critic", "correction", "visual"],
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
    critic: "AI Critic",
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

  if (nodeId === "critic") {
    const done = states.critic === "completed";
    return {
      title: "AI Critic",
      reasoning: done
        ? "Quality harness finished against shot plan and character locks. Failures route to Correction; passes hand back to the Director."
        : "Waiting for rendered scene plates so the critic gate can score identity, continuity, and dialogue.",
      confidence: done ? Math.max(production.director.confidence, 90) : 70,
      currentTask: done
        ? "Critic pass complete"
        : "Standby for critic evaluation",
      delegatedAgent: "AI Critic",
      expectedOutcome: done
        ? "Gate closed — Director review or selective Correction"
        : "Critic scores ready for Director",
      state: states.critic,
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
      position: { x: 0, y: 130 },
      data: { label: "Story", kind: "story", state: "idle", subtitle: "Source" },
    },
    {
      id: "screenplay",
      position: { x: 230, y: 130 },
      data: {
        label: "Screenplay",
        kind: "screenplay",
        state: "idle",
        subtitle: "Architect",
      },
    },
    {
      id: "planning",
      position: { x: 460, y: 130 },
      data: {
        label: "Planning",
        kind: "planning",
        state: "idle",
        subtitle: "Casting",
      },
    },
    {
      id: "visual",
      position: { x: 720, y: 0 },
      data: { label: "Visual", kind: "agent", state: "idle", subtitle: "Agent" },
    },
    {
      id: "audio",
      position: { x: 720, y: 120 },
      data: { label: "Audio", kind: "agent", state: "idle", subtitle: "Agent" },
    },
    {
      id: "casting",
      position: { x: 720, y: 240 },
      data: {
        label: "Casting",
        kind: "agent",
        state: "idle",
        subtitle: "Agent",
      },
    },
    {
      id: "localization",
      position: { x: 720, y: 360 },
      data: {
        label: "Locale",
        kind: "agent",
        state: "idle",
        subtitle: "Agent",
      },
    },
    {
      id: "director",
      position: { x: 1000, y: 130 },
      data: {
        label: "Director",
        kind: "director",
        state: "idle",
        subtitle: "Control",
      },
    },
    {
      id: "critic",
      position: { x: 1230, y: 130 },
      data: {
        label: "AI Critic",
        kind: "critic",
        state: "idle",
        subtitle: "Gate done",
      },
    },
    {
      id: "correction",
      position: { x: 1460, y: 20 },
      data: {
        label: "Correction",
        kind: "correction",
        state: "idle",
        subtitle: "Selective",
      },
    },
    {
      id: "assembly",
      position: { x: 1460, y: 250 },
      data: {
        label: "Assembly",
        kind: "assembly",
        state: "idle",
        subtitle: "Compile",
      },
    },
    {
      id: "export",
      position: { x: 1690, y: 130 },
      data: {
        label: "Export",
        kind: "export",
        state: "idle",
        subtitle: "Deliver",
      },
    },
  ];
}
