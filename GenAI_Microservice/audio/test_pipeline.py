"""Offline check for the mixing/timing math. Run: python test_pipeline.py"""

import audioop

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

    # no music: background stem empty, mixed == speech
    s2, b2, m2 = p.stems(segments)
    assert b2 == b"" and m2 == s2, "music is optional"
    assert p.prosody({"text": "hi", "emotion": "sad", "intensity": 1.0, "pace": "slow"})[1]["speed"] < 1.0

    scene = p._extract_naive("[SCENE 1]\nMeera: Where were you? I called you.\nHe said nothing.")
    assert len(scene["turns"]) == 3, scene["turns"]
    assert {c["name"] for c in scene["characters"]} == {"Narrator", "Meera"}
    assert scene["turns"][0]["character_id"] != scene["turns"][2]["character_id"]

    print("ok")


if __name__ == "__main__":
    main()
