"""Static smoke tests for the Streamlit studio interface.

These checks validate the app's UI contract without requiring a browser,
Streamlit server, Railway credentials, or external model services.
"""
import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app.py"


def app_source():
    return APP.read_text(encoding="utf-8")


def test_app_is_valid_python():
    ast.parse(app_source())


def test_studio_has_premium_visual_shell():
    source = app_source()
    assert "class=\"hero\"" in source
    assert "hero-tags" in source
    assert "linear-gradient" in source
    assert "Space Grotesk" in source


def test_movie_genre_is_selectable_and_added_to_prompt():
    source = app_source()
    assert '"Movie genre"' in source
    assert '"Science fiction"' in source
    assert 'f"\\n\\nMOVIE GENRE: {genre}.' in source


def test_existing_production_engines_are_preserved():
    source = app_source()
    assert "render_3d_movie(" in source
    assert "render_movie(" in source
    assert "develop screenplay" in source.lower()


def test_language_and_movie_download_controls_remain():
    source = app_source()
    assert "LANGUAGES =" in source
    assert "st.download_button(" in source
    assert 'mime="video/mp4"' in source


def test_fast_cpu_engine_and_long_form_duration_are_wired():
    source = app_source()
    assert "Fast Cinematic (CPU)" in source
    assert 'target_minutes = st.selectbox("Movie duration", [1, 3, 5, 10, 15, 20, 30], index=3)' in source
    assert "render_fast_movie(" in source
    assert "target_seconds" in source
