from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any


BLENDER_PATH = os.getenv("BLENDER_PATH", "/usr/bin/blender")
SCENE_SCRIPT = Path(__file__).with_name("blender_scene.py")


def render_3d_movie(
    story: dict[str, Any],
    output_path: str | Path,
    scene_seconds: int = 5,
    fps: int = 12,
    width: int = 640,
    height: int = 360,
) -> Path:
    """
    Render a simple procedural 3D animated movie from CineAI's screenplay.

    This first integration uses Blender-generated stylized 3D scenes and
    characters. It does not yet create photorealistic humans or lip-sync.
    """
    output_path = Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if not Path(BLENDER_PATH).exists():
        # Allow PATH lookup when BLENDER_PATH is just an executable name.
        if BLENDER_PATH == "blender":
            blender_executable = "blender"
        else:
            raise RuntimeError(
                f"Blender executable was not found at {BLENDER_PATH!r}. "
                "Check the Dockerfile and BLENDER_PATH environment variable."
            )
    else:
        blender_executable = BLENDER_PATH

    if not SCENE_SCRIPT.exists():
        raise RuntimeError(f"Blender scene script is missing: {SCENE_SCRIPT}")

    safe_fps = max(8, min(int(fps), 30))
    safe_seconds = max(2, min(int(scene_seconds), 20))
    safe_width = max(320, min(int(width), 1920))
    safe_height = max(180, min(int(height), 1080))

    with tempfile.TemporaryDirectory(prefix="cineai-blender-") as temp_dir:
        story_file = Path(temp_dir) / "story.json"
        story_file.write_text(
            json.dumps(story, ensure_ascii=False),
            encoding="utf-8",
        )

        command = [
            blender_executable,
            "--background",
            "--factory-startup",
            "--python",
            str(SCENE_SCRIPT),
            "--",
            str(story_file),
            str(output_path),
            str(safe_seconds),
            str(safe_fps),
            str(safe_width),
            str(safe_height),
        ]

        try:
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=max(1800, len(story.get("scenes", [])) * safe_seconds * 90),
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                "Blender rendering exceeded its time limit. Try fewer scenes "
                "or a lower resolution."
            ) from exc

        if result.returncode != 0:
            details = (result.stderr or result.stdout or "No Blender log output")[-6000:]
            raise RuntimeError(f"Blender rendering failed:\n{details}")

    if not output_path.exists() or output_path.stat().st_size == 0:
        raise RuntimeError(
            "Blender finished without creating an MP4. Check the Railway deployment logs."
        )

    return output_path
