"""Render and validate a real 3-second CineAI Blender/Cycles acceptance video.

Run inside the deployed container:
    python scripts/acceptance_render.py
The output is written to /app/exports/cineai_acceptance_3sec.mp4 by default.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from cineai.engines.blender_renderer import render_3d_movie


def main() -> None:
    output = Path(os.getenv("CINEAI_ACCEPTANCE_OUTPUT", "/app/exports/cineai_acceptance_3sec.mp4"))
    story = {
        "title": "CineAI 3-Second Acceptance Test",
        "logline": "A character walks into a cinematic scene and looks toward the horizon.",
        "characters": [{
            "name": "Mira",
            "role": "protagonist",
            "description": "A young adventurer with a distinctive jacket and boots.",
        }],
        "scenes": [{
            "title": "The First Step",
            "description": "Mira walks forward through a cinematic outdoor setting and looks toward the distant horizon.",
            "visual_prompt": "Cinematic wide shot, layered outdoor environment, warm rim lighting, clear character silhouette.",
            "narration": "A new journey begins.",
            "action": "Mira walks forward, then turns to look at the horizon.",
            "characters_present": ["Mira"],
        }],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    render_3d_movie(
        story=story,
        output_path=output,
        scene_seconds=3,
        fps=8,
        width=640,
        height=360,
        threads=int(os.getenv("CINEAI_RENDER_THREADS", "2")),
        language="en",
        narration_enabled=True,
        burn_captions=True,
    )
    if not output.is_file() or output.stat().st_size < 1500:
        raise SystemExit("ACCEPTANCE_FAILED: MP4 missing or too small")
    ffprobe = os.getenv("FFPROBE_PATH", "ffprobe")
    probe = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "format=duration,size",
         "-of", "default=noprint_wrappers=1", str(output)],
        capture_output=True, text=True, timeout=30, check=False,
    )
    if probe.returncode != 0:
        raise SystemExit(f"ACCEPTANCE_FAILED: ffprobe could not read MP4: {probe.stderr[-2000:]}")
    print("CINEAI_ACCEPTANCE_VIDEO_READY", flush=True)
    print(f"OUTPUT={output}", flush=True)
    print(probe.stdout.strip(), flush=True)


if __name__ == "__main__":
    main()
