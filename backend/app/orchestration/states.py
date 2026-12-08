from app.domain.enums import ProjectStatus, SceneStatus

PROJECT_TRANSITIONS: dict[ProjectStatus, set[ProjectStatus]] = {
    ProjectStatus.DRAFT: {ProjectStatus.INGESTING_SOURCE, ProjectStatus.CANCELLED},
    ProjectStatus.INGESTING_SOURCE: {
        ProjectStatus.ANALYZING_STORY,
        ProjectStatus.FAILED,
        ProjectStatus.CANCELLED,
    },
    ProjectStatus.ANALYZING_STORY: {
        ProjectStatus.SCREENPLAY_READY,
        ProjectStatus.FAILED,
        ProjectStatus.CANCELLED,
    },
    ProjectStatus.SCREENPLAY_READY: {
        ProjectStatus.AWAITING_SCRIPT_APPROVAL,
        ProjectStatus.FAILED,
        ProjectStatus.CANCELLED,
    },
    ProjectStatus.AWAITING_SCRIPT_APPROVAL: {
        ProjectStatus.PLANNING_PRODUCTION,
        ProjectStatus.ANALYZING_STORY,
        ProjectStatus.FAILED,
        ProjectStatus.AWAITING_HUMAN_REVIEW,
        ProjectStatus.CANCELLED,
    },
    ProjectStatus.PLANNING_PRODUCTION: {
        ProjectStatus.GENERATING_MEDIA,
        ProjectStatus.FAILED,
        ProjectStatus.CANCELLED,
    },
    ProjectStatus.GENERATING_MEDIA: {
        ProjectStatus.REVIEWING_MEDIA,
        ProjectStatus.FAILED,
        ProjectStatus.CANCELLED,
    },
    ProjectStatus.REVIEWING_MEDIA: {
        ProjectStatus.REVISION_REQUIRED,
        ProjectStatus.GENERATING_MEDIA,
        ProjectStatus.FINAL_REVIEW,
        ProjectStatus.AWAITING_HUMAN_REVIEW,
        ProjectStatus.FAILED,
        ProjectStatus.CANCELLED,
    },
    ProjectStatus.REVISION_REQUIRED: {
        ProjectStatus.GENERATING_MEDIA,
        ProjectStatus.REVIEWING_MEDIA,
        ProjectStatus.AWAITING_HUMAN_REVIEW,
        ProjectStatus.FAILED,
        ProjectStatus.CANCELLED,
    },
    ProjectStatus.FINAL_REVIEW: {
        ProjectStatus.COMPLETED,
        ProjectStatus.REVISION_REQUIRED,
        ProjectStatus.FAILED,
        ProjectStatus.AWAITING_HUMAN_REVIEW,
        ProjectStatus.CANCELLED,
    },
    ProjectStatus.AWAITING_HUMAN_REVIEW: {
        ProjectStatus.PLANNING_PRODUCTION,
        ProjectStatus.GENERATING_MEDIA,
        ProjectStatus.REVIEWING_MEDIA,
        ProjectStatus.FINAL_REVIEW,
        ProjectStatus.CANCELLED,
    },
    ProjectStatus.FAILED: {ProjectStatus.DRAFT, ProjectStatus.CANCELLED},
    ProjectStatus.CANCELLED: set(),
    ProjectStatus.COMPLETED: set(),
}

SCENE_TRANSITIONS: dict[SceneStatus, set[SceneStatus]] = {
    SceneStatus.DRAFT: {SceneStatus.PLANNED},
    SceneStatus.PLANNED: {SceneStatus.READY_FOR_GENERATION},
    SceneStatus.READY_FOR_GENERATION: {SceneStatus.GENERATING},
    SceneStatus.GENERATING: {SceneStatus.GENERATED, SceneStatus.REVISION_REQUIRED},
    SceneStatus.GENERATED: {SceneStatus.PREPROCESSING},
    SceneStatus.PREPROCESSING: {SceneStatus.UNDER_DIRECTOR_REVIEW},
    SceneStatus.UNDER_DIRECTOR_REVIEW: {
        SceneStatus.UNDER_CRITIC_REVIEW,
        SceneStatus.REVISION_REQUIRED,
        SceneStatus.APPROVED,
    },
    SceneStatus.UNDER_CRITIC_REVIEW: {
        SceneStatus.REVISION_REQUIRED,
        SceneStatus.APPROVED,
    },
    SceneStatus.REVISION_REQUIRED: {SceneStatus.GENERATING, SceneStatus.READY_FOR_GENERATION},
    SceneStatus.APPROVED: set(),
}
