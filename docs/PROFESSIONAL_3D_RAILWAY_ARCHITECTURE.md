# CineAI Railway + Wan 2.1 deployment architecture

## What runs where

- Railway application: Streamlit, Groq screenplay generation, FFmpeg assembly and the existing PostgreSQL database.
- Separate NVIDIA GPU worker: Wan 2.1 inference. Do not install the GPU worker's PyTorch/CUDA dependencies in the Railway app image.
- PostgreSQL: the existing `cineai_render_jobs` table records completed and failed renders. `cineai.database.init_db()` creates or safely extends this table at application startup.

## Railway variables

Keep the existing Railway PostgreSQL `DATABASE_URL` reference. Set these only after deploying the separate GPU worker behind HTTPS:

- `CINEAI_GPU_WORKER_URL`: HTTPS base URL of the GPU worker.
- `CINEAI_GPU_TOKEN`: same long random bearer token configured on the worker.
- `CINEAI_GPU_RENDER_TIMEOUT`: optional, default 7200 seconds.
- `CINEAI_GPU_POLL_SECONDS`: optional, default 4 seconds.

The app shows the Wan 2.1 engine only when the worker URL and token are configured.

## Wan modes

- Text-to-video uses `Wan-AI/Wan2.1-T2V-1.3B-Diffusers`.
- Image-to-video uses `Wan-AI/Wan2.1-I2V-14B-480P-Diffusers` by default. This 14B checkpoint needs substantially more GPU memory and may not fit on free 16 GB notebook GPUs. Do not choose image-to-video unless the GPU worker can load the checkpoint.
- The reference image is sent from the app to the worker as base64 JSON, limited to 12 MB, and is resized/cropped to 832x480 by the worker.
- Wan worker output is downloaded by the app and saved under `CINEAI_EXPORT_DIR`. For persistence across Railway redeployments, attach a Railway Volume at that path or configure durable object storage.

## Database verification

At startup the app calls `init_db()` and performs a real PostgreSQL read check. After a render, the app writes a completed or failed row to `cineai_render_jobs`. The database URL must be the Railway app service's reference to the PostgreSQL service, not a copied public URL unless you intentionally use public networking.

## Deployment and validation

1. Deploy the project root to Railway using the included Dockerfile.
2. Confirm `DATABASE_URL` is attached and the app reports PostgreSQL read check successful.
3. Deploy `gpu-worker/` separately on an NVIDIA GPU host. Configure `CINEAI_GPU_TOKEN` and persistent model/output volumes.
4. Verify worker `GET /health` reports `cuda_available: true`.
5. Add the worker URL and token to Railway, then redeploy the app.
6. Run `python gpu-worker/acceptance_test.py` from a machine with `ffprobe` installed.
7. Test text-to-video first. Test image-to-video only after confirming enough VRAM for the 14B checkpoint.

## What has and has not been verified

Local checks cover Python syntax and automated unit tests. A live Railway PostgreSQL connection, Railway deployment, remote GPU availability, model download, and actual Wan inference must be tested in the user's accounts and GPU runtime. No ZIP can guarantee those external services are available.
