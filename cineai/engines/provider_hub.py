"""CineAI single integration hub.

Routes rendering between Railway-local engines and remote CineAI v1 workers.
A remote worker is considered render-compatible only when it implements the
complete CineAI v1 contract and returns an actual MP4 file.

Expected remote contract:
  GET  /health                         -> {"status": "ready"|"ok"}
  POST /v1/jobs                        -> {"job_id": "..."}
  GET  /v1/jobs/{job_id}               -> {"status": "queued|running|completed|failed", ...}
  GET  /v1/jobs/{job_id}/video         -> MP4 bytes

The Kaggle CPU Worker V3 currently exposes /process and /result/{job_id} and
only writes JSON scene metadata. It is deliberately NOT treated as an MP4
rendering worker. Keep CINEAI_CPU_RENDER_MODE=railway until a real MP4 worker
implements the contract above.
"""
from __future__ import annotations

import base64
import json
import logging
import os
import random
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

log = logging.getLogger("cineai.provider_hub")
Progress = Callable[[int, str], None] | None


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _json_env(name: str, default: Any) -> Any:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{name} must contain valid JSON: {exc}") from exc
    if not isinstance(value, list):
        raise RuntimeError(f"{name} must be a JSON array")
    return value


def _request(
    url: str,
    token: str = "",
    method: str = "GET",
    payload: dict | None = None,
    timeout: int = 60,
) -> tuple[bytes, str]:
    """HTTP request with bounded retries for idempotent GET requests only."""
    headers = {"Accept": "application/json, video/mp4, application/octet-stream"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    if data is not None:
        headers["Content-Type"] = "application/json"

    method = method.upper()
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    retries = max(0, min(12, int(os.getenv("CINEAI_PROVIDER_CONNECT_RETRIES", "8"))))
    attempts = retries + 1 if method == "GET" else 1
    last_error: Exception | None = None

    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read(), response.headers.get("Content-Type", "")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:1500]
            if exc.code == 404:
                raise RuntimeError(
                    f"HTTP 404 from provider at {method} {url}. The worker is reachable, "
                    f"but this endpoint is not registered. Check that the worker implements "
                    f"the CineAI v1 route. Response: {detail}"
                ) from exc
            if exc.code in {401, 403}:
                raise RuntimeError(
                    f"HTTP {exc.code} from provider at {method} {url}; check the worker token. {detail}"
                ) from exc
            raise RuntimeError(f"HTTP {exc.code} from provider at {method} {url}: {detail}") from exc
        except Exception as exc:
            last_error = exc
            if method != "GET" or attempt >= attempts - 1:
                break
            delay = min(10.0, 1.5 * (2 ** attempt))
            log.warning(
                "[ProviderHub] GET attempt %d/%d failed for %s: %s; retrying in %.1fs",
                attempt + 1, attempts, url, exc, delay,
            )
            time.sleep(delay)

    raise RuntimeError(
        f"Provider connection failed for {method} {url} after {attempts} attempt(s): "
        f"{type(last_error).__name__}: {last_error}"
    ) from last_error


def _worker_config(worker: dict, name: str = "worker") -> tuple[str, str]:
    if not isinstance(worker, dict):
        raise RuntimeError(f"{name} configuration must be an object")
    url = str(worker.get("url") or "").strip().rstrip("/")
    if not url.startswith(("https://", "http://")):
        raise RuntimeError(f"{name} URL must start with https:// or http://")
    return url, str(worker.get("token") or "").strip()


def _v1_render(
    worker: dict,
    story: dict,
    output_path: str | Path,
    seconds: int,
    language: str,
    progress: Progress,
    image_bytes: bytes | None = None,
) -> Path:
    """Submit, poll and download a job using the CineAI v1 MP4 contract."""
    base, token = _worker_config(worker)
    payload = {
        "story": story,
        "target_seconds": int(seconds),
        "language": language,
        "generation_type": "image_to_video" if image_bytes else "text_to_video",
    }
    if image_bytes:
        payload["image_base64"] = base64.b64encode(image_bytes).decode("ascii")

    raw, _ = _request(base + "/v1/jobs", token, "POST", payload, timeout=90)
    try:
        created = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise RuntimeError(f"Provider returned invalid JSON when creating a job: {raw[:500]!r}") from exc
    job_id = created.get("job_id") if isinstance(created, dict) else None
    if not job_id:
        raise RuntimeError(f"Provider did not return job_id from POST /v1/jobs: {created}")

    deadline = time.monotonic() + max(60, int(os.getenv("CINEAI_PROVIDER_TIMEOUT", "7200")))
    poll_seconds = max(1, min(30, int(os.getenv("CINEAI_PROVIDER_POLL_SECONDS", "4"))))
    last_state: dict = {}

    while time.monotonic() < deadline:
        raw, _ = _request(f"{base}/v1/jobs/{job_id}", token, timeout=45)
        try:
            state = json.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise RuntimeError(f"Provider returned invalid job-status JSON for {job_id}") from exc
        if not isinstance(state, dict):
            raise RuntimeError(f"Provider job status must be a JSON object: {state!r}")
        last_state = state
        status = str(state.get("status", "unknown")).lower()
        try:
            percent = max(0, min(100, int(state.get("progress", 0) or 0)))
        except (TypeError, ValueError):
            percent = 0
        if progress:
            progress(percent, str(state.get("message") or status))
        if status in {"completed", "succeeded", "success"}:
            break
        if status in {"failed", "error", "cancelled", "canceled"}:
            raise RuntimeError(
                f"Remote job {job_id} {status}: {state.get('message') or state.get('error') or 'No details'}"
            )
        time.sleep(poll_seconds)
    else:
        raise TimeoutError(f"Remote job {job_id} exceeded provider timeout; last status: {last_state}")

    video, content_type = _request(f"{base}/v1/jobs/{job_id}/video", token, timeout=600)
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(video)

    # MP4 files contain the ISO-BMFF ftyp box near the beginning.
    if len(video) < 1024 or (b"ftyp" not in video[:64] and "video/" not in content_type.lower()):
        destination.unlink(missing_ok=True)
        raise RuntimeError(
            f"Provider job {job_id} completed but did not return a valid MP4 "
            f"(content-type={content_type!r}, bytes={len(video)})."
        )
    return destination


def _configured_workers(env_name: str, legacy_url_env: str, legacy_token_env: str) -> list[dict]:
    workers = _json_env(env_name, [])
    if workers:
        return workers
    legacy_url = os.getenv(legacy_url_env, "").strip()
    if not legacy_url:
        return []

    # The legacy CPU V3 worker is a metadata processor, not an MP4 renderer.
    # Do not silently label it CineAI v1; explicit protocol is required for CPU.
    if legacy_url_env == "CINEAI_CPU_WORKER_URL":
        protocol = os.getenv("CINEAI_CPU_WORKER_PROTOCOL", "metadata_v3").strip().lower()
    else:
        protocol = os.getenv("CINEAI_GPU_WORKER_PROTOCOL", "cineai_v1").strip().lower()
    return [{
        "name": "default",
        "url": legacy_url,
        "token": os.getenv(legacy_token_env, ""),
        "protocol": protocol,
    }]


def _pool_render(
    env_name: str,
    legacy_url_env: str,
    legacy_token_env: str,
    label: str,
    story: dict,
    output_path: str | Path,
    seconds: int,
    language: str,
    progress: Progress,
    image_bytes: bytes | None = None,
) -> Path:
    workers = _configured_workers(env_name, legacy_url_env, legacy_token_env)
    if not workers:
        raise RuntimeError(f"No {label} workers configured. Set {env_name} or {legacy_url_env}.")

    incompatible = []
    candidates = []
    for index, worker in enumerate(workers):
        if not isinstance(worker, dict) or not worker.get("url"):
            incompatible.append(f"worker-{index + 1}: invalid configuration")
            continue
        protocol = str(worker.get("protocol") or "").strip().lower()
        if protocol != "cineai_v1":
            incompatible.append(
                f"{worker.get('name') or f'worker-{index + 1}'}: protocol={protocol or 'unspecified'} "
                "is not an MP4 renderer; expected cineai_v1"
            )
            continue
        candidates.append(worker)

    if not candidates:
        detail = " | ".join(incompatible[:6])
        raise RuntimeError(
            f"No compatible {label} MP4-rendering workers. Workers must implement "
            f"GET /health, POST /v1/jobs, GET /v1/jobs/{{job_id}}, and "
            f"GET /v1/jobs/{{job_id}}/video. {detail}"
        )

    healthy: list[dict] = []
    failures: list[str] = []
    for worker in candidates:
        name = str(worker.get("name") or worker.get("url"))
        try:
            base, token = _worker_config(worker, name)
            raw, _ = _request(base + "/health", token, timeout=15)
            health = json.loads(raw.decode("utf-8"))
            if isinstance(health, dict) and health.get("status") in {"ready", "ok"}:
                healthy.append(worker)
            else:
                failures.append(f"{name}: unexpected health response {health!r}")
        except Exception as exc:
            failures.append(f"{name}: {exc}")

    if not healthy:
        raise RuntimeError(f"No healthy compatible {label} workers. " + " | ".join(failures[:6]))

    random.shuffle(healthy)
    errors = []
    for worker in healthy:
        name = str(worker.get("name") or worker.get("url"))
        try:
            log.info("[ProviderHub] dispatching to %s worker %s", label, name)
            return _v1_render(worker, story, output_path, seconds, language, progress, image_bytes)
        except Exception as exc:
            errors.append(f"{name}: {exc}")
            log.exception("[ProviderHub] %s worker %s failed", label, name)

    raise RuntimeError(f"All healthy {label} workers failed: " + " | ".join(errors[:6]))


def check_worker_fleet() -> dict[str, Any]:
    """Report reachability separately from actual MP4-render compatibility."""
    report: dict[str, Any] = {
        "railway_local": {
            "status": "available",
            "role": "local app/container CPU; subject to Railway CPU/RAM limits",
        },
        "cpu": [],
        "wan_gpu": [],
        "custom_provider_configured": False,
    }
    groups = [
        ("cpu", _configured_workers("CINEAI_CPU_WORKERS_JSON", "CINEAI_CPU_WORKER_URL", "CINEAI_CPU_TOKEN")),
        ("wan_gpu", _configured_workers("CINEAI_GPU_WORKERS_JSON", "CINEAI_GPU_WORKER_URL", "CINEAI_GPU_TOKEN")),
    ]
    for group, workers in groups:
        for index, worker in enumerate(workers):
            if not isinstance(worker, dict) or not worker.get("url"):
                report[group].append({"name": f"worker-{index + 1}", "status": "invalid_config", "reachable": False})
                continue
            name = str(worker.get("name") or f"worker-{index + 1}")
            protocol = str(worker.get("protocol") or "unspecified")
            try:
                base, token = _worker_config(worker, name)
                raw, _ = _request(base + "/health", token, timeout=12)
                health = json.loads(raw.decode("utf-8"))
                reachable = isinstance(health, dict) and health.get("status") in {"ready", "ok"}
                compatible = protocol == "cineai_v1"
                report[group].append({
                    "name": name,
                    "status": health.get("status", "unknown") if isinstance(health, dict) else "invalid_health_response",
                    "reachable": reachable,
                    "protocol": protocol,
                    "render_compatible": bool(reachable and compatible),
                    "cpu_cores": health.get("cpu_cores") if isinstance(health, dict) else None,
                    "parallel_workers": health.get("parallel_workers") if isinstance(health, dict) else None,
                    "gpu_name": health.get("gpu_name") if isinstance(health, dict) else None,
                    "cuda_available": health.get("cuda_available") if isinstance(health, dict) else None,
                })
            except Exception as exc:
                report[group].append({
                    "name": name,
                    "status": "unreachable",
                    "reachable": False,
                    "protocol": protocol,
                    "render_compatible": False,
                    "error": f"{type(exc).__name__}: {exc}"[:350],
                })
    report["custom_provider_configured"] = bool(
        os.getenv("CINEAI_CUSTOM_PROVIDER_URL") and os.getenv("CINEAI_CUSTOM_PROVIDER_TOKEN")
    )
    return report


def render_remote(
    engine: str,
    story: dict,
    output_path: str | Path,
    target_seconds: int,
    language: str = "en",
    progress_callback: Progress = None,
    image_bytes: bytes | None = None,
    **options: Any,
) -> Path:
    if not 3 <= int(target_seconds) <= 10:
        raise ValueError("Remote video duration must be 3–10 seconds in this build.")

    if engine == "Hugging Face Wan 2.1 + Voice":
        from cineai.engines.huggingface_wan_client import render_huggingface_wan
        return render_huggingface_wan(story, output_path, target_seconds, language, progress_callback)
    if engine == "Wan 2.1 Cinematic (NVIDIA GPU)":
        return _pool_render(
            "CINEAI_GPU_WORKERS_JSON", "CINEAI_GPU_WORKER_URL", "CINEAI_GPU_TOKEN", "GPU",
            story, output_path, target_seconds, language, progress_callback, image_bytes,
        )
    if engine == "Blender GPU (Cycles OptiX/CUDA)":
        from cineai.engines.blender_gpu_worker_client import render_on_blender_gpu_worker
        return render_on_blender_gpu_worker(
            story, output_path, target_seconds,
            scene_seconds=int(options.get("scene_seconds", 3)),
            fps=int(options.get("fps", 24)),
            width=int(options.get("width", 1280)),
            height=int(options.get("height", 720)),
            samples=int(options.get("samples", 16)),
            language=language,
            progress_callback=progress_callback,
        )
    if engine == "LTX-Video 13B Cinematic (NVIDIA GPU)":
        from cineai.engines.ltx_worker_client import render_on_ltx_worker
        return render_on_ltx_worker(
            story, output_path, target_seconds,
            profile=str(options.get("profile", "balanced")),
            language=language,
            progress_callback=progress_callback,
        )
    if engine == "Flexible Provider Hub (CineAI v1 API)":
        worker = {
            "url": os.getenv("CINEAI_CUSTOM_PROVIDER_URL", ""),
            "token": os.getenv("CINEAI_CUSTOM_PROVIDER_TOKEN", ""),
        }
        if not worker["url"]:
            raise RuntimeError("Set CINEAI_CUSTOM_PROVIDER_URL and CINEAI_CUSTOM_PROVIDER_TOKEN.")
        return _v1_render(worker, story, output_path, target_seconds, language, progress_callback, image_bytes)
    raise ValueError(f"Unsupported remote engine: {engine}")


def render_selected(
    engine: str,
    story: dict,
    output_path: str | Path,
    target_seconds: int,
    language: str = "en",
    style: str = "Cinematic storybook",
    scene_seconds: int = 3,
    fps: int = 24,
    width: int = 640,
    height: int = 360,
    threads: int = 4,
    progress_callback: Progress = None,
    image_bytes: bytes | None = None,
    ltx_profile: str = "balanced",
    samples: int = 16,
) -> Path:
    """Single app entry point; preserves existing Railway-local renderers."""
    cpu_engines = {
        "Character Animation (CPU)",
        "Fast Cinematic (CPU)",
        "Illustrated Movie",
        "3D Cartoon Film (Blender + Python)",
        "Blender 3D Movie",
        "Professional 3D Film (Cycles CPU)",
    }
    if engine in cpu_engines:
        mode = os.getenv("CINEAI_CPU_RENDER_MODE", "railway").strip().lower()
        if mode in {"remote", "auto"}:
            try:
                return _pool_render(
                    "CINEAI_CPU_WORKERS_JSON", "CINEAI_CPU_WORKER_URL", "CINEAI_CPU_TOKEN", "CPU",
                    story, output_path, target_seconds, language, progress_callback,
                )
            except Exception:
                fallback_allowed = _env_bool("CINEAI_CPU_FALLBACK", True)
                if mode == "remote" or not fallback_allowed:
                    raise
                log.exception("[ProviderHub] remote CPU renderer unavailable; falling back to Railway-local CPU")

        if engine in {"Character Animation (CPU)", "Fast Cinematic (CPU)", "Illustrated Movie"}:
            if engine == "Character Animation (CPU)":
                from cineai.engines.character_animation import render_character_movie
                renderer = render_character_movie
            else:
                from cineai.engines.fast_movie_renderer import render_fast_movie
                renderer = render_fast_movie
            return renderer(
                story=story,
                output_path=output_path,
                duration_seconds=target_seconds,
                style=style,
                language=language,
                width=width,
                height=height,
                fps=min(fps, 8),
            )

        from cineai.engines.blender_renderer import render_3d_movie
        return render_3d_movie(
            story=story,
            output_path=output_path,
            scene_seconds=scene_seconds,
            fps=fps,
            width=width,
            height=height,
            threads=threads,
            language=language,
            progress_callback=progress_callback,
        )

    return render_remote(
        engine, story, output_path, target_seconds, language, progress_callback,
        image_bytes=image_bytes, scene_seconds=scene_seconds, fps=fps,
        width=width, height=height, samples=samples, profile=ltx_profile,
    )
