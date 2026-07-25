# OrpheusAI Graphic Style Guide

| | |
|---|---|
| **Version** | 1.0 |
| **Product** | OrpheusAI Frontend |
| **Audience** | Design, product, engineering |
| **Related** | [PRD](./prd.md) |

---

## Table of Contents

1. [Design Philosophy](#design-philosophy)
2. [Graphic Language Principles](#graphic-language-principles)
3. [Visual System Catalogue](#visual-system-catalogue)
4. [1. Neural Brain Visualisation](#1-neural-brain-visualisation)
5. [2. Agent Constellation](#2-agent-constellation)
6. [3. Memory Graph](#3-memory-graph)
7. [4. Story Flow](#4-story-flow)
8. [5. Director Thinking Stream](#5-director-thinking-stream)
9. [6. Synaptic Activity](#6-synaptic-activity)
10. [7. Scene DNA](#7-scene-dna)
11. [8. Production Genome](#8-production-genome)
12. [9. Confidence Rings](#9-confidence-rings)
13. [10. Cinematic Timeline](#10-cinematic-timeline)
14. [11. Agent Pulse](#11-agent-pulse)
15. [12. Story Universe](#12-story-universe)
16. [13. Knowledge Threads](#13-knowledge-threads)
17. [14. Director Lens](#14-director-lens)
18. [15. Scene Heatmap](#15-scene-heatmap)
19. [16. Living Production Graph](#16-living-production-graph)
20. [17. Creative Energy](#17-creative-energy)
21. [Composition Rules](#composition-rules)
22. [Do / Don't](#do--dont)

---

## Design Philosophy

OrpheusAI should feel like **observing an intelligent production studio at work** — not using a traditional software application.

Graphics should communicate:

| Signal | Meaning |
|--------|---------|
| Intelligence | The system understands story, craft, and intent |
| Autonomy | Agents act without constant user prompting |
| Collaboration | Specialists coordinate under the Director |
| Creativity | Production is generative and cinematic |
| Continuous thinking | Work is always progressing or deliberating |
| Cinematic production | Visual language echoes film, not dashboards |

**Avoid decorative illustrations.** Every visual element should communicate system activity.

```mermaid
flowchart LR
  subgraph Feel["Desired feel"]
    Studio[Intelligent production studio]
  end

  subgraph Avoid["Avoid"]
    App[Generic SaaS UI chrome]
    Deco[Decorative illustration]
  end

  Studio --> Activity[Every graphic = system activity]
  App -.->|do not| Activity
  Deco -.->|do not| Activity
```

---

## Graphic Language Principles

Every visual should answer at least one of these questions:

| Question | Example visual |
|----------|----------------|
| What is the AI thinking? | Director Thinking Stream |
| Which agent is working? | Agent Pulse / Constellation |
| How confident is the Director? | Confidence Rings |
| Where is information flowing? | Synaptic Activity / Neural Brain |
| What changed? | Scene DNA strand highlight |
| Why was it changed? | Director reasoning + Knowledge Threads |
| What happens next? | Production Genome / Story Flow |

If a graphic answers none of these, remove or redesign it.

---

## Visual System Catalogue

| # | System | Primary job | Typical surfaces |
|---|--------|-------------|------------------|
| 1 | Neural Brain | Collective intelligence | Director Panel, Dashboard, Loading, Overview |
| 2 | Agent Constellation | Collaboration map | Production Workspace, AI Brain |
| 3 | Memory Graph | Long-term story understanding | Character Detail, Story Review, Reasoning |
| 4 | Story Flow | Narrative progression | Story Navigator, Overview |
| 5 | Director Thinking Stream | Replace loading | Loading, Review, Generation |
| 6 | Synaptic Activity | Agent communication | Brain, Constellation edges |
| 7 | Scene DNA | Scene composition strands | Scene Review, Regeneration |
| 8 | Production Genome | Pipeline stages | Progress, Dashboard |
| 9 | Confidence Rings | Decision confidence | Review, Director Panel |
| 10 | Cinematic Timeline | Scene scrubbing | Timeline module |
| 11 | Agent Pulse | Active computation | Agent nodes |
| 12 | Story Universe | Project overview | Dashboard, Projects |
| 13 | Knowledge Threads | Relationships | Memory, Reasoning |
| 14 | Director Lens | Focus of evaluation | Scene Viewer during review |
| 15 | Scene Heatmap | Quality signal | Scene cards, Timeline |
| 16 | Living Production Graph | System health | Dashboard, Overview |
| 17 | Creative Energy | Intensity / calm | Global ambient state |

---

## 1. Neural Brain Visualisation

**Purpose:** Represent the collective intelligence of OrpheusAI.

**Used in:** Director Panel · Dashboard · Loading screens · Production Overview

**Description**

An animated neural network of interconnected nodes. The **Director** is the central node; specialised agents form surrounding cognitive regions. Animated particles travel through the network to show information flow.

Never use a realistic human brain. Use an **abstract digital neural cortex**.

```mermaid
flowchart TD
  D((Director))

  D --- SA[Story Architect]
  D --- CA[Casting]
  D --- AA[Audio]
  D --- VA[Visual]
  D --- LA[Localization]
  D --- Mem[(Memory)]
  D --- FA[Assembly]

  SA -.->|particles| D
  VA -.->|particles| D
  AA -.->|particles| D
```

### States

| State | Visual behaviour |
|-------|------------------|
| Idle | Dim nodes, slow particle drift |
| Processing | Bright core, dense particle flow |
| Delegating | Pulses radiate from Director to agents |
| Reviewing | Soft circular pulse around Director |
| Approved | Stable glow, calm particle rate |
| Failed | Red fracture / interrupted edges |

```mermaid
stateDiagram-v2
  [*] --> Idle
  Idle --> Processing: work begins
  Processing --> Delegating: assign agents
  Delegating --> Processing: agents return
  Processing --> Reviewing: output ready
  Reviewing --> Approved: pass
  Reviewing --> Processing: regenerate
  Processing --> Failed: error
  Failed --> Processing: retry
  Approved --> Idle: await next task
```

### Interactions

| Action | Result |
|--------|--------|
| Hover | Shows current reasoning snippet |
| Click | Expands into detailed agent execution |

---

## 2. Agent Constellation

**Purpose:** Visualise AI collaboration.

**Description**

Each AI agent is an independent glowing node. The network reshapes as production progresses. Connections **pulse** whenever agents communicate.

**Nodes**

| Agent | Role signal |
|-------|-------------|
| Director | Central supervisor |
| Story Architect | Structure / screenplay |
| Visual | Image / video generation |
| Audio | Dialogue, narration, music |
| Localization | Multilingual adaptation |
| Memory | Shared knowledge store |
| Assembly | Final compile |

```mermaid
flowchart TD
  Dir((Director))

  Dir --- Story[Story Architect]
  Dir --- Visual[Visual]
  Dir --- Audio[Audio]
  Dir --- Loc[Localization]
  Dir --- Mem[(Memory)]
  Dir --- Asm[Assembly]

  Story <-.-> Visual
  Visual <-.-> Audio
  Audio <-.-> Loc
  Mem <-.-> Story
  Mem <-.-> Asm
```

**Behaviour**

- Topology updates as stages change
- Edge pulses = active communication
- Inactive agents recede; active agents advance visually

---

## 3. Memory Graph

**Purpose:** Represent long-term story understanding.

**Description**

A graph connecting characters, scenes, objects, locations, relationships, and events. Memories are **interconnected knowledge**, not folders.

**Used in:** Character Detail · Story Review · Director Reasoning

```mermaid
flowchart LR
  Char[Character] --- Scene[Scene]
  Char --- Rel[Relationship]
  Scene --- Loc[Location]
  Scene --- Obj[Object]
  Scene --- Ev[Event]
  Rel --- Ev
  Obj --- Loc
```

**Rules**

- Prefer graph edges over hierarchical trees
- Highlight related nodes on hover
- New memories appear as nodes that attach, not as list items

---

## 4. Story Flow

**Purpose:** Visualise narrative progression.

**Description**

Scenes appear as connected chapters flowing left → right. Each node is a cinematic scene.

**Hover reveals**

| Field | Example |
|-------|---------|
| Characters | Maya, Jonah |
| Emotion | Tension / resolve |
| Duration | `00:42` |
| Director Score | `91` |

Failed scenes **visually interrupt** the flow until corrected.

```mermaid
flowchart LR
  S1[Scene 1] --> S2[Scene 2] --> S3[Scene 3]
  S3 -.->|failed / broken edge| S4[Scene 4]
  S4 --> S5[Scene 5]

  style S4 stroke:#c44,stroke-width:3px
```

---

## 5. Director Thinking Stream

**Purpose:** Replace traditional loading indicators.

**Description**

A continuously updating stream of reasoning. Users observe the Director **thinking**, not a spinner.

**Example lines**

```text
Analysing screenplay...
Extracting characters...
Checking emotional continuity...
Comparing dialogue...
Evaluating pacing...
Delegating visual correction...
```

```mermaid
sequenceDiagram
  participant U as User
  participant D as Director Stream
  participant A as Agents

  U->>D: Awaits progress
  D-->>U: Analysing screenplay...
  D->>A: Delegate task
  D-->>U: Checking emotional continuity...
  A-->>D: Result
  D-->>U: Evaluating pacing...
```

**Rules**

- Never show only a generic “Loading…”
- Prefer short, present-tense reasoning lines
- Stream should feel live and chronological

---

## 6. Synaptic Activity

**Purpose:** Represent communication between agents.

**Description**

Small animated particles move along neural connections. Speed and pattern reflect workload.

| Condition | Particle behaviour |
|-----------|--------------------|
| High activity | Fast pulses |
| Idle | Slow pulses |
| Review | Circular pulse |

```mermaid
flowchart LR
  A[Agent A] -->|fast particles| B[Agent B]
  B -->|slow particles| C[Agent C]
  D((Director)) -.->|circular pulse| D
```

---

## 7. Scene DNA

**Purpose:** Represent scene composition as creative strands.

**Strands**

| Strand | Content |
|--------|---------|
| Narrative | Story beats |
| Dialogue | Spoken lines |
| Emotion | Tone / performance |
| Music | Score / underscore |
| Visual | Picture / image |
| Lighting | Look / exposure |
| Camera | Framing / motion |
| Voice | Vocal performance |

When the Director regenerates **one** component, only that strand changes.

```mermaid
flowchart TB
  Scene[Scene]

  Scene --- N[Narrative]
  Scene --- D[Dialogue]
  Scene --- E[Emotion]
  Scene --- M[Music]
  Scene --- V[Visual]
  Scene --- L[Lighting]
  Scene --- C[Camera]
  Scene --- Vo[Voice]

  style V stroke:#e6a700,stroke-width:3px
```

*Example: Visual strand regenerating while others stay stable.*

---

## 8. Production Genome

**Purpose:** Represent the complete production pipeline.

A horizontal (or vertical) chain of connected modules. **Completed stages stay permanently illuminated.**

```mermaid
flowchart LR
  Story[Story] --> Screenplay[Screenplay]
  Screenplay --> Planning[Planning]
  Planning --> Generation[Generation]
  Generation --> Review[Review]
  Review --> Correction[Correction]
  Correction --> Assembly[Assembly]
  Assembly --> Export[Export]
```

| Stage | Meaning |
|-------|---------|
| Story | Source material ingested |
| Screenplay | Structured scenes |
| Planning | Casting, pacing, assets |
| Generation | Audio / visual production |
| Review | Director evaluation |
| Correction | Selective regeneration |
| Assembly | Final compile |
| Export | Deliverable output |

---

## 9. Confidence Rings

**Purpose:** Visualise AI confidence as a living metric — not a progress bar.

**Examples**

| Metric | Confidence |
|--------|------------|
| Story Understanding | 94% |
| Character Consistency | 98% |
| Visual Quality | 89% |
| Emotion | 91% |

```mermaid
flowchart LR
  subgraph Rings["Confidence Rings"]
    R1["Story 94%"]
    R2["Consistency 98%"]
    R3["Visual 89%"]
    R4["Emotion 91%"]
  end
```

**Rules**

- Use circular rings, not linear bars, for Director confidence
- Rings can breathe / pulse gently with updates
- Low confidence should feel visibly incomplete, not “error red” by default (reserve red for critical heatmap / failure)

---

## 10. Cinematic Timeline

**Purpose:** Represent production progress like editing a film.

Instead of rectangular task cards, each scene appears as a **film strip**.

**Each frame shows**

- Thumbnail
- Status
- Duration
- Director Score

Users scrub through the story like editing a movie.

```mermaid
flowchart LR
  F1[▌ Scene 1 ▐] --- F2[▌ Scene 2 ▐] --- F3[▌ Scene 3 ▐] --- F4[▌ Scene 4 ▐]
```

**Rules**

- Film-strip metaphor over generic cards
- Scrubbing is first-class interaction
- Status and score remain readable at small sizes

---

## 11. Agent Pulse

**Purpose:** Represent active computation.

| Condition | Pulse |
|-----------|-------|
| Active agent | Soft expanding pulse |
| Director | Larger pulse than all others |
| Completed | Gradually fades to idle |

```mermaid
flowchart TD
  D((Director · strong pulse))
  A1((Visual · active))
  A2((Audio · idle fade))

  D --- A1
  D --- A2
```

---

## 12. Story Universe

**Purpose:** High-level overview of the user’s creative world.

| Scale | Metaphor |
|-------|----------|
| Stories | Galaxies |
| Projects | Constellations |
| Scenes | Stars |
| Characters | Links between stars |

Opening a project **zooms into** that constellation.

```mermaid
flowchart TD
  Universe[Story Universe]
  Universe --> G1[Galaxy: Story A]
  Universe --> G2[Galaxy: Story B]
  G1 --> C1[Constellation: Project]
  C1 --> Star1[Scene ★]
  C1 --> Star2[Scene ★]
  Star1 --- Char[Character link]
  Char --- Star2
```

---

## 13. Knowledge Threads

**Purpose:** Visualise relationships across the production.

Animated threads connect:

- Characters
- Locations
- Scenes
- Dialogue
- Objects
- Director decisions

Hovering highlights **every related element**.

```mermaid
flowchart LR
  Char[Character] -.-> Loc[Location]
  Char -.-> Scene[Scene]
  Scene -.-> Dialogue[Dialogue]
  Scene -.-> Obj[Object]
  Dialogue -.-> Decision[Director decision]
```

---

## 14. Director Lens

**Purpose:** Show what the Director is currently evaluating.

Instead of highlighting the entire scene, a soft **spotlight** moves across:

- Faces
- Dialogue
- Objects
- Camera framing

It should feel like an invisible cinematographer reviewing footage.

```mermaid
sequenceDiagram
  participant Lens as Director Lens
  participant Scene as Scene Viewer

  Lens->>Scene: Spotlight face
  Lens->>Scene: Spotlight dialogue
  Lens->>Scene: Spotlight object
  Lens->>Scene: Spotlight framing
```

---

## 15. Scene Heatmap

**Purpose:** Represent scene quality at a glance.

Each scene card carries a subtle heat layer.

| Colour | Meaning |
|--------|---------|
| Green | Excellent |
| Amber | Needs review |
| Red | Critical issues |

Hovering expands into a metric breakdown (narrative, consistency, audio, visual, etc.).

```mermaid
flowchart LR
  G[Green · Excellent] --> A[Amber · Needs review] --> R[Red · Critical]
```

---

## 16. Living Production Graph

**Purpose:** Visualise overall system health continuously — not as static analytics.

**Displays**

| Signal | Meaning |
|--------|---------|
| Active Agents | Who is working now |
| Completed Tasks | Throughput |
| Current Bottlenecks | Where work stalls |
| Pending Reviews | Human / Director attention needed |

```mermaid
flowchart TD
  Graph[Living Production Graph]
  Graph --> Active[Active Agents]
  Graph --> Done[Completed Tasks]
  Graph --> Bottleneck[Bottlenecks]
  Graph --> Reviews[Pending Reviews]
```

---

## 17. Creative Energy

**Purpose:** Ambient feedback for production intensity.

| Phase | Energy behaviour |
|-------|------------------|
| Heavy collaboration | Network brighter, more active |
| Near export | System gradually calms |
| Complete | Quiet, stable illumination |

```mermaid
flowchart LR
  Low[Idle / calm] --> Mid[Building activity]
  Mid --> High[Peak collaboration]
  High --> Calm[Settle toward export]
  Calm --> Done[Complete · quiet]
```

Creative Energy is a **global ambient layer** that modulates Neural Brain, Synaptic Activity, and Agent Pulse — not a separate chart.

---

## Composition Rules

1. **State over decoration** — If it doesn’t show status, flow, confidence, or change, cut it.
2. **Director is gravity** — Visual hierarchy centres on Director intent and focus.
3. **Motion has meaning** — Speed, pulse, and brightness map to workload and urgency.
4. **Selective change** — Regeneration animates only affected strands / nodes.
5. **Calm completion** — Finished production should feel settled, not busy.
6. **Readable first** — Scores, agents, and stages must remain legible under motion.

---

## Do / Don't

| Do | Don't |
|----|-------|
| Abstract digital neural cortex | Realistic human brain imagery |
| Living confidence rings | Generic progress bars for Director confidence |
| Reasoning stream while waiting | Spinner-only loading |
| Film-strip timeline | Plain rectangle scene cards as the primary metaphor |
| Pulse edges on agent communication | Static org-chart connectors |
| Heat layers for quality | Dense numeric tables as the only quality signal |
| Spotlight Director focus | Full-scene flash for “reviewing” |
| Illuminate completed genome stages permanently | Reset pipeline visuals after each step |

---

## Mapping to Product Surfaces

```mermaid
flowchart TB
  subgraph Surfaces
    Dash[Dashboard]
    WS[Production Workspace]
    Char[Character Library]
    Review[Scene Review]
  end

  Dash --> Universe[Story Universe]
  Dash --> Genome[Production Genome]
  Dash --> Living[Living Production Graph]
  Dash --> Brain[Neural Brain]

  WS --> Const[Agent Constellation]
  WS --> Pulse[Agent Pulse]
  WS --> Synapse[Synaptic Activity]
  WS --> Timeline[Cinematic Timeline]
  WS --> Stream[Thinking Stream]
  WS --> Lens[Director Lens]
  WS --> Energy[Creative Energy]

  Char --> Memory[Memory Graph]
  Char --> Threads[Knowledge Threads]

  Review --> DNA[Scene DNA]
  Review --> Heat[Scene Heatmap]
  Review --> Rings[Confidence Rings]
  Review --> Flow[Story Flow]
```

Use this guide alongside the [PRD](./prd.md) when designing or implementing production UI so every graphic remains a signal of system activity.
