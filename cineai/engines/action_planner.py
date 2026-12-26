"""
Rule-based screenplay-to-action planner for CineAI.

Input follows the current CineAI screenplay shape:
{
  "scenes": [
    {"title": "...", "description": "...", "visual": "...", "narration": "..."}
  ]
}
Optional top-level "characters" / "character_bible" is supported.
The planner returns JSON-serializable action instructions. It does not call an
LLM and does not execute Blender operations itself.
"""

from __future__ import annotations

from typing import Any

from cineai.engines.character_manager import (
    find_character_mentions,
    list_character_specs,
)


ACTION_RULES = [
    ("run", ("runs", "running", "sprints", "sprinting", "rushes", "rushing")),
    ("jump", ("jumps", "jumping", "leaps", "leaping", "hops", "hop")),
    ("lift", ("lifts", "lifting", "raises", "raising", "picks up", "heaves", "holds up")),
    ("talk", ("says", "speaks", "talks", "whispers", "shouts", "asks", "replies", "dialogue")),
    ("react", ("gasps", "startles", "surprised", "reacts", "giggles", "smiles", "laughs")),
    ("walk", ("walks", "walking", "steps", "trots", "follows", "approaches", "moves toward")),
]


def _scene_text(scene: dict[str, Any]) -> str:
    return " ".join(
        str(scene.get(key, "") or "")
        for key in ("title", "description", "visual", "visual_prompt", "narration", "dialogue", "action", "characters_present", "props", "camera", "mood")
    )


def _choose_action(text: str) -> str:
    lowered = text.lower()
    for action, words in ACTION_RULES:
        if any(word in lowered for word in words):
            return action
    return "idle"


def _emotion(text: str) -> str:
    lowered = text.lower()
    for emotion, words in {
        "surprised": ("surprised", "gasps", "startles", "astonished"),
        "happy": ("smiles", "giggles", "laughs", "joy", "happy"),
        "angry": ("angry", "furious", "grumpy", "roars"),
        "afraid": ("afraid", "scared", "frightened", "terrified"),
        "curious": ("curious", "wonders", "notices", "looks at"),
    }.items():
        if any(word in lowered for word in words):
            return emotion
    return "neutral"


def _camera(text: str) -> str:
    lowered = text.lower()
    if any(word in lowered for word in ("close-up", "close up", "face", "eyes", "expression")):
        return "close_up"
    if any(word in lowered for word in ("wide shot", "establishing", "city", "park", "nursery")):
        return "wide"
    if any(word in lowered for word in ("follows", "tracking", "runs", "running", "flies", "flight")):
        return "tracking"
    return "medium"


def plan_scene(scene: dict[str, Any], index: int, total_scenes: int,
               character_specs=None) -> dict[str, Any]:
    text = _scene_text(scene)
    action = _choose_action(text)
    mentioned = find_character_mentions(text, character_specs)
    if not mentioned and character_specs:
        mentioned = [spec.key for spec in character_specs[:1]]

    # Character-specific overrides make the Mighty Munchkin example more useful.
    lowered = text.lower()
    actions = []
    for key in mentioned:
        selected = action
        if key == "lila" and any(w in lowered for w in ("gasps", "surprised", "startles")):
            selected = "react"
        elif key == "tom" and any(w in lowered for w in ("leans", "grin", "smile", "surprised")):
            selected = "react"
        elif key == "pip" and any(w in lowered for w in ("trots", "follows", "runs")):
            selected = "walk" if "runs" not in lowered else "run"
        actions.append({
            "character": key,
            "action": selected,
            "emotion": _emotion(text),
        })

    # Infer an object action without pretending to create a real prop model.
    prop_action = None
    if action == "lift":
        prop_action = {
            "action": "lift",
            "object_hint": "wooden toy car" if "car" in lowered else "story prop",
        }

    return {
        "scene_index": index,
        "scene_id": str(scene.get("id") or f"scene_{index + 1:02d}"),
        "title": str(scene.get("title") or f"Scene {index + 1}"),
        "summary": str(scene.get("description") or scene.get("visual") or ""),
        "camera": _camera(str(scene.get("camera") or text)),
        "characters": actions,
        "prop_action": prop_action,
        "source_text": text,
    }


def plan_story(story: dict[str, Any]) -> dict[str, Any]:
    """Return an action plan aligned with CineAI's existing story['scenes'] format."""
    scenes = [item for item in (story or {}).get("scenes", []) if isinstance(item, dict)]
    specs = list_character_specs(story)
    planned = [
        plan_scene(scene, i, len(scenes), specs)
        for i, scene in enumerate(scenes)
    ]
    return {
        "version": 1,
        "planner": "cineai_rule_based_v1",
        "character_keys": [spec.key for spec in specs],
        "scenes": planned,
    }
