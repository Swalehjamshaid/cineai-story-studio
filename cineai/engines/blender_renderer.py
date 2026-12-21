from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

BLENDER_PATH = os.getenv("BLENDER_PATH", "/usr/bin/blender")
SCENE_SCRIPT = Path(__file__).with_name("blender_scene.py")


def _find_blender() -> str:
    candidate = Path(BLENDER_PATH)
    if candidate.is_file():
        return str(candidate)
    if BLENDER_PATH == "blender":
        return "blender"
    # Fall back to PATH if the configured path is not an absolute executable.
    from shutil import which
    found = which(BLENDER_PATH)
    if found:
        return found
    raise RuntimeError(
        f"Blender executable not found at {BLENDER_PATH!r}. Check Dockerfile and BLENDER_PATH."
    )


def render_3d_movie(
    story: dict[str, Any],
    output_path: str | Path,
    scene_seconds: int = 3,
    fps: int = 8,
    width: int = 640,
    height: int = 360,
    threads: int | None = None,
) -> Path:
    """Render a CPU-friendly, stylized animated MP4 with Blender."""
    output_path = Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if not SCENE_SCRIPT.is_file():
        raise RuntimeError(f"Blender scene script is missing: {SCENE_SCRIPT}")

    scenes = story.get("scenes") or []
    if not scenes:
        raise RuntimeError("The screenplay contains no scenes.")
    # Protect a shared Railway CPU from unexpectedly huge user jobs.
    scenes = scenes[:6]
    safe_fps = max(6, min(int(fps), 15))
    safe_seconds = max(2, min(int(scene_seconds), 8))
    safe_width = max(320, min(int(width), 1280))
    safe_height = max(180, min(int(height), 720))
    cpu_threads = max(1, min(int(threads or os.getenv("CINEAI_RENDER_THREADS", "2")), 4))

    with tempfile.TemporaryDirectory(prefix="cineai-blender-") as temp_dir:
        story_file = Path(temp_dir) / "story.json"
        story_file.write_text(
            json.dumps({**story, "scenes": scenes}, ensure_ascii=False),
            encoding="utf-8",
        )
        command = [
            _find_blender(), "--background", "--factory-startup",
            "--threads", str(cpu_threads), "--python", str(SCENE_SCRIPT), "--",
            str(story_file), str(output_path), str(safe_seconds), str(safe_fps),
            str(safe_width), str(safe_height),
        ]
        timeout_seconds = max(300, len(scenes) * safe_seconds * safe_fps * 8)
        try:
            result = subprocess.run(
                command, capture_output=True, text=True, timeout=timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                f"Blender exceeded the {timeout_seconds}-second render limit. "
                "Try Fast Preview or fewer scenes."
            ) from exc

        log = ((result.stdout or "") + "\n" + (result.stderr or ""))[-9000:]
        if result.returncode != 0:
            raise RuntimeError(f"Blender rendering failed (exit {result.returncode}):\n{log}")

    if not output_path.is_file() or output_path.stat().st_size < 1024:
        raise RuntimeError("Blender did not create a valid MP4. Check Railway deployment logs.")
    return output_path
