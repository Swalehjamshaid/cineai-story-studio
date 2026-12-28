"""CineAI single integration hub.

All compute routing lives here: Railway-local CPU, remote CPU/GPU fleets,
Wan/LTX/Blender workers, and compatible CineAI-v1 external APIs. New provider
protocol adapters should be added here, not scattered through app.py.
"""
from __future__ import annotations
import json, logging, os, random, time, urllib.error, urllib.request
from pathlib import Path
from typing import Any, Callable

log = logging.getLogger("cineai.provider_hub")
Progress = Callable[[int, str], None] | None


def _json_env(name: str, default: Any) -> Any:
    raw = os.getenv(name, "").strip()
    if not raw: return default
    try: value = json.loads(raw)
    except json.JSONDecodeError as exc: raise RuntimeError(f"{name} must be valid JSON: {exc}") from exc
    if not isinstance(value, list): raise RuntimeError(f"{name} must be a JSON array")
    return value


def _request(url: str, token: str = "", method: str = "GET", payload: dict | None = None,
             timeout: int = 60) -> tuple[bytes, str]:
    """Make a provider request, retrying transient GET connectivity/DNS failures.

    Quick Tunnel hostnames can take a short time to resolve after startup. Only
    idempotent GET requests are retried; POST job submissions are never replayed.
    """
    headers = {"Accept": "application/json, video/mp4, application/octet-stream"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None
    if data is not None:
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    retries = max(0, min(12, int(os.getenv("CINEAI_PROVIDER_CONNECT_RETRIES", "8"))))
    last_error: Exception | None = None

    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                return response.read(), response.headers.get("Content-Type", "")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:1200]
            raise RuntimeError(f"HTTP {exc.code} from provider: {detail}") from exc
        except Exception as exc:
            last_error = exc
            # Retrying a POST could create duplicate remote jobs. Restrict
            # retries to GET health/status/download requests.
            if method.upper() != "GET" or attempt >= retries:
                break
            delay = min(10, 1.5 * (2 ** attempt))
            log.warning(
                "[ProviderHub] GET connection attempt %d/%d failed for %s: %s; retrying in %.1fs",
                attempt + 1, retries + 1, url, exc, delay
            )
            time.sleep(delay)

    raise RuntimeError(
        f"Provider connection failed after {retries + 1 if method.upper() == 'GET' else 1} "
        f"attempt(s) ({type(last_error).__name__}): {last_error}"
    ) from last_error


def _v1_render(worker: dict, story: dict, output_path: str | Path, seconds: int,
               language: str, progress: Progress, image_bytes: bytes | None = None) -> Path:
    """Common CineAI v1 contract: POST /v1/jobs; GET /v1/jobs/{id}; GET /video."""
    import base64
    base, token = str(worker["url"]).rstrip("/"), str(worker.get("token") or "")
    payload = {"story": story, "target_seconds": int(seconds), "language": language,
               "generation_type": "image_to_video" if image_bytes else "text_to_video"}
    if image_bytes: payload["image_base64"] = base64.b64encode(image_bytes).decode("ascii")
    raw, _ = _request(base + "/v1/jobs", token, "POST", payload, 90)
    created = json.loads(raw.decode())
    job_id = created.get("job_id")
    if not job_id: raise RuntimeError(f"Provider did not return job_id: {created}")
    deadline = time.monotonic() + max(60, int(os.getenv("CINEAI_PROVIDER_TIMEOUT", "7200")))
    poll = max(1, min(30, int(os.getenv("CINEAI_PROVIDER_POLL_SECONDS", "4"))))
    while time.monotonic() < deadline:
        raw, _ = _request(f"{base}/v1/jobs/{job_id}", token, timeout=45)
        state = json.loads(raw.decode()); status = str(state.get("status", "unknown")).lower()
        pct = max(0, min(100, int(state.get("progress", 0) or 0)))
        if progress: progress(pct, str(state.get("message") or status))
        if status in {"completed", "succeeded", "success"}: break
        if status in {"failed", "error", "cancelled", "canceled"}:
            raise RuntimeError(f"Remote job {job_id} {status}: {state.get('message', '')}")
        time.sleep(poll)
    else: raise TimeoutError(f"Remote job {job_id} exceeded provider timeout")
    video, ctype = _request(f"{base}/v1/jobs/{job_id}/video", token, timeout=600)
    dest = Path(output_path); dest.parent.mkdir(parents=True, exist_ok=True); dest.write_bytes(video)
    if len(video) < 1024 or (b"ftyp" not in video[:64] and "video/" not in ctype):
        dest.unlink(missing_ok=True); raise RuntimeError("Provider did not return a valid MP4")
    return dest


def _pool_render(env_name: str, legacy_url_env: str, legacy_token_env: str, label: str,
                 story: dict, output_path: str | Path, seconds: int, language: str,
                 progress: Progress, image_bytes: bytes | None = None) -> Path:
    workers = _json_env(env_name, [])
    if not workers and os.getenv(legacy_url_env):
        workers = [{"name": "default", "url": os.getenv(legacy_url_env), "token": os.getenv(legacy_token_env, ""), "protocol": "cineai_v1"}]
    candidates = [w for w in workers if isinstance(w, dict) and w.get("url") and w.get("protocol", "cineai_v1") == "cineai_v1"]
    if not candidates: raise RuntimeError(f"No compatible {label} workers configured in {env_name}; workers must implement CineAI v1.")
    healthy, failures = [], []
    for w in candidates:
        base = str(w["url"]).rstrip("/")
        try:
            raw, _ = _request(base + "/health", str(w.get("token") or ""), timeout=15)
            h = json.loads(raw.decode())
            if h.get("status") in {"ready", "ok"}: healthy.append(w)
            else: failures.append(f"{w.get('name', base)}: status={h.get('status')}")
        except Exception as exc: failures.append(f"{w.get('name', base)}: {exc}")
    if not healthy: raise RuntimeError(f"No healthy compatible {label} workers. " + " | ".join(failures[:6]))
    # Randomized healthy-first selection avoids a single hard-coded notebook.
    random.shuffle(healthy)
    errors = []
    for w in healthy:
        try:
            log.info("[ProviderHub] dispatching to %s worker %s (%d/%d healthy)", label, w.get("name", w["url"]), len(healthy), len(candidates))
            return _v1_render(w, story, output_path, seconds, language, progress, image_bytes)
        except Exception as exc:
            errors.append(f"{w.get('name', w['url'])}: {exc}")
            log.exception("[ProviderHub] %s worker failed; trying another", label)
    raise RuntimeError(f"All healthy {label} workers failed: " + " | ".join(errors[:6]))


def check_worker_fleet() -> dict[str, Any]:
    report = {"railway_local": {"status": "available", "role": "local app/container CPU; subject to Railway CPU/RAM limits"},
              "cpu": [], "wan_gpu": [], "custom_provider_configured": False}
    groups = [("cpu", _json_env("CINEAI_CPU_WORKERS_JSON", [])),
              ("wan_gpu", _json_env("CINEAI_GPU_WORKERS_JSON", []))]
    for group, workers in groups:
        for i, w in enumerate(workers):
            if not isinstance(w, dict) or not w.get("url"):
                report[group].append({"name": f"worker-{i+1}", "status": "invalid_config"}); continue
            name, base = str(w.get("name") or f"worker-{i+1}"), str(w["url"]).rstrip("/")
            try:
                raw, _ = _request(base + "/health", str(w.get("token") or ""), timeout=12)
                h = json.loads(raw.decode()); compatible = w.get("protocol", "cineai_v1") == "cineai_v1"
                report[group].append({"name": name, "status": h.get("status", "unknown"), "reachable": True,
                    "protocol": w.get("protocol", "cineai_v1"), "render_compatible": compatible,
                    "cpu_cores": h.get("cpu_cores"), "parallel_workers": h.get("parallel_workers"),
                    "gpu_name": h.get("gpu_name"), "cuda_available": h.get("cuda_available")})
            except Exception as exc:
                report[group].append({"name": name, "status": "unreachable", "reachable": False,
                                      "error": f"{type(exc).__name__}: {exc}"[:250]})
    report["custom_provider_configured"] = bool(os.getenv("CINEAI_CUSTOM_PROVIDER_URL") and os.getenv("CINEAI_CUSTOM_PROVIDER_TOKEN"))
    return report


def render_remote(engine: str, story: dict, output_path: str | Path, target_seconds: int,
                  language: str = "en", progress_callback: Progress = None,
                  image_bytes: bytes | None = None, **options: Any) -> Path:
    if not 3 <= int(target_seconds) <= 10: raise ValueError("Remote video duration must be 3–10 seconds in this build.")
    if engine == "Wan 2.1 Cinematic (NVIDIA GPU)":
        return _pool_render("CINEAI_GPU_WORKERS_JSON", "CINEAI_GPU_WORKER_URL", "CINEAI_GPU_TOKEN", "GPU",
                            story, output_path, target_seconds, language, progress_callback, image_bytes)
    if engine == "Blender GPU (Cycles OptiX/CUDA)":
        from cineai.engines.blender_gpu_worker_client import render_on_blender_gpu_worker
        return render_on_blender_gpu_worker(story, output_path, target_seconds,
            scene_seconds=int(options.get("scene_seconds", 3)), fps=int(options.get("fps", 24)),
            width=int(options.get("width", 1280)), height=int(options.get("height", 720)),
            samples=int(options.get("samples", 16)), language=language, progress_callback=progress_callback)
    if engine == "LTX-Video 13B Cinematic (NVIDIA GPU)":
        from cineai.engines.ltx_worker_client import render_on_ltx_worker
        return render_on_ltx_worker(story, output_path, target_seconds, profile=str(options.get("profile", "balanced")),
                                    language=language, progress_callback=progress_callback)
    if engine == "Flexible Provider Hub (CineAI v1 API)":
        worker = {"url": os.getenv("CINEAI_CUSTOM_PROVIDER_URL", ""), "token": os.getenv("CINEAI_CUSTOM_PROVIDER_TOKEN", "")}
        if not worker["url"]: raise RuntimeError("Set CINEAI_CUSTOM_PROVIDER_URL and CINEAI_CUSTOM_PROVIDER_TOKEN.")
        return _v1_render(worker, story, output_path, target_seconds, language, progress_callback, image_bytes)
    raise ValueError(f"Unsupported remote engine: {engine}")


def render_selected(engine: str, story: dict, output_path: str | Path, target_seconds: int,
                    language: str = "en", style: str = "Cinematic storybook", scene_seconds: int = 3,
                    fps: int = 24, width: int = 640, height: int = 360, threads: int = 4,
                    progress_callback: Progress = None, image_bytes: bytes | None = None,
                    ltx_profile: str = "balanced", samples: int = 16) -> Path:
    """Single app entry point. Railway local rendering is default for local CPU engines.

    Remote CPU offload is opt-in and only occurs for workers implementing CineAI v1.
    A health-only Kaggle metadata worker is never misrepresented as an MP4 renderer.
    """
    cpu_engines = {"Character Animation (CPU)", "Fast Cinematic (CPU)", "Illustrated Movie",
                   "3D Cartoon Film (Blender + Python)", "Blender 3D Movie", "Professional 3D Film (Cycles CPU)"}
    if engine in cpu_engines:
        mode = os.getenv("CINEAI_CPU_RENDER_MODE", "railway").strip().lower()
        if mode in {"remote", "auto"}:
            try:
                return _pool_render("CINEAI_CPU_WORKERS_JSON", "CINEAI_CPU_WORKER_URL", "CINEAI_CPU_TOKEN", "CPU",
                                    story, output_path, target_seconds, language, progress_callback)
            except Exception:
                if mode == "remote" or os.getenv("CINEAI_CPU_FALLBACK", "true").lower() not in {"1", "true", "yes"}:
                    raise
                log.exception("[ProviderHub] remote CPU fleet unavailable; falling back to Railway local CPU")
        if engine in {"Character Animation (CPU)", "Fast Cinematic (CPU)", "Illustrated Movie"}:
            if engine == "Character Animation (CPU)":
                from cineai.engines.character_animation import render_character_movie
                fn = render_character_movie
            else:
                from cineai.engines.fast_movie_renderer import render_fast_movie
                fn = render_fast_movie
            return fn(story=story, output_path=output_path, duration_seconds=target_seconds, style=style,
                      language=language, width=width, height=height, fps=min(fps, 8))
        from cineai.engines.blender_renderer import render_3d_movie
        return render_3d_movie(story=story, output_path=output_path, scene_seconds=scene_seconds,
                               fps=fps, width=width, height=height, threads=threads,
                               language=language, progress_callback=progress_callback)
    return render_remote(engine, story, output_path, target_seconds, language, progress_callback,
                         image_bytes=image_bytes, scene_seconds=scene_seconds, fps=fps, width=width,
                         height=height, samples=samples, profile=ltx_profile)
