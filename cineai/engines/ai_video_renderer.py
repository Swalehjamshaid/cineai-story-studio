"""Optional scene-by-scene AI video generation through Replicate's Predictions API.

Configure REPLICATE_API_TOKEN, REPLICATE_MODEL (owner/name), and optionally
REPLICATE_INPUT_JSON. The JSON template may use {{prompt}}, {{duration}},
{{aspect_ratio}}, and {{seed}} placeholders. Because model input schemas differ,
the template must match the selected Replicate model.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from cineai.engines.audio import create_narration, detect_script_language


API = "https://api.replicate.com/v1"


def _request(url: str, token: str, payload: dict | None = None, timeout: int = 90):
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if payload is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[-3000:]
        raise RuntimeError(f"Replicate API returned HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not connect to Replicate: {exc}") from exc


def _model_input(prompt: str, duration: int, aspect_ratio: str) -> dict[str, Any]:
    template = os.getenv("REPLICATE_INPUT_JSON", "").strip()
    if template:
        try:
            raw = json.loads(template)
        except json.JSONDecodeError as exc:
            raise RuntimeError("REPLICATE_INPUT_JSON must be valid JSON.") from exc
        if not isinstance(raw, dict):
            raise RuntimeError("REPLICATE_INPUT_JSON must be a JSON object.")
        def replace(value):
            if isinstance(value, str):
                return (value.replace("{{prompt}}", prompt)
                            .replace("{{duration}}", str(duration))
                            .replace("{{aspect_ratio}}", aspect_ratio)
                            .replace("{{seed}}", str(int(time.time()) % 2_000_000_000)))
            if isinstance(value, list):
                return [replace(x) for x in value]
            if isinstance(value, dict):
                return {k: replace(v) for k, v in value.items()}
            return value
        return replace(raw)
    # Common fields used by several text-to-video models. Override this template
    # for models with different input names or accepted duration values.
    return {"prompt": prompt, "duration": duration, "aspect_ratio": aspect_ratio}


def _extract_video_url(output: Any) -> str:
    if isinstance(output, str) and output.startswith("http"):
        return output
    if isinstance(output, list):
        for item in output:
            try:
                return _extract_video_url(item)
            except RuntimeError:
                continue
    if isinstance(output, dict):
        for key in ("video", "url", "output", "mp4"):
            if key in output:
                try:
                    return _extract_video_url(output[key])
                except RuntimeError:
                    pass
    raise RuntimeError(f"Replicate returned no video URL. Output type: {type(output).__name__}")


def _generate_scene(prompt: str, duration: int, aspect_ratio: str, token: str, model: str, timeout: int) -> str:
    parts = model.split("/")
    if len(parts) != 2 or not all(parts):
        raise RuntimeError("REPLICATE_MODEL must use owner/model format, for example owner/model-name.")
    url = f"{API}/models/{urllib.parse.quote(parts[0])}/{urllib.parse.quote(parts[1])}/predictions"
    prediction = _request(url, token, {"input": _model_input(prompt, duration, aspect_ratio)})
    poll_url = prediction.get("urls", {}).get("get")
    if not poll_url:
        raise RuntimeError(f"Replicate did not return a prediction status URL: {prediction}")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status = prediction.get("status")
        if status == "succeeded":
            return _extract_video_url(prediction.get("output"))
        if status in {"failed", "canceled"}:
            raise RuntimeError(f"Replicate video generation {status}: {prediction.get('error')}")
        time.sleep(3)
        prediction = _request(poll_url, token)
    raise TimeoutError(f"AI video scene exceeded {timeout} seconds. Check Replicate prediction status.")


def _download(url: str, target: Path, timeout: int = 180) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "CineAI/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            target.write_bytes(response.read())
    except Exception as exc:
        raise RuntimeError(f"Could not download generated scene video: {exc}") from exc
    if not target.is_file() or target.stat().st_size < 10_000:
        raise RuntimeError("The AI video provider returned an empty or invalid video file.")


def _scene_prompt(story: dict, scene: dict, index: int) -> str:
    characters = story.get("characters") or story.get("character_bible") or []
    if isinstance(characters, dict):
        characters = [{"name": k, **(v if isinstance(v, dict) else {})} for k, v in characters.items()]
    bible = []
    for character in characters:
        if isinstance(character, dict):
            bible.append(f"{character.get('name', 'Character')}: {character.get('description', '')}")
    identity = "\n".join(bible) or "Preserve the same lead character design across every scene."
    visual = scene.get("visual_prompt") or scene.get("visual") or scene.get("description") or ""
    action = scene.get("action") or scene.get("description") or ""
    camera = scene.get("camera") or "cinematic medium shot, controlled camera movement"
    style = story.get("style") or "cinematic storybook"
    return (
        f"Create scene {index + 1} of one continuous original film. Visual style: {style}. "
        f"Scene title: {scene.get('title', f'Scene {index + 1}')}. "
        f"Visual direction: {visual}. Physical action: {action}. Camera: {camera}. "
        f"Character continuity bible (keep exact appearance, clothing, colors and proportions): {identity}. "
        "High-quality cinematic composition, coherent motion, expressive acting, detailed environment, "
        "motivated lighting, natural movement, consistent character identity. No subtitles, no text, "
        "no logos, no watermarks. Make this shot visually distinct and advance the story."
    )


def render_ai_video(
    story: dict[str, Any],
    output_path: str | Path,
    scene_seconds: int = 5,
    language: str = "en",
    progress_callback=None,
) -> Path:
    """Generate each screenplay scene as a video clip, join clips, and add narration."""
    import shutil
    import subprocess
    import tempfile

    token = os.getenv("REPLICATE_API_TOKEN", "").strip()
    model = os.getenv("REPLICATE_MODEL", "").strip()
    if not token or not model:
        raise RuntimeError(
            "AI Video is not configured. Add REPLICATE_API_TOKEN and REPLICATE_MODEL "
            "to Railway Variables. See docs/AI_VIDEO_SETUP.md."
        )
    ffmpeg = shutil.which(os.getenv("FFMPEG_PATH", "ffmpeg"))
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required for AI video assembly.")
    scenes = [s for s in story.get("scenes", []) if isinstance(s, dict)]
    if not scenes:
        raise RuntimeError("No screenplay scenes were supplied.")
    scenes = scenes[:8]
    seconds = max(3, min(int(scene_seconds), 10))
    width, height = 1280, 720
    fps = 24
    timeout = max(120, min(int(os.getenv("REPLICATE_POLL_TIMEOUT", "900")), 3600))
    output_path = Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="cineai-ai-video-") as tmp:
        temp = Path(tmp)
        clips = []
        for index, scene in enumerate(scenes):
            if progress_callback:
                progress_callback(index, len(scenes), f"Generating AI video scene {index + 1}/{len(scenes)}")
            prompt = _scene_prompt(story, scene, index)
            url = _generate_scene(prompt, seconds, "16:9", token, model, timeout)
            raw = temp / f"raw_{index:02d}.mp4"
            normalized = temp / f"scene_{index:02d}.mp4"
            _download(url, raw)
            cmd = [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(raw),
                "-t", str(seconds), "-vf",
                f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p",
                "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                "-movflags", "+faststart", str(normalized),
            ]
            subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=300)
            clips.append(normalized)

        concat = temp / "concat.txt"
        concat.write_text("".join(f"file '{p.as_posix()}'\n" for p in clips), encoding="utf-8")
        silent = temp / "picture.mp4"
        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                        "-f", "concat", "-safe", "0", "-i", str(concat),
                        "-c", "copy", "-movflags", "+faststart", str(silent)],
                       check=True, capture_output=True, text=True, timeout=300)

        narration = " ".join(str(s.get("narration", "")).strip() for s in scenes if s.get("narration"))
        dialogue = []
        for scene in scenes:
            for line in scene.get("dialogue", []) or []:
                if isinstance(line, dict) and line.get("line"):
                    dialogue.append(f"{line.get('character', 'Character')}: {line['line']}")
        narration_text = " ".join([narration, " ".join(dialogue)]).strip()
        if narration_text:
            voice = temp / "voice.wav"
            detected = detect_script_language(narration_text, language)
            create_narration(narration_text, voice, detected)
            subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                            "-i", str(silent), "-i", str(voice),
                            "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                            "-c:a", "aac", "-b:a", "160k", "-af", "apad",
                            "-shortest", "-movflags", "+faststart", str(output_path)],
                           check=True, capture_output=True, text=True, timeout=300)
        else:
            shutil.copy2(silent, output_path)
    if progress_callback:
        progress_callback(len(scenes), len(scenes), "AI video movie assembled")
    return output_path
