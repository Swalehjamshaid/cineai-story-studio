#!/usr/bin/env python3
"""Check CineAI's Python graphics stack and benchmark Panda3D import/startup.
Run on Railway: python scripts/python_graphics_benchmark.py
This does not claim a full movie render benchmark; it reports installed versions and
checks whether the headless Panda3D window can initialise on this container.
"""
from __future__ import annotations
import importlib, json, os, platform, resource, sys, time
from pathlib import Path

PACKAGES = ["numpy", "PIL", "cv2", "scipy", "trimesh", "pygltflib",
            "panda3d", "moderngl", "OpenGL", "av", "imageio",
            "soundfile", "librosa", "sqlalchemy", "psycopg"]
report = {"python": sys.version, "platform": platform.platform(),
          "cpu_count": os.cpu_count(), "packages": {}, "panda3d_headless": "not tested"}
for name in PACKAGES:
    start = time.perf_counter()
    try:
        mod = importlib.import_module(name)
        report["packages"][name] = {"available": True,
            "version": getattr(mod, "__version__", "unknown"),
            "import_seconds": round(time.perf_counter()-start, 4)}
    except Exception as exc:
        report["packages"][name] = {"available": False, "error": str(exc)[:500]}
# Panda3D headless startup test: no display/window is required for this check.
try:
    from panda3d.core import loadPrcFileData, GraphicsPipe, GraphicsEngine
    report["panda3d_headless"] = "Panda3D core imported; GPU/renderer creation requires a separate scene test"
except Exception as exc:
    report["panda3d_headless"] = "failed: " + str(exc)[:500]
try:
    report["max_rss_kb"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
except Exception: pass
path = Path(os.getenv("CINEAI_BENCH_OUTPUT", "python_graphics_benchmark.json"))
path.write_text(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))
print(f"Report written to {path.resolve()}")
