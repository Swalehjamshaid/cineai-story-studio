from __future__ import annotations

import json
import re
from typing import Any

from cineai.config import settings


MAX_SCENES = max(8, min(int(settings.max_scenes), 60))
MAX_FIELD_LENGTH = 3000


def _clean_text(value: Any) -> str:
    """Return a safe, trimmed string for screenplay fields."""
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _fallback_story(
    idea: str, count: int, style: str, audience: str, tone: str
) -> dict[str, Any]:
    """
    Offline fallback.

    This keeps the app usable without Groq, but it cannot invent a detailed,
    personalized screenplay as well as the language model. The UI should make
    it clear that this is a basic fallback.
    """
    count = max(2, min(int(count), MAX_SCENES))
    idea_text = _clean_text(idea)
    titles = [
        "The First Sign",
        "The Unexpected Meeting",
        "A Brave Decision",
        "The Difficult Journey",
        "A New Discovery",
        "The Final Challenge",
        "The Turning Point",
        "A New Beginning",
    ]

    scenes: list[dict[str, Any]] = []
    for i in range(count):
        title = titles[i] if i < len(titles) else f"Chapter {i + 1}: The Journey Continues"
        description = (
            f"The story develops from this idea: {idea_text}. "
            f"In this chapter, the protagonist takes a clear step forward. "
            "The scene begins with an establishing moment, shows a visible "
            "character action, and ends with a story beat that leads into "
            "the next scene."
        )
        visual = (
            f"{style}. Scene {i + 1}: {title}. Show the main character clearly "
            "in a readable medium-wide composition, with a detailed foreground, "
            "recognizable setting, layered background, expressive lighting, "
            "and visible physical action. Keep character appearance consistent."
        )
        narration = (
            f"In scene {i + 1}, {idea_text}. The protagonist takes action, "
            "faces a new challenge, and moves the story closer to its conclusion."
        )
        action = (
            "The protagonist enters the scene, looks toward the main story "
            "objective, performs one clear purposeful action, and reacts to "
            "the result."
        )
        scenes.append(
            {
                "title": title,
                "description": description,
                "visual_prompt": visual,
                "visual": visual,
                "narration": narration,
                "dialogue": [],
                "action": action,
                "characters_present": ["The Protagonist"],
                "props": [],
                "camera": "Establishing shot, then a gentle push-in toward the action.",
                "mood": tone.lower(),
            }
        )

    return {
        "title": "A CineAI Original",
        "logline": idea_text[:240],
        "style": style,
        "audience": audience,
        "characters": [
            {
                "name": "The Protagonist",
                "description": (
                    "A clearly recognizable central character. Define a unique "
                    "silhouette, age or creature type, body shape, face, hair or "
                    "fur, clothing, colors, and distinguishing accessories before "
                    "using this character consistently in every scene."
                ),
                "role": "protagonist",
            }
        ],
        "scenes": scenes,
        "generation_mode": "offline_fallback",
    }


def _build_system_prompt(
    count: int, style: str, audience: str, tone: str
) -> str:
    schema = {
        "title": "Film title",
        "logline": "One-sentence story hook",
        "style": style,
        "audience": audience,
        "characters": [
            {
                "name": "Exact character name",
                "description": (
                    "Distinct, production-ready visual identity: species or age, "
                    "body shape, face, eyes, hair/fur/feathers, clothing, colors, "
                    "accessories, and recognizable silhouette."
                ),
                "role": "protagonist / supporting / antagonist",
            }
        ],
        "scenes": [
            {
                "title": "Scene title",
                "description": "Specific story events in this scene",
                "visual_prompt": "Detailed visual composition for the scene",
                "visual": "Same visual direction as visual_prompt",
                "narration": "Narrator text, including spoken dialogue where appropriate",
                "dialogue": [
                    {"character": "Character name", "line": "Spoken line"}
                ],
                "action": "Observable physical actions in chronological order",
                "characters_present": ["Exact character names from characters"],
                "props": ["Important physical objects used in the action"],
                "camera": "Shot size, angle, movement, and focus",
                "mood": "Emotional mood",
            }
        ],
    }

    return (
        "You are a professional animated-film screenwriter, storyboard artist, "
        "and animation director. Return ONLY one valid JSON object. Do not use "
        "Markdown or add commentary. Follow this schema exactly:\n"
        + json.dumps(schema, ensure_ascii=False)
        + "\n\nSCREENPLAY REQUIREMENTS:\n"
        f"1. Produce exactly {count} complete scenes, numbered by their order in the array.\n"
        "2. Every scene must be a meaningful part of one continuous story. "
        "Do not leave a scene blank, use placeholder text, or repeat the same action.\n"
        "3. Every scene needs a concrete beginning, visible physical action, "
        "character reaction, and a transition or story development.\n"
        "4. Create a character bible with distinct, visually identifiable characters. "
        "Keep each character's appearance, clothing, colors and proportions consistent.\n"
        "5. Use only exact character names from the character bible in characters_present "
        "and dialogue. Do not introduce unnamed replacement characters.\n"
        "6. Write actions so a 3D animation system can attempt to stage them: "
        "walks to, turns toward, looks at, picks up, carries, places, waves, "
        "jumps, runs, sits, stands, flies, lands, opens, closes, hugs, or reacts.\n"
        "7. If a character interacts with an object, name the object in props and "
        "describe who touches it and what changes.\n"
        "8. The visual_prompt must describe the setting, foreground, background, "
        "lighting, character positions, expressions, props and composition. "
        "Avoid abstract-only descriptions.\n"
        "8a. Across the film, vary locations and production design when the plot changes: "
        "do not reuse the same street, room or empty background for every scene.\n"
        "8b. Give every scene at least one concrete, visible set piece or prop that "
        "the characters can approach, hold, open, carry or react to.\n"
        "9. The camera field must specify a practical shot and movement, such as "
        "wide establishing shot, medium shot, close-up, tracking shot or gentle dolly.\n"
        "10. Narration must be complete and speakable, not merely 'Scene 1' or a "
        "copy of the story idea. Include dialogue naturally where useful.\n"
        "11. Make the final scene resolve the central story question and provide "
        "an emotionally satisfying ending.\n"
        "12. Keep the story family-safe unless the creative brief explicitly requests otherwise.\n"
        "13. Do not invent missing scene content by leaving empty strings. Fully write "
        "every requested scene.\n"
        f"Visual style: {style}. Audience: {audience}. Tone: {tone}.\n"
        "Return valid JSON with double-quoted keys and strings."
    )


def _parse_json_object(raw: str) -> dict[str, Any]:
    """Parse Groq JSON, allowing harmless Markdown fences or surrounding text."""
    text = (raw or "").strip()
    if not text:
        raise ValueError("Groq returned an empty screenplay.")
    text = re.sub(r"^\s*```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```\s*$", "", text)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        first, last = text.find("{"), text.rfind("}")
        if first < 0 or last <= first:
            raise ValueError("Groq response did not contain a JSON object.")
        data = json.loads(text[first:last + 1])
    if not isinstance(data, dict):
        raise ValueError("Screenplay must be a JSON object.")
    return data


def _complete_screenplay(data: dict[str, Any], idea: str, count: int,
                         style: str, audience: str, tone: str) -> dict[str, Any]:
    """Repair recoverable missing fields; use a safe complete fallback for missing scenes."""
    data = dict(data or {})
    characters = data.get("characters")
    if not isinstance(characters, list) or not characters:
        characters = [{
            "name": "The Protagonist",
            "description": (
                "A distinctive central character with consistent face, silhouette, "
                "body shape, clothing, colors and recognizable accessories."
            ),
            "role": "protagonist",
        }]
    data["characters"] = characters
    names = [
        _clean_text(c.get("name")) for c in characters
        if isinstance(c, dict) and _clean_text(c.get("name"))
    ]
    protagonist = names[0] if names else "The Protagonist"
    scenes = data.get("scenes")

    # Never pass zero/partial scenes to the renderer. Generate a complete fallback.
    if not isinstance(scenes, list) or len(scenes) != count:
        fallback = _fallback_story(idea, count, style, audience, tone)
        fallback["title"] = _clean_text(data.get("title")) or fallback["title"]
        fallback["logline"] = _clean_text(data.get("logline")) or fallback["logline"]
        fallback["generation_mode"] = "offline_fallback_incomplete_groq"
        return fallback

    data["title"] = _clean_text(data.get("title")) or "A CineAI Original"
    data["logline"] = _clean_text(data.get("logline")) or _clean_text(idea)[:240]
    data["style"] = _clean_text(data.get("style")) or style
    data["audience"] = _clean_text(data.get("audience")) or audience

    allowed_names = {n.casefold() for n in names}
    for i, scene in enumerate(scenes, 1):
        if not isinstance(scene, dict):
            scene = {}
            scenes[i - 1] = scene
        title = _clean_text(scene.get("title")) or f"Scene {i}"
        action = _clean_text(scene.get("action")) or (
            f"{protagonist} enters the scene, moves toward the story objective, "
            "performs a clear physical action, and reacts to the result."
        )
        description = _clean_text(scene.get("description")) or (
            f"{title}. {action} This event advances the story and leads to "
            "the next development."
        )
        visual = _clean_text(scene.get("visual_prompt") or scene.get("visual")) or (
            f"{style} cinematic composition showing {protagonist}: {action} "
            "Show a clear location, foreground, layered background, lighting, "
            "character expression, position and important props."
        )
        narration = _clean_text(scene.get("narration")) or (
            f"In scene {i}, {action} This moment moves the story forward "
            "and reveals the character's determination."
        )
        scene.update({
            "title": title,
            "description": description,
            "visual_prompt": visual,
            "visual": _clean_text(scene.get("visual")) or visual,
            "narration": narration,
            "action": action,
            "camera": _clean_text(scene.get("camera")) or
                      "Medium shot followed by a gentle cinematic tracking shot.",
            "mood": _clean_text(scene.get("mood")) or tone.lower(),
        })
        present = scene.get("characters_present")
        if not isinstance(present, list) or not present:
            scene["characters_present"] = [protagonist]
        else:
            known = [n for n in present if _clean_text(n).casefold() in allowed_names]
            scene["characters_present"] = known or [protagonist]
        if not isinstance(scene.get("dialogue"), list):
            scene["dialogue"] = []
        if not isinstance(scene.get("props"), list):
            scene["props"] = []
    return data


def generate_story(
    idea: str, count: int, style: str, audience: str, tone: str
) -> dict[str, Any]:
    """Generate screenplay with one corrective retry and a validated offline fallback."""
    if not isinstance(idea, str) or len(idea.strip()) < 20:
        raise ValueError("Please provide a story idea of at least 20 characters.")
    count = int(count)
    if count < 2 or count > MAX_SCENES:
        raise ValueError(f"Scene count must be between 2 and {MAX_SCENES}.")

    if not settings.groq_api_key:
        result = _fallback_story(idea, count, style, audience, tone)
        result["generation_mode"] = "offline_fallback_no_api_key"
        validate_story(result, count)
        return result

    try:
        from groq import Groq
        client = Groq(
            api_key=settings.groq_api_key,
            timeout=60,
            max_retries=2,
        )
        last_error: Exception | None = None

        for attempt in range(2):
            try:
                correction = (
                    "\nYour previous response was invalid. Return the entire corrected "
                    "JSON object. It MUST contain exactly the requested number of "
                    "non-empty scenes. Every scene MUST include title, description, "
                    "visual_prompt, narration, action and camera."
                    if attempt else ""
                )
                response = client.chat.completions.create(
                    model=settings.groq_model,
                    temperature=0.45 if attempt else 0.65,
                    response_format={"type": "json_object"},
                    messages=[
                        {
                            "role": "system",
                            "content": _build_system_prompt(count, style, audience, tone),
                        },
                        {
                            "role": "user",
                            "content": (
                                "Create a complete animated-film screenplay. Return "
                                "ONLY a JSON object. Include a non-empty characters "
                                f"array and EXACTLY {count} complete scenes. Every scene "
                                "must have title, description, visual_prompt, narration, "
                                "action and camera. Do not omit or leave fields empty. "
                                "Use the language requested in the brief.\n\n"
                                f"CREATIVE BRIEF:\n{idea}\n"
                                f"EXACT SCENE COUNT: {count}{correction}"
                            ),
                        },
                    ],
                )
                raw = response.choices[0].message.content
                result = _parse_json_object(raw or "")
                result = _complete_screenplay(result, idea, count, style, audience, tone)
                validate_story(result, count)
                if result.get("generation_mode") != "offline_fallback_incomplete_groq":
                    result["generation_mode"] = "groq" if attempt == 0 else "groq_retry"
                return result
            except Exception as exc:
                last_error = exc

        # Keep production usable even if Groq returns zero scenes or invalid JSON.
        fallback = _fallback_story(idea, count, style, audience, tone)
        fallback["generation_mode"] = "offline_fallback_after_groq_error"
        fallback["generation_warning"] = str(last_error or "Groq screenplay generation failed")[:500]
        validate_story(fallback, count)
        return fallback

    except Exception as exc:
        fallback = _fallback_story(idea, count, style, audience, tone)
        fallback["generation_mode"] = "offline_fallback_after_groq_error"
        fallback["generation_warning"] = str(exc)[:500]
        validate_story(fallback, count)
        return fallback


def validate_story(data: dict[str, Any], expected_scenes: int) -> None:
    """Reject incomplete screenplays before they reach the rendering engine."""
    if not isinstance(data, dict):
        raise ValueError("The screenplay must be a JSON object.")

    title = _clean_text(data.get("title"))
    if not title:
        raise ValueError("Screenplay is missing a film title.")
    if len(title) > 160:
        raise ValueError("Film title is too long.")

    characters = data.get("characters")
    if not isinstance(characters, list) or not characters:
        raise ValueError("Screenplay must contain a character bible.")

    character_names: set[str] = set()
    for index, character in enumerate(characters, 1):
        if not isinstance(character, dict):
            raise ValueError(f"Character {index} is invalid.")
        name = _clean_text(character.get("name"))
        description = _clean_text(character.get("description"))
        if not name or not description:
            raise ValueError(
                f"Character {index} needs both a name and visual description."
            )
        if len(description) > MAX_FIELD_LENGTH:
            raise ValueError(f"Character {name} description is too long.")
        character_names.add(name.casefold())

    scenes = data.get("scenes")
    if not isinstance(scenes, list) or len(scenes) != expected_scenes:
        actual = len(scenes) if isinstance(scenes, list) else 0
        raise ValueError(
            f"Screenplay must contain exactly {expected_scenes} scenes; received {actual}."
        )

    required_text_fields = (
        "title",
        "description",
        "visual_prompt",
        "narration",
        "action",
        "camera",
    )

    for index, scene in enumerate(scenes, 1):
        if not isinstance(scene, dict):
            raise ValueError(f"Scene {index} is invalid.")

        for key in required_text_fields:
            value = _clean_text(scene.get(key))
            if not value:
                raise ValueError(
                    f"Scene {index} ('{scene.get('title', 'Untitled')}') "
                    f"is incomplete: missing '{key}'. Regenerate the screenplay."
                )
            if len(value) > MAX_FIELD_LENGTH:
                raise ValueError(f"Scene {index} field '{key}' is too long.")

        if len(_clean_text(scene["description"]).split()) < 12:
            raise ValueError(f"Scene {index} description is too short.")
        if len(_clean_text(scene["visual_prompt"]).split()) < 12:
            raise ValueError(f"Scene {index} visual direction is too short.")
        if len(_clean_text(scene["narration"]).split()) < 8:
            raise ValueError(f"Scene {index} narration is too short.")

        # Keep the visual field expected by the Blender scene script in sync.
        scene["visual"] = _clean_text(
            scene.get("visual") or scene.get("visual_prompt")
        )

        present = scene.get("characters_present", [])
        if not isinstance(present, list):
            raise ValueError(f"Scene {index} characters_present must be a list.")
        unknown = [
            str(name)
            for name in present
            if str(name).strip().casefold() not in character_names
        ]
        if unknown:
            raise ValueError(
                f"Scene {index} references characters missing from the character bible: "
                + ", ".join(unknown)
            )

        dialogue = scene.get("dialogue", [])
        if not isinstance(dialogue, list):
            raise ValueError(f"Scene {index} dialogue must be a list.")
        for line_index, line in enumerate(dialogue, 1):
            if not isinstance(line, dict):
                raise ValueError(
                    f"Scene {index} dialogue line {line_index} is invalid."
                )
            if not _clean_text(line.get("character")) or not _clean_text(
                line.get("line")
            ):
                raise ValueError(
                    f"Scene {index} dialogue line {line_index} needs a character and line."
                )

        props = scene.get("props", [])
        if not isinstance(props, list):
            raise ValueError(f"Scene {index} props must be a list.")
