"""Tiny real Cycles CPU render used by Docker and CineAI runtime preflight."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import bpy
from cineai.engines.cycles_runtime import ensure_cycles_cpu

out = os.getenv("CINEAI_CYCLES_TEST_OUTPUT", "/tmp/cineai_cycles_acceptance.png")
ensure_cycles_cpu(bpy.context.scene, render_test=True, test_output=out)
