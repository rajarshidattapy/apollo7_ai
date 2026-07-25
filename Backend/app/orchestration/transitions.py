from app.core.errors import AppError
from app.domain.enums import ProjectStatus, SceneStatus
from app.orchestration.states import PROJECT_TRANSITIONS, SCENE_TRANSITIONS


def validate_project_transition(current: ProjectStatus, target: ProjectStatus) -> None:
    allowed = PROJECT_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise AppError(
            code="INVALID_PROJECT_STATE",
            message=f"Cannot transition project from {current} to {target}.",
            status_code=409,
            details={"current_state": current, "target_state": target},
        )


def validate_scene_transition(current: SceneStatus, target: SceneStatus) -> None:
    allowed = SCENE_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise AppError(
            code="INVALID_SCENE_STATE",
            message=f"Cannot transition scene from {current} to {target}.",
            status_code=409,
            details={"current_state": current, "target_state": target},
        )
