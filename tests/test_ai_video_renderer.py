import json
import os

from cineai.engines.ai_video_renderer import _extract_video_url, _model_input, _scene_prompt


def test_model_input_default_uses_expected_common_fields(monkeypatch):
    monkeypatch.delenv("REPLICATE_INPUT_JSON", raising=False)
    payload = _model_input("a cinematic scene", 5, "16:9")
    assert payload == {
        "prompt": "a cinematic scene",
        "duration": 5,
        "aspect_ratio": "16:9",
    }


def test_model_input_template_replaces_prompt_duration_and_ratio(monkeypatch):
    monkeypatch.setenv(
        "REPLICATE_INPUT_JSON",
        json.dumps({"text_prompt": "{{prompt}}", "seconds": "{{duration}}", "ratio": "{{aspect_ratio}}"}),
    )
    payload = _model_input("hero runs through rain", 6, "16:9")
    assert payload == {
        "text_prompt": "hero runs through rain",
        "seconds": "6",
        "ratio": "16:9",
    }


def test_extract_video_url_from_output_list():
    assert _extract_video_url(["https://cdn.example/movie.mp4"]) == "https://cdn.example/movie.mp4"


def test_scene_prompt_includes_character_bible_and_action():
    story = {
        "style": "cinematic fantasy",
        "characters": [{"name": "Mira", "description": "short silver hair, red coat"}],
    }
    scene = {
        "title": "The Bridge",
        "visual_prompt": "a stone bridge in a storm",
        "action": "Mira runs across the bridge",
        "camera": "tracking shot",
    }
    prompt = _scene_prompt(story, scene, 0)
    assert "Mira: short silver hair, red coat" in prompt
    assert "Mira runs across the bridge" in prompt
    assert "tracking shot" in prompt
