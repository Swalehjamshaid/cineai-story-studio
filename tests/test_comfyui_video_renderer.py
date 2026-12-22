from cineai.engines.comfyui_video_renderer import _scene_prompt


def test_scene_prompt_includes_cast_action_and_camera():
    story = {
        "title": "The Last Light",
        "characters": [{"name": "Ayan", "description": "blue coat, short dark hair"}],
    }
    scene = {
        "title": "The Door",
        "visual_prompt": "an old wooden door in a rainy alley",
        "action": "Ayan opens the door slowly",
        "camera": "slow dolly in",
    }
    prompt = _scene_prompt(story, scene, 0)
    assert "Ayan: blue coat, short dark hair" in prompt
    assert "Ayan opens the door slowly" in prompt
    assert "slow dolly in" in prompt
