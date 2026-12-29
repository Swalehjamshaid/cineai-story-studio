from __future__ import annotations

import os
import secrets
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from cineai.engines.blender_renderer import render_3d_movie

APP = FastAPI(title="CineAI Blender GPU Worker", version="1.0.0")
TOKEN = os.getenv("CINEAI_BLENDER_GPU_TOKEN", "")
OUTPUT_DIR = Path(os.getenv("CINEAI_GPU_OUTPUT_DIR", "/workspace/outputs"))
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
JOBS: dict[str, dict[str, Any]] = {}
LOCK = threading.Lock()


class RenderRequest(BaseModel):
    story: dict[str, Any]
    target_seconds: int = Field(ge=3, le=10)
    scene_seconds: int = Field(default=3, ge=2, le=10)
    fps: int = Field(default=24, ge=8, le=24)
    width: int = Field(default=1920, ge=320, le=1920)
    height: int = Field(default=1080, ge=180, le=1080)
    samples: int = Field(default=4, ge=2, le=64)
    language: str = "en"


def _auth(value: str | None) -> None:
    if not TOKEN:
        raise HTTPException(503, "CINEAI_BLENDER_GPU_TOKEN is not configured")
    if not value or not secrets.compare_digest(value.removeprefix("Bearer "), TOKEN):
        raise HTTPException(401, "Invalid worker token")


def _gpu_status() -> dict[str, Any]:
    nvidia = shutil.which("nvidia-smi")
    if not nvidia:
        return {"cuda_available": False, "gpu_name": None, "driver": None}
    try:
        result = subprocess.run(
            [nvidia, "--query-gpu=name,driver_version", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=10, check=True,
        )
        first = (result.stdout or "").strip().splitlines()[0]
        name, _, driver = first.partition(",")
        return {"cuda_available": True, "gpu_name": name.strip(), "driver": driver.strip()}
    except Exception as exc:
        return {"cuda_available": False, "gpu_name": None, "driver": None, "gpu_error": str(exc)[:300]}


def _run_job(job_id: str, request: RenderRequest) -> None:
    job = JOBS[job_id]
    started = time.monotonic()
    output = OUTPUT_DIR / f"{job_id}.mp4"
    try:
        gpu = _gpu_status()
        if not gpu.get("cuda_available"):
            raise RuntimeError("No NVIDIA GPU is visible in this worker. Attach a GPU and NVIDIA Container Toolkit.")
        job.update(status="running", progress=2, message="Preparing Blender Cycles GPU render", gpu=gpu)
        backend = os.getenv("CINEAI_BLENDER_GPU_BACKEND", "OPTIX").strip().upper()
        if backend not in {"OPTIX", "CUDA"}:
            raise RuntimeError(
                f"Unsupported CINEAI_BLENDER_GPU_BACKEND={backend!r}; use OPTIX or CUDA."
            )
        os.environ["CINEAI_CYCLES_DEVICE"] = backend
        os.environ["CINEAI_CYCLES_SAMPLES"] = str(max(16, min(64, request.samples)))
        os.environ["CINEAI_RENDER_THREADS"] = str(max(1, min(os.cpu_count() or 2, 16)))
        os.environ["CINEAI_SKIP_RENDER_PREFLIGHT"] = "1"
        print(
            f"[CineAI GPU] GPU={gpu.get('gpu_name')} backend={backend} "
            f"samples={os.environ['CINEAI_CYCLES_SAMPLES']} "
            f"resolution={request.width}x{request.height}@{request.fps}",
            flush=True,
        )

        def progress(done: int, total: int, message: str) -> None:
            pct = min(94, 5 + int(88 * done / max(1, total)))
            job.update(progress=pct, message=message, frames_done=done, frames_total=total)

        with LOCK:  # one Cycles job at a time per GPU to avoid VRAM contention
            render_3d_movie(
                story=request.story,
                output_path=output,
                scene_seconds=request.scene_seconds,
                fps=request.fps,
                width=request.width,
                height=request.height,
                threads=max(1, min(os.cpu_count() or 2, 8)),
                language=request.language,
                progress_callback=progress,
            )
        if not output.is_file() or output.stat().st_size < 1024:
            raise RuntimeError("Blender did not produce a valid MP4.")
        probe = shutil.which("ffprobe")
        if probe:
            result = subprocess.run(
                [probe, "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(output)],
                capture_output=True, text=True, timeout=20,
            )
            if result.returncode != 0 or not (result.stdout or "").strip():
                raise RuntimeError("FFprobe could not validate the generated MP4.")
            job["duration"] = float(result.stdout.strip())
        job.update(status="completed", progress=100, message="MP4 rendered and verified", file=str(output),
                   size_bytes=output.stat().st_size, elapsed_seconds=round(time.monotonic() - started, 2))
    except Exception as exc:
        output.unlink(missing_ok=True)
        job.update(status="failed", progress=100, message=str(exc)[:2000], elapsed_seconds=round(time.monotonic() - started, 2))


@APP.get("/health")
def health():
    gpu = _gpu_status()
    return {"service": "cineai-blender-gpu-worker", "status": "ready" if gpu["cuda_available"] else "no_gpu",
            **gpu, "blender_path": os.getenv("BLENDER_PATH", "/opt/blender/blender"),
            "token_configured": bool(TOKEN), "output_dir": str(OUTPUT_DIR)}


@APP.post("/v1/jobs")
def create_job(payload: RenderRequest, authorization: str | None = Header(default=None)):
    _auth(authorization)
    if not payload.story.get("scenes"):
        raise HTTPException(400, "The screenplay has no scenes.")
    job_id = uuid.uuid4().hex
    JOBS[job_id] = {"status": "queued", "progress": 0, "message": "Queued", "created_at": time.time()}
    threading.Thread(target=_run_job, args=(job_id, payload), daemon=True).start()
    return {"job_id": job_id, "status": "queued"}


@APP.get("/v1/jobs/{job_id}")
def job_status(job_id: str, authorization: str | None = Header(default=None)):
    _auth(authorization)
    job = JOBS.get(job_id)
    if not job:
        # Completed files survive worker restarts on the mounted volume.
        path = OUTPUT_DIR / f"{job_id}.mp4"
        if path.is_file():
            return {"status": "completed", "progress": 100, "message": "Recovered completed MP4 from persistent worker storage",
                    "size_bytes": path.stat().st_size}
        raise HTTPException(404, "GPU job not found")
    return {k: v for k, v in job.items() if k != "file"}


@APP.get("/v1/jobs/{job_id}/video")
def job_video(job_id: str, authorization: str | None = Header(default=None)):
    _auth(authorization)
    path = OUTPUT_DIR / f"{job_id}.mp4"
    if not path.is_file() or path.stat().st_size < 1024:
        raise HTTPException(404, "Completed MP4 is not available")
    return FileResponse(path, media_type="video/mp4", filename=f"cineai_{job_id}.mp4")
