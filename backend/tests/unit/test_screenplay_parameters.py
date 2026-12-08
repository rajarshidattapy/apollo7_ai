from app.domain.screenplay import (
    DopamineBeat,
    PerformanceTagRecommendations,
    ScriptAnalysis,
    ScreenplayParameters,
)


def test_parameters_from_analysis():
    analysis = ScriptAnalysis(
        primary_genre="thriller",
        emotional_arc_summary="A tense arc",
        climax_description="Big reveal",
        climax_dopamine_score=8.5,
        dopamine_curve=[DopamineBeat(story_percent=90, intensity=9.0, label="climax")],
        pacing_assessment="fast",
        audience_engagement_notes="High engagement expected",
        recommended_tags=PerformanceTagRecommendations(
            emotional_states=["nervous", "calm"],
            reactions=["gasps"],
            cognitive_beats=["pauses"],
            tone_cues=["deadpan"],
        ),
    )
    params = ScreenplayParameters.from_analysis(analysis)
    assert params.genre_emphasis == "thriller"
    assert params.climax_dopamine_boost == 0.85
    assert "nervous" in params.enabled_emotional_states
    assert "gasps" in params.enabled_reactions
