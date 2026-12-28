# Run the CineAI Wan 2.1 worker on Kaggle

This directory contains the same authenticated FastAPI service called by Railway's
`cineai/engines/gpu_worker_client.py`. It is Kaggle-compatible as a runtime, but
the original archive did **not** include a Kaggle launcher or Cloudflare tunnel
setup. `kaggle_start.py` adds that missing launch/integration layer.

## Kaggle notebook setup

1. Upload/push the repository or upload `gpu-worker/main.py`, `requirements.txt`,
   and `kaggle_start.py` into the notebook working directory, preserving them
   together in one `gpu-worker` folder.
2. Enable **GPU** in Notebook Settings.
3. Install dependencies. Kaggle's preinstalled CUDA PyTorch should be retained:

   ```python
   %cd /kaggle/working/cineai-story-studio-main/gpu-worker
   !pip install -q "fastapi>=0.115,<1" "uvicorn[standard]>=0.30,<1" "pydantic>=2.8,<3" "diffusers>=0.33.0" "transformers>=4.49.0" "accelerate>=1.2.0" "safetensors>=0.4.5" "imageio>=2.36" "imageio-ffmpeg>=0.5" "huggingface_hub>=0.27"
   ```

4. Install the Cloudflare `cloudflared` executable in Kaggle (the launcher
   requires `shutil.which("cloudflared")` to find it). Do not install or run
   `cloudflared` as a Python package.
5. Set a long random secret in Kaggle Secrets or the notebook environment:

   ```python
   import os
   os.environ["CINEAI_GPU_TOKEN"] = "PASTE_A_LONG_RANDOM_SECRET"
   ```

6. Start the worker and keep this cell running:

   ```python
   !python -u kaggle_start.py
   ```

7. Wait for `PUBLIC_WORKER_URL=https://....trycloudflare.com` in output.
   The launcher also writes `/kaggle/working/cineai_worker.log`.

## Railway variables

Set on the Railway **CineAI web app service**:

- `CINEAI_GPU_WORKER_URL` = the current `https://....trycloudflare.com` URL printed by Kaggle
- `CINEAI_GPU_TOKEN` = exactly the same secret as `CINEAI_GPU_TOKEN` in Kaggle
- `CINEAI_GPU_RENDER_TIMEOUT` = `7200`
- `CINEAI_GPU_POLL_SECONDS` = `4`

Redeploy Railway after changing variables. In CineAI select
**Wan 2.1 Cinematic (NVIDIA GPU)**. The option only appears when both URL and
token are configured.

## Verify the connection

Open `https://YOUR-CURRENT-TUNNEL.trycloudflare.com/health` in a browser.
Expected JSON includes `service: cineai-gpu-worker`, `cuda_available: true`,
a GPU name and `token_configured: true`. `/health` is intentionally public and
does not reveal the token. Job routes require bearer authentication.

Then submit a 3-second test from the Railway app. Railway logs should include
the `[CINEAI-GPU]` messages added to the client. The first render downloads
model weights and may take a long time.

## Important limitations

- Kaggle sessions are temporary and may stop; a Quick Tunnel URL changes when
  the tunnel restarts. Update Railway's `CINEAI_GPU_WORKER_URL` each time.
- This is not a permanently available production endpoint. The Kaggle cell must
  remain running while Railway submits and polls jobs.
- The included Wan worker accepts only 3–10 seconds per job, not 10-minute
  movies. Longer movies require a separate orchestration design that submits
  many shots, persists job state and assembles them.
- A successful `/health` response confirms API reachability, not that the Wan
  model has loaded or a render has completed. Run a real 3-second acceptance
  test to verify inference.
