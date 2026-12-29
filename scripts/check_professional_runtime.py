"""Run CineAI's canonical Cycles CPU acceptance test against configured Blender."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
blender = os.getenv("BLENDER_PATH", "/opt/blender/blender")
if not (os.path.isfile(blender) and os.access(blender, os.X_OK)):
    blender = shutil.which("blender") or blender
if not (os.path.isfile(blender) and os.access(blender, os.X_OK)):
    print(f"BLENDER_MISSING: {blender}")
    raise SystemExit(1)

script = ROOT / "scripts" / "blender_cycles_preflight.py"
result = subprocess.run(
    [blender, "--background", "--factory-startup", "--python", str(script)],
    capture_output=True, text=True, timeout=180, check=False,
)
print(result.stdout or "")
if result.stderr:
    print(result.stderr[-8000:], file=sys.stderr)
if result.returncode != 0 or "CINEAI_CYCLES_CPU_READY=True" not in (result.stdout or ""):
    raise SystemExit(result.returncode or 1)
