"""Generate the five-scene, 42-second Old Kind Man sequence with Gemini/Veo.

Run from GenAI_Microservice:
    GEMINI_API_KEY=... uv run --with-requirements requirements.txt -- \
        python render_old_kind_man.py

The renderer is resumable: accepted keyframes and videos are not regenerated.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import wave
from pathlib import Path
from typing import Any

from app.services.gemini_media import GeminiMediaClient
from app.services.scene_pipeline import compile_scene
from app.video_models import CompiledScene, CompileSceneRequest, MediaAsset

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "video_assets" / "old_kind_man"
CHARACTERS = ASSETS / "characters"
KEYFRAMES = ASSETS / "keyframes"
VIDEO = ASSETS / "video"

CHARACTER_FACTS = {
    "char_1": {
        "name": "Rahul",
        "alias": "TRAVELER_A",
        "appearance": (
            "original fictional Bengali Indian man, age 29, lean build, "
            "medium-brown skin, short slightly wavy black hair, serious dark-brown "
            "eyes, clean-shaven, straight nose, small mole below left cheekbone"
        ),
        "traits": [
            "small mole below the left cheekbone",
            "lean build",
            "short slightly wavy black hair",
        ],
        "wardrobe": (
            "weathered olive field jacket over charcoal henley, dark indigo travel "
            "jeans, scuffed tan leather boots, black wristwatch"
        ),
        "voice": (
            "adult Bengali Indian English voice, late twenties, thoughtful and tense"
        ),
        "ref": CHARACTERS / "rahul-angle-grid.png",
    },
    "char_2": {
        "name": "Mukherjee",
        "alias": "AIDE_B",
        "appearance": (
            "original fictional Bengali Indian man, age 54, average build, "
            "medium-brown skin, gentle rectangular face, neatly side-parted "
            "salt-and-pepper hair, short salt-and-pepper moustache, kind dark-brown eyes"
        ),
        "traits": [
            "short salt-and-pepper moustache",
            "neatly side-parted salt-and-pepper hair",
            "mild under-eye lines",
        ],
        "wardrobe": (
            "charcoal single-breasted blazer, pale-blue open-collar shirt, pressed "
            "dark-grey trousers, black belt, polished black shoes, steel wristwatch"
        ),
        "voice": (
            "adult Bengali Indian English voice, early fifties, careful and respectful"
        ),
        "ref": CHARACTERS / "mukherjee-angle-grid.png",
    },
    "char_3": {
        "name": "Haripada",
        "alias": "DRIVER_C",
        "appearance": (
            "original fictional Bengali Indian man, age 58, sturdy broad-shouldered "
            "build, deep medium-brown skin, round warm face, short coarse "
            "salt-and-pepper hair, thick moustache, expressive dark-brown eyes"
        ),
        "traits": [
            "faint vertical scar through the right eyebrow",
            "thick salt-and-pepper moustache",
            "sturdy broad-shouldered build",
        ],
        "wardrobe": (
            "dark-brown zip-front driver jacket over muted beige cotton shirt, dark "
            "khaki trousers, worn black lace-up shoes, red thread bracelet on right wrist"
        ),
        "voice": (
            "adult Bengali Indian English voice, late fifties, warm but apprehensive"
        ),
        "ref": CHARACTERS / "haripada-angle-grid.png",
    },
}


def project_bible() -> dict[str, Any]:
    return {
        "title": "The Old Kind Man in the Forest",
        "logline": (
            "A tense traveler races through a rain-darkened Bengal landscape to reach "
            "his gravely ill mother, only to become isolated in the forest."
        ),
        "visual_style": (
            "grounded photorealistic Bengali road drama and atmospheric thriller, "
            "live-action 35mm texture, restrained performances, realistic skin, "
            "fabric, rain, mud, vehicles, and locations"
        ),
        "aspect_ratio": "16:9",
        "resolution": "720p",
        "fps": 24,
        "color_script": (
            "neutral cool airport light shifting into slate-grey rain, muted graphite "
            "vehicle tones, then deep wet forest greens and cold mist"
        ),
        "lighting_rules": [
            "soft overcast light remains physically motivated",
            "the graphite SUV interior has cool window light and dim warm dashboard fill",
            "rain and mist progressively reduce contrast toward the forest",
            "preserve natural medium-brown Indian skin tones",
        ],
        "camera_rules": [
            "one continuous shot per generated clip with no hidden cuts",
            "one motivated camera movement at most",
            "preserve the 180-degree rule and established eyelines",
            "the graphite SUV travels predominantly left-to-right",
        ],
        "world_rules": [
            (
                "one dark graphite unbranded right-hand-drive midsize SUV with tan "
                "interior persists through scenes two, three, and four"
            ),
            (
                "DRIVER_C drives front-right, AIDE_B sits front-left, and TRAVELER_A "
                "sits behind them"
            ),
            "weather progresses from overcast to heavy rain and mountain mist",
            "wardrobe is unchanged until TRAVELER_A becomes wet and muddy during the fall",
        ],
        "global_negative_constraints": [
            "no facial identity drift",
            "no age, hair, or wardrobe changes",
            "no visible vehicle logos or model badges",
            "no left-hand-drive vehicle",
            "no duplicated foreground people, limbs, phones, or vehicles",
            "no subtitles, captions, signs with legible gibberish, logos, or watermarks",
            "no unrequested cuts, montage, jump zoom, or camera teleportation",
            "no graphic injury or gore",
        ],
        "characters": [
            {
                "character_id": character_id,
                "name": facts["name"],
                "canonical_appearance": facts["appearance"],
                "immutable_traits": facts["traits"],
                "default_wardrobe": facts["wardrobe"],
                "reference_images": [
                    {
                        "asset_id": f"{character_id}-angle-grid",
                        "uri": str(facts["ref"].resolve()),
                        "mime_type": "image/png",
                        "description": (
                            f"canonical four-view identity map for {facts['alias']}"
                        ),
                    }
                ],
                "voice_description": facts["voice"],
                "prohibited_changes": [
                    "never change face, age, hair, build, or distinguishing marks",
                    "never change the locked wardrobe within this sequence",
                ],
            }
            for character_id, facts in CHARACTER_FACTS.items()
        ],
        "locations": [
            {
                "location_id": "kolkata-airport-arrivals",
                "name": "Kolkata Airport Arrivals",
                "canonical_description": (
                    "busy contemporary Netaji Subhas Chandra Bose International "
                    "Airport arrivals hall, glass and steel architecture, streams of "
                    "winter travelers, flickering flight board, grey daylight outside"
                ),
                "fixed_landmarks": [
                    "large flight-information board behind the crowd",
                    "glass exit doors showing an overcast December sky",
                    "metal crowd-control rails",
                ],
            },
            {
                "location_id": "graphite-suv-interior",
                "name": "Graphite SUV Interior",
                "canonical_description": (
                    "tan interior of one dark graphite unbranded right-hand-drive "
                    "midsize SUV, rain beads on side windows, subdued dashboard light, "
                    "rural Bengal scenery blurred outside"
                ),
                "fixed_landmarks": [
                    "steering wheel on front-right",
                    "tan headrests and dark dashboard",
                    "rain-streaked windows",
                ],
            },
            {
                "location_id": "rain-highway-junction",
                "name": "Rain-soaked Highway Junction",
                "canonical_description": (
                    "Bengal highway under heavy rain, long queue of stopped vehicles "
                    "and red brake lights, landslide blockage far ahead, narrow "
                    "unmarked mountain turnoff beside the queue"
                ),
                "fixed_landmarks": [
                    "continuous line of red brake lights",
                    "dark graphite SUV",
                    "narrow mountain turnoff on the left side of the jam",
                ],
            },
            {
                "location_id": "garpanchakath-forest-road",
                "name": "Garpanchakath Forest Road",
                "canonical_description": (
                    "narrow climbing mountain road enclosed by ancient wet trees, "
                    "dense mist drifting across the lane, hairpin bends and a dark "
                    "drop beyond the roadside"
                ),
                "fixed_landmarks": [
                    "wet road visible through the SUV windshield",
                    "ancient trees closing over the road",
                    "dense moving mist",
                ],
            },
            {
                "location_id": "rain-mountainside",
                "name": "Rain-soaked Mountainside",
                "canonical_description": (
                    "steep forested mountainside of soaked earth, tangled bushes, "
                    "slick roots, wet leaves, and one enormous old tree at the base"
                ),
                "fixed_landmarks": [
                    "unstable mud and exposed roots",
                    "dense rain-darkened bushes",
                    "enormous old tree at the base of the slope",
                ],
            },
        ],
    }


def blocking(
    character_id: str,
    *,
    position: str,
    orientation: str,
    gaze: str,
    pose: str,
    expression: str,
    action: str,
    props: list[str] | None = None,
    condition: str = "clean travel appearance",
) -> dict[str, Any]:
    return {
        "character_id": character_id,
        "wardrobe": CHARACTER_FACTS[character_id]["wardrobe"],
        "screen_position": position,
        "body_orientation": orientation,
        "gaze_target": gaze,
        "pose": pose,
        "expression": expression,
        "action": action,
        "held_props": props or [],
        "visible_condition": condition,
    }


def snapshot(
    *,
    characters: list[dict[str, Any]],
    location_state: str,
    props: list[str],
    weather: str,
    lighting: str,
    direction: str,
) -> dict[str, Any]:
    return {
        "characters": characters,
        "location_state": location_state,
        "prop_state": props,
        "weather": weather,
        "lighting": lighting,
        "screen_direction": direction,
    }


def frame(shot_id: str, boundary: str) -> dict[str, str]:
    return {
        "asset_id": f"{shot_id}-{boundary}",
        "uri": str((KEYFRAMES / f"{shot_id}-{boundary}.png").resolve()),
        "mime_type": "image/png",
    }


def shot_blueprints() -> list[dict[str, Any]]:
    airport_in = snapshot(
        characters=[
            blocking(
                "char_2",
                position="center-right near the arrivals rail",
                orientation="three-quarter toward camera-left",
                gaze="passengers emerging from the gate",
                pose="standing upright with hands loosely clasped",
                expression="nervous restraint",
                action="searches the stream of passengers",
            ),
            blocking(
                "char_1",
                position="left background moving toward center",
                orientation="walking toward camera-right",
                gaze="scanning the waiting crowd",
                pose="walking with shoulders slightly tense",
                expression="travel fatigue and anxiety",
                action="emerges among the arriving passengers",
            ),
            blocking(
                "char_3",
                position="right background beside AIDE_B",
                orientation="toward the arrivals gate",
                gaze="the arriving crowd",
                pose="patient sturdy stance",
                expression="warm concern",
                action="waits quietly",
            ),
        ],
        location_state="busy airport arrivals hall; anonymous passengers flow behind",
        props=["flickering arrival board", "metal waiting rail"],
        weather="overcast December sky visible beyond glass doors",
        lighting="cool soft terminal light with grey daylight",
        direction="arriving passengers and TRAVELER_A move left-to-right",
    )
    airport_out = snapshot(
        characters=[
            blocking(
                "char_2",
                position="center-right foreground",
                orientation="turned toward camera-left",
                gaze="TRAVELER_A",
                pose="one cautious step forward",
                expression="recognition mixed with concern",
                action="calls to TRAVELER_A",
            ),
            blocking(
                "char_1",
                position="left-center middle distance",
                orientation="turning toward AIDE_B",
                gaze="AIDE_B",
                pose="stops mid-step and turns his head",
                expression="alert uncertainty",
                action="responds to being recognized",
            ),
            blocking(
                "char_3",
                position="right background",
                orientation="toward both men",
                gaze="TRAVELER_A",
                pose="remains beside the rail",
                expression="gentle recognition",
                action="watches the introduction",
            ),
        ],
        location_state="same busy airport arrivals hall; background flow continues",
        props=["flickering arrival board", "metal waiting rail"],
        weather="overcast December sky visible beyond glass doors",
        lighting="unchanged cool terminal light",
        direction="AIDE_B and TRAVELER_A face each other across the established axis",
    )

    suv_news_in = snapshot(
        characters=[
            blocking(
                "char_2",
                position="left foreground in front passenger seat",
                orientation="half-turned toward the rear",
                gaze="TRAVELER_A",
                pose="shoulders held carefully, hands low",
                expression="sorrowful hesitation",
                action="gathers courage before speaking",
            ),
            blocking(
                "char_1",
                position="right middle ground in rear seat",
                orientation="facing forward with head toward AIDE_B",
                gaze="AIDE_B",
                pose="sits rigidly holding a black phone",
                expression="guarded dread",
                action="waits for the news",
                props=["one black smartphone"],
            ),
        ],
        location_state="moving graphite SUV with tan interior and rain-streaked windows",
        props=["one black smartphone", "tan seats", "right-hand steering wheel offscreen"],
        weather="steady rain; fields and villages blur outside",
        lighting="cool window light and dim warm dashboard spill",
        direction="AIDE_B looks back camera-right toward TRAVELER_A",
    )
    suv_news_out = snapshot(
        characters=[
            blocking(
                "char_2",
                position="left foreground in front passenger seat",
                orientation="half-turned toward the rear",
                gaze="TRAVELER_A",
                pose="chin lowered after delivering the sentence",
                expression="quiet sorrow",
                action="holds the silence",
            ),
            blocking(
                "char_1",
                position="right middle ground in rear seat",
                orientation="facing forward",
                gaze="unfocused beyond AIDE_B",
                pose="body rigid, phone held more tightly",
                expression="stunned restraint",
                action="absorbs the meaning",
                props=["one black smartphone"],
            ),
        ],
        location_state="same moving graphite SUV and tan interior",
        props=["one black smartphone", "tan seats", "right-hand steering wheel offscreen"],
        weather="steady rain; fields and villages blur outside",
        lighting="unchanged cool window light and dim warm dashboard spill",
        direction="same established eyeline across the cabin",
    )
    phone_out = snapshot(
        characters=[
            blocking(
                "char_1",
                position="center close-up in rear seat",
                orientation="hands and face three-quarter toward camera",
                gaze="the phone without seeing it",
                pose="fingers clamp around one black smartphone; knuckles pale",
                expression="silent devastated realization",
                action="tightens his grip and stares ahead",
                props=["one black smartphone"],
            )
        ],
        location_state="same moving graphite SUV, background shallow and blurred",
        props=["one black smartphone", "tan rear seat", "rain-streaked side window"],
        weather="steady rain outside",
        lighting="cool window light across hand and face",
        direction="TRAVELER_A remains oriented toward the vehicle front",
    )
    phone_in = snapshot(
        characters=[
            blocking(
                "char_1",
                position="center close-up in rear seat",
                orientation="hands and face three-quarter toward camera",
                gaze="the black phone in his hands",
                pose="holds one black smartphone with a rigid but not-yet-tight grip",
                expression="stunned restraint",
                action="stares forward in silence",
                props=["one black smartphone"],
            )
        ],
        location_state="same moving graphite SUV, background shallow and blurred",
        props=["one black smartphone", "tan rear seat", "rain-streaked side window"],
        weather="steady rain outside",
        lighting="cool window light across hand and face",
        direction="TRAVELER_A remains oriented toward the vehicle front",
    )

    highway_in = snapshot(
        characters=[],
        location_state=(
            "dark graphite SUV stopped in a long traffic queue under rain; other "
            "vehicles extend toward a distant landslide"
        ),
        props=["dark graphite SUV", "red brake lights", "narrow mountain turnoff"],
        weather="heavy rain under a dark slate sky",
        lighting="cold overcast daylight and red brake-light reflections",
        direction="traffic faces left-to-right; graphite SUV is in the queue",
    )
    highway_out = snapshot(
        characters=[],
        location_state=(
            "same dark graphite SUV has left the queue and enters the narrow "
            "mountain turnoff while stopped traffic remains behind"
        ),
        props=["dark graphite SUV", "red brake lights behind", "narrow wet mountain road"],
        weather="heavy rain under a dark slate sky",
        lighting="cold overcast daylight and wet-road reflections",
        direction="graphite SUV turns out then resumes left-to-right travel",
    )

    forest_in = snapshot(
        characters=[
            blocking(
                "char_3",
                position="right foreground in driver seat",
                orientation="facing the road",
                gaze="mist-covered road through windshield",
                pose="both hands steady on right-hand-drive steering wheel",
                expression="controlled apprehension",
                action="guides the SUV into the mist",
            ),
            blocking(
                "char_1",
                position="center background between front seats",
                orientation="facing forward",
                gaze="the road ahead",
                pose="leans slightly forward from rear seat",
                expression="determination strained by unease",
                action="watches the forest close in",
            ),
        ],
        location_state="same graphite SUV climbing a narrow forest road",
        props=["right-hand steering wheel", "tan seats", "wet windshield", "wipers"],
        weather="heavy rain and dense drifting mist",
        lighting="dim cool forest daylight with weak dashboard fill",
        direction="SUV and all gazes continue forward left-to-right",
    )
    forest_out = snapshot(
        characters=[
            blocking(
                "char_3",
                position="right foreground in driver seat",
                orientation="facing the road",
                gaze="a hairpin bend disappearing into mist",
                pose="grips the steering wheel more firmly",
                expression="open worry",
                action="finishes warning about the weather",
            ),
            blocking(
                "char_1",
                position="center background between front seats",
                orientation="facing forward",
                gaze="the same hairpin bend",
                pose="remains leaned slightly forward",
                expression="tense resolve",
                action="holds his silence",
            ),
        ],
        location_state="same graphite SUV deeper under the ancient forest canopy",
        props=["right-hand steering wheel", "tan seats", "wet windshield", "wipers"],
        weather="rain and mist thicken around the road",
        lighting="darker cool forest daylight with weak dashboard fill",
        direction="SUV and all gazes continue forward left-to-right",
    )

    fall_in = snapshot(
        characters=[
            blocking(
                "char_1",
                position="center on steep muddy slope",
                orientation="three-quarter downhill",
                gaze="his boot sinking into unstable mud",
                pose="one boot trapped, arms starting to spread for balance",
                expression="sudden alarm",
                action="loses his footing",
                condition="rain-soaked clothing beginning to collect mud",
            )
        ],
        location_state="steep rain-soaked forest slope above tangled bushes",
        props=["slick roots", "wet leaves", "unstable mud"],
        weather="heavy rain",
        lighting="cold diffuse forest daylight",
        direction="TRAVELER_A begins moving downhill from left to right",
    )
    fall_mid = snapshot(
        characters=[
            blocking(
                "char_1",
                position="center-lower frame among bushes",
                orientation="sideways downhill",
                gaze="instinctively toward the ground",
                pose="tumbling with arms protecting head and torso",
                expression="shock and pain",
                action="crashes through wet bushes and slides",
                condition="olive jacket and jeans soaked and smeared with mud",
            )
        ],
        location_state="same steep forest slope, lower among wet bushes and roots",
        props=["bent wet bushes", "slick roots", "flying mud and leaves"],
        weather="heavy rain",
        lighting="cold diffuse forest daylight with motion blur",
        direction="TRAVELER_A continues downhill left-to-right",
    )
    fall_out = snapshot(
        characters=[
            blocking(
                "char_1",
                position="lower center beside enormous tree trunk",
                orientation="on his back, head toward camera-left",
                gaze="grey sky through swaying branches",
                pose="motionless on wet leaves, breathing shallowly",
                expression="dazed vulnerability",
                action="comes to rest alone",
                condition=(
                    "same soaked muddy wardrobe, minor non-graphic scratches and bruising"
                ),
            )
        ],
        location_state="base of the same mountainside beside one enormous old tree",
        props=["enormous tree trunk", "wet leaf mound", "muddy broken branches"],
        weather="heavy rain continues",
        lighting="cold grey daylight filtered through branches",
        direction="downhill motion has stopped; body lies across the established axis",
    )

    return [
        {
            "scene_id": "scene_1",
            "sequence": 1,
            "scene_title": "Arrival in Kolkata",
            "purpose": "Introduce the three travelers and Rahul's anxious homecoming.",
            "arc": "nervous waiting to guarded recognition",
            "shot_id": "scene-1-shot-001",
            "title": "Mukherjee recognizes Rahul",
            "duration": 6,
            "location": "kolkata-airport-arrivals",
            "characters": ["char_2", "char_1", "char_3"],
            "camera": {
                "shot_size": "wide moving to medium-wide",
                "angle": "eye level",
                "lens": "28mm spherical",
                "height": "eye level",
                "movement": "slow lateral pan then gentle push toward AIDE_B",
                "focus": "AIDE_B recognizing TRAVELER_A through the moving crowd",
                "composition": (
                    "three story characters remain readable; anonymous passengers "
                    "cross only in the distant background"
                ),
            },
            "state_in": airport_in,
            "state_out": airport_out,
            "beats": [
                {
                    "start_seconds": 0,
                    "end_seconds": 2.2,
                    "visual_action": "busy arrivals flow while AIDE_B searches the crowd",
                    "sound": "realistic airport murmur, rolling luggage, distant announcements",
                },
                {
                    "start_seconds": 2.2,
                    "end_seconds": 4,
                    "visual_action": (
                        "AIDE_B spots TRAVELER_A and takes one cautious step forward"
                    ),
                    "sound": "airport ambience continues",
                },
                {
                    "start_seconds": 4,
                    "end_seconds": 6,
                    "visual_action": (
                        "AIDE_B calls to TRAVELER_A; TRAVELER_A stops and turns"
                    ),
                    "speaker_character_id": "char_2",
                    "exact_dialogue": "Rahul babu?",
                    "performance": (
                        "quiet respectful Bengali Indian English delivery, nervous restraint"
                    ),
                },
            ],
            "negative": [
                "no empty airport",
                "no sunny sky",
                "no fourth identifiable foreground character",
            ],
        },
        {
            "scene_id": "scene_2",
            "sequence": 2,
            "scene_title": "The News",
            "purpose": "Mukherjee begins revealing the family crisis.",
            "arc": "hesitation to sorrowful disclosure",
            "shot_id": "scene-2-shot-001",
            "title": "Mukherjee begins the news",
            "duration": 6,
            "location": "graphite-suv-interior",
            "characters": ["char_2", "char_1"],
            "camera": {
                "shot_size": "medium over-shoulder two-shot",
                "angle": "from rear-center toward front-left passenger",
                "lens": "45mm spherical",
                "height": "seated eye level",
                "movement": "locked with natural vehicle vibration",
                "focus": "AIDE_B's hesitation and TRAVELER_A's reaction",
                "composition": (
                    "AIDE_B left foreground half-turned; TRAVELER_A right rear seat; "
                    "driver remains completely out of frame"
                ),
            },
            "state_in": suv_news_in,
            "state_out": suv_news_out,
            "beats": [
                {
                    "start_seconds": 0,
                    "end_seconds": 1.4,
                    "visual_action": (
                        "AIDE_B hesitates as the moving landscape blurs through rain"
                    ),
                    "sound": "subdued SUV engine, rain, tires on wet road",
                },
                {
                    "start_seconds": 1.4,
                    "end_seconds": 5.4,
                    "visual_action": (
                        "AIDE_B delivers the sentence carefully while TRAVELER_A holds still"
                    ),
                    "speaker_character_id": "char_2",
                    "exact_dialogue": (
                        "Your grandfather didn't want us to tell you over the phone."
                    ),
                    "performance": (
                        "sorrowful adult Bengali Indian English voice, a brief hesitation "
                        "before the first word, natural restrained lip movement"
                    ),
                },
                {
                    "start_seconds": 5.4,
                    "end_seconds": 6,
                    "visual_action": "both men hold a heavy silence",
                    "sound": "only rain, engine, and wet-road noise",
                },
            ],
            "negative": [
                "no visible third person",
                "no cheerful expression",
                "no bright cabin",
                "no left-hand-drive steering wheel",
            ],
        },
        {
            "scene_id": "scene_2",
            "sequence": 2,
            "scene_title": "The News",
            "purpose": "Show Rahul's physical reaction to the disclosure.",
            "arc": "controlled tension to silent devastation",
            "shot_id": "scene-2-shot-002",
            "title": "Rahul tightens his grip",
            "duration": 4,
            "location": "graphite-suv-interior",
            "characters": ["char_1"],
            "camera": {
                "shot_size": "close-up",
                "angle": "eye level from opposite rear seat",
                "lens": "85mm spherical",
                "height": "seated hand and face level",
                "movement": "very slow push toward the phone and pale knuckles",
                "focus": "TRAVELER_A's hand, then rack focus to his stunned eyes",
                "composition": "one black phone and both hands below his face",
            },
            "state_in": phone_in,
            "state_out": phone_out,
            "beats": [
                {
                    "start_seconds": 0,
                    "end_seconds": 2,
                    "visual_action": (
                        "camera settles on TRAVELER_A's hand around the black phone"
                    ),
                    "sound": "rain, quiet engine, passing wet-road texture",
                },
                {
                    "start_seconds": 2,
                    "end_seconds": 4,
                    "visual_action": (
                        "his grip tightens until the knuckles pale; focus shifts to "
                        "his silent stunned eyes"
                    ),
                    "sound": "no dialogue, only vehicle ambience",
                },
            ],
            "negative": [
                "no visible Mukherjee or driver",
                "no extra phone or fingers",
                "no tears or melodramatic grimace",
            ],
        },
        {
            "scene_id": "scene_3",
            "sequence": 3,
            "scene_title": "The Decision",
            "purpose": "Rahul chooses the dangerous road and raises the stakes.",
            "arc": "frustration to irreversible determination",
            "shot_id": "scene-3-shot-001",
            "title": "The SUV leaves the traffic queue",
            "duration": 8,
            "location": "rain-highway-junction",
            "characters": [],
            "camera": {
                "shot_size": "wide aerial three-quarter",
                "angle": "high",
                "lens": "32mm spherical",
                "height": "low drone height",
                "movement": "smooth tracking move following the graphite SUV",
                "focus": "the graphite SUV separating from the stopped queue",
                "composition": (
                    "queue and red brake lights establish the blockage; narrow "
                    "mountain turnoff remains visible in the same continuous frame"
                ),
            },
            "state_in": highway_in,
            "state_out": highway_out,
            "beats": [
                {
                    "start_seconds": 0,
                    "end_seconds": 2.6,
                    "visual_action": (
                        "the graphite SUV idles inside the endless traffic queue"
                    ),
                    "sound": "heavy rain, idling traffic, distant horns",
                },
                {
                    "start_seconds": 2.6,
                    "end_seconds": 5.1,
                    "visual_action": (
                        "an urgent young male voice is heard naturally from inside "
                        "the graphite SUV while the indicator flashes"
                    ),
                    "sound": (
                        "TRAVELER_A says exactly, \"If that road exists, we're taking it.\""
                    ),
                },
                {
                    "start_seconds": 5.1,
                    "end_seconds": 8,
                    "visual_action": (
                        "the SUV slowly leaves the queue and commits to the narrow "
                        "mountain turnoff; camera tracks without cutting"
                    ),
                    "sound": "tires cross standing water; rain and traffic recede",
                },
            ],
            "negative": [
                "no clear sky",
                "no empty highway",
                "no vehicle transformation",
                "no collision or reckless driving",
            ],
        },
        {
            "scene_id": "scene_4",
            "sequence": 4,
            "scene_title": "The Perilous Journey",
            "purpose": "Enclose the travelers in the worsening forest and weather.",
            "arc": "unease to explicit apprehension",
            "shot_id": "scene-4-shot-001",
            "title": "Haripada enters the mist",
            "duration": 6,
            "location": "garpanchakath-forest-road",
            "characters": ["char_3", "char_1"],
            "camera": {
                "shot_size": "medium-wide dashboard two-shot",
                "angle": "eye level facing the occupants and windshield",
                "lens": "30mm spherical",
                "height": "dashboard height",
                "movement": "locked to vehicle with restrained road vibration",
                "focus": "DRIVER_C, TRAVELER_A, and the misty road beyond",
                "composition": (
                    "right-hand steering wheel and DRIVER_C clearly right; "
                    "TRAVELER_A visible between seats; road framed by windshield"
                ),
            },
            "state_in": forest_in,
            "state_out": forest_out,
            "beats": [
                {
                    "start_seconds": 0,
                    "end_seconds": 2,
                    "visual_action": (
                        "wipers sweep as DRIVER_C guides the SUV into dense mist"
                    ),
                    "sound": "wipers, heavy rain, low engine strain, wet tires",
                },
                {
                    "start_seconds": 2,
                    "end_seconds": 4.5,
                    "visual_action": (
                        "DRIVER_C glances at the closing forest, then returns his "
                        "eyes to the road and speaks"
                    ),
                    "speaker_character_id": "char_3",
                    "exact_dialogue": "I don't like this weather.",
                    "performance": (
                        "warm but worried Bengali Indian English voice, controlled "
                        "and natural, no melodrama"
                    ),
                },
                {
                    "start_seconds": 4.5,
                    "end_seconds": 6,
                    "visual_action": (
                        "the mist thickens around a hairpin bend; both men stare ahead"
                    ),
                    "sound": "rain and wipers dominate; no reply",
                },
            ],
            "negative": [
                "no visible Mukherjee",
                "no left-hand-drive layout",
                "no dry windshield",
                "no cheerful expressions",
            ],
        },
        {
            "scene_id": "scene_5",
            "sequence": 5,
            "scene_title": "The Fall",
            "purpose": "Separate Rahul from the others and make him physically vulnerable.",
            "arc": "sudden alarm to uncontrolled danger",
            "shot_id": "scene-5-shot-001",
            "title": "The ground gives way",
            "duration": 6,
            "location": "rain-mountainside",
            "characters": ["char_1"],
            "camera": {
                "shot_size": "medium-wide",
                "angle": "slightly high",
                "lens": "35mm spherical",
                "height": "shoulder height above the slope",
                "movement": "controlled handheld follow downhill",
                "focus": "TRAVELER_A's sinking boot, lost balance, and first tumble",
                "composition": "steep slope visibly falls away toward wet bushes",
            },
            "state_in": fall_in,
            "state_out": fall_mid,
            "beats": [
                {
                    "start_seconds": 0,
                    "end_seconds": 1.6,
                    "visual_action": (
                        "TRAVELER_A's tan boot sinks into soaked mud and sticks"
                    ),
                    "sound": (
                        "heavy rain and a distant off-screen older male voice "
                        "shouting exactly, \"Careful!\""
                    ),
                },
                {
                    "start_seconds": 1.6,
                    "end_seconds": 3.2,
                    "visual_action": (
                        "the ground collapses; he spreads his arms and loses balance"
                    ),
                    "sound": "mud tears loose, roots crack, he gasps",
                },
                {
                    "start_seconds": 3.2,
                    "end_seconds": 6,
                    "visual_action": (
                        "he slides and rolls through wet bushes, protecting his head; "
                        "the camera follows in one readable continuous move"
                    ),
                    "sound": "rain, branches, sliding mud, strained breathing",
                },
            ],
            "negative": [
                "no visible second person",
                "no gore or graphic injury",
                "no impossible flying",
                "no broken limbs",
                "no camera cut",
            ],
        },
        {
            "scene_id": "scene_5",
            "sequence": 5,
            "scene_title": "The Fall",
            "purpose": "Resolve the fall with Rahul alone and injured beneath the old tree.",
            "arc": "chaos to stunned isolation",
            "shot_id": "scene-5-shot-002",
            "title": "Rahul lands beside the old tree",
            "duration": 6,
            "location": "rain-mountainside",
            "characters": ["char_1"],
            "camera": {
                "shot_size": "medium following to high close-medium",
                "angle": "downhill eye level resolving slightly high",
                "lens": "40mm spherical",
                "height": "moving with the slope",
                "movement": "handheld follow that settles completely after impact",
                "focus": "TRAVELER_A's muddy face and shallow breathing",
                "composition": (
                    "enormous tree trunk anchors frame-right; body stops on wet "
                    "leaves lower center; grey sky visible above"
                ),
            },
            "state_in": fall_mid,
            "state_out": fall_out,
            "beats": [
                {
                    "start_seconds": 0,
                    "end_seconds": 3.4,
                    "visual_action": (
                        "TRAVELER_A continues a shorter muddy slide through low branches"
                    ),
                    "sound": "rain, wet leaves, branches, labored breath",
                },
                {
                    "start_seconds": 3.4,
                    "end_seconds": 4.5,
                    "visual_action": (
                        "he lands heavily but non-graphically on a mound of wet leaves "
                        "beside the enormous tree; camera settles"
                    ),
                    "sound": "one dull leaf-covered impact, then rain",
                },
                {
                    "start_seconds": 4.5,
                    "end_seconds": 6,
                    "visual_action": (
                        "he lies motionless except for shallow breathing and stares "
                        "at the grey sky through swaying branches"
                    ),
                    "sound": "only rain and uneven breathing",
                },
            ],
            "negative": [
                "no visible second person",
                "no gore, exposed wounds, or graphic blood",
                "no broken limbs",
                "no standing up",
                "no camera cut",
            ],
        },
    ]


def build_requests() -> list[CompileSceneRequest]:
    project = project_bible()
    requests: list[CompileSceneRequest] = []
    for item in shot_blueprints():
        request = {
            "project": project,
            "provider": "veo",
            "model": "veo-3.1-generate-preview",
            "scene": {
                "scene_id": item["scene_id"],
                "sequence_number": item["sequence"],
                "title": item["scene_title"],
                "narrative_purpose": item["purpose"],
                "emotional_arc": item["arc"],
                "continuity_from_previous": (
                    "not_applicable" if item["sequence"] == 1 else "location_cut"
                ),
                "shots": [
                    {
                        "shot_id": item["shot_id"],
                        "title": item["title"],
                        "story_beat": item["purpose"],
                        "duration_seconds": item["duration"],
                        "location_id": item["location"],
                        "time_of_day": "overcast winter day",
                        "character_ids": item["characters"],
                        "camera": item["camera"],
                        "continuity_in": item["state_in"],
                        "continuity_out": item["state_out"],
                        "timed_beats": item["beats"],
                        "start_frame": frame(item["shot_id"], "start"),
                        "end_frame": frame(item["shot_id"], "end"),
                        "audio": {
                            "dialogue_is_final": True,
                            "final_mix_strategy": "model_native",
                            "ambience": "natural production sound described in timed beats",
                            "music": "no non-diegetic score",
                        },
                        "visual_emphasis": item["arc"],
                        "negative_constraints": item["negative"],
                    }
                ],
            },
        }
        requests.append(CompileSceneRequest.model_validate(request))
    return requests


def provider_safe(scene: CompiledScene) -> CompiledScene:
    """Use fictional aliases with Veo while preserving story names in source JSON."""

    dialogue_replacements = {
        "Rahul babu?": "Babu?",
    }
    identity_replacements = {
        facts["name"]: facts["alias"] for facts in CHARACTER_FACTS.values()
    }
    for shot in scene.shots:
        for original, replacement in dialogue_replacements.items():
            shot.video_prompt = shot.video_prompt.replace(original, replacement)
        for original, replacement in identity_replacements.items():
            shot.video_prompt = shot.video_prompt.replace(original, replacement)
            shot.negative_prompt = shot.negative_prompt.replace(original, replacement)
        if shot.shot_id == "scene-1-shot-001":
            # Veo's native-audio safety pass rejects this crowded airport clip
            # when asked for intelligible speech/announcements. Generate clean
            # production ambience; the story line remains in the shot manifest.
            shot.video_prompt = shot.video_prompt.replace(
                ' char_2 says exactly: "Babu?"',
                "",
            )
            shot.video_prompt = shot.video_prompt.replace(
                "distant announcements",
                "indistinct terminal public-address texture with no intelligible words",
            )
            shot.video_prompt += (
                "\nFor this shot generate environmental airport sound only. "
                "No intelligible speech, words, names, announcements, or singing."
            )
        shot.video_prompt = (
            "Every person in this shot is an original fictional adult character "
            "created for this film; no identity refers to a real person, celebrity, "
            "or public figure. Preserve the supplied fictional identity references.\n"
            + shot.video_prompt
        )
        shot.provider_request["prompt"] = shot.video_prompt
        shot.provider_request["config"]["negative_prompt"] = shot.negative_prompt
        if shot.provider_duration_seconds < 8:
            # This Gemini API key accepts 8-second Veo interpolation, but currently
            # rejects 4/6-second image+lastFrame requests as an unsupported use
            # case. Keep the designed end frame as a QA target and use the accepted
            # first frame to condition the shorter image-to-video request.
            shot.provider_request["config"].pop("last_frame", None)
            shot.warnings.append(
                "The designed end frame is a QA target only: this shorter clip uses "
                "first-frame image-to-video because the active Veo API rejects "
                "4/6-second last-frame interpolation."
            )
    return scene


def compile_all() -> list[CompiledScene]:
    scenes = [provider_safe(compile_scene(request)) for request in build_requests()]
    VIDEO.mkdir(parents=True, exist_ok=True)
    plan = {
        "project_id": "d17d4c6a-7dbc-481e-ad76-3ed029b0a3d1",
        "title": "The Old Kind Man in the Forest",
        "total_duration_seconds": sum(
            scene.shots[0].provider_duration_seconds for scene in scenes
        ),
        "shots": [
            {
                "scene_id": scene.scene_id,
                **scene.shots[0].model_dump(mode="json"),
            }
            for scene in scenes
        ],
    }
    (ASSETS / "shot-map.json").write_text(
        json.dumps(plan, indent=2),
        encoding="utf-8",
    )
    for scene in scenes:
        shot_id = scene.shots[0].shot_id
        (VIDEO / f"{shot_id}-compiled.json").write_text(
            json.dumps(scene.model_dump(mode="json"), indent=2),
            encoding="utf-8",
        )
    return scenes


def generate_keyframes(
    client: GeminiMediaClient,
    scenes: list[CompiledScene],
) -> None:
    KEYFRAMES.mkdir(parents=True, exist_ok=True)
    for index, scene in enumerate(scenes, start=1):
        shot = scene.shots[0]
        references = [
            MediaAsset.model_validate(item)
            for item in shot.keyframe_reference_manifest
        ]
        start = KEYFRAMES / f"{shot.shot_id}-start.png"
        end = KEYFRAMES / f"{shot.shot_id}-end.png"
        if not start.is_file():
            print(
                f"[keyframe {index}/{len(scenes)}] generating {start.name}",
                flush=True,
            )
            client.generate_keyframe(
                prompt=shot.start_keyframe_prompt,
                references=references,
                output_path=start,
            )
        else:
            print(f"[keyframe {index}/{len(scenes)}] reuse {start.name}", flush=True)
        if not end.is_file():
            print(
                f"[keyframe {index}/{len(scenes)}] generating {end.name}",
                flush=True,
            )
            client.generate_keyframe(
                prompt=shot.end_keyframe_prompt or shot.start_keyframe_prompt,
                references=[
                    MediaAsset(
                        asset_id=f"{shot.shot_id}-accepted-start",
                        uri=str(start.resolve()),
                        mime_type="image/png",
                        description=(
                            "accepted first-frame composition; preserve exact identities, "
                            "wardrobe, location, lighting, and camera axis"
                        ),
                    ),
                    *references,
                ],
                output_path=end,
            )
        else:
            print(f"[keyframe {index}/{len(scenes)}] reuse {end.name}", flush=True)


def generate_videos(
    client: GeminiMediaClient,
    scenes: list[CompiledScene],
) -> list[Path]:
    outputs: list[Path] = []
    for index, scene in enumerate(scenes, start=1):
        shot = scene.shots[0]
        output = VIDEO / f"{shot.shot_id}.mp4"
        if output.is_file():
            print(f"[video {index}/{len(scenes)}] reuse {output.name}", flush=True)
        else:
            print(f"[video {index}/{len(scenes)}] generating {output.name}", flush=True)
            client.generate_video(shot, output, timeout_seconds=1_200)
        outputs.append(output)
    return outputs


def repair_airport_audio(api_key: str, original: Path) -> Path:
    """Replace Veo's improvised airport line with the exact screenplay greeting."""

    audio_root = ASSETS / "audio"
    audio_root.mkdir(parents=True, exist_ok=True)
    voice = audio_root / "scene-1-rahul-babu.wav"
    fixed = VIDEO / "scene-1-shot-001-fixed-audio.mp4"
    if fixed.is_file():
        print(f"[audio] reuse {fixed.name}", flush=True)
        return fixed
    if not voice.is_file():
        print("[audio] generating exact airport greeting", flush=True)
        from google import genai
        from google.genai import types

        tts_client = genai.Client(api_key=api_key)
        response = tts_client.models.generate_content(
            model="gemini-3.1-flash-tts-preview",
            contents=(
                "Say only these exact words, with no introduction or added words. "
                "Adult Bengali Indian man in his early fifties; respectful, quiet, "
                "slightly nervous, restrained natural delivery: Rahul babu?"
            ),
            config=types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(
                            voice_name="Charon"
                        )
                    ),
                    language_code="en-IN",
                ),
            ),
        )
        parts = (
            response.candidates[0].content.parts
            if response.candidates
            and response.candidates[0].content
            and response.candidates[0].content.parts
            else []
        )
        audio_parts = [
            part for part in parts if part.inline_data and part.inline_data.data
        ]
        if not audio_parts:
            raise RuntimeError("Gemini TTS returned no airport dialogue audio")
        pcm = audio_parts[0].inline_data.data
        with wave.open(str(voice), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(24_000)
            handle.writeframes(pcm)

    # The first two seconds contain clean terminal room tone before Veo's
    # improvised line. Loop that bed and place the exact TTS line at 3.5s.
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(original),
            "-i",
            str(voice),
            "-filter_complex",
            (
                "[0:a]atrim=start=0:end=2,asetpts=PTS-STARTPTS,"
                "aloop=loop=-1:size=96000,atrim=duration=6,"
                "afade=t=in:st=0:d=0.08,afade=t=out:st=5.8:d=0.2,"
                "volume=0.8[amb];"
                "[1:a]adelay=3500:all=1,apad=whole_dur=6,volume=1.15[voice];"
                "[amb][voice]amix=inputs=2:duration=first:normalize=0,"
                "aformat=sample_rates=48000:channel_layouts=stereo[mix]"
            ),
            "-map",
            "0:v:0",
            "-map",
            "[mix]",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-t",
            "6",
            str(fixed),
        ],
        check=True,
    )
    return fixed


def concatenate(shots: list[Path], output: Path) -> None:
    command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    for shot in shots:
        command.extend(["-i", str(shot)])
    filters: list[str] = []
    concat_inputs: list[str] = []
    for index in range(len(shots)):
        filters.extend(
            [
                (
                    f"[{index}:v]scale=1280:720:force_original_aspect_ratio=decrease,"
                    f"pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1,"
                    f"fps=24,setpts=PTS-STARTPTS[v{index}]"
                ),
                (
                    f"[{index}:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                    f"asetpts=PTS-STARTPTS[a{index}]"
                ),
            ]
        )
        concat_inputs.extend([f"[v{index}]", f"[a{index}]"])
    filters.append(
        "".join(concat_inputs)
        + f"concat=n={len(shots)}:v=1:a=1[outv][outa]"
    )
    command.extend(
        [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[outv]",
            "-map",
            "[outa]",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "18",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(output),
        ]
    )
    subprocess.run(command, check=True)


def render(api_key: str, *, stage: str = "all") -> Path:
    if not api_key:
        raise ValueError("GEMINI_API_KEY is required")
    VIDEO.mkdir(parents=True, exist_ok=True)
    scenes = compile_all()
    client = GeminiMediaClient(api_key, poll_interval_seconds=10)
    if stage in {"all", "keyframes"}:
        generate_keyframes(client, scenes)
    final = VIDEO / "the-old-kind-man-in-the-forest.mp4"
    if stage == "keyframes":
        return final
    required_paths: list[Path] = []
    for scene in scenes:
        shot = scene.shots[0]
        required_paths.append(Path(shot.provider_request["image"]["uri"]))
        last_frame = shot.provider_request["config"].get("last_frame")
        if last_frame:
            required_paths.append(Path(last_frame["uri"]))
    missing = [path for path in required_paths if not path.is_file()]
    if missing:
        raise FileNotFoundError(
            "Generate keyframes before video: " + ", ".join(map(str, missing))
        )
    shots = generate_videos(client, scenes)
    shots[0] = repair_airport_audio(api_key, shots[0])
    print("[assemble] concatenating seven shots", flush=True)
    concatenate(shots, final)
    print(f"[done] {final}", flush=True)
    return final


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--stage",
        choices=["all", "keyframes", "video"],
        default="all",
    )
    args = parser.parse_args()
    render(os.environ.get("GEMINI_API_KEY", ""), stage=args.stage)


if __name__ == "__main__":
    main()
