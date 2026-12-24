"""Legacy LTX helper utilities retained for compatibility with the source archive.

This uploaded archive contains the LTX-Video source but not a complete runnable
LTX service. CineAI's supported GPU production worker in this build is
blender-gpu-worker/.
"""
from __future__ import annotations
from typing import Any


def _frames_for(seconds: int, fps: int) -> int:
    """Return the next valid LTX frame count (8n+1) covering the requested time."""
    target = max(1, int(seconds) * int(fps))
    return ((max(1, target - 1) + 7) // 8) * 8 + 1


def build_cinematic_prompt(story: dict[str, Any]) -> str:
    scenes = story.get("scenes") or []
    if not scenes or not isinstance(scenes[0], dict):
        raise ValueError("LTX prompt requires at least one complete scene.")
    characters = story.get("characters") or story.get("character_bible") or []
    character_text = "; ".join(
        f"{c.get('name', 'Character')}: {c.get('description', '')}"
        for c in characters if isinstance(c, dict)
    )
    parts = [str(story.get("title") or "Untitled cinematic story"), str(story.get("style") or "cinematic film")]
    if character_text:
        parts.append("Character continuity: " + character_text)
    for scene in scenes:
        if not isinstance(scene, dict):
            continue
        for key in ("description", "action", "visual_prompt", "camera", "mood"):
            value = str(scene.get(key) or "").strip()
            if value:
                parts.append(value)
    prompt = ". ".join(parts)
    if len(prompt.strip()) < 30:
        raise ValueError("LTX prompt requires at least one complete scene.")
    return prompt
