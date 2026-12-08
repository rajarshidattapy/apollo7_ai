from enum import StrEnum


class ProjectStatus(StrEnum):
    DRAFT = "DRAFT"
    INGESTING_SOURCE = "INGESTING_SOURCE"
    ANALYZING_STORY = "ANALYZING_STORY"
    SCREENPLAY_READY = "SCREENPLAY_READY"
    AWAITING_SCRIPT_APPROVAL = "AWAITING_SCRIPT_APPROVAL"
    PLANNING_PRODUCTION = "PLANNING_PRODUCTION"
    GENERATING_MEDIA = "GENERATING_MEDIA"
    REVIEWING_MEDIA = "REVIEWING_MEDIA"
    REVISION_REQUIRED = "REVISION_REQUIRED"
    FINAL_REVIEW = "FINAL_REVIEW"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    AWAITING_HUMAN_REVIEW = "AWAITING_HUMAN_REVIEW"


class SceneStatus(StrEnum):
    DRAFT = "DRAFT"
    PLANNED = "PLANNED"
    READY_FOR_GENERATION = "READY_FOR_GENERATION"
    GENERATING = "GENERATING"
    GENERATED = "GENERATED"
    PREPROCESSING = "PREPROCESSING"
    UNDER_DIRECTOR_REVIEW = "UNDER_DIRECTOR_REVIEW"
    UNDER_CRITIC_REVIEW = "UNDER_CRITIC_REVIEW"
    REVISION_REQUIRED = "REVISION_REQUIRED"
    APPROVED = "APPROVED"


class OutputFormat(StrEnum):
    AUDIO = "audio"
    VIDEO = "video"
    BOTH = "both"


class SourceType(StrEnum):
    TEXT = "text"
    DOCUMENT = "document"
    AUDIO = "audio"


class GenerationType(StrEnum):
    NARRATION = "narration"
    CHARACTER_DIALOGUE = "character_dialogue"
    BACKGROUND_MUSIC = "background_music"
    SOUND_EFFECTS = "sound_effects"
    CHARACTER_REFERENCE = "character_reference"
    STORYBOARD = "storyboard"
    VIDEO_SHOT = "video_shot"
    SCENE_COMPOSITION = "scene_composition"
    FINAL_SCENE_RENDER = "final_scene_render"


class GenerationStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class IssueCategory(StrEnum):
    NARRATIVE = "narrative"
    CHARACTER = "character"
    EMOTION = "emotion"
    VISUAL = "visual"
    AUDIO = "audio"
    PACING = "pacing"
    SYNC = "sync"
    CONTINUITY = "continuity"
    LOCALIZATION = "localization"


class IssueSeverity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class RevisionTarget(StrEnum):
    SCRIPT_AGENT = "script_agent"
    LOCALIZATION_AGENT = "localization_agent"
    CASTING_AGENT = "casting_agent"
    AUDIO_GENERATION = "audio_generation"
    VIDEO_GENERATION = "video_generation"
    SCENE_COMPOSITION = "scene_composition"
    FINAL_EDITING = "final_editing"


class WorkflowRunStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class VisualMedium(StrEnum):
    CINEMATIC_LIVE_ACTION = "cinematic_live_action"
    DOCUMENTARY = "documentary"
    ANIMATION_2D = "animation_2d"
    ANIMATION_3D = "animation_3d"
    ILLUSTRATED = "illustrated"
    MIXED_MEDIA = "mixed_media"


class RealismLevel(StrEnum):
    PHOTOREALISTIC = "photorealistic"
    REALISTIC = "realistic"
    STYLIZED = "stylized"
    SURREAL = "surreal"


class AspectRatio(StrEnum):
    WIDESCREEN_16_9 = "16:9"
    CINEMA_2_39 = "2.39:1"
    SQUARE_1_1 = "1:1"
    VERTICAL_9_16 = "9:16"
    CLASSIC_4_3 = "4:3"


class SceneTransitionType(StrEnum):
    CONTINUOUS = "continuous"
    TIME_CUT = "time_cut"
    LOCATION_CUT = "location_cut"
    MONTAGE = "montage"


class ShotSize(StrEnum):
    EXTREME_WIDE = "extreme_wide"
    WIDE = "wide"
    FULL = "full"
    MEDIUM_WIDE = "medium_wide"
    MEDIUM = "medium"
    MEDIUM_CLOSE = "medium_close"
    CLOSE_UP = "close_up"
    EXTREME_CLOSE_UP = "extreme_close_up"
    INSERT = "insert"
    POV = "pov"


class CameraAngle(StrEnum):
    EYE_LEVEL = "eye_level"
    LOW = "low"
    HIGH = "high"
    DUTCH = "dutch"
    OVERHEAD = "overhead"
    GROUND = "ground"


class CameraMovement(StrEnum):
    STATIC = "static"
    PAN = "pan"
    TILT = "tilt"
    DOLLY = "dolly"
    TRACK = "track"
    CRANE = "crane"
    HANDHELD = "handheld"
    STEADICAM = "steadicam"
    ZOOM = "zoom"
    ORBIT = "orbit"


class ScreenPosition(StrEnum):
    LEFT = "left"
    CENTER_LEFT = "center_left"
    CENTER = "center"
    CENTER_RIGHT = "center_right"
    RIGHT = "right"
    BACKGROUND = "background"
    FOREGROUND = "foreground"
    OFFSCREEN = "offscreen"


class AudioMixMode(StrEnum):
    REPLACE = "replace"
    MIX = "mix"
    UNDERLAY = "underlay"
