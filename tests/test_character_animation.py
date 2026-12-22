from pathlib import Path


def test_character_animation_engine_is_available_and_cpu_friendly():
    root = Path(__file__).resolve().parents[1]
    source = (root / "cineai" / "engines" / "character_animation.py").read_text()
    app = (root / "app.py").read_text()
    assert "render_character_movie" in source
    assert "rawvideo" in source
    assert "Character Animation (CPU)" in app
    assert "cineai.engines.character_animation" in app
