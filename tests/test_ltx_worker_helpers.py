import importlib.util
from pathlib import Path

WORKER = Path(__file__).parents[1] / "ltx-worker" / "main.py"
spec = importlib.util.spec_from_file_location("cineai_ltx_worker", WORKER)
worker = importlib.util.module_from_spec(spec)
assert spec and spec.loader
spec.loader.exec_module(worker)


def test_ltx_frames_follow_eight_plus_one_constraint():
    for seconds in (3, 5, 8, 10):
        frames = worker._frames_for(seconds, 24)
        assert (frames - 1) % 8 == 0
        assert frames >= seconds * 24
        assert frames <= seconds * 24 + 7


def test_ltx_prompt_uses_groq_story_and_character_bible():
    story = {
        "title": "The Last Light",
        "style": "photorealistic cinematic",
        "logline": "A pilot discovers a signal.",
        "characters": [{"name": "Ari", "description": "Pilot in a red flight suit"}],
        "scenes": [{
            "description": "A stormy hangar at dawn",
            "action": "Ari runs to a glowing console and presses a switch",
            "visual_prompt": "Rain on glass, blue practical lights",
            "camera": "slow tracking shot",
            "mood": "urgent",
        }],
    }
    prompt = worker.build_cinematic_prompt(story)
    assert "The Last Light" in prompt
    assert "Ari" in prompt
    assert "glowing console" in prompt
    assert "slow tracking shot" in prompt


def test_ltx_prompt_rejects_missing_scenes():
    import pytest
    with pytest.raises(ValueError, match="at least one complete scene"):
        worker.build_cinematic_prompt({"title": "Empty film", "scenes": []})
