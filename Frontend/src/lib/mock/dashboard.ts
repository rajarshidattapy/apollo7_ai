export type AgentState =
  | "idle"
  | "running"
  | "waiting"
  | "reviewing"
  | "completed"
  | "failed";

export type WorkflowNodeKind =
  | "story"
  | "screenplay"
  | "planning"
  | "agent"
  | "director"
  | "critic"
  | "correction"
  | "assembly"
  | "export";

export interface InspectorPayload {
  title: string;
  reasoning: string;
  confidence: number;
  currentTask: string;
  delegatedAgent: string;
  expectedOutcome: string;
  state: AgentState;
}

export interface ProjectSummary {
  id: string;
  title: string;
  stage: string;
  duration: string;
  score: number;
  status: "active" | "review" | "export";
}

export interface ExportSummary {
  id: string;
  title: string;
  format: string;
  when: string;
}

export interface ThinkingLine {
  id: string;
  text: string;
}

export const thinkingStream: ThinkingLine[] = [
  { id: "t1", text: "Analysing screenplay structure…" },
  { id: "t2", text: "Checking emotional continuity across Scene 4–6…" },
  { id: "t3", text: "Delegating visual correction to Visual Agent…" },
  { id: "t4", text: "Evaluating pacing against Director score 91…" },
  { id: "t5", text: "Comparing dialogue take against Memory graph…" },
];

export const recentProjects: ProjectSummary[] = [
  {
    id: "p1",
    title: "Night Ferry",
    stage: "Director Review",
    duration: "12:40",
    score: 91,
    status: "review",
  },
  {
    id: "p2",
    title: "Ash Orchard",
    stage: "Visual Generation",
    duration: "08:12",
    score: 84,
    status: "active",
  },
  {
    id: "p3",
    title: "Red Signal",
    stage: "Assembly",
    duration: "01:45",
    score: 96,
    status: "export",
  },
];

export const recentExports: ExportSummary[] = [
  { id: "e1", title: "Night Ferry — Trailer", format: "16:9", when: "2h ago" },
  { id: "e2", title: "Ash Orchard — Reel", format: "9:16", when: "Yesterday" },
  { id: "e3", title: "Red Signal — Cut", format: "Movie", when: "3d ago" },
];

export const activeProduction = {
  title: "Night Ferry",
  scene: "Scene 06 — Bridge Crossing",
  agentsActive: 3,
  genomeProgress: 0.72,
};

export const nodeInspectors: Record<string, InspectorPayload> = {
  story: {
    title: "Story",
    reasoning:
      "Source narration holds a clear three-act spine. Tone leans noir; Director preserves rain-soaked restraint.",
    confidence: 94,
    currentTask: "Ingest and index story beats",
    delegatedAgent: "Story Architect",
    expectedOutcome: "Beat sheet ready for screenplay expansion",
    state: "completed",
  },
  screenplay: {
    title: "Screenplay",
    reasoning:
      "Scene boundaries align with emotional turns. Dialogue density is high in Act II — flagged for pacing review.",
    confidence: 91,
    currentTask: "Lock Scene 1–12 structure",
    delegatedAgent: "Story Architect",
    expectedOutcome: "Navigable screenplay with quality scores",
    state: "completed",
  },
  planning: {
    title: "Planning",
    reasoning:
      "Casting locked for Maya and Jonah. Continuity map requires wet-coat consistency from Scene 4 onward.",
    confidence: 88,
    currentTask: "Allocate visual / audio slots",
    delegatedAgent: "Casting Agent",
    expectedOutcome: "Production plan with asset calls",
    state: "completed",
  },
  visual: {
    title: "Visual Agent",
    reasoning:
      "Bridge plates read cold and correct. Lip framing on close-ups needs a tighter regenerate for Scene 6.",
    confidence: 82,
    currentTask: "Generate Scene 06 plates",
    delegatedAgent: "Visual Agent",
    expectedOutcome: "Approved visual pass for Scene 06",
    state: "running",
  },
  audio: {
    title: "Audio Agent",
    reasoning:
      "Rain bed sits under dialogue without masking consonants. Music cue at 06:12 is one beat early.",
    confidence: 86,
    currentTask: "Mix Scene 06 dialogue + underscore",
    delegatedAgent: "Audio Agent",
    expectedOutcome: "Synced audio stem for review",
    state: "running",
  },
  casting: {
    title: "Casting Agent",
    reasoning:
      "Maya consistency score 98. Jonah voice lock stable across languages pending Localization.",
    confidence: 98,
    currentTask: "Hold appearance + voice locks",
    delegatedAgent: "Casting Agent",
    expectedOutcome: "No character drift across scenes",
    state: "waiting",
  },
  localization: {
    title: "Localization",
    reasoning:
      "Primary English locked. Spanish track queued; cultural adaptation notes pending Director.",
    confidence: 76,
    currentTask: "Idle until Assembly window",
    delegatedAgent: "Localization Agent",
    expectedOutcome: "Subtitle + voice packs",
    state: "idle",
  },
  director: {
    title: "AI Director",
    reasoning:
      "Scene 06 emotional alignment is strong; visual lip sync is the only critical interrupt. Delegating selective regenerate.",
    confidence: 89,
    currentTask: "Review Scene 06 and route correction",
    delegatedAgent: "Visual Agent",
    expectedOutcome: "Approve Scene 06 or open correction loop",
    state: "reviewing",
  },
  critic: {
    title: "AI Critic",
    reasoning:
      "Quality harness finished. Identity, continuity, and dialogue checks landed — lip sync is the only fail that routes to Correction.",
    confidence: 92,
    currentTask: "Critic pass complete — handoff to Director",
    delegatedAgent: "AI Critic",
    expectedOutcome: "Gate closed; Correction opens only on failed strands",
    state: "completed",
  },
  correction: {
    title: "Correction",
    reasoning:
      "Only the Visual strand of Scene DNA will change. Narrative, dialogue, and music remain frozen.",
    confidence: 80,
    currentTask: "Await Visual Agent return",
    delegatedAgent: "Visual Agent",
    expectedOutcome: "Improved lip sync without full-scene regen",
    state: "waiting",
  },
  assembly: {
    title: "Assembly",
    reasoning:
      "Genome stages through Review are illuminated. Assembly waits on Scene 06 approval.",
    confidence: 70,
    currentTask: "Hold compile until approval",
    delegatedAgent: "Final Assembly",
    expectedOutcome: "Continuous cut for export config",
    state: "idle",
  },
  export: {
    title: "Export",
    reasoning:
      "Export presets ready (Movie / Trailer / Reel). No queue until Assembly completes.",
    confidence: 65,
    currentTask: "Standby",
    delegatedAgent: "Final Assembly",
    expectedOutcome: "Downloadable deliverable",
    state: "idle",
  },
};
