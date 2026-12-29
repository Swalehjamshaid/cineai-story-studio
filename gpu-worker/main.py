"""Authenticated CineAI GPU worker using the open Wan 2.1 T2V 1.3B model.

The worker is deliberately separate from Railway. It keeps the model resident on
an NVIDIA GPU, accepts short scene jobs from the Railway app, and returns MP4.
"""
from __future__ import annotations

import hmac
import base64
import os
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any

import torch
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

APP = FastAPI(title="CineAI NVIDIA GPU Worker", version="1.0.0")
T2V_MODEL_ID = os.getenv("CINEAI_MODEL_ID", "Wan-AI/Wan2.1-T2V-1.3B-Diffusers")
I2V_MODEL_ID = os.getenv("CINEAI_I2V_MODEL_ID", "Wan-AI/Wan2.1-I2V-14B-480P-Diffusers")
OUTPUT_DIR = Path(os.getenv("CINEAI_OUTPUT_DIR", "/workspace/outputs"))
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
API_TOKEN = os.getenv("CINEAI_GPU_TOKEN", "")
INFERENCE_STEPS = max(12, min(int(os.getenv("CINEAI_INFERENCE_STEPS", "30")), 50))
GPU_LOCK = threading.Lock()
PIPE = None
I2V_PIPE = None
JOBS: dict[str, dict[str, Any]] = {}
JOBS_LOCK = threading.Lock()


class RenderRequest(BaseModel):
    story: dict[str, Any]
    target_seconds: int = Field(default=5, ge=3, le=10)
    language: str = "en"
    generation_type: str = Field(default="text_to_video", pattern="^(text_to_video|image_to_video)$")
    image_base64: str | None = None


def _auth(authorization: str | None) -> None:
    if not API_TOKEN:
        raise HTTPException(503, "GPU worker is not secured: set CINEAI_GPU_TOKEN before accepting jobs.")
    supplied = (authorization or "").removeprefix("Bearer ").strip()
    if not hmac.compare_digest(supplied, API_TOKEN):
        raise HTTPException(401, "Invalid GPU worker token.")


def _load_pipeline():
    global PIPE
    if PIPE is not None:
        return PIPE
    if not torch.cuda.is_available():
        raise RuntimeError("No NVIDIA CUDA GPU detected. Deploy this worker on an NVIDIA GPU machine.")
    from diffusers import AutoencoderKLWan, UniPCMultistepScheduler, WanPipeline
    dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    vae = AutoencoderKLWan.from_pretrained(T2V_MODEL_ID, subfolder="vae", torch_dtype=torch.float32)
    pipe = WanPipeline.from_pretrained(T2V_MODEL_ID, vae=vae, torch_dtype=dtype)
    pipe.scheduler = UniPCMultistepScheduler(
        prediction_type="flow_prediction", use_flow_sigmas=True,
        num_train_timesteps=1000, flow_shift=3.0,
    )
    # Offload modules between CPU and GPU to keep the 1.3B model viable on
    # mid-range cards. A 24GB+ card is still recommended for better headroom.
    pipe.enable_model_cpu_offload()
    if hasattr(pipe.vae, "enable_tiling"):
        pipe.vae.enable_tiling()
    PIPE = pipe
    return PIPE


def _load_i2v_pipeline():
    global I2V_PIPE
    if I2V_PIPE is not None:
        return I2V_PIPE
    if not torch.cuda.is_available():
        raise RuntimeError("No NVIDIA CUDA GPU detected. Wan image-to-video requires a separate NVIDIA GPU worker.")
    from diffusers import AutoencoderKLWan, UniPCMultistepScheduler, WanImageToVideoPipeline
    dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    vae = AutoencoderKLWan.from_pretrained(I2V_MODEL_ID, subfolder="vae", torch_dtype=torch.float32)
    pipe = WanImageToVideoPipeline.from_pretrained(I2V_MODEL_ID, vae=vae, torch_dtype=dtype)
    pipe.scheduler = UniPCMultistepScheduler(
        prediction_type="flow_prediction", use_flow_sigmas=True,
        num_train_timesteps=1000, flow_shift=3.0,
    )
    pipe.enable_model_cpu_offload()
    if hasattr(pipe.vae, "enable_tiling"):
        pipe.vae.enable_tiling()
    I2V_PIPE = pipe
    return I2V_PIPE


def _decode_reference_image(encoded: str, destination: Path):
    try:
        raw = base64.b64decode(encoded, validate=True)
        if len(raw) > 12 * 1024 * 1024:
            raise ValueError("Reference image exceeds 12 MB.")
        from PIL import Image
        from io import BytesIO
        image = Image.open(BytesIO(raw)).convert("RGB")
        # Wan I2V uses a 16:9 working frame in this initial integration.
        target = (832, 480)
        ratio = max(target[0] / image.width, target[1] / image.height)
        resized = image.resize((round(image.width * ratio), round(image.height * ratio)))
        left = (resized.width - target[0]) // 2
        top = (resized.height - target[1]) // 2
        image = resized.crop((left, top, left + target[0], top + target[1]))
        image.save(destination, format="PNG")
        return image
    except Exception as exc:
        raise ValueError(f"Could not decode the image-to-video reference image: {exc}") from exc


def build_prompt(story: dict[str, Any], scene: dict[str, Any], scene_index: int) -> str:
    cast = story.get("characters", [])
    character_lines = []
    for character in cast[:5]:
        if isinstance(character, dict):
            name = str(character.get("name", "Character"))
            description = str(character.get("description", ""))
            character_lines.append(f"{name}: {description}")
    title = str(story.get("title", "Cinematic short film"))
    action = str(scene.get("action") or scene.get("description") or scene.get("visual_prompt") or "A character moves naturally through the scene.")
    camera = str(scene.get("camera") or "smooth controlled dolly-in, medium-wide composition")
    visual = str(scene.get("visual_prompt") or "")
    style = str(story.get("style") or "photorealistic live-action cinema")
    return (
        f"A frame from a premium photorealistic live-action feature film, {style}. "
        f"Film: {title}. Scene {scene_index + 1}. "
        f"Characters and identity details: {'; '.join(character_lines) or 'realistic human actors with natural anatomy'}. "
        f"Action performed continuously on camera: {action}. Visual details: {visual}. "
        f"Camera direction: {camera}. Natural human movement, believable body mechanics, "
        "expressive faces, realistic hands, detailed costumes and fabric, physically based lighting, "
        "cinematic depth of field, coherent environment, realistic motion blur, professional color grading, "
        "high-detail film cinematography, consistent character appearance throughout the shot. "
        "No captions, no subtitles, no typography, no logos, no watermark."
    )


NEGATIVE_PROMPT = (
    "cartoon, illustration, anime, painting, 2D, 3D render, plastic skin, mannequin, "
    "static image, slideshow, frozen pose, low resolution, blurry, flicker, jitter, "
    "warped face, deformed hands, extra fingers, extra limbs, duplicate people, "
    "inconsistent clothing, bad anatomy, text, subtitles, watermark, logo"
)


def _make_clip(pipe, prompt: str, destination: Path, seconds: int, image=None) -> None:
    frames = 49 if seconds <= 3 else 81
    generator = torch.Generator(device="cuda").manual_seed(int(os.getenv("CINEAI_SEED", "42")))
    common = dict(
        prompt=prompt, negative_prompt=NEGATIVE_PROMPT, height=480, width=832,
        num_frames=frames, guidance_scale=5.0, num_inference_steps=INFERENCE_STEPS,
        generator=generator,
    )
    if image is not None:
        result = pipe(image=image, **common)
    else:
        result = pipe(**common)
    from diffusers.utils import export_to_video
    raw = destination.with_name(destination.stem + "_raw.mp4")
    export_to_video(result.frames[0], str(raw), fps=16)
    subprocess.run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(raw),
        "-t", str(seconds), "-vf", "scale=832:480:flags=lanczos,fps=24,format=yuv420p",
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
        "-movflags", "+faststart", str(destination),
    ], check=True, capture_output=True, text=True, timeout=300)
    raw.unlink(missing_ok=True)
    if not destination.is_file() or destination.stat().st_size < 20_000:
        raise RuntimeError("Wan finished without producing a valid MP4 clip.")


def _run_job(job_id: str, request: RenderRequest) -> None:
    job = JOBS[job_id]
    started = time.monotonic()
    try:
        if not 3 <= request.target_seconds <= 10:
            raise ValueError("Wan 2.1 video duration must be between 3 and 10 seconds.")
        scenes = request.story.get("scenes") or []
        if not scenes:
            raise ValueError("The screenplay has no scenes to render.")
        # Hard product limit: one generated video is 3–10 seconds.
        # A 6–10 second output is assembled from at most two Wan shots,
        # each capped at five seconds.
        remaining = request.target_seconds
        shot_specs: list[tuple[dict[str, Any], int, int]] = []
        shot_index = 0
        while remaining > 0:
            scene = scenes[min(shot_index, len(scenes) - 1)]
            seconds = min(5, remaining)
            shot_specs.append((scene, seconds, shot_index))
            remaining -= seconds
            shot_index += 1
        if len(shot_specs) > 2:
            raise ValueError("The 10-second limit allows no more than two generated shots.")
        if request.generation_type == "image_to_video" and not request.image_base64:
            raise ValueError("Image-to-video requires an uploaded reference image.")
        if request.generation_type == "text_to_video" and request.image_base64:
            raise ValueError("Do not send a reference image for text-to-video.")
        job.update(status="running", progress=2, message="Loading Wan 2.1 on the NVIDIA GPU…")
        with GPU_LOCK:
            pipe = _load_i2v_pipeline() if request.generation_type == "image_to_video" else _load_pipeline()
            clips: list[Path] = []
            with tempfile.TemporaryDirectory(prefix=f"cineai-{job_id}-", dir=str(OUTPUT_DIR)) as temp:
                temp_path = Path(temp)
                reference_image = _decode_reference_image(request.image_base64, temp_path / "reference.png") if request.image_base64 else None
                for index, (scene, seconds, scene_index) in enumerate(shot_specs):
                    job.update(progress=5 + int(85 * index / len(shot_specs)), message=f"Generating {request.generation_type.replace('_', ' ')} shot {index + 1}/{len(shot_specs)}…")
                    clip = temp_path / f"shot_{index:03d}.mp4"
                    _make_clip(pipe, build_prompt(request.story, scene, scene_index), clip, seconds, image=reference_image)
                    clips.append(clip)
                output = OUTPUT_DIR / f"{job_id}.mp4"
                if len(clips) == 1:
                    shutil.copyfile(clips[0], output)
                else:
                    concat = temp_path / "concat.txt"
                    concat.write_text("".join(f"file '{p.as_posix()}'\n" for p in clips), encoding="utf-8")
                    subprocess.run([
                        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
                        "-i", str(concat), "-c", "copy", "-movflags", "+faststart", str(output),
                    ], check=True, capture_output=True, text=True, timeout=600)
            job.update(status="completed", progress=100, message="MP4 ready", file=str(output), elapsed_seconds=round(time.monotonic() - started, 1))
    except Exception as exc:
        job.update(status="failed", message=str(exc)[:1500], elapsed_seconds=round(time.monotonic() - started, 1))


@APP.get("/health")
def health():
    cuda = torch.cuda.is_available()
    return {
        "service": "cineai-gpu-worker", "status": "ready" if cuda else "no_cuda",
        "cuda_available": cuda,
        "gpu_name": torch.cuda.get_device_name(0) if cuda else None,
        "vram_gb": round(torch.cuda.get_device_properties(0).total_memory / (1024 ** 3), 1) if cuda else 0,
        "model": T2V_MODEL_ID, "i2v_model": I2V_MODEL_ID, "model_loaded": PIPE is not None, "i2v_model_loaded": I2V_PIPE is not None,
        "token_configured": bool(API_TOKEN),
    }


@APP.post("/v1/jobs")
def create_job(payload: RenderRequest, background_tasks: BackgroundTasks, authorization: str | None = Header(default=None)):
    _auth(authorization)
    job_id = uuid.uuid4().hex
    JOBS[job_id] = {"status": "queued", "progress": 0, "message": "Queued", "created_at": time.time()}
    background_tasks.add_task(_run_job, job_id, payload)
    return {"job_id": job_id, "status": "queued"}


@APP.get("/v1/jobs/{job_id}")
def job_status(job_id: str, authorization: str | None = Header(default=None)):
    _auth(authorization)
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "GPU job not found. It may have expired after a worker restart.")
    return {k: v for k, v in job.items() if k != "file"}


@APP.get("/v1/jobs/{job_id}/video")
def job_video(job_id: str, authorization: str | None = Header(default=None)):
    _auth(authorization)
    job = JOBS.get(job_id)
    if not job or job.get("status") != "completed" or not job.get("file"):
        raise HTTPException(409, "Video is not ready.")
    return FileResponse(job["file"], media_type="video/mp4", filename="cineai_movie.mp4")
