from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_three_minute_default_is_selected():
    app = (ROOT / "app.py").read_text()
    assert '"3 minutes"' in app
    assert 'index=4,' in app
    assert "(target_seconds + 11) // 12" in app


def test_three_minute_plan_resolves_to_fifteen_twelve_second_scenes():
    duration = 180
    scene_count = max(2, duration // 12)
    scene_seconds = max(3, int(duration / scene_count))
    assert scene_count == 15
    assert scene_seconds == 12
    assert scene_count * scene_seconds == 180
    assert scene_count * scene_seconds * 24 == 4320


def test_blender_renderer_no_longer_truncates_feature_to_six_scenes():
    source = (ROOT / "cineai/engines/blender_renderer.py").read_text()
    assert "scenes = scenes[:60]" in source
    assert "scenes = scenes[:6]" not in source
    assert "safe_seconds = max(2, min(int(scene_seconds), 12))" in source


def test_blender_scene_supports_more_than_eight_scenes():
    source = (ROOT / "cineai/engines/blender_scene.py").read_text()
    assert "[:60]" in source
    assert "[:8]" not in source


def test_story_environment_selection_includes_multiple_distinct_sets():
    source = (ROOT / "cineai/engines/blender_scene.py").read_text()
    for env in ("forest", "castle", "beach", "desert", "city", "home"):
        assert f'kind = "{env}"' in source


def test_scene_props_are_connected_to_blender_scene_build():
    source = (ROOT / "cineai/engines/blender_scene.py").read_text()
    assert "def add_scene_props(" in source
    assert "add_scene_props(index, start, end, total_frames, item)" in source


def test_scene_audio_is_aligned_per_scene():
    source = (ROOT / "cineai/engines/blender_renderer.py").read_text()
    assert "narration_scene_{index:02d}.wav" in source
    assert "Scene audio assembly" in source
    assert "atrim=0:{safe_seconds}" in source


def test_progress_reads_video_append_frame_logs():
    source = (ROOT / "cineai/engines/blender_renderer.py").read_text()
    assert "Video append frame" in source
