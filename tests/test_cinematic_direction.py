from cineai.engines.cinematic_direction import visual_direction
from cineai.engines.comfyui_video_renderer import _scene_prompt as comfy_prompt


def test_live_action_direction_is_photorealistic():
    text = visual_direction("Realistic Live-Action Cinema")
    assert "Photorealistic live-action" in text
    assert "human performers" in text


def test_live_action_comfyui_prompt_excludes_cartoon_and_static_image():
    story = {"style": "Realistic Live-Action Cinema", "characters": [{"name": "A", "description": "brown coat"}]}
    scene = {"title": "Duel", "visual_prompt": "two performers in a courtyard", "action": "They move through a choreographed sword duel", "camera": "handheld tracking shot"}
    prompt = comfy_prompt(story, scene, 0)
    assert "Photorealistic live-action" in prompt
    assert "cartoon" in prompt
    assert "still image" in prompt
    assert "choreographed sword duel" in prompt
