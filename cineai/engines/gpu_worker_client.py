"""Railway-side client for the separately hosted authenticated CineAI GPU worker."""
from __future__ import annotations

import json
import base64
import logging
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[int, str], None] | None


def _request(url: str, token: str, timeout: int = 60) -> tuple[bytes, str]:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.read(), response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1000]
        raise RuntimeError(f"GPU worker returned HTTP {exc.code}: {detail}") from exc
    except Exception as exc:
        raise RuntimeError(f"Cannot reach the CineAI GPU worker: {exc}") from exc


def render_on_gpu_worker(
    story: dict[str, Any], output_path: str | Path, target_seconds: int,
    language: str = "en", progress_callback: ProgressCallback = None,
    image_bytes: bytes | None = None,
) -> Path:
    if not 3 <= int(target_seconds) <= 10:
        raise ValueError("CineAI video duration must be between 3 and 10 seconds.")
    base = os.getenv("CINEAI_GPU_WORKER_URL", "").strip().rstrip("/")
    token = os.getenv("CINEAI_GPU_TOKEN", "").strip()
    logger.info("[CINEAI-GPU] Worker config: url_configured=%s token_configured=%s", bool(base), bool(token))
    if not base or not token:
        raise RuntimeError("GPU worker is not connected. Set CINEAI_GPU_WORKER_URL and CINEAI_GPU_TOKEN in Railway Variables.")
    generation_type = "image_to_video" if image_bytes else "text_to_video"
    if image_bytes and len(image_bytes) > 12 * 1024 * 1024:
        raise ValueError("Reference image must be 12 MB or smaller.")
    payload_data = {"story": story, "target_seconds": int(target_seconds), "language": language,
                    "generation_type": generation_type}
    if image_bytes:
        payload_data["image_base64"] = base64.b64encode(image_bytes).decode("ascii")
    payload = json.dumps(payload_data).encode("utf-8")
    req = urllib.request.Request(
        f"{base}/v1/jobs", data=payload,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        method="POST",
    )
    logger.info("[CINEAI-GPU] Submitting render request to %s/v1/jobs (duration=%ss)", base, target_seconds)
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            created = json.loads(response.read().decode("utf-8"))
            logger.info("[CINEAI-GPU] Worker accepted job: %s", created.get("job_id"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1000]
        raise RuntimeError(f"GPU worker rejected the render request (HTTP {exc.code}): {detail}") from exc
    except Exception as exc:
        raise RuntimeError(f"Could not submit job to the GPU worker: {exc}") from exc
    job_id = created.get("job_id")
    if not job_id:
        raise RuntimeError(f"GPU worker returned no job ID: {created}")

    deadline = time.monotonic() + max(600, int(os.getenv("CINEAI_GPU_RENDER_TIMEOUT", "7200")))
    last_progress = -1
    while time.monotonic() < deadline:
        raw, _ = _request(f"{base}/v1/jobs/{job_id}", token, timeout=30)
        status = json.loads(raw.decode("utf-8"))
        logger.info("[CINEAI-GPU] Job %s status=%s progress=%s message=%s", job_id, status.get("status"), status.get("progress"), status.get("message"))
        pct = int(status.get("progress", 0))
        message = str(status.get("message", status.get("status", "Rendering")))
        if progress_callback and pct != last_progress:
            progress_callback(pct, message)
            last_progress = pct
        if status.get("status") == "completed":
            break
        if status.get("status") == "failed":
            raise RuntimeError(f"GPU video generation failed: {message}")
        time.sleep(max(2, min(int(os.getenv("CINEAI_GPU_POLL_SECONDS", "4")), 15)))
    else:
        raise TimeoutError(f"GPU worker job {job_id} exceeded the configured render timeout.")

    video, content_type = _request(f"{base}/v1/jobs/{job_id}/video", token, timeout=300)
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(video)
    logger.info("[CINEAI-GPU] Downloaded MP4 to %s (%s bytes)", destination, len(video))
    if "video/" not in content_type and not video[:64].startswith(b"\x00\x00\x00"):
        # MP4 files usually begin with an ISO BMFF ftyp box at offset 4.
        if len(video) < 1024 or b"ftyp" not in video[:32]:
            destination.unlink(missing_ok=True)
            raise RuntimeError("GPU worker response was not a valid MP4 video.")
    if not destination.is_file() or destination.stat().st_size < 1024:
        raise RuntimeError("GPU worker returned an empty MP4 file.")
    return destination
