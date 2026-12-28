# CineAI NVIDIA GPU worker — Wan 2.1

This is the separate inference service. Keep Streamlit and PostgreSQL on Railway; deploy this folder as a long-running container on an NVIDIA GPU host. It uses the open Apache-2.0 Wan 2.1 T2V 1.3B Diffusers model. Model weights download from Hugging Face on the first render and are cached in `/workspace/hf-cache`.

## Hardware and quality expectations

- The Wan 2.1 T2V 1.3B model is the lower-memory entry point for genuine AI-generated moving scenes. Its publisher reports about 8.19 GB VRAM and recommends 832×480 for this model.
- An NVIDIA GPU with 16 GB VRAM is a practical starting point with CPU offload; 24 GB+ is recommended for smoother operation and more headroom. This is a deployment recommendation, not a guarantee that every card will fit or render at a particular speed.
- The official Wan repository reports roughly four minutes for a five-second 480p generation on an RTX 4090 without optimization. A 3-second output is therefore not instant. Actual speed varies with GPU, steps, offload and software versions.
- Text-to-video uses the 1.3B checkpoint. Image-to-video is also wired into the API and UI, but uses the much larger 14B I2V checkpoint (`CINEAI_I2V_MODEL_ID`) and needs a high-memory NVIDIA GPU; do not assume it will fit on a 16 GB T4. Set `CINEAI_I2V_MODEL_ID=Wan-AI/Wan2.1-I2V-14B-480P-Diffusers` to select the official Diffusers checkpoint. The reference image is transferred from Railway to the worker as a base64-encoded request (12 MB maximum). Character identity and clothing are described in every shot, but strict identity consistency across many shots is not guaranteed. The 3-second single-shot test is the first quality gate.
- Wan 2.1 14B / Wan 2.2 Animate are higher-capability upgrade paths, but need substantially more VRAM and deployment work. Do not switch models until the 1.3B service is proven end-to-end.

## Deploy the GPU worker

1. Provision a persistent NVIDIA GPU instance with Docker and NVIDIA Container Toolkit. Use an RTX 4090 / 24 GB class GPU or better if possible.
2. Build this folder as the Docker build context:

   ```bash
   docker build -t cineai-wan-worker -f Dockerfile .
   ```

3. Start it with a long random token and persistent cache/output volumes:

   ```bash
   docker run --gpus all -d --name cineai-wan \
     -p 8000:8000 \
     -e CINEAI_GPU_TOKEN='REPLACE_WITH_A_LONG_RANDOM_SECRET' \
     -e CINEAI_INFERENCE_STEPS=30 \
     -v cineai-hf-cache:/workspace/hf-cache \
     -v cineai-outputs:/workspace/outputs \
     cineai-wan-worker
   ```

4. Put the service behind HTTPS (GPU provider's HTTPS proxy or a TLS reverse proxy). Do not expose port 8000 over plain public HTTP. The API uses bearer-token authentication; HTTPS is still required to protect the token in transit.
5. Check `GET /health`. It should report `cuda_available: true`, the NVIDIA GPU name and `token_configured: true`.
6. On Railway, set these variables on the CineAI app service:

   ```env
   CINEAI_GPU_WORKER_URL=https://YOUR-SECURE-GPU-WORKER-HOST
   CINEAI_GPU_TOKEN=THE_SAME_LONG_RANDOM_SECRET
   CINEAI_GPU_RENDER_TIMEOUT=7200
   CINEAI_GPU_POLL_SECONDS=4
   ```

7. Redeploy Railway. The `Wan 2.1 Cinematic (NVIDIA GPU)` engine will appear automatically when both URL and token are configured. Railway's existing `DATABASE_URL` remains unchanged.

## 3-second acceptance test

Run this from a machine with `ffprobe` installed after the GPU worker is healthy and Railway variables are set:

```bash
CINEAI_GPU_WORKER_URL=https://YOUR-SECURE-GPU-WORKER-HOST \
CINEAI_GPU_TOKEN='YOUR_SECRET' \
python gpu-worker/acceptance_test.py
```

The script submits one realistic human-character shot, waits for the actual Wan inference job, downloads the MP4, and verifies:

- duration: 2.90–3.10 seconds
- frame size: 832×480
- frame rate: 24 FPS
- non-trivial MP4 file size

Those are technical acceptance checks. A human must also inspect the clip for realistic anatomy, continuous action, stable face/clothing, coherent camera motion and flicker. This acceptance test has not been run in this build environment because no NVIDIA GPU worker is attached.

## API

- `GET /health` — GPU and model readiness (does not load model weights).
- `POST /v1/jobs` — submit `{ "story": {...}, "target_seconds": 3, "language": "en" }`.
- `GET /v1/jobs/{job_id}` — poll progress.
- `GET /v1/jobs/{job_id}/video` — download completed MP4.

All `/v1/*` routes require `Authorization: Bearer <CINEAI_GPU_TOKEN>`.

## Notes

- First generation downloads several GB of model files; later jobs reuse the cache and loaded pipeline.
- Jobs/status are held in worker memory. A worker restart loses active job state; completed MP4s remain in the mounted output volume. This initial build is a single-worker/single-GPU service.
- Long films are assembled from generated shots and can take a long time and incur GPU charges. Start with 3 seconds, then 5 seconds, then expand gradually.


## Output duration limit

The API accepts only `target_seconds` from 3 through 10. Requests above
10 seconds are rejected. The worker generates at most two shots of up to five
seconds each and assembles them into one MP4. The Railway app and GPU-worker
client enforce the same limit.


## Image-to-video hardware note

The I2V integration uses the official Wan 2.1 I2V 14B Diffusers checkpoint by default. This is substantially heavier than T2V 1.3B and may not fit on free notebook GPUs. It is not run on Railway. Verify the worker's available VRAM before selecting image-to-video. T2V 1.3B remains the recommended first acceptance test.
