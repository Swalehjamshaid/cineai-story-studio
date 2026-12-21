from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from cineai.engines.audio import create_narration, detect_script_language

BLENDER_PATH = os.getenv("BLENDER_PATH", "/usr/bin/blender")
SCENE_SCRIPT = Path(__file__).with_name("blender_scene.py")

def _find_executable(configured: str, label: str) -> str:
    found = shutil.which(configured)
    if found:
        return found
    candidate = Path(configured)
    if candidate.is_file():
        return str(candidate)
    raise RuntimeError(f"{label} executable not found: {configured!r}")

def _run(command: list[str], timeout: int, label: str) -> subprocess.CompletedProcess:
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"{label} exceeded its {timeout}-second time limit.") from exc
    if result.returncode != 0:
        log = ((result.stdout or "") + "\n" + (result.stderr or ""))[-7000:]
        raise RuntimeError(f"{label} failed (exit {result.returncode}):\n{log}")
    return result

def render_3d_movie(
    story: dict[str, Any],
    output_path: str | Path,
    scene_seconds: int = 3,
    fps: int = 8,
    width: int = 640,
    height: int = 360,
    threads: int | None = None,
    language: str = "en",
    narration_language: str | None = None,
    narration_speed: int = 150,
) -> Path:
    """Render Blender video, synthesize scene narration, and mux AAC audio."""
    output_path = Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not SCENE_SCRIPT.is_file():
        raise RuntimeError(f"Blender scene script is missing: {SCENE_SCRIPT}")
    scenes = (story or {}).get("scenes") or []
    if not scenes:
        raise RuntimeError("The screenplay contains no scenes.")
    scenes = scenes[:6]
    lang = narration_language or language or "en"
    all_narration = " ".join(
        str(item.get("narration", "")).strip()
        for item in scenes if str(item.get("narration", "")).strip()
    )
    lang = detect_script_language(all_narration, lang)
    blender = _find_executable(BLENDER_PATH, "Blender")
    ffmpeg = _find_executable(os.getenv("FFMPEG_PATH", "ffmpeg"), "FFmpeg")
    cpu_threads = max(1, min(int(threads or os.getenv("CINEAI_RENDER_THREADS", "2")), 4))
    safe_fps = max(6, min(int(fps), 15))
    safe_seconds = max(2, min(int(scene_seconds), 8))
    safe_width = max(320, min(int(width), 1280))
    safe_height = max(180, min(int(height), 720))

    with tempfile.TemporaryDirectory(prefix="cineai-blender-") as temp_dir:
        temp = Path(temp_dir)
        story_file = temp / "story.json"
        silent_video = temp / "silent.mp4"
        narration_files: list[Path] = []
        story_file.write_text(
            json.dumps({**story, "scenes": scenes}, ensure_ascii=False),
            encoding="utf-8"
        )
        command = [
            blender, "--background", "--factory-startup", "--threads", str(cpu_threads),
            "--python", str(SCENE_SCRIPT), "--", str(story_file), str(silent_video),
            str(safe_seconds), str(safe_fps), str(safe_width), str(safe_height),
        ]
        timeout = max(300, len(scenes) * safe_seconds * safe_fps * 12)
        _run(command, timeout, "Blender rendering")
        if not silent_video.is_file() or silent_video.stat().st_size < 1024:
            raise RuntimeError("Blender did not produce a valid video.")

        for index, item in enumerate(scenes, start=1):
            narration = str(item.get("narration", "")).strip()
            if not narration:
                continue
            wav = temp / f"narration_{index:02d}.wav"
            create_narration(narration, wav, lang, narration_speed)
            narration_files.append(wav)

        if not narration_files:
            raise RuntimeError("No scene narration was supplied; cannot create a voiced movie.")

        # Concatenate narration clips in scene order. This is narration, not music.
        concat_file = temp / "audio_list.txt"
        concat_file.write_text(
            "".join(f"file '{p.as_posix()}'\n" for p in narration_files),
            encoding="utf-8"
        )
        narration_wav = temp / "narration.wav"
        _run([
            ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
            "-c:a", "pcm_s16le", str(narration_wav)
        ], 180, "Narration concatenation")

        # Fit narration to video duration; pad silence if speech is shorter.
        _run([
            ffmpeg, "-y", "-i", str(silent_video), "-i", str(narration_wav),
            "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac",
            "-b:a", "128k", "-af", "apad", "-shortest", "-movflags", "+faststart",
            str(output_path)
        ], 180, "Audio/video muxing")

    if not output_path.is_file() or output_path.stat().st_size < 1500:
        raise RuntimeError("Final MP4 was not created.")
    # Verify an audio stream exists.
    ffprobe = shutil.which(os.getenv("FFPROBE_PATH", "ffprobe"))
    if ffprobe:
        probe = subprocess.run(
            [ffprobe, "-v", "error", "-select_streams", "a:0",
             "-show_entries", "stream=codec_name", "-of", "default=nw=1",
             str(output_path)], capture_output=True, text=True, timeout=20, check=False
        )
        if probe.returncode != 0 or not (probe.stdout or "").strip():
            raise RuntimeError("Final MP4 has no audio stream; narration mux verification failed.")
    return output_path
