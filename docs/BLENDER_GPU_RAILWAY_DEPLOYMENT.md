# CineAI Blender Cycles GPU deployment and quality-preserving speed-up

## What changed

- Added `blender-gpu-worker/`, an authenticated FastAPI service that executes CineAI's existing Blender scene builder and narration/mux pipeline on an NVIDIA GPU.
- Blender still uses Cycles, the same procedural character/environment construction, camera animation, scene duration, FPS, resolution and sample setting. Only the Cycles compute device changes from CPU to GPU.
- GPU worker serializes renders so multiple jobs do not compete for VRAM.
- Per-movie Cycles CPU acceptance preflight is skipped on the worker; run the explicit GPU preflight once during deployment instead.
- Completed MP4 files are written to `CINEAI_EXPORT_DIR`, not a temporary directory. The database records the persistent path.
- Added a previous-productions panel. Users can preview or download an already completed MP4 without submitting another render.
- Added an apples-to-apples CPU/GPU benchmark script using the same screenplay scene and render settings, reporting elapsed time and FFmpeg SSIM.

## Railway web service

1. Keep the existing Railway app and PostgreSQL service.
2. Add a Railway Volume to the CineAI web service mounted at `/data`.
3. Set `CINEAI_EXPORT_DIR=/data/exports` (already the Docker default).
4. Keep `DATABASE_URL` referencing the Railway PostgreSQL service.

Without a mounted volume, `/data/exports` is only container-local and files can be lost during redeploys. PostgreSQL stores metadata and paths, not the video bytes.

## NVIDIA GPU service

Build from repository root:

```bash
docker build -f blender-gpu-worker/Dockerfile -t cineai-blender-gpu .
```

Run on a GPU host with NVIDIA Container Toolkit and a persistent volume:

```bash
docker run --gpus all -p 8000:8000 \
  -e CINEAI_BLENDER_GPU_TOKEN='LONG_RANDOM_SECRET' \
  -e CINEAI_BLENDER_GPU_BACKEND=OPTIX \
  -v cineai-blender-output:/workspace/outputs \
  cineai-blender-gpu
```

Put the service behind HTTPS. On the Railway web service configure:

```env
CINEAI_BLENDER_GPU_URL=https://YOUR_GPU_WORKER_HOST
CINEAI_BLENDER_GPU_TOKEN=THE_SAME_LONG_RANDOM_SECRET
CINEAI_BLENDER_GPU_TIMEOUT=7200
CINEAI_BLENDER_GPU_POLL_SECONDS=3
CINEAI_EXPORT_DIR=/data/exports
CINEAI_CYCLES_SAMPLES=4
```

The Blender GPU option appears in CineAI after URL and token are configured. Select it for professional Cycles production. If the GPU worker is not configured, use the existing CPU option; do not expect the Railway CPU container to access a remote GPU automatically.

## Verify GPU capability

Check `GET /health` for NVIDIA driver/GPU visibility. Then run the actual Blender GPU test inside the GPU container:

```bash
CINEAI_BLENDER_GPU_BACKEND=OPTIX /opt/blender/blender --background --factory-startup --python /workspace/scripts/blender_gpu_preflight.py
```

The expected log contains `CINEAI_CYCLES_GPU_READY=True`. `nvidia-smi` visibility alone is not sufficient; Blender must enumerate and render with the Cycles GPU device.

## Same-scene CPU vs GPU benchmark

Create a JSON file with exactly one scene and a character description. Run inside a worker image that has both CPU and GPU available:

```bash
python scripts/benchmark_blender_cpu_gpu.py /workspace/test-story.json \
  --scene-seconds 3 --fps 12 --width 640 --height 360 --samples 4
```

It renders the same story and settings once on CPU and once on the configured GPU, records both elapsed times and file sizes, and calculates FFmpeg SSIM. Inspect both MP4s as well: SSIM is a useful numerical comparison, not a substitute for checking animation, lighting, shadows, character appearance and flicker. For a production benchmark, repeat at 1920x1080, 24 FPS and the chosen final sample count.

## Persistence and download recovery

- Attach a Railway Volume at `/data`.
- Keep `CINEAI_EXPORT_DIR=/data/exports`.
- `cineai_render_jobs.output_path` stores the full path and metadata.
- The production history lists completed jobs and exposes a download button using the existing file. Download/preview does not invoke the renderer.
- The GPU worker also persists its intermediate completed file in its own mounted `/workspace/outputs` volume until the web app downloads it.

## Validation boundary

Local tests can verify code paths, request validation, database query functions and MP4 persistence logic. Actual speedup and visual-quality equivalence cannot be claimed until a real NVIDIA GPU host runs the preflight and same-scene benchmark. The current development container has no NVIDIA GPU and cannot execute OptiX/CUDA rendering.
