"""Optional open-source ComfyUI video workflow adapter.

Uses ComfyUI's local HTTP API and an exported API-format workflow. No hosted
inference provider is required; the user supplies their own local GPU host.
"""
from __future__ import annotations

import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from cineai.engines.audio import create_narration, detect_script_language
from cineai.engines.cinematic_direction import visual_direction, NEGATIVE_LIVE_ACTION

ProgressCallback = Callable[[int, int, str], None] | None


def _request_json(url: str, payload: dict[str, Any] | None = None, timeout: int = 60) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        url, data=data,
        headers={"Content-Type": "application/json"} if data is not None else {},
        method="POST" if data is not None else "GET",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _download_output(base_url: str, item: dict[str, Any], destination: Path) -> None:
    query = urllib.parse.urlencode({
        "filename": item["filename"],
        "subfolder": item.get("subfolder", ""),
        "type": item.get("type", "output"),
    })
    with urllib.request.urlopen(f"{base_url}/view?{query}", timeout=180) as response:
        destination.write_bytes(response.read())
    if not destination.is_file() or destination.stat().st_size < 1024:
        raise RuntimeError("ComfyUI returned an empty or invalid video file.")


def _scene_prompt(story: dict[str, Any], scene: dict[str, Any], index: int) -> str:
    cast = "; ".join(
        f"{c.get('name', 'Character')}: {c.get('description', '')}"
        for c in story.get("characters", []) if isinstance(c, dict)
    )
    style = story.get("style", "Realistic Live-Action Cinema")
    direction = visual_direction(style)
    return "\n".join(filter(None, [
        f"Film: {story.get('title', 'CineAI film')}",
        f"Visual style: {style}",
        f"Production direction: {direction}",
        f"Character continuity: {cast}",
        f"Scene {index + 1}: {scene.get('title', '')}",
        str(scene.get("visual_prompt", "")),
        f"Action: {scene.get('action', scene.get('description', ''))}",
        f"Camera: {scene.get('camera', 'cinematic camera movement')}",
        "Keep character identity, clothing and environment consistent. " + (f"Negative constraints: {NEGATIVE_LIVE_ACTION}" if style == "Realistic Live-Action Cinema" else "") + " No text, logos or watermark.",
    ]))


def render_comfyui_video(
    story: dict[str, Any], output_path: str | Path, scene_seconds: int = 5,
    language: str = "en", progress_callback: ProgressCallback = None,
) -> Path:
    base = os.getenv("COMFYUI_URL", "http://127.0.0.1:8188").rstrip("/")
    workflow_path = Path(os.getenv("COMFYUI_WORKFLOW_JSON", "comfyui_workflow_api.json"))
    if not workflow_path.is_file():
        raise RuntimeError(
            "ComfyUI workflow is missing. Export an API-format workflow from ComfyUI "
            "and set COMFYUI_WORKFLOW_JSON to its path. See docs/OPEN_SOURCE_VIDEO_SETUP.md."
        )
    workflow = json.loads(workflow_path.read_text(encoding="utf-8"))
    if not isinstance(workflow, dict) or not workflow:
        raise RuntimeError("COMFYUI_WORKFLOW_JSON must contain a non-empty API workflow object.")
    node_id = os.getenv("COMFYUI_PROMPT_NODE_ID", "").strip()
    input_name = os.getenv("COMFYUI_PROMPT_INPUT", "text").strip()
    if not node_id or node_id not in workflow:
        raise RuntimeError("Set COMFYUI_PROMPT_NODE_ID to the text-prompt node ID in your API workflow.")
    node_inputs = workflow[node_id].get("inputs", {})
    if input_name not in node_inputs:
        raise RuntimeError(f"Prompt input {input_name!r} was not found on ComfyUI node {node_id}.")

    scenes = story.get("scenes", [])
    if not scenes:
        raise RuntimeError("The screenplay contains no scenes.")
    output_path = Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_dir = output_path.parent / f".{output_path.stem}_comfyui"
    temp_dir.mkdir(parents=True, exist_ok=True)
    clips: list[Path] = []
    timeout = max(120, min(int(os.getenv("COMFYUI_TIMEOUT", "1800")), 7200))
    poll_interval = max(1, min(int(os.getenv("COMFYUI_POLL_INTERVAL", "3")), 15))

    for index, scene in enumerate(scenes):
        job = json.loads(json.dumps(workflow))
        job[node_id]["inputs"][input_name] = _scene_prompt(story, scene, index)
        submitted = _request_json(f"{base}/prompt", {"prompt": job}, timeout=60)
        prompt_id = submitted.get("prompt_id")
        if not prompt_id:
            raise RuntimeError(f"ComfyUI did not return a prompt_id: {submitted}")
        started = time.monotonic()
        history: dict[str, Any] = {}
        while time.monotonic() - started < timeout:
            history = _request_json(f"{base}/history/{prompt_id}", timeout=30)
            record = history.get(prompt_id, {})
            outputs = record.get("outputs", {})
            files = [
                item for output in outputs.values() if isinstance(output, dict)
                for key in ("videos", "gifs") for item in output.get(key, [])
                if isinstance(item, dict) and item.get("filename")
            ]
            if files:
                clip = temp_dir / f"scene_{index:02d}.mp4"
                _download_output(base, files[0], clip)
                clips.append(clip)
                break
            status = record.get("status", {})
            if status.get("status_str") == "error":
                raise RuntimeError(f"ComfyUI scene {index + 1} failed: {status}")
            time.sleep(poll_interval)
        else:
            raise TimeoutError(f"ComfyUI scene {index + 1} exceeded {timeout} seconds.")
        if progress_callback:
            progress_callback(index + 1, len(scenes), f"ComfyUI rendered scene {index + 1}/{len(scenes)}")

    if not clips:
        raise RuntimeError("ComfyUI completed without returning video outputs. Ensure the workflow uses a video output node.")

    import subprocess
    ffmpeg = os.getenv("FFMPEG_PATH", "ffmpeg")
    normalized: list[Path] = []
    for i, clip in enumerate(clips):
        target = temp_dir / f"normalized_{i:02d}.mp4"
        subprocess.run([
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(clip),
            "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=24,format=yuv420p",
            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-movflags", "+faststart", str(target),
        ], check=True, capture_output=True, text=True, timeout=600)
        normalized.append(target)
    concat = temp_dir / "concat.txt"
    concat.write_text("".join(f"file '{p.as_posix()}'\n" for p in normalized), encoding="utf-8")
    silent = temp_dir / "silent.mp4"
    subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(concat), "-c", "copy", str(silent)], check=True, capture_output=True, text=True, timeout=300)

    narration = " ".join(str(scene.get("narration", "")).strip() for scene in scenes if scene.get("narration"))
    if narration:
        voice = temp_dir / "narration.wav"
        lang = detect_script_language(narration, language)
        create_narration(narration, voice, lang)
        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(silent), "-i", str(voice), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11,apad", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(output_path)], check=True, capture_output=True, text=True, timeout=300)
    else:
        output_path.write_bytes(silent.read_bytes())
    return output_path
