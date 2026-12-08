# OrpheusAI Main Backend — Architecture and Implementation Specification

> This document is the source of truth for building the OrpheusAI main backend.
> It is intended to be imported into Cursor and used as persistent project context
> while implementing features incrementally.

## 1. Product Overview

OrpheusAI is a multi-agent storytelling production system that transforms a
creator's written story, screenplay, or voice narration into multilingual audio
and video content.

The platform is divided into three major systems:

1. **Frontend UI**
   - Accepts stories, files, voice narrations, production preferences, and edits.
   - Displays projects, characters, scenes, generation progress, Director
     reviews, Critic feedback, and final outputs.

2. **Main Backend**
   - Owns project data, application APIs, workflow state, and orchestration.
   - Runs the Story/Script Agent, Casting Agent, Scene Planning Agent,
     Localization Agent, AI Director, and AI Critic.
   - Sends structured generation requests to the separate Media Generation
     Service.
   - Receives generated assets, evaluates them, requests targeted revisions,
     and approves final scenes.

3. **Media Generation Service**
   - Generates audio, images, and video from structured requests.
   - May integrate multiple external generation providers.
   - Does not decide the story, creative direction, quality threshold, or
     revision strategy.
   - Returns assets and generation metadata to the Main Backend.

This document describes only the **Main Backend** and its communication
contracts with the Frontend and Media Generation Service.

---

## 2. Core Architectural Principle

The Main Backend is the creative and operational brain of OrpheusAI.

It should never send a raw story directly to an audio or video model. It must
first convert the story into structured, versioned production data:

```text
Story
  → Narrative Blueprint
  → Character Bible
  → Screenplay
  → Scene Plans
  → Shot Plans
  → Media Generation Requests
  → Generated Assets
  → Director Evaluation
  → Critic Evaluation
  → Targeted Revisions
  → Approved Production
```

Every stage must produce a validated data object that can be stored, inspected,
edited, versioned, and passed to the next stage.

---

## 3. Scope of the Main Backend

### 3.1 Responsibilities

The Main Backend owns:

- User and project APIs
- Story ingestion and normalization
- Workflow orchestration and background jobs
- Story understanding and narrative planning
- Script generation and script tweaking
- Character extraction and casting
- Cultural and linguistic localization
- Scene decomposition
- Production and shot planning
- Prompt preparation for external media generation
- Character, scene, and continuity memory
- AI Director evaluation
- AI Critic evaluation
- Revision routing
- Human approval and overrides
- Asset metadata and version history
- Final production assembly requests
- Audit logs, costs, errors, and observability

### 3.2 Non-responsibilities

The Main Backend does not directly own:

- Low-level audio synthesis
- Voice cloning or voice-model hosting
- Image generation
- Video generation
- GPU inference infrastructure
- Provider-specific generation queues
- Large media file delivery

These belong to the Media Generation Service. The Main Backend may still use
FFmpeg, OpenCV, transcription, and signal-processing tools for evaluation and
preprocessing.

---

## 4. Recommended Technology Stack

### Application

- **Python 3.12**
- **FastAPI** for REST APIs and webhooks
- **Pydantic v2** for all domain and API contracts
- **SQLAlchemy 2** for database access
- **Alembic** for database migrations
- **PostgreSQL** for persistent application data
- **Redis** for caching, locks, and background-job coordination
- **Celery**, **Dramatiq**, or **Arq** for asynchronous tasks

For the hackathon MVP, use FastAPI, PostgreSQL, Redis, and one worker framework.
Do not introduce multiple queue systems.

### AI and Media Evaluation

- OpenAI Responses API for story reasoning and multimodal Director decisions
- OpenAI transcription or Whisper/WhisperX for timestamped transcripts
- FFmpeg for extracting and assembling media
- OpenCV for frame extraction and basic visual checks
- PySceneDetect for shot-boundary detection
- librosa and pyloudnorm for audio metrics
- CLIP/SigLIP or DINOv2 for visual-reference similarity
- SyncNet as an optional lip-sync evaluator

### Storage

- PostgreSQL for structured data
- S3-compatible object storage for uploaded and generated files
- Signed asset URLs for temporary frontend and service access

### Observability

- Structured JSON logging
- Sentry for exceptions
- OpenTelemetry for traces when time permits
- Persisted `agent_runs` and `generation_jobs` for AI and provider debugging

---

## 5. Suggested Repository Structure

```text
orpheus-backend/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── dependencies.py
│   │
│   ├── api/
│   │   ├── router.py
│   │   └── v1/
│   │       ├── projects.py
│   │       ├── sources.py
│   │       ├── scripts.py
│   │       ├── characters.py
│   │       ├── scenes.py
│   │       ├── generations.py
│   │       ├── reviews.py
│   │       ├── exports.py
│   │       └── webhooks.py
│   │
│   ├── core/
│   │   ├── database.py
│   │   ├── security.py
│   │   ├── logging.py
│   │   ├── storage.py
│   │   ├── errors.py
│   │   └── idempotency.py
│   │
│   ├── domain/
│   │   ├── enums.py
│   │   ├── project.py
│   │   ├── story.py
│   │   ├── character.py
│   │   ├── scene.py
│   │   ├── production.py
│   │   ├── generation.py
│   │   └── review.py
│   │
│   ├── models/
│   │   ├── project.py
│   │   ├── source_asset.py
│   │   ├── screenplay.py
│   │   ├── character.py
│   │   ├── scene.py
│   │   ├── generation_job.py
│   │   ├── media_asset.py
│   │   ├── review.py
│   │   └── agent_run.py
│   │
│   ├── schemas/
│   │   ├── common.py
│   │   ├── project.py
│   │   ├── story.py
│   │   ├── character.py
│   │   ├── scene.py
│   │   ├── generation.py
│   │   └── review.py
│   │
│   ├── agents/
│   │   ├── base.py
│   │   ├── story_architect.py
│   │   ├── script_agent.py
│   │   ├── casting_agent.py
│   │   ├── localization_agent.py
│   │   ├── scene_planner.py
│   │   ├── director.py
│   │   ├── critic.py
│   │   ├── prompts/
│   │   └── tools/
│   │
│   ├── evaluators/
│   │   ├── audio.py
│   │   ├── visual.py
│   │   ├── transcript.py
│   │   ├── continuity.py
│   │   ├── synchronization.py
│   │   └── aggregation.py
│   │
│   ├── orchestration/
│   │   ├── engine.py
│   │   ├── states.py
│   │   ├── transitions.py
│   │   ├── pipelines/
│   │   │   ├── story_pipeline.py
│   │   │   ├── production_pipeline.py
│   │   │   └── review_pipeline.py
│   │   └── revision_router.py
│   │
│   ├── integrations/
│   │   ├── llm/
│   │   │   ├── client.py
│   │   │   └── structured_output.py
│   │   ├── transcription/
│   │   │   └── client.py
│   │   └── media_service/
│   │       ├── client.py
│   │       ├── schemas.py
│   │       └── webhook_handler.py
│   │
│   ├── services/
│   │   ├── project_service.py
│   │   ├── source_service.py
│   │   ├── screenplay_service.py
│   │   ├── character_service.py
│   │   ├── scene_service.py
│   │   ├── generation_service.py
│   │   ├── review_service.py
│   │   └── export_service.py
│   │
│   └── workers/
│       ├── celery_app.py
│       ├── story_tasks.py
│       ├── generation_tasks.py
│       └── review_tasks.py
│
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── contract/
│   └── fixtures/
├── alembic/
├── scripts/
├── pyproject.toml
├── .env.example
├── docker-compose.yml
└── README.md
```

Do not create every file immediately. Build vertical features and introduce
modules only when the feature requires them.

---

## 6. Core Domain Objects

All agents and services must communicate through Pydantic models. Do not pass
unvalidated dictionaries between pipeline stages.

### 6.1 Project

```python
class Project(BaseModel):
    id: UUID
    owner_id: UUID
    title: str
    status: ProjectStatus
    source_language: str
    target_languages: list[str]
    genre: str | None
    target_audience: str | None
    target_duration_seconds: int | None
    output_formats: list[OutputFormat]
    creative_preferences: CreativePreferences
    current_workflow_run_id: UUID | None
    created_at: datetime
    updated_at: datetime
```

### 6.2 Narrative Blueprint

```python
class NarrativeBlueprint(BaseModel):
    project_id: UUID
    version: int
    title: str
    logline: str
    synopsis: str
    genres: list[str]
    themes: list[str]
    tone: list[str]
    target_audience: str
    central_conflict: str
    story_arc: list[StoryBeat]
    ending: str
    estimated_duration_seconds: int
```

### 6.3 Character Bible

```python
class CharacterProfile(BaseModel):
    id: UUID
    project_id: UUID
    canonical_name: str
    role: str
    age_description: str | None
    personality_traits: list[str]
    motivations: list[str]
    relationships: list[CharacterRelationship]
    speaking_style: str
    cultural_context: str | None
    visual_identity: VisualIdentity
    voice_identity: VoiceIdentity
    continuity_rules: list[str]
    reference_asset_ids: list[UUID]
    version: int
```

### 6.4 Scene

```python
class ScenePlan(BaseModel):
    id: UUID
    project_id: UUID
    sequence_number: int
    title: str
    narrative_purpose: str
    location: str
    time_of_day: str | None
    expected_duration_seconds: float
    character_ids: list[UUID]
    emotional_arc: EmotionalArc
    dialogue: list[DialogueLine]
    narration: list[NarrationLine]
    shot_plan: list[ShotPlan]
    audio_direction: AudioDirection
    visual_direction: VisualDirection
    continuity_requirements: list[str]
    status: SceneStatus
    version: int
```

### 6.5 Generation Job

```python
class GenerationJob(BaseModel):
    id: UUID
    project_id: UUID
    scene_id: UUID
    job_type: GenerationType
    status: GenerationStatus
    request_payload: dict
    provider_job_id: str | None
    attempt: int
    idempotency_key: str
    output_asset_ids: list[UUID]
    error: str | None
    created_at: datetime
    updated_at: datetime
```

### 6.6 Director Review

```python
class ReviewScores(BaseModel):
    narrative_alignment: float
    character_consistency: float
    emotional_delivery: float
    visual_quality: float
    audio_quality: float
    pacing: float
    synchronization: float
    continuity: float
    localization_quality: float


class ReviewIssue(BaseModel):
    category: IssueCategory
    severity: IssueSeverity
    start_time: float | None
    end_time: float | None
    asset_ids: list[UUID]
    description: str
    evidence: str
    target_service: RevisionTarget
    correction_instruction: str
    preserve: list[str]


class DirectorReview(BaseModel):
    id: UUID
    project_id: UUID
    scene_id: UUID
    generation_version: int
    scores: ReviewScores
    overall_score: float
    approved: bool
    confidence: float
    issues: list[ReviewIssue]
    summary: str
```

---

## 7. Workflow States

### 7.1 Project States

```text
DRAFT
→ INGESTING_SOURCE
→ ANALYZING_STORY
→ SCREENPLAY_READY
→ AWAITING_SCRIPT_APPROVAL
→ PLANNING_PRODUCTION
→ GENERATING_MEDIA
→ REVIEWING_MEDIA
→ REVISION_REQUIRED
→ FINAL_REVIEW
→ COMPLETED
```

Failure and pause states:

```text
FAILED
CANCELLED
AWAITING_HUMAN_REVIEW
```

### 7.2 Scene States

```text
DRAFT
→ PLANNED
→ READY_FOR_GENERATION
→ GENERATING
→ GENERATED
→ PREPROCESSING
→ UNDER_DIRECTOR_REVIEW
→ UNDER_CRITIC_REVIEW
→ REVISION_REQUIRED
→ APPROVED
```

Every state transition must:

1. Validate the current state.
2. Persist the new state.
3. Record an event or audit entry.
4. Schedule the next task after the transaction commits.

---

## 8. Main Workflow

### Stage 1: Project Creation

The Frontend creates a project with language, audience, genre, duration, and
output preferences.

### Stage 2: Source Ingestion

The creator submits text, a document, or a narration recording.

- Text is normalized directly.
- Documents are parsed into normalized text.
- Audio is passed to transcription.
- Both the original asset and normalized text are preserved.

### Stage 3: Story Architecture

The Story Architect creates:

- Narrative blueprint
- Plot beats
- Themes and tone
- Character candidates
- Location candidates
- Duration and pacing estimates

### Stage 4: Script Generation and Tweaking

The Script Agent converts the blueprint into:

- Scene outline
- Dialogue
- Narration
- Character actions
- Emotional directions
- Initial continuity rules

It must also support targeted commands such as:

- Make Scene 2 more suspenseful.
- Shorten the episode to three minutes.
- Preserve the ending but simplify the dialogue.
- Make one character more humorous.
- Rewrite only a selected dialogue line.

Each change creates a new screenplay version.

### Stage 5: Character Casting

The Casting Agent:

- Extracts canonical characters.
- Creates character profiles.
- Selects or requests voice profiles.
- Creates visual identity requirements.
- Ensures voices are distinct.
- Produces sample-casting requests for the Media Generation Service.
- Stores approved reference assets and voice identities.

### Stage 6: Localization

For every selected language, the Localization Agent:

- Adapts dialogue rather than translating literally.
- Preserves character personality and relationships.
- Preserves culturally essential story elements.
- Adjusts idioms, humour, formality, and speech patterns.
- Estimates localized dialogue duration.
- Flags changes that require creator approval.

### Stage 7: Scene and Production Planning

The Scene Planning Agent creates:

- Scene objectives
- Shot lists
- Character positions and actions
- Camera direction
- Lighting and visual style
- Dialogue timing
- Music and ambience direction
- Sound-effect requirements
- Continuity requirements
- Expected scene duration

### Stage 8: Media Generation

The Main Backend converts scene and shot plans into structured generation
requests and sends them to the Media Generation Service.

Audio and video may be generated independently. A scene can therefore have
separate generation jobs for:

- Narration
- Character dialogue
- Background music
- Sound effects
- Character reference image
- Storyboard
- Individual video shot
- Scene composition
- Final scene render

### Stage 9: Director Review

The Director evaluates the generated content against the production plan.

It reviews:

- Story and screenplay alignment
- Character appearance and voice consistency
- Dialogue emotion and performance
- Shot composition
- Visual continuity
- Audio quality and balance
- Pacing
- Audio-video synchronization
- Cultural and language authenticity

It returns structured scores, evidence, timestamps, and correction instructions.

### Stage 10: Critic Review

The Critic is different from the Director.

- The **Director** asks: "Did the production follow the creative plan?"
- The **Critic** asks: "Is the result engaging, understandable, and effective for
  an audience?"

The Critic evaluates:

- Hook strength
- Narrative clarity
- Emotional impact
- Audience engagement
- Pacing from a viewer/listener perspective
- Repetition or unnecessary content
- Memorability
- Suitability for the target audience and format

The Critic should not directly regenerate assets. It submits recommendations to
the Director, which decides whether a revision is necessary.

### Stage 11: Revision

The Revision Router maps every approved issue to the smallest possible target:

- `script_agent`
- `localization_agent`
- `casting_agent`
- `audio_generation`
- `video_generation`
- `scene_composition`
- `final_editing`

Only failed assets should be regenerated. All correction requests must include
a `preserve` list describing what cannot change.

### Stage 12: Final Approval and Export

When every scene is approved, the backend requests final assembly and export
from the Media Generation Service. The Director performs one episode-level
review before the project is marked complete.

---

## 9. AI Agent Specifications

### 9.1 Shared Agent Interface

Every internal agent should follow one interface:

```python
class AgentResult[T](BaseModel):
    data: T
    warnings: list[str]
    model: str
    prompt_version: str
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int


class BaseAgent(Protocol):
    async def run(self, context: AgentContext) -> AgentResult:
        ...
```

Each agent call must persist:

- Agent name
- Model name and version
- Prompt version
- Relevant input snapshot or hash
- Structured output
- Latency
- Token usage
- Estimated cost
- Error details

### 9.2 Story Architect Agent

Inputs:

- Normalized story
- Creator preferences
- Source language
- Target duration

Outputs:

- Narrative blueprint
- Story beats
- Character and location candidates
- Ambiguities and questions

The Story Architect understands the complete story before scene generation.

### 9.3 Script Agent

Inputs:

- Narrative blueprint
- Current screenplay version
- Creator instructions
- Character bible

Outputs:

- Screenplay or targeted screenplay patch
- Scene list
- Dialogue and narration
- Emotional and action directions

The Script Agent should support both full generation and narrow edits.

### 9.4 Casting Agent

Inputs:

- Character candidates
- Screenplay
- Cultural context
- Available voice and visual-generation capabilities

Outputs:

- Canonical character profiles
- Voice requirements
- Visual identity requirements
- Casting sample requests

### 9.5 Localization Agent

Inputs:

- Canonical screenplay
- Character bible
- Target language and region
- Cultural-preservation rules

Outputs:

- Localized screenplay
- Adaptation notes
- Duration differences
- Cultural review warnings

### 9.6 Scene Planning Agent

Inputs:

- Approved screenplay
- Character bible
- Creative preferences
- Media-service capabilities

Outputs:

- Scene plan
- Shot plan
- Audio direction
- Visual direction
- Generation requirements

### 9.7 AI Director

Inputs:

- Scene specification
- Script and production plan
- Generated media assets
- Extracted frames
- Timestamped transcript
- Technical evaluator results
- Character references
- Previous scene state
- Previous review, if any

Outputs:

- Dimension scores
- Approval decision
- Evidence-backed issues
- Targeted corrections
- Preservation requirements

The Director uses creative reasoning plus deterministic evaluator results.
Technical measurements must not be invented by the language model.

### 9.8 AI Critic

Inputs:

- Generated scene or episode
- Screenplay
- Target audience
- Intended format
- Director review

Outputs:

- Audience-experience scores
- Strengths
- Weaknesses
- Engagement risks
- Suggested improvements

The Critic is advisory. The Director owns final revision routing.

---

## 10. Director Evaluation Pipeline

```text
Generated scene received
  → Validate media metadata
  → Extract audio
  → Extract representative frames
  → Detect shot boundaries
  → Transcribe dialogue with timestamps
  → Calculate audio metrics
  → Calculate visual metrics
  → Calculate optional synchronization metrics
  → Run multimodal Director
  → Validate structured Director response
  → Apply deterministic approval policy
  → Run Critic
  → Approve or create revision jobs
```

### 10.1 Deterministic Evaluators

Audio evaluator:

- Integrated loudness
- Peak level and clipping
- Silence ratio
- Speaking rate
- Transcript similarity
- Dialogue-to-music ratio

Visual evaluator:

- Blur
- Black or corrupted frames
- Brightness discontinuity
- Repeated frames
- Character/reference similarity
- Required character and object presence

Synchronization evaluator:

- Transcript timing
- Shot timing
- Expected dialogue timing
- Optional lip-sync score

### 10.2 Approval Policy

The Director's `approved` boolean is not sufficient by itself.

Approval should combine:

- Hard technical thresholds
- Minimum required category scores
- No critical issue
- Director recommendation
- Maximum revision count

Example:

```python
approved = (
    not hard_technical_failure
    and not has_critical_issue
    and director_review.overall_score >= settings.director_min_score
    and director_review.scores.narrative_alignment >= 8.0
    and director_review.scores.continuity >= 7.0
)
```

Thresholds belong in configuration.

---

## 11. Media Generation Service Contract

The external media service should expose a provider-neutral contract.

### 11.1 Create Generation Job

```http
POST /v1/generations
Authorization: Bearer <service-token>
Idempotency-Key: <unique-key>
```

```json
{
  "request_id": "uuid",
  "project_id": "uuid",
  "scene_id": "uuid",
  "job_type": "video_shot",
  "priority": "normal",
  "input": {
    "prompt": "Structured generation prompt",
    "negative_prompt": "Unwanted attributes",
    "duration_seconds": 6,
    "aspect_ratio": "16:9",
    "language": "bn",
    "character_references": [
      {
        "character_id": "uuid",
        "asset_url": "short-lived-signed-url"
      }
    ],
    "audio_reference_url": null
  },
  "callback_url": "https://backend.example.com/v1/webhooks/media",
  "metadata": {
    "scene_version": 2,
    "shot_id": "uuid",
    "revision_attempt": 1
  }
}
```

Response:

```json
{
  "provider_job_id": "media-job-123",
  "status": "queued"
}
```

### 11.2 Media Webhook

```http
POST /v1/webhooks/media
X-Webhook-Signature: <signature>
```

```json
{
  "provider_job_id": "media-job-123",
  "request_id": "uuid",
  "status": "completed",
  "outputs": [
    {
      "asset_type": "video",
      "asset_url": "signed-download-url",
      "mime_type": "video/mp4",
      "duration_seconds": 6.1,
      "width": 1920,
      "height": 1080,
      "checksum": "sha256:..."
    }
  ],
  "provider_metadata": {
    "provider": "provider-name",
    "model": "model-name",
    "seed": 1234
  }
}
```

The Main Backend must:

1. Verify the webhook signature.
2. Resolve the job using `request_id` and `provider_job_id`.
3. Treat duplicate events idempotently.
4. Copy outputs into owned object storage.
5. Create media-asset records.
6. Update the generation job.
7. Trigger the next workflow stage.

The database must store stable asset keys, not temporary provider URLs.

---

## 12. Frontend API Surface

### Projects

```text
POST   /v1/projects
GET    /v1/projects/{project_id}
PATCH  /v1/projects/{project_id}
POST   /v1/projects/{project_id}/run
POST   /v1/projects/{project_id}/cancel
GET    /v1/projects/{project_id}/status
```

### Sources and Scripts

```text
POST   /v1/projects/{project_id}/sources
GET    /v1/projects/{project_id}/sources
POST   /v1/projects/{project_id}/screenplay/generate
GET    /v1/projects/{project_id}/screenplay
PATCH  /v1/projects/{project_id}/screenplay
POST   /v1/projects/{project_id}/screenplay/tweak
POST   /v1/projects/{project_id}/screenplay/approve
```

### Characters

```text
POST   /v1/projects/{project_id}/characters/extract
GET    /v1/projects/{project_id}/characters
GET    /v1/projects/{project_id}/characters/{character_id}
PATCH  /v1/projects/{project_id}/characters/{character_id}
POST   /v1/projects/{project_id}/characters/{character_id}/cast
POST   /v1/projects/{project_id}/characters/{character_id}/approve
```

### Scenes

```text
POST   /v1/projects/{project_id}/scenes/plan
GET    /v1/projects/{project_id}/scenes
GET    /v1/projects/{project_id}/scenes/{scene_id}
PATCH  /v1/projects/{project_id}/scenes/{scene_id}
POST   /v1/projects/{project_id}/scenes/{scene_id}/generate
POST   /v1/projects/{project_id}/scenes/{scene_id}/review
POST   /v1/projects/{project_id}/scenes/{scene_id}/approve
POST   /v1/projects/{project_id}/scenes/{scene_id}/regenerate
```

### Reviews and Exports

```text
GET    /v1/projects/{project_id}/reviews
GET    /v1/projects/{project_id}/scenes/{scene_id}/reviews
POST   /v1/projects/{project_id}/exports
GET    /v1/projects/{project_id}/exports/{export_id}
```

Long-running endpoints should return `202 Accepted` with a workflow or job ID.

---

## 13. Persistence Model

Minimum database tables:

- `users`
- `projects`
- `source_assets`
- `narrative_blueprints`
- `screenplay_versions`
- `characters`
- `character_versions`
- `scenes`
- `scene_versions`
- `dialogue_lines`
- `generation_jobs`
- `media_assets`
- `director_reviews`
- `critic_reviews`
- `revision_jobs`
- `workflow_runs`
- `workflow_events`
- `agent_runs`

Important persistence rules:

- Never overwrite an approved screenplay or scene plan.
- Use version rows for creative artifacts.
- Soft-delete user-editable domain records.
- Store immutable AI run records for debugging.
- Store object-storage keys rather than expiring URLs.
- Store provider metadata separately from the canonical domain model.

---

## 14. Orchestration Rules

1. Background jobs must be idempotent.
2. External requests must include an idempotency key.
3. Never hold a database transaction open during an AI or media API call.
4. Use row-level state checks or distributed locks to prevent duplicate runs.
5. Retry only transient failures.
6. Use exponential backoff with a maximum attempt count.
7. Permanent validation failures should move the item to `FAILED`.
8. Revision loops must have a configured maximum.
9. Human edits must invalidate only affected downstream artifacts.
10. A completed asset must not be deleted when a newer version is created.

---

## 15. Error Handling

Use a consistent API error shape:

```json
{
  "error": {
    "code": "INVALID_SCENE_STATE",
    "message": "The scene must be planned before generation.",
    "details": {
      "scene_id": "uuid",
      "current_state": "DRAFT"
    },
    "request_id": "uuid"
  }
}
```

Classify failures as:

- Validation failure
- Authentication or authorization failure
- State-transition failure
- AI provider failure
- Media provider failure
- Storage failure
- Timeout
- Rate limit
- Internal failure

Do not expose provider secrets, raw prompts, stack traces, or signed URLs in
client-facing errors.

---

## 16. Security and Safety

- Authenticate users and authorize access to every project.
- Use service-to-service authentication for the Media Generation Service.
- Verify webhook signatures.
- Use short-lived signed URLs.
- Encrypt sensitive provider credentials.
- Rate-limit expensive generation and review endpoints.
- Validate file types, MIME types, and file sizes.
- Scan user uploads where possible.
- Require explicit consent before using or cloning a real person's voice.
- Record consent metadata for creator-provided voice samples.
- Apply content moderation before external generation.
- Maintain audit records for generation and revisions.

---

## 17. Configuration

Suggested `.env.example`:

```dotenv
APP_ENV=development
APP_HOST=0.0.0.0
APP_PORT=8000
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/orpheus
REDIS_URL=redis://localhost:6379/0

OPENAI_API_KEY=
OPENAI_REASONING_MODEL=
OPENAI_TRANSCRIPTION_MODEL=

OBJECT_STORAGE_ENDPOINT=
OBJECT_STORAGE_BUCKET=
OBJECT_STORAGE_ACCESS_KEY=
OBJECT_STORAGE_SECRET_KEY=

MEDIA_SERVICE_BASE_URL=
MEDIA_SERVICE_TOKEN=
MEDIA_WEBHOOK_SECRET=

DIRECTOR_MIN_SCORE=7.5
MAX_SCENE_REVISIONS=2
AGENT_TIMEOUT_SECONDS=120
MEDIA_JOB_TIMEOUT_SECONDS=900
```

Do not commit real secrets.

---

## 18. Testing Strategy

### Unit Tests

- Pydantic validation
- State transitions
- Approval policy
- Revision routing
- Score aggregation
- Prompt-input construction
- Media callback validation

### Integration Tests

- Project creation to screenplay generation
- Screenplay approval to scene planning
- Scene plan to mocked media-service request
- Media webhook to Director review
- Failed review to targeted revision
- Approved scenes to export

### Contract Tests

Maintain contract tests between:

- Frontend and Main Backend
- Main Backend and Media Generation Service
- Main Backend and AI providers

### AI Evaluation Tests

Create a small fixture set with:

- Correct scene
- Wrong character appearance
- Missing dialogue
- Neutral voice for an emotional line
- Excessive silence
- Broken continuity
- Incorrect localization

The expected evaluation does not need an identical natural-language response,
but the correct issue category and target service should be detected.

---

## 19. MVP Implementation Plan

### Milestone 1: Foundation

- FastAPI application
- Configuration and logging
- PostgreSQL and migrations
- Project and source models
- Background worker
- Object-storage abstraction
- Health endpoints

### Milestone 2: Story-to-Screenplay

- Source ingestion
- Text normalization
- Story Architect
- Narrative Blueprint schema
- Script Agent
- Screenplay versioning
- Script approval and tweaking APIs

### Milestone 3: Characters and Scenes

- Character extraction
- Character Bible
- Casting requests
- Scene Planning Agent
- Shot plans
- Scene editing and approval

### Milestone 4: Media-Service Integration

- Generation request schema
- Media-service client
- Webhook receiver
- Asset import
- Generation states and retries

### Milestone 5: Director and Critic

- Frame and audio preprocessing
- Timestamped transcription
- Basic audio and visual metrics
- Structured Director review
- Deterministic approval policy
- Critic review
- Revision Router

### Milestone 6: Final Production

- Scene-level approval
- Final assembly request
- Episode-level Director review
- Export tracking
- Frontend-ready progress API

---

## 20. Hackathon MVP Boundary

The MVP should demonstrate:

1. A creator submits one short story.
2. The backend generates a three-scene screenplay.
3. It extracts two main characters and produces casting requirements.
4. It creates structured scene and shot plans.
5. One scene is sent to the external Media Generation Service.
6. The generated scene returns to the backend.
7. The Director detects at least one real or intentionally introduced issue.
8. The Revision Router requests a targeted correction.
9. The corrected version is reviewed again.
10. The UI shows the before-and-after score and approved result.

Do not attempt every advanced model during the hackathon. The minimum Director
stack should be:

- Multimodal reasoning model
- Timestamped transcription
- FFmpeg
- OpenCV
- Basic audio metrics
- Structured output and revision routing

---

## 21. Cursor Implementation Instructions

When this document is provided to Cursor, follow these rules:

1. Treat this specification as the architectural source of truth.
2. Ask which milestone or feature should be implemented before generating a
   large amount of code.
3. Implement one vertical feature at a time.
4. Do not scaffold empty files for the entire proposed repository.
5. Use async Python for database, network, and storage operations.
6. Use Pydantic models at every system boundary.
7. Keep domain models independent of provider-specific payloads.
8. Keep API routes thin; business logic belongs in services.
9. Keep orchestration separate from individual agent implementations.
10. Persist state before scheduling the next asynchronous task.
11. Make external calls idempotent and observable.
12. Never parse unstructured LLM text when structured output can be used.
13. Add unit tests for every state transition and routing rule.
14. Mock AI and media providers in tests.
15. Do not hardcode model names, thresholds, URLs, or credentials.
16. Preserve existing working code when implementing new features.
17. Explain any architectural deviation before changing the design.

### Recommended First Cursor Prompt

```text
Read ORPHEUSAI_BACKEND_SPEC.md and treat it as the source of truth.

Start with Milestone 1 only. First inspect the current repository and report:
1. what already exists,
2. what is missing for Milestone 1,
3. the smallest implementation plan,
4. any conflicts with the specification.

Do not write code until the plan is approved. Do not scaffold later milestones.
```

---

## 22. Definition of Done for Each Feature

A backend feature is complete when:

- Its API or worker behavior is implemented.
- Inputs and outputs use validated schemas.
- State changes are persisted correctly.
- External calls are idempotent.
- Errors use the shared error model.
- Logs contain project, scene, workflow, and request identifiers.
- Unit tests cover success and failure paths.
- Integration or contract tests cover system boundaries where applicable.
- The feature does not depend on raw temporary provider URLs.
- Relevant configuration is documented in `.env.example`.
- The implementation matches the scope of the active milestone.

---

## 23. Final System Boundary Summary

```text
Frontend
  |
  | REST APIs / progress updates
  v
Main Backend
  ├── Project and workflow orchestration
  ├── Story Architect
  ├── Script Agent
  ├── Casting Agent
  ├── Localization Agent
  ├── Scene Planning Agent
  ├── AI Director
  ├── AI Critic
  ├── Revision Router
  ├── PostgreSQL / Redis
  └── Media metadata and owned storage
          |
          | Provider-neutral generation jobs / signed webhooks
          v
Media Generation Service
  ├── Voice generation
  ├── Music and sound generation
  ├── Image generation
  ├── Video generation
  └── Media composition
```

The Main Backend controls **what should be created, why it should be created,
whether it is good enough, and what should be corrected**. The Media Generation
Service controls **how the requested audio and video assets are generated**.

