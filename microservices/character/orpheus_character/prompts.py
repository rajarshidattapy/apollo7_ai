from __future__ import annotations

NORMALIZATION_PROMPT = """
Use the uploaded image as the sole character-design reference.

Create exactly one centered, full-body character in a neutral standing pose,
visible head-to-toe, facing directly toward the camera. Use an eye-level,
orthographic-like character-sheet view on a uniform opaque light-gray
background with soft neutral lighting.

Preserve the subject's identity and design: facial features, expression,
hair or fur, skin tone, body proportions, clothing, footwear, accessories,
materials, color palette, asymmetries, and the visual style of the reference.
Infer only details that are not visible and do so conservatively.

Do not redesign the character. Do not add props, text, borders, scenery,
dramatic lighting, extra people, duplicated body parts, or cropping.
""".strip()


ANGLE_DESCRIPTIONS = {
    "right": "camera on the character's right side, showing the character's right profile (90 degrees)",
    "back": "camera directly behind the character, showing a full back view (180 degrees)",
    "left": "camera on the character's left side, showing the character's left profile (270 degrees)",
    "front_right": "camera halfway between the front and the character's right side (45 degrees)",
    "back_right": "camera halfway between the back and the character's right side (135 degrees)",
    "back_left": "camera halfway between the back and the character's left side (225 degrees)",
    "front_left": "camera halfway between the character's left side and the front (315 degrees)",
}


def angle_prompt(angle: str, reference_roles: tuple[str, ...]) -> str:
    if angle not in ANGLE_DESCRIPTIONS:
        raise ValueError(f"Unsupported angle: {angle}")
    references = ", ".join(reference_roles)
    return f"""
Generate one new character-sheet view using the supplied images as identity
and geometry references. The reference images, in order, are: {references}.

Target view: {ANGLE_DESCRIPTIONS[angle]}.

Keep exactly the same character identity, facial structure, hair or fur,
skin tone, body proportions, neutral standing pose, clothing, footwear,
accessories, materials, color palette, asymmetries, visual style, scale,
framing, eye-level camera, soft neutral lighting, and opaque light-gray
background. Preserve left/right-specific details on the physically correct
side. Show exactly one full body, head-to-toe.

Do not redesign, mirror the character incorrectly, add props, text, borders,
scenery, dramatic lighting, extra people, duplicated parts, or crop the body.
""".strip()
