# CineAI Blender Cycles NVIDIA GPU worker

This is the dedicated Blender rendering service. Railway continues to host Streamlit and PostgreSQL. The worker runs the same `cineai/engines/blender_renderer.py` and `blender_scene.py` code as the app, but enables Cycles GPU rendering with OptiX (or CUDA if selected).

## Hardware

Use an NVIDIA GPU host with a supported NVIDIA driver and Docker NVIDIA Container Toolkit. A 16 GB VRAM GPU is a practical starting point for the procedural scenes; 24 GB or more is recommended for 1080p headroom. Exact speed depends on GPU model, scene complexity, samples, and CPU/audio finalization. The container checks `nvidia-smi` and Blender separately verifies that a Cycles GPU device is visible; a CUDA container alone does not guarantee Blender OptiX support.

## Deploy

Build this directory as Docker context from the repository root (or use the repository root as context with `-f blender-gpu-worker/Dockerfile`). Run with GPU passthrough and persistent output storage:

```bash
docker build -f blender-gpu-worker/Dockerfile -t cineai-blender-gpu .
docker run --gpus all -p 8000:8000 \
  -e CINEAI_BLENDER_GPU_TOKEN='GENERATE_A_LONG_RANDOM_SECRET' \
  -e CINEAI_BLENDER_GPU_BACKEND=OPTIX \
  -v cineai-blender-output:/workspace/outputs \
  cineai-blender-gpu
```

Expose the service only over HTTPS. Configure these variables on the Railway CineAI web service:

```env
CINEAI_BLENDER_GPU_URL=https://YOUR_GPU_WORKER_HOST
CINEAI_BLENDER_GPU_TOKEN=THE_SAME_LONG_RANDOM_SECRET
CINEAI_BLENDER_GPU_TIMEOUT=7200
CINEAI_EXPORT_DIR=/data/exports
```

Attach a Railway Volume to the web service at `/data`. The worker must also have a persistent volume mounted at `/workspace/outputs`.

## API

- `GET /health` reports NVIDIA driver/GPU visibility.
- `POST /v1/jobs` accepts story, target_seconds (3–10), scene_seconds, fps, width, height, samples and language.
- `GET /v1/jobs/{id}` polls progress.
- `GET /v1/jobs/{id}/video` downloads the completed MP4.

The GPU worker uses the exact same scene-generation and narration pipeline as the local Blender renderer. It only changes Cycles from CPU to verified NVIDIA GPU.

## Important

The code package can be tested without a GPU for compilation and API contracts. Actual OptiX rendering and CPU-vs-GPU performance/visual comparison require a real NVIDIA worker. Do not treat `/health` `nvidia-smi` visibility alone as proof that Blender Cycles OptiX is available; the first render validates this.
