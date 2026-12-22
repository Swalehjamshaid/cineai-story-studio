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


def test_workflow_prompt_and_negative_prompt_injection(monkeypatch):
    from cineai.engines.comfyui_video_renderer import _apply_workflow_configuration

    monkeypatch.setenv("COMFYUI_PROMPT_NODE_ID", "10")
    monkeypatch.setenv("COMFYUI_PROMPT_INPUT", "text")
    monkeypatch.setenv("COMFYUI_NEGATIVE_PROMPT_NODE_ID", "11")
    monkeypatch.setenv("COMFYUI_NEGATIVE_PROMPT_INPUT", "text")
    workflow = {
        "10": {"class_type": "CLIPTextEncode", "inputs": {"text": "old"}},
        "11": {"class_type": "CLIPTextEncode", "inputs": {"text": "old negative"}},
    }
    _apply_workflow_configuration(workflow, "live action scene")
    assert workflow["10"]["inputs"]["text"] == "live action scene"
    assert workflow["11"]["inputs"]["text"]


def test_workflow_input_overrides(monkeypatch):
    from cineai.engines.comfyui_video_renderer import _apply_workflow_configuration

    monkeypatch.setenv("COMFYUI_PROMPT_NODE_ID", "10")
    monkeypatch.setenv("COMFYUI_PROMPT_INPUT", "text")
    monkeypatch.setenv("COMFYUI_INPUT_OVERRIDES", '{"20":{"steps":18,"width":832}}')
    workflow = {
        "10": {"class_type": "CLIPTextEncode", "inputs": {"text": "old"}},
        "20": {"class_type": "KSampler", "inputs": {"steps": 30, "width": 1024}},
    }
    _apply_workflow_configuration(workflow, "test prompt")
    assert workflow["20"]["inputs"]["steps"] == 18
    assert workflow["20"]["inputs"]["width"] == 832
