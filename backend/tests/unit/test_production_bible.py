from uuid import uuid4

from app.domain.continuity import NegativeConstraints, SceneVisualPackage
from app.domain.enums import AspectRatio, RealismLevel, VisualMedium
from app.domain.production_bible import ProjectProductionBible, StyleBible
from app.integrations.media_service.schemas import MediaGenerationInput


def test_negative_constraints_prompt_lines():
    lines = NegativeConstraints().as_prompt_lines()
    assert "no identity drift" in lines
    assert "no rendered captions or subtitles" in lines


def test_media_input_merges_negative_prompt():
    media = MediaGenerationInput(
        prompt="test",
        negative_prompt="blurry, low-res",
        negative_constraints=NegativeConstraints(custom=["no text overlays"]),
    )
    merged = media.build_negative_prompt()
    assert "blurry" in merged
    assert "no identity drift" in merged
    assert "no text overlays" in merged


def test_project_production_bible_defaults():
    bible = ProjectProductionBible(
        project_id=uuid4(),
        style=StyleBible(
            visual_medium=VisualMedium.CINEMATIC_LIVE_ACTION,
            realism=RealismLevel.REALISTIC,
            aspect_ratio=AspectRatio.WIDESCREEN_16_9,
            palette=["wet asphalt grey", "amber brake lights"],
            lighting_rules=["overcast softbox sky", "practical headlights only at night"],
            camera_grammar=["motivated handheld in forest road", "locked-off interiors"],
        ),
    )
    assert bible.style.aspect_ratio == AspectRatio.WIDESCREEN_16_9
    assert "no extra people" in bible.global_negative_constraints


def test_scene_visual_package_roundtrip():
    package = SceneVisualPackage(location_name="Garpanchakath forest road")
    raw = package.model_dump(mode="json")
    restored = SceneVisualPackage.model_validate(raw)
    assert restored.location_name == "Garpanchakath forest road"
    assert restored.negative_constraints.no_identity_drift is True
