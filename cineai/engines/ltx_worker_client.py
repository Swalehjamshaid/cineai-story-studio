"""Client for CineAI's separate LTX-Video GPU worker."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

ProgressCallback = Callable[[int, str], None] | None


def _call(url: str, token: str, payload: bytes | None = None, method: str = "GET", timeout: int = 60):
    req = urllib.request.Request(
        url, data=payload, method=method,
        headers={"Authorization": f"Bearer {token}", **({"Content-Type": "application/json"} if payload else {})},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return response.read(), response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1500]
        raise RuntimeError(f"LTX worker returned HTTP {exc.code}: {detail}") from exc
    except Exception as exc:
        raise RuntimeError(f"Cannot reach the LTX GPU worker: {exc}") from exc


def render_on_ltx_worker(
    story: dict[str, Any], output_path: str | Path, target_seconds: int,
    profile: str = "quality", language: str = "en",
    progress_callback: ProgressCallback = None,
) -> Path:
    if not 3 <= int(target_seconds) <= 10:
        raise ValueError("CineAI duration must be between 3 and 10 seconds.")
    base = os.getenv("CINEAI_LTX_WORKER_URL", "").strip().rstrip("/")
    token = os.getenv("CINEAI_LTX_TOKEN", "").strip()
    if not base or not token:
        raise RuntimeError("Configure CINEAI_LTX_WORKER_URL and CINEAI_LTX_TOKEN in Railway Variables.")
    payload = json.dumps({
        "story": story, "target_seconds": int(target_seconds),
        "profile": profile, "language": language,
    }).encode("utf-8")
    raw, _ = _call(f"{base}/v1/jobs", token, payload, method="POST")
    created = json.loads(raw.decode("utf-8"))
    job_id = created.get("job_id")
    if not job_id:
        raise RuntimeError(f"LTX worker returned no job ID: {created}")
    timeout = max(900, int(os.getenv("CINEAI_LTX_TIMEOUT", "10800")))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        raw, _ = _call(f"{base}/v1/jobs/{job_id}", token, timeout=45)
        status = json.loads(raw.decode("utf-8"))
        pct = int(status.get("progress", 0))
        message = str(status.get("message") or status.get("status"))
        if progress_callback:
            progress_callback(pct, message)
        if status.get("status") == "completed":
            break
        if status.get("status") == "failed":
            raise RuntimeError(f"LTX video generation failed: {message}")
        time.sleep(max(2, min(int(os.getenv("CINEAI_LTX_POLL_SECONDS", "5")), 20)))
    else:
        raise TimeoutError(f"LTX job {job_id} exceeded {timeout} seconds.")
    video, content_type = _call(f"{base}/v1/jobs/{job_id}/video", token, timeout=600)
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(video)
    if len(video) < 20_000 or b"ftyp" not in video[:64]:
        destination.unlink(missing_ok=True)
        raise RuntimeError(f"LTX worker did not return a valid MP4 (content type: {content_type}).")
    return destination
