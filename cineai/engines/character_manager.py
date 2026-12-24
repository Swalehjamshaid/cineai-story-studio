"""
CineAI character registry and lightweight Blender character helpers.

This module is safe to import from Blender's Python runtime. It keeps character
identity (name, role, appearance, palette, scale) separate from scene animation.
It does not download models or require external services.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any, Iterable


@dataclass(frozen=True)
class CharacterSpec:
    key: str
    display_name: str
    role: str
    description: str
    outfit: str
    skin_rgb: tuple[float, float, float]
    clothing_rgb: tuple[float, float, float]
    accent_rgb: tuple[float, float, float]
    scale: float = 1.0


# Stable character identities for the "Mighty Munchkin" example.
# Generic defaults are provided for stories with different character names.
CHARACTERS: dict[str, CharacterSpec] = {
    "benny": CharacterSpec(
        "benny", "Benny", "baby hero",
        "plump bright-eyed infant with a small tuft of golden hair",
        "red onesie and tiny blue cape",
        (0.72, 0.43, 0.29), (0.78, 0.055, 0.075), (0.10, 0.30, 0.82), 0.72
    ),
    "lila": CharacterSpec(
        "lila", "Lila", "mother",
        "warm-hearted woman with soft brown curls and gentle eyes",
        "floral apron",
        (0.72, 0.46, 0.33), (0.28, 0.48, 0.72), (0.88, 0.42, 0.55), 1.0
    ),
    "tom": CharacterSpec(
        "tom", "Tom", "father",
        "tall sturdy man with a playful grin",
        "denim shirt and pocket-sized tool belt",
        (0.68, 0.42, 0.28), (0.12, 0.28, 0.48), (0.38, 0.22, 0.10), 1.12
    ),
    "pip": CharacterSpec(
        "pip", "Pip", "puppy",
        "fluffy golden puppy with oversized ears and curious eyes",
        "golden fur",
        (0.78, 0.53, 0.22), (0.86, 0.58, 0.20), (0.95, 0.78, 0.40), 0.48
    ),
    "grumble_giant": CharacterSpec(
        "grumble_giant", "The Grumble Giant", "villain",
        "oversized shadow creature made of tangled vines and rusted gears with amber eyes",
        "vines, rusted gears and shadowy surfaces",
        (0.16, 0.19, 0.12), (0.12, 0.16, 0.10), (0.92, 0.42, 0.05), 2.2
    ),
}


def normalize_key(value: str) -> str:
    return "_".join(str(value or "").strip().lower().replace("-", " ").split())


def get_character_spec(name: str, character_data: dict[str, Any] | None = None) -> CharacterSpec:
    """Return a known character or construct a stable generic specification."""
    key = normalize_key(name)
    if key in CHARACTERS:
        return CHARACTERS[key]

    data = character_data or {}
    display = str(data.get("name") or name or "Character").strip()
    description = str(data.get("description") or data.get("appearance") or "stylized story character")
    outfit = str(data.get("outfit") or data.get("clothing") or "simple story clothing")
    return CharacterSpec(
        key=key or "character",
        display_name=display,
        role=str(data.get("role") or "supporting character"),
        description=description,
        outfit=outfit,
        skin_rgb=(0.68, 0.43, 0.30),
        clothing_rgb=(0.18, 0.34, 0.62),
        accent_rgb=(0.88, 0.62, 0.18),
        scale=1.0,
    )


def list_character_specs(story: dict[str, Any] | None = None) -> list[CharacterSpec]:
    """Read optional story['characters'] while retaining known character identities."""
    story = story or {}
    raw = story.get("characters") or story.get("character_bible") or []
    result: list[CharacterSpec] = []

    if isinstance(raw, dict):
        entries = [{"name": name, **(value if isinstance(value, dict) else {})}
                   for name, value in raw.items()]
    elif isinstance(raw, list):
        entries = [item for item in raw if isinstance(item, dict)]
    else:
        entries = []

    for item in entries:
        name = str(item.get("name") or item.get("character") or "").strip()
        if name:
            result.append(get_character_spec(name, item))

    # If no structured character bible was supplied, use story mentions.
    if not result:
        text = " ".join(
            str(scene.get(k, "")) for scene in (story.get("scenes") or [])
            if isinstance(scene, dict) for k in ("title", "description", "visual", "narration")
        ).lower()
        for key, spec in CHARACTERS.items():
            if spec.display_name.lower() in text or key.replace("_", " ") in text:
                result.append(spec)

    return result


def character_to_dict(spec: CharacterSpec) -> dict[str, Any]:
    """JSON-friendly representation for logs and action planning."""
    data = asdict(spec)
    for key in ("skin_rgb", "clothing_rgb", "accent_rgb"):
        data[key] = list(data[key])
    return data


def find_character_mentions(text: str, specs: Iterable[CharacterSpec] | None = None) -> list[str]:
    """Return character keys mentioned in a scene text, in registry order."""
    haystack = str(text or "").lower()
    candidates = list(specs) if specs is not None else list(CHARACTERS.values())
    return [spec.key for spec in candidates if spec.display_name.lower() in haystack
            or spec.key.replace("_", " ") in haystack]
