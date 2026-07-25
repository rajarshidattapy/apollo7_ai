from app.main import app


def test_legacy_scene_routes_are_disabled_by_default() -> None:
    assert not any(
        path.startswith("/api/video/scenes")
        for path in app.openapi()["paths"]
    )
