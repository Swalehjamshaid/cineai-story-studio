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


def test_fast_cpu_engine_and_ten_second_duration_cap_are_wired():
    source = app_source()
    assert "Fast Cinematic (CPU)" in source
    assert '["3 seconds", "5 seconds", "8 seconds", "10 seconds"]' in source
    assert "render_fast_movie(" in source
    assert "validate_video_duration" in source
    assert "target_seconds" in source


def test_wan_gpu_worker_engine_and_short_video_presets_are_wired():
    source = app_source()
    assert '"3 seconds"' in source
    assert '"Wan 2.1 Cinematic (NVIDIA GPU)"' in source
    assert "render_on_gpu_worker(" in source
    assert "CINEAI_GPU_WORKER_URL" in source
    assert "CINEAI_GPU_TOKEN" in source


def test_gpu_worker_has_authenticated_wan_pipeline_and_acceptance_test():
    root = Path(__file__).resolve().parents[1]
    worker = (root / "gpu-worker" / "main.py").read_text(encoding="utf-8")
    acceptance = (root / "gpu-worker" / "acceptance_test.py").read_text(encoding="utf-8")
    assert "WanPipeline" in worker
    assert "Wan-AI/Wan2.1-T2V-1.3B-Diffusers" in worker
    assert "compare_digest" in worker
    assert '"/v1/jobs"' in worker
    assert '"/v1/jobs/{job_id}/video"' in worker
    assert '"target_seconds": 3' in acceptance
    assert "832, 480" in acceptance
    assert '"24/1"' in acceptance
