"""Offline check for the mixing/timing math. Run: python test_pipeline.py"""

import audioop
import json
import math

import pipeline as p


def tone(ms: int, level: int = 8000) -> bytes:
    n = int(p.SR * ms / 1000)
    return b"".join((level if i % 100 < 50 else -level).to_bytes(2, "little", signed=True) for i in range(n))


def main() -> None:
    segments = [(tone(1000), True), (p.silence(250), False), (tone(500), True)]

    spans = p.timeline(segments)
    assert spans == [(0.0, 1.0), (1.25, 1.75)], spans

    cues = [
        {"scene_id": 1, "text": "one", "start": spans[0][0], "end": spans[0][1]},
        {"scene_id": 2, "text": "two", "start": spans[1][0], "end": spans[1][1]},
    ]
    srt = p.build_srt(cues)
    assert "00:00:00,000 --> 00:00:01,000" in srt, srt
    assert "00:00:01,250 --> 00:00:01,750" in srt, srt

    beats = p.build_cue_sheet(cues)
    assert beats == [
        {"beat_id": 1, "scene_id": 1, "start": 0.0, "end": 1.0},
        {"beat_id": 2, "scene_id": 2, "start": 1.25, "end": 1.75},
    ], beats
    # same scene collapses into one beat
    assert len(p.build_cue_sheet([dict(c, scene_id=1) for c in cues])) == 1

    bed = tone(300, 6000)  # shorter than the speech: must loop, not truncate
    speech, background, mixed = p.stems(segments, bed)
    total = sum(len(s) for s, _ in segments)
    assert len(speech) == len(background) == len(mixed) == total, "stems must stay sample-aligned"
    assert audioop.max(mixed, 2) <= 32767

    # the background stem alone: audible in the gap, ducked under speech
    gap = background[2 * p.SR : 2 * p.SR + 2 * 4000]
    under = background[p.SR : p.SR + 2 * 4000]
    assert audioop.rms(gap, 2) > audioop.rms(under, 2), "bed must duck under speech"
    assert audioop.rms(under, 2) > 0, "duck is a dip, not a mute"
    assert audioop.rms(speech[2 * p.SR : 2 * p.SR + 2 * 4000], 2) == 0, "speech stem is silent in gaps"

    # a quiet bed must end up at the same level as a loud one — ducking a raw,
    # un-levelled bed is what made generated ambience inaudible
    loud = p.duck_bed(segments, tone(300, 30000))
    quiet = p.duck_bed(segments, tone(300, 900))
    ratio = audioop.rms(quiet, 2) / max(1, audioop.rms(loud, 2))
    assert 0.8 < ratio < 1.25, f"bed level must not depend on the API's output level (ratio {ratio:.2f})"

    # ...and one loud transient must not drag the whole bed down (peak-normalising did)
    spiky = bytearray(tone(300, 6000))
    spiky[:200] = (32000).to_bytes(2, "little", signed=True) * 100  # a brake screech
    ratio = audioop.rms(p.duck_bed(segments, bytes(spiky)), 2) / max(1, audioop.rms(loud, 2))
    assert 0.7 < ratio < 1.4, f"a transient must not decide the bed's level (ratio {ratio:.2f})"

    # the bed has to land at the level the constants promise, not wherever the API left it.
    # Measure the settled tail of the gap — the head of it is still ramping back up.
    settled = background[2 * (p.SR + 4000) : 2 * (p.SR + 6000)]
    gap_db = 20 * math.log10(max(1, audioop.rms(settled, 2)) / 32768)
    want_db = 20 * math.log10(p.BED_RMS * p.DUCK_GAP / 32768)
    assert abs(gap_db - want_db) < 3, f"bed in gaps should sit near {want_db:.1f} dBFS, got {gap_db:.1f}"

    # the duck must ramp, not step: a hard gain jump at a line boundary is an audible click
    edge = 2 * p.SR  # first speech segment ends here
    win = 2 * int(p.SR * 0.01)  # 10 ms either side
    before = audioop.rms(background[edge - win:edge], 2)
    after = audioop.rms(background[edge:edge + win], 2)
    jump = max(before, after) / max(1, min(before, after))
    assert jump < 2.0, f"duck steps {20 * math.log10(jump):.1f} dB at a boundary — that clicks"

    # each rendered line is edge-faded, so a clip starting mid-waveform can't pop
    line = p.edge_fade(tone(300))
    assert audioop.max(line[:2 * 24], 2) < audioop.max(line[2 * 2000:2 * 2100], 2), "line edges must ramp"

    # short pieces must not be mostly fade: the ramp is capped at a fraction of the length
    flat = tone(2000)
    faded = p._fade(flat)
    n, win = len(flat), 2 * 2400
    edge = (int(n * p.FADE_MAX_FRACTION) + win) & ~1
    assert audioop.rms(faded[:win], 2) < 0.5 * audioop.rms(flat[:win], 2), "head should ramp in"
    assert audioop.rms(faded[edge:edge + win], 2) > 0.95 * audioop.rms(flat[edge:edge + win], 2), \
        "past the ramp the bed must be at full level"
    mid = (n // 2) & ~1
    assert audioop.rms(faded[mid:mid + win], 2) == audioop.rms(flat[mid:mid + win], 2), "middle untouched"

    # no music: background stem empty, mixed == speech
    s2, b2, m2 = p.stems(segments)
    assert b2 == b"" and m2 == s2, "music is optional"
    assert p.prosody({"text": "hi", "emotion": "sad", "intensity": 1.0, "pace": "slow"})[1]["speed"] < 1.0

    scene = p._extract_naive("[SCENE 1]\nMeera: Where were you? I called you.\nHe said nothing.")
    assert len(scene["turns"]) == 3, scene["turns"]
    assert {c["name"] for c in scene["characters"]} == {"Narrator", "Meera"}
    assert scene["turns"][0]["character_id"] != scene["turns"][2]["character_id"]

    # structured screenplay JSON goes straight to Scene JSON — no LLM, nothing dropped
    sp = {
        "screenplay": {
            "title": "T",
            "analysis": {"character_profiles": [{"name": "A", "speaking_style": "gruff",
                                                 "dominant_emotions": ["worry"]}]},
            "scenes": [{
                "sequence_number": 1, "location": "a shed", "dopamine_intensity": 8,
                "narration": [{"text": "Rain fell.", "tone_cue": "nervous"}],
                "dialogue": [{"character_name": "A", "text": "Careful!", "emotional_state": "worried",
                              "reaction": "shouts", "cognitive_beat": None, "tone_cue": "resigned tone",
                              "formatted_line": "[worried] [shouts] [resigned tone] Careful!"}],
            }],
        }
    }
    s = p.extract(json.dumps(sp))
    assert [t["text"] for t in s["turns"]] == ["Rain fell.", "Careful!"], s["turns"]
    assert "[" not in s["turns"][1]["text"], "bracket tags must never reach the TTS text"
    assert s["turns"][1]["emotion"] == "fearful", "worried must fold onto a voiceable emotion"
    assert "shouts" in s["turns"][1]["subtext"], "delivery tags must survive for v3"
    assert s["turns"][1]["intensity"] == 0.8, "dopamine_intensity drives style exaggeration"
    assert {c["name"] for c in s["characters"]} == {"A", "Narrator"}
    assert "shed" in s["background"], s["background"]
    assert p.map_emotion("sorrowful") == "sad" and p.map_emotion("nonsense") == "neutral"

    print("ok")


if __name__ == "__main__":
    main()
