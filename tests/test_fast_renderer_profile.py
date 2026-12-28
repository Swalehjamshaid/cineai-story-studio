from pathlib import Path
import ast


def test_fast_renderer_enforces_ten_second_cap():
    source = (Path(__file__).resolve().parents[1] / "cineai" / "engines" / "fast_movie_renderer.py").read_text()
    assert "validate_video_duration(duration_seconds)" in source
    assert "fps=max(6,min(int(fps),24))" in source


def test_app_exposes_only_short_video_presets():
    source = (Path(__file__).resolve().parents[1] / "app.py").read_text()
    assert '["3 seconds", "5 seconds", "8 seconds", "10 seconds"]' in source
    assert "maximum 10 seconds" in source
