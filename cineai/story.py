from __future__ import annotations
import json
from typing import Any
from cineai.config import settings

def _fallback_story(idea: str, count: int, style: str, audience: str, tone: str) -> dict[str, Any]:
    """Offline fallback: usable storyboard structure when Groq is not configured."""
    titles = ["The Beginning", "A New Discovery", "The Challenge", "The Journey", "The Turning Point", "The Climax", "The Choice", "A New Dawn"]
    scenes = []
    for i in range(count):
        scenes.append({
            "title": titles[i],
            "description": f"Develop the next chapter of this {tone.lower()} story: {idea}",
            "visual_prompt": f"{style}; scene {i+1}; cinematic composition, layered foreground and background, expressive lighting",
            "narration": f"Scene {i+1}. {idea}",
            "mood": tone.lower()
        })
    return {
        "title": "A CineAI Original",
        "logline": idea[:240],
        "style": style,
        "audience": audience,
        "characters": [{"name":"The Protagonist","description":"A determined central character whose appearance can be refined in the storyboard."}],
        "scenes": scenes
    }

def generate_story(idea: str, count: int, style: str, audience: str, tone: str) -> dict[str, Any]:
    if not settings.groq_api_key:
        return _fallback_story(idea, count, style, audience, tone)
    try:
        from groq import Groq
        client = Groq(api_key=settings.groq_api_key, timeout=45, max_retries=2)
        schema_hint = {
            "title":"Film title", "logline":"One-sentence hook", "style":style, "audience":audience,
            "characters":[{"name":"Name","description":"Distinct visual description"}],
            "scenes":[{"title":"Scene title","description":"What happens","visual_prompt":"Detailed visual composition",
                       "narration":"Narrator dialogue","mood":"emotional mood"}]
        }
        system = (
            "You are a professional animation screenwriter and storyboard director. "
            "Return only valid JSON matching this structure: " + json.dumps(schema_hint) +
            ". Make scenes visually distinct, coherent, family-safe unless the user specifies otherwise, "
            "and maintain consistent character identities across scenes. Do not include markdown."
        )
        response = client.chat.completions.create(
            model=settings.groq_model, temperature=0.75,
            response_format={"type":"json_object"},
            messages=[{"role":"system","content":system},
                      {"role":"user","content":f"Idea: {idea}\nScene count: {count}\nStyle: {style}\nAudience: {audience}\nTone: {tone}"}]
        )
        result = json.loads(response.choices[0].message.content)
        validate_story(result, count)
        return result
    except Exception as exc:
        raise RuntimeError(f"Screenplay generation failed. Check GROQ_API_KEY, GROQ_MODEL and Groq availability. Details: {exc}") from exc

def validate_story(data: dict[str, Any], expected_scenes: int) -> None:
    if not isinstance(data, dict):
        raise ValueError("The screenplay must be a JSON object.")
    for key in ("title", "scenes"):
        if key not in data:
            raise ValueError(f"Screenplay is missing '{key}'.")
    if not isinstance(data["scenes"], list) or len(data["scenes"]) != expected_scenes:
        raise ValueError(f"Screenplay must contain exactly {expected_scenes} scenes.")
    for i, scene in enumerate(data["scenes"], 1):
        if not isinstance(scene, dict):
            raise ValueError(f"Scene {i} is invalid.")
        for key in ("title", "description", "visual_prompt", "narration"):
            if not isinstance(scene.get(key), str):
                raise ValueError(f"Scene {i} is missing valid '{key}' text.")
        for key in ("title", "description", "visual_prompt", "narration"):
            if len(scene[key]) > 3000:
                raise ValueError(f"Scene {i} field '{key}' is too long.")
    if len(str(data["title"])) > 160:
        raise ValueError("Film title is too long.")
