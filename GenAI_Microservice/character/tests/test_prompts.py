from __future__ import annotations

import pytest

from orpheus_character.prompts import NORMALIZATION_PROMPT, angle_prompt


def test_prompts_lock_identity_and_reference_order() -> None:
    assert "sole character-design reference" in NORMALIZATION_PROMPT
    assert "full-body" in NORMALIZATION_PROMPT
    prompt = angle_prompt("back_right", ("right", "back"))
    assert "right, back" in prompt
    assert "135 degrees" in prompt
    assert "physically correct" in prompt
    assert "side." in prompt


def test_unknown_angle_is_rejected() -> None:
    with pytest.raises(ValueError):
        angle_prompt("three_quarter", ("front",))
