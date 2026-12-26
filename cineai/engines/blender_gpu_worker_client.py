"""Railway client for the authenticated Blender Cycles NVIDIA GPU worker."""
from __future__ import annotations
import json, os, time, urllib.error, urllib.request
from pathlib import Path
from typing import Any, Callable

ProgressCallback = Callable[[int, str], None] | None


def _read(url: str, token: str, timeout: int = 60) -> tuple[bytes, str]:
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read(), response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1200]
        raise RuntimeError(f"Blender GPU worker returned HTTP {exc.code}: {detail}") from exc
    except Exception as exc:
        raise RuntimeError(f"Cannot reach Blender GPU worker: {exc}") from exc


def render_on_blender_gpu_worker(
    story: dict[str, Any], output_path: str | Path, target_seconds: int,
    scene_seconds: int = 3, fps: int = 24, width: int = 1920, height: int = 1080,
    samples: int = 4, language: str = "en", progress_callback: ProgressCallback = None,
) -> Path:
    if not 3 <= int(target_seconds) <= 10:
        raise ValueError("CineAI video duration must be between 3 and 10 seconds.")
    base = os.getenv("CINEAI_BLENDER_GPU_URL", "").strip().rstrip("/")
    token = os.getenv("CINEAI_BLENDER_GPU_TOKEN", "").strip()
    if not base or not token:
        raise RuntimeError("Blender GPU worker is not configured. Set CINEAI_BLENDER_GPU_URL and CINEAI_BLENDER_GPU_TOKEN in Railway Variables.")
    payload = {
        "story": story, "target_seconds": int(target_seconds), "scene_seconds": int(scene_seconds),
        "fps": int(fps), "width": int(width), "height": int(height), "samples": int(samples), "language": language,
    }
    request = urllib.request.Request(
        f"{base}/v1/jobs", data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"}, method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            created = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1200]
        raise RuntimeError(f"Blender GPU worker rejected the job (HTTP {exc.code}): {detail}") from exc
    job_id = created.get("job_id")
    if not job_id:
        raise RuntimeError(f"Blender GPU worker returned no job ID: {created}")
    deadline = time.monotonic() + max(300, int(os.getenv("CINEAI_BLENDER_GPU_TIMEOUT", "7200")))
    poll = max(1, min(int(os.getenv("CINEAI_BLENDER_GPU_POLL_SECONDS", "3")), 15))
    last = None
    while time.monotonic() < deadline:
        raw, _ = _read(f"{base}/v1/jobs/{job_id}", token, 30)
        status = json.loads(raw.decode("utf-8"))
        pct = int(status.get("progress", 0))
        message = str(status.get("message", status.get("status", "Rendering")))
        if progress_callback and (pct, message) != last:
            progress_callback(pct, message)
            last = (pct, message)
        if status.get("status") == "completed":
            break
        if status.get("status") == "failed":
            raise RuntimeError(f"Blender GPU render failed: {message}")
        time.sleep(poll)
    else:
        raise TimeoutError(f"Blender GPU render job {job_id} exceeded its configured timeout.")
    video, content_type = _read(f"{base}/v1/jobs/{job_id}/video", token, 300)
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(video)
    if len(video) < 1024 or b"ftyp" not in video[:32]:
        destination.unlink(missing_ok=True)
        raise RuntimeError(f"Blender GPU worker returned an invalid MP4 (content type: {content_type}).")
    return destination
