"""Offline check for the mixing/timing math. Run: python test_pipeline.py"""

import audioop
import json
import math
import pathlib
import tempfile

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
    # Measured in a gap long enough for the release to settle AND for the lookahead dip
    # into the next line to stay clear: a 250 ms gap never reaches full level, by design.
    roomy = p.duck_bed([(tone(1000), True), (p.silence(1500), False), (tone(500), True)], tone(300, 6000))
    settled = roomy[2 * int(p.SR * 1.6) : 2 * int(p.SR * 1.8)]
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

    # --- two-track background: cues land on the real timeline ---
    ids = ["a", "b", "c"]
    anchors = {"a": 0, "b": 2 * p.SR * 2, "c": 2 * p.SR * 4}  # 0s, 2s, 4s
    total = 2 * p.SR * 6  # 6 s
    sfx_calls = []

    def fake_sfx(prompt, seconds, loop=False):
        sfx_calls.append((prompt, round(seconds, 1), loop))
        return tone(int(seconds * 1000), 8000)

    real, p.sound_effect = p.sound_effect, fake_sfx
    try:
        ambience_layer, events_layer = p.build_background(
            [
                {"type": "ambience", "prompt": "room", "anchor_line_id": "a"},
                {"type": "ambience", "prompt": "street", "anchor_line_id": "c"},
                {"type": "event", "prompt": "door slam", "anchor_line_id": "b", "duration_seconds": 1},
            ],
            anchors,
            total,
        )
    finally:
        p.sound_effect = real

    assert len(ambience_layer) == len(events_layer) == total, "layers must match the dialogue length"
    assert [c[2] for c in sfx_calls if c[0] != "door slam"] == [True, True], "ambience must loop"
    assert ("door slam", 1.0, False) in sfx_calls, "events are one-shots, not loops"

    win = 2 * int(p.SR * 0.2)
    at = lambda t, s: audioop.rms(t[2 * int(p.SR * s):2 * int(p.SR * s) + win], 2)  # noqa: E731
    assert at(events_layer, 2.1) > 0, "the event must land where it was anchored"
    assert at(events_layer, 1.0) == 0, "events must not bleed outside their cue"
    assert at(ambience_layer, 5.0) > 0, "the last ambience bed must run to the end"
    # the crossfade means neither bed cuts out abruptly at the handover
    assert 0.4 < at(ambience_layer, 4.2) / max(1, at(ambience_layer, 5.0)) < 2.5, "beds should cross-fade"

    # --- sidechain duck driven by a speech-activity envelope ---
    # a pause *inside* a line must open the duck: line boundaries alone would miss it
    spoken = tone(1000) + p.silence(500) + tone(1000)
    env = p.speech_envelope(spoken)
    mid = len(env) // 2
    assert env[5] and env[-5], "speech blocks must register"
    assert not env[mid], "an intra-line pause must read as silence"

    bed = p.level_bed(tone(len(spoken) // 2 // p.SR * 1000 or 2500))
    ducked = p.duck_track(p.level_bed(p._fit(bed, len(spoken))), env)
    win = 2 * int(p.SR * 0.1)
    lvl = lambda t, s: audioop.rms(t[2 * int(p.SR * s):2 * int(p.SR * s) + win], 2)  # noqa: E731
    assert lvl(ducked, 1.35) > 2 * lvl(ducked, 0.7), "the bed must come back up inside the pause"

    # lookahead: the duck is already at depth ON the first syllable, not 80 ms into it
    onset = p.duck_track(p.level_bed(p._fit(bed, len(spoken))), p.speech_envelope(p.silence(500) + spoken))
    win = 2 * int(p.SR * 0.04)
    first = audioop.rms(onset[2 * int(p.SR * 0.5):2 * int(p.SR * 0.5) + win], 2)
    settled = audioop.rms(onset[2 * int(p.SR * 1.0):2 * int(p.SR * 1.0) + win], 2)
    assert first < 1.6 * settled, f"bed masks the line's first syllable ({first} vs settled {settled})"

    # an event is peaky (an impact IS a transient), and it plays at EVENT_DUCK_GAP in gaps.
    # Sizing its lift against ambience's shallower gap overshoots and clips inside the mul —
    # and a clipped SFX is spectrally denser than the one that was cued, so it masks harder.
    impact = bytearray(tone(300, 1000))
    impact[:2 * 24] = (20000).to_bytes(2, "little", signed=True) * 24
    hot = p.level_bed(bytes(impact), p.EVENT_RMS, p.EVENT_DUCK_GAP)
    assert audioop.max(hot, 2) < 32767, "the lift must not clip the event"
    assert audioop.max(hot, 2) <= p.BED_CEILING, "an event needs headroom at ITS gap gain, not ambience's"

    # an event overlapping speech ducks BELOW ambience — it masks harder at equal gain
    speech_only = [True] * 300
    ev = p.duck_track(events_layer, speech_only, p.EVENT_DUCK_UNDER, p.EVENT_DUCK_GAP)
    amb = p.duck_track(ambience_layer, speech_only)
    assert p.EVENT_DUCK_UNDER * p.EVENT_RMS <= p.DUCK_UNDER * p.BED_RMS * 1.2, \
        "a spectrally denser event must not sit above ambience under speech"
    assert audioop.max(audioop.add(ev, amb, 2), 2) <= 32767

    # ...and it is nudged into a nearby gap rather than buried under the line
    gapped = [True] * 50 + [False] * 20 + [True] * 50
    assert p.snap_to_gap(0, gapped) == 50 * p.ENV_BLOCK, "an event in speech should move to the gap"
    assert p.snap_to_gap(60 * p.ENV_BLOCK, gapped) == 60 * p.ENV_BLOCK, "already in a gap: don't move"
    assert p.snap_to_gap(0, [True] * 200) == 0, "no gap within reach: stay put and duck instead"

    # --- per-line loudness: fixed BEFORE concatenation, not at the mix ---
    shout, sigh = tone(400, 26000), tone(400, 1200)  # what two ElevenLabs calls really differ by
    assert audioop.rms(shout, 2) / audioop.rms(sigh, 2) > 20, "fixture must start inconsistent"
    a, b = p.level_line(shout), p.level_line(sigh)
    spread = p.gated_rms(a) / p.gated_rms(b)
    assert 0.9 < spread < 1.11, f"lines must land within ~1 dB of each other, got {spread:.2f}x"
    assert max(audioop.max(a, 2), audioop.max(b, 2)) <= p.LINE_TP, "true-peak ceiling"

    # ...and the lead-in/tail silence every TTS clip carries must not skew the measurement
    # (measured with a plain RMS over the spoken part, so the meter can't excuse the gate)
    padded = p.silence(600) + tone(400, 8000) + p.silence(600)
    spoken = p.level_line(padded)[2 * int(p.SR * 0.6):2 * int(p.SR * 1.0)]
    ratio = audioop.rms(spoken, 2) / audioop.rms(p.level_line(tone(400, 8000)), 2)
    assert 0.9 < ratio < 1.11, f"silence padding moved the level by {ratio:.2f}x — gate is not working"

    # the mix stage must not undo it: one loud line can't set the gain for the whole track
    assert p.normalize(shout + sigh, p.LINE_TP, max_gain=1.0) == shout + sigh, "peak guard only, no lift"

    # --- distance is a tagged effect: attenuation AND an HF roll-off, nothing else ---
    hiss = b"".join((7000 if i % 4 < 2 else -7000).to_bytes(2, "little", signed=True)
                    for i in range(p.SR // 4))  # 6 kHz, well above the 2.5 kHz corner
    rumble = tone(250, 7000)  # 240 Hz, well below it
    keeps = lambda src: audioop.rms(p.distant(src), 2) / audioop.rms(src, 2)  # noqa: E731
    assert keeps(rumble) < 1.0, "a distant source must be quieter"
    assert keeps(hiss) < 0.5 * keeps(rumble), "distance must eat highs harder than lows"
    assert p._far({}, hiss) == hiss, "an untagged cue is never touched"
    assert p._far({"perceived_distance": "far"}, rumble) != rumble, "a tagged cue is"

    # a partial order must not drop lines; an omitted line keeps the place it followed
    order = p.apply_order(
        [{"line_id": "1", "scene_id": 1}, {"line_id": "n1", "scene_id": 1}, {"line_id": "2", "scene_id": 1}],
        ["n1", "1"],
    )
    assert [t["line_id"] for t in order] == ["n1", "2", "1"], [t["line_id"] for t in order]

    # the resolver may interleave within a scene but must never move a line across scenes
    two_scenes = [
        {"line_id": "n1", "scene_id": 1}, {"line_id": "1", "scene_id": 1},
        {"line_id": "n2", "scene_id": 2}, {"line_id": "2", "scene_id": 2},
    ]
    got = p.apply_order(two_scenes, ["n1", "2", "1", "n2"])  # deliberately cross-scene
    assert [t["line_id"] for t in got] == ["n1", "1", "2", "n2"], [t["line_id"] for t in got]
    assert [t["scene_id"] for t in got] == [1, 1, 2, 2], "scenes must stay contiguous and in order"

    # --- casting: a recorded voice outranks a library match, and is never reassigned ---
    proj = "test_only_project"
    chars = [{"id": "c1", "name": "Meera"}, {"id": "c2", "name": "Arjun"}]
    bank = [{"voice_id": "lib1", "name": "", "gender": "", "age": "", "accent": ""}]
    p.voice_bank, real_bank = (lambda *a, **k: bank), p.voice_bank
    try:
        p._save_voice_map(proj, {"Meera": {"voice_id": "cloned1", "source": "user_recorded",
                                           "sample_hash": "sha256:x"}})
        got = p.cast(chars, proj)
        assert got["c1"] == "cloned1", "a user recording wins over the library"
        assert got["c2"] == "lib1", "everyone else still gets matched"

        # ...and a cloned id can't also be handed to a second character
        p._save_voice_map(proj, {"Meera": {"voice_id": "lib1", "source": "user_recorded"}})
        got = p.cast(chars, proj)
        assert got["c1"] == "lib1" and got["c2"] != "lib1", got

        assert p.cast(chars)["c1"] == "lib1", "no project: library only, no map to read"
        p.forget_voice(proj, "Meera")
        assert p.voice_map(proj) == {}, "forgetting drops back to a library match"
    finally:
        p.voice_bank = real_bank
        (p.PROJECTS / f"{p._slug(proj)}.json").unlink(missing_ok=True)

    # a short sample must be rejected before it costs a cloning call
    try:
        p.clone_voice(proj, "Meera", b"\0" * 200)
        raise SystemExit("a 200-byte sample must not reach ElevenLabs")
    except ValueError:
        pass

    # --- line cache: keyed so one re-recorded voice re-renders only that character ---
    calls = []

    def fake_post(url, **kw):
        calls.append(kw["json"]["text"])
        return type("R", (), {"content": tone(300), "raise_for_status": lambda self: None,
                              "json": lambda self: {}})()

    p.httpx.post, real_post = fake_post, p.httpx.post
    p.EL_KEY = p.EL_KEY or "test-key"
    with tempfile.TemporaryDirectory() as tmp:  # never touch the real cache: it is billed audio
        p.CACHE, real_cache = pathlib.Path(tmp), p.CACHE
        try:
            for _ in range(2):
                p.tts("hello", "voiceA", {"speed": 1.0})
            assert len(calls) == 1, "an unchanged line must come from the cache, not ElevenLabs"
            p.tts("hello", "voiceB", {"speed": 1.0})  # same line, new voice = re-render
            p.tts("hello", "voiceA", {"speed": 0.9})  # same voice, new prosody = re-render
            assert len(calls) == 3, calls
        finally:
            p.httpx.post, p.CACHE = real_post, real_cache

    assert p.gap_ms({"pace": "fast"}) == 150
    assert p.gap_ms({"pace": "fast", "subtext": "pauses"}) == 400, "a scripted beat lengthens the gap"

    print("ok")


if __name__ == "__main__":
    main()
