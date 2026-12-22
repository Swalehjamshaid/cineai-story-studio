from pathlib import Path
import ast


def test_fast_renderer_supports_five_seconds_and_ten_minutes():
    source = (Path(__file__).resolve().parents[1] / "cineai" / "engines" / "fast_movie_renderer.py").read_text()
    assert "duration_seconds=max(5,min(int(duration_seconds),1800))" in source
    assert "fps=max(6,min(int(fps),24))" in source


def test_app_exposes_short_preview_and_long_form():
    source = (Path(__file__).resolve().parents[1] / "app.py").read_text()
    assert '"5 seconds"' in source
    assert '"10 minutes"' in source
