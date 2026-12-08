import pytest

from app.core.errors import AppError
from app.domain.enums import ProjectStatus, SceneStatus
from app.orchestration.transitions import validate_project_transition, validate_scene_transition


def test_valid_project_transition():
    validate_project_transition(ProjectStatus.DRAFT, ProjectStatus.INGESTING_SOURCE)


def test_invalid_project_transition():
    with pytest.raises(AppError) as exc:
        validate_project_transition(ProjectStatus.COMPLETED, ProjectStatus.DRAFT)
    assert exc.value.code == "INVALID_PROJECT_STATE"


def test_valid_scene_transition():
    validate_scene_transition(SceneStatus.PLANNED, SceneStatus.READY_FOR_GENERATION)


def test_invalid_scene_transition():
    with pytest.raises(AppError) as exc:
        validate_scene_transition(SceneStatus.APPROVED, SceneStatus.DRAFT)
    assert exc.value.code == "INVALID_SCENE_STATE"
