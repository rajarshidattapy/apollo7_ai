# OrpheusAI Frontend Product Requirements Document (PRD)

| | |
|---|---|
| **Version** | 1.0 |
| **Product** | OrpheusAI Frontend |
| **Audience** | Product, design, engineering |

---

## Table of Contents

1. [Product Overview](#product-overview)
2. [Goals](#goals)
3. [User Flow](#user-flow)
4. [Information Architecture](#information-architecture)
5. [Pages](#pages)
6. [Production Workspace](#production-workspace)
7. [Character Library](#character-library)
8. [Scene Review & Regeneration](#scene-review--regeneration)
9. [Localization](#localization)
10. [Export](#export)
11. [Search, Notifications & Settings](#search-notifications--settings)
12. [Functional Requirements](#functional-requirements)
13. [Future Scope](#future-scope)
14. [Success Criteria](#success-criteria)

---

## Product Overview

OrpheusAI is an autonomous AI production studio that transforms written stories, scripts, or voice narrations into cinematic multimedia experiences through a team of specialised AI agents supervised by an AI Director.

The frontend provides a production environment where users can **monitor**, **control**, **review**, and **export** the complete production pipeline.

The experience should emphasise:

- Transparency of agent decisions
- Collaboration between specialised AI agents
- Continuous quality improvement through review and regeneration

```mermaid
flowchart LR
  subgraph Input
    S[Story / Script / Voice]
  end

  subgraph Agents["AI Agent Team"]
    D[AI Director]
    SA[Story Architect]
    CA[Casting Agent]
    AA[Audio Agent]
    VA[Visual Agent]
    LA[Localization Agent]
    FA[Final Assembly]
  end

  subgraph Output
    M[Movie / Podcast / Trailer / Reel]
  end

  S --> D
  D --> SA & CA & AA & VA & LA
  SA & CA & AA & VA & LA --> FA
  FA --> M
  D -.->|supervises| FA
```

---

## Goals

The frontend should enable users to:

| Goal | Description |
|------|-------------|
| Create | Start a production from a story |
| Observe | Watch AI agents collaborate in real time |
| Review | Inspect every generated scene |
| Understand | See why changes are recommended or made |
| Decide | Accept or regenerate scenes |
| Export | Deliver the finished production |

---

## User Flow

End-to-end path from project creation to export:

```mermaid
flowchart TD
  A[Create Project] --> B[Upload Story]
  B --> C[Generate Screenplay]
  C --> D[Production Planning]
  D --> E[Audio + Visual Generation]
  E --> F[Director Review]
  F --> G{Scene OK?}
  G -->|No| H[Scene Corrections / Regeneration]
  H --> E
  G -->|Yes| I[Final Assembly]
  I --> J[Export]
```

### Stage summary

| Stage | What happens |
|-------|----------------|
| Create Project | User defines title, input, language, and output type |
| Upload Story | Text, PDF, DOCX, or voice recording |
| Generate Screenplay | Story Architect structures scenes |
| Production Planning | Casting, pacing, and asset planning |
| Audio + Visual Generation | Agents produce scene media |
| Director Review | Quality scoring and recommendations |
| Scene Corrections | Selective regeneration of weak components |
| Final Assembly | Scenes compiled into the deliverable |
| Export | User configures and downloads output |

---

## Information Architecture

### Primary navigation

```mermaid
flowchart LR
  Nav[Primary Nav]
  Nav --> Dashboard
  Nav --> Projects
  Nav --> Production
  Nav --> Characters
  Nav --> Assets
  Nav --> Exports
  Nav --> Settings
```

| Item | Purpose |
|------|---------|
| Dashboard | Overview of projects, activity, and exports |
| Projects | Browse and manage all productions |
| Production | Open the active production workspace |
| Characters | Character library and consistency tools |
| Assets | Media and production assets |
| Exports | Queued and completed exports |
| Settings | Account, providers, preferences |

---

## Pages

### Dashboard

**Purpose:** Landing page for all projects.

**Requirements**

- Recent projects
- Continue production
- New project
- Production statistics
- Recent exports
- Active productions

**Actions**

- Create Project
- Open Existing Project

```mermaid
flowchart LR
  D[Dashboard]
  D --> RP[Recent Projects]
  D --> AP[Active Productions]
  D --> RE[Recent Exports]
  D --> Stats[Production Stats]
  D --> CTA[Create / Continue]
```

---

### Create Project

**Purpose:** Create a new production.

**Inputs**

| Field | Details |
|-------|---------|
| Story title | Required |
| Description | Optional |
| Story input | Text, PDF, DOCX, or voice recording |
| Primary language | Locale selection |
| Output type | Movie, Podcast, Trailer, or Reel |

**Actions**

- Save Draft
- Start Production

```mermaid
flowchart TD
  Start[Create Project] --> Form[Fill title, description, language]
  Form --> Input{Story input type}
  Input -->|Text| T[Paste story]
  Input -->|PDF / DOCX| F[Upload file]
  Input -->|Voice| V[Record or upload audio]
  T & F & V --> Type[Select output type]
  Type --> Choice{Action}
  Choice -->|Save Draft| Draft[Project saved]
  Choice -->|Start Production| Prod[Enter Production Workspace]
```

---

### Production Workspace

**Purpose:** Primary working environment for an active production.

**Contains**

- Scene Viewer
- Story Navigator
- Director Panel
- Agent Status / AI Brain
- Timeline
- Scene Metadata

```mermaid
flowchart TB
  subgraph Workspace["Production Workspace"]
    direction TB
    SN[Story Navigator]
    SV[Scene Viewer]
    DP[AI Director Panel]
    Brain[AI Brain Visualisation]
    Feed[Agent Activity Feed]
    TL[Timeline]
  end

  SN -->|select scene| SV
  TL -->|select scene| SV
  DP -->|approve / regenerate| SV
  Brain -->|agent detail| Feed
  DP -.->|status| Brain
```

---

## Production Workspace

### Story Navigator

Displays the screenplay and scene list.

**Capabilities**

- Expand / collapse scenes
- Jump to scene
- Edit screenplay
- Search scenes

**Each scene shows**

| Field | Description |
|-------|-------------|
| Title | Scene name |
| Characters | Cast appearing in the scene |
| Duration | Estimated or actual length |
| Status | Generation / review state |
| Quality Score | Director score |

---

### Scene Viewer

Displays the currently selected scene.

**Capabilities**

- Play / pause
- Scrub timeline
- Toggle subtitles
- Fullscreen

**Displays**

- Generated video
- Script
- Dialogue
- Narration
- Camera instructions
- Audio information

---

### AI Director Panel

**Purpose:** Control centre for the production.

**Displays**

- Overall production status
- Current task
- Quality score
- Review summary
- Scene recommendations
- Director reasoning
- Current active agent

**Actions**

- Approve Scene
- Request Regeneration
- Continue Production

---

### AI Brain Visualisation

**Purpose:** Visual representation of how autonomous agents collaborate during production.

```mermaid
flowchart TD
  D((AI Director))

  D --> SA[Story Architect]
  D --> CA[Casting Agent]
  D --> AA[Audio Agent]
  D --> VA[Visual Agent]
  D --> LA[Localization Agent]
  D --> Mem[(Memory)]
  D --> FA[Final Assembly]

  SA -.-> Mem
  CA -.-> Mem
  AA -.-> Mem
  VA -.-> Mem
  LA -.-> Mem
  FA -.-> Mem
```

**Nodes**

| Node | Role |
|------|------|
| Director | Central supervisor |
| Story Architect | Screenplay and structure |
| Audio Agent | Dialogue, narration, music |
| Visual Agent | Scene visuals / video |
| Casting Agent | Character casting and consistency |
| Localization Agent | Multilingual adaptations |
| Memory | Shared production memory |
| Final Assembly | Compile finished output |

**Behaviour**

- Active agents become highlighted
- Connections animate while tasks execute
- Director remains central
- Agent states update in real time
- Clicking a node opens detailed execution information
- Hover shows current task and confidence score

**Agent states**

```mermaid
stateDiagram-v2
  [*] --> Idle
  Idle --> Running: task assigned
  Running --> Waiting: blocked / dependency
  Waiting --> Running: dependency resolved
  Running --> Reviewing: output ready
  Reviewing --> Completed: approved
  Reviewing --> Running: regenerate
  Running --> Failed: error
  Failed --> Running: retry
  Completed --> [*]
```

| State | Meaning |
|-------|---------|
| Idle | No active work |
| Running | Executing a task |
| Waiting | Blocked on another agent or resource |
| Reviewing | Output under Director or user review |
| Completed | Task finished successfully |
| Failed | Task failed; may retry |

---

### Agent Activity Feed

**Purpose:** Chronological production logs.

**Each event shows**

| Field | Example |
|-------|---------|
| Timestamp | `14:32:01` |
| Agent | Visual Agent |
| Event | Generated Scene 4 |
| Status | Completed |

**Example events**

- Story Architect completed screenplay
- Visual Agent generated Scene 4
- Director requested regeneration
- Audio Agent updated dialogue

---

### Timeline

**Purpose:** Navigate between scenes.

**Each scene card shows**

- Scene number
- Thumbnail
- Status
- Duration
- Quality score

**Actions**

- Select
- Review
- Compare versions

```mermaid
flowchart LR
  S1[Scene 1] --> S2[Scene 2] --> S3[Scene 3] --> S4[Scene 4] --> Sn[Scene N]
```

---

### Production Progress

| Metric | Description |
|--------|-------------|
| Scenes completed | Count of finished scenes |
| Current scene | Scene currently in generation or review |
| Estimated completion | Time remaining |
| Total duration | Full production runtime |
| Current production stage | e.g. Generation, Review, Assembly |

---

## Character Library

**Purpose:** Maintain character consistency across the production.

**Each character shows**

| Field | Description |
|-------|-------------|
| Name | Character name |
| Portrait | Visual reference |
| Voice | Voice profile |
| Language | Spoken language |
| Personality | Traits / tone |
| Consistency score | Cross-scene consistency |

**Character detail**

- Scene appearances
- Memory graph
- Relationships
- Voice settings
- Appearance settings

```mermaid
flowchart TD
  Char[Character]
  Char --> Appear[Scene Appearances]
  Char --> Mem[Memory Graph]
  Char --> Rel[Relationships]
  Char --> Voice[Voice Settings]
  Char --> Look[Appearance Settings]
```

---

## Scene Review & Regeneration

### Scene Review

**Purpose:** Display Director evaluation for a scene.

**Metrics**

| Metric | Focus |
|--------|-------|
| Narrative accuracy | Story fidelity |
| Character consistency | Casting / appearance / behaviour |
| Emotional alignment | Tone and performance |
| Audio quality | Clarity and mix |
| Visual quality | Image / video fidelity |
| Lip sync | Speech–mouth alignment |
| Continuity | Cross-scene consistency |
| Pacing | Timing and rhythm |

**Displays**

- Overall score
- Director comments
- Recommended actions

**Actions**

- Accept
- Regenerate
- Compare previous version

### Regeneration

**Purpose:** Allow selective regeneration of only affected components.

**Supported targets**

- Audio
- Visual
- Dialogue
- Music
- Entire scene

**Displays**

- Reason
- Estimated duration
- Previous score
- Expected improvement

```mermaid
flowchart TD
  Review[Director Review] --> Decision{Accept scene?}
  Decision -->|Yes| Next[Next scene / Continue]
  Decision -->|No| Scope{Selective regenerate}
  Scope --> Audio[Audio]
  Scope --> Visual[Visual]
  Scope --> Dialogue[Dialogue]
  Scope --> Music[Music]
  Scope --> Entire[Entire scene]
  Audio & Visual & Dialogue & Music & Entire --> Gen[Regenerate]
  Gen --> Review
```

---

## Localization

**Purpose:** Generate multilingual versions of the production.

**Displays**

- Available languages
- Voice selection
- Subtitle generation
- Cultural adaptation status

**Actions**

- Add language
- Remove language
- Regenerate localisation

```mermaid
flowchart LR
  Base[Primary Language] --> Loc[Localization Agent]
  Loc --> L1[Language A]
  Loc --> L2[Language B]
  Loc --> L3[Language C]
  L1 & L2 & L3 --> Subs[Subtitles + Voices]
```

---

## Export

**Supported formats**

- Movie
- Podcast
- Trailer
- Reel

**Configuration**

| Option | Description |
|--------|-------------|
| Resolution | Output resolution |
| Aspect ratio | e.g. 16:9, 9:16 |
| Subtitle options | Burn-in / sidecar / none |
| Language | Selected localisation |
| Output quality | Quality preset |

**Actions**

- Export
- Download
- Share

```mermaid
flowchart TD
  Ready[Final Assembly Ready] --> Config[Configure export]
  Config --> Queue[Queue export]
  Queue --> Progress[Track progress]
  Progress --> Done{Complete?}
  Done -->|Yes| Download[Download / Share]
  Done -->|No| Progress
```

---

## Search, Notifications & Settings

### Search

Global search across:

- Projects
- Stories
- Scenes
- Characters
- Assets

### Notifications

Display production events, for example:

- Production completed
- Export completed
- Scene approved
- Regeneration failed
- New review available

### Settings

| Category | Scope |
|----------|--------|
| Account | Profile and identity |
| AI Providers | Model / provider configuration |
| Notifications | Alert preferences |
| Workspace | UI and workspace defaults |
| Export Preferences | Default export settings |
| Connected Services | Integrations |

---

## Functional Requirements

### Project Management

- Create project
- Edit project
- Delete project
- Duplicate project

### Production

- Start production
- Pause production
- Resume production
- Stop production

### Scene Management

- Review scene
- Edit screenplay
- Request regeneration
- Compare versions

### Character Management

- Create character
- Edit character
- Lock appearance
- Lock voice

### Export Management

- Queue exports
- Track export progress
- Download completed exports

```mermaid
flowchart LR
  subgraph Project
    P1[Create]
    P2[Edit]
    P3[Delete]
    P4[Duplicate]
  end

  subgraph ProductionCtrl["Production"]
    C1[Start]
    C2[Pause]
    C3[Resume]
    C4[Stop]
  end

  subgraph Scene
    S1[Review]
    S2[Edit screenplay]
    S3[Regenerate]
    S4[Compare versions]
  end

  Project --> ProductionCtrl --> Scene --> ExportMgmt[Export queue / download]
```

---

## Future Scope

| Capability | Notes |
|------------|--------|
| Collaborative editing | Multi-user production sessions |
| Version history | Full revision timeline |
| Audience simulation | Preview reception signals |
| Story analytics | Narrative and pacing insights |
| AI cost monitoring | Spend visibility per production |
| Plugin marketplace | Extensibility |
| Custom AI agents | User-defined specialist agents |
| Production templates | Reusable project starters |

---

## Success Criteria

A user should complete the following workflow **without guidance**:

```mermaid
flowchart TD
  1[Create a project] --> 2[Upload a story]
  2 --> 3[Start production]
  3 --> 4[Monitor AI agents]
  4 --> 5[Review generated scenes]
  5 --> 6[Approve or regenerate]
  6 --> 7[Export the finished production]
```

1. Create a project
2. Upload a story
3. Start production
4. Monitor AI agents
5. Review generated scenes
6. Approve or regenerate scenes
7. Export the finished production

The frontend should clearly communicate that OrpheusAI is an **autonomous production studio** powered by collaborating AI agents — not a single generative AI model.
