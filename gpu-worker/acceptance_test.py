"""End-to-end 3-second Wan acceptance test against a running GPU worker.

Run: CINEAI_GPU_WORKER_URL=https://... CINEAI_GPU_TOKEN=... python gpu-worker/acceptance_test.py
Requires ffprobe on the machine running this test.
"""
from __future__ import annotations
import json, os, time, urllib.request
from pathlib import Path

base = os.environ["CINEAI_GPU_WORKER_URL"].rstrip("/")
token = os.environ["CINEAI_GPU_TOKEN"]
headers = {"Authorization": f"Bearer {token}"}
story = {
    "title": "The Last Guardian",
    "style": "photorealistic live-action historical adventure cinema",
    "characters": [{
        "name": "Ayaan",
        "description": "A 30-year-old South Asian male actor, athletic build, expressive brown eyes, short dark hair, wearing a detailed dark indigo historical tunic, leather belt and weathered boots; same face and costume throughout the shot."
    }],
    "scenes": [{
        "title": "The Guardian Rises",
        "description": "At dawn, a lone guardian stands in a windswept stone courtyard as dust moves through shafts of sunlight.",
        "visual_prompt": "Photorealistic historical stone courtyard at dawn, detailed sandstone walls, atmospheric dust, realistic fabric texture, natural golden-hour light, cinematic composition.",
        "action": "The guardian takes two deliberate steps forward, turns toward the camera, raises his eyes with determination, and his cloak moves naturally in the wind.",
        "camera": "A smooth low-angle dolly-in from a medium-wide shot to a medium shot, subtle handheld realism.",
        "narration": "A guardian rises to face a new day."
    }]
}
req = urllib.request.Request(base + "/v1/jobs", data=json.dumps({"story": story, "target_seconds": 3, "language": "en"}).encode(), headers={**headers, "Content-Type": "application/json"}, method="POST")
with urllib.request.urlopen(req, timeout=60) as r:
    job_id = json.load(r)["job_id"]
print("GPU job:", job_id)
deadline = time.time() + 3600
while time.time() < deadline:
    req = urllib.request.Request(base + f"/v1/jobs/{job_id}", headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        status = json.load(r)
    print(status.get("progress", 0), status.get("status"), status.get("message"))
    if status.get("status") == "completed":
        break
    if status.get("status") == "failed":
        raise SystemExit("GPU acceptance render failed: " + status.get("message", "unknown error"))
    time.sleep(4)
else:
    raise SystemExit("Timed out waiting for GPU render")
req = urllib.request.Request(base + f"/v1/jobs/{job_id}/video", headers=headers)
with urllib.request.urlopen(req, timeout=300) as r:
    video = r.read()
out = Path("cineai_wan_3sec_acceptance.mp4")
out.write_bytes(video)
import subprocess
probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=width,height,avg_frame_rate", "-of", "json", str(out)], check=True, capture_output=True, text=True)
meta = json.loads(probe.stdout)
video_stream = next(s for s in meta["streams"] if "width" in s)
duration = float(meta["format"]["duration"])
assert 2.90 <= duration <= 3.10, f"Expected 3 seconds, got {duration}"
assert (video_stream["width"], video_stream["height"]) == (832, 480), video_stream
assert video_stream["avg_frame_rate"] == "24/1", video_stream
assert out.stat().st_size > 20_000, f"Video unexpectedly small: {out.stat().st_size} bytes"
print(f"PASS: {out} | {duration:.2f}s | 832x480 | 24 FPS | {out.stat().st_size:,} bytes")
print("Manual review still required: realistic human anatomy, coherent motion, face/wardrobe consistency, and no flicker.")
