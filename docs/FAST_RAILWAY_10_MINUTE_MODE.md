# CineAI Railway short-video mode

This build is deliberately capped at 10 seconds per exported video.

## Supported duration presets

- 3 seconds: one scene
- 5 seconds: one scene
- 8 seconds: two scenes
- 10 seconds: two scenes

The Streamlit app validates the selected duration. The GPU client rejects
requests outside 3–10 seconds. The GPU worker API also has a Pydantic limit
(`ge=3`, `le=10`) and a runtime guard. The Wan worker assembles no more than
two shots, each no longer than five seconds.

## Deployment layout

- Railway app service: Streamlit interface, screenplay orchestration and
  PostgreSQL connection.
- Separate NVIDIA GPU worker: Wan 2.1 inference and MP4 output.
- Railway variables on the app service:
  - `CINEAI_GPU_WORKER_URL`
  - `CINEAI_GPU_TOKEN`
- GPU worker variables:
  - `CINEAI_GPU_TOKEN` (same shared secret)
  - `CINEAI_MODEL_ID` (defaults to `Wan-AI/Wan2.1-T2V-1.3B-Diffusers`)
  - `CINEAI_INFERENCE_STEPS` (12–50; default 30)

## Important hardware note

The Railway app service does not perform Wan inference. The GPU worker must
run on an NVIDIA CUDA machine with sufficient VRAM and download the model
weights at startup/first inference. A CPU-only Railway Hobby service cannot
run Wan 2.1 at practical speed.

## Acceptance checks

1. Select 3 seconds and render a clip.
2. Select 5, 8 and 10 seconds and verify each output duration with ffprobe.
3. Submit an 11-second API request directly to `/v1/jobs`; it must be rejected.
4. Confirm the completed job is saved in the existing Railway PostgreSQL
   `cineai_render_jobs` table through the CineAI app.
