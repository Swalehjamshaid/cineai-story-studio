# CineAI Story Studio — Railway CPU edition

A CPU-based illustrated motion-comic renderer. Groq creates a screenplay; the worker creates deterministic illustrated backgrounds/character silhouettes with Pillow, adds camera movement with FFmpeg, optionally generates narration using gTTS, and returns an MP4.

## Important capability boundary
This is not Wan 2.1, Diffusers, photorealistic text-to-video, or full skeletal character animation. CPU-only Railway containers cannot be made into a GPU video-generation system by installing Python packages. This package creates illustrated scenes with motion-camera effects and narration.

## Deploy on Railway

### Main Streamlit service
Use `Dockerfile`. Set `GROQ_API_KEY`, optional `GROQ_MODEL`, `VIDEO_WORKER_URL` (worker base URL), and `VIDEO_WORKER_TOKEN`.

### Worker service
Create another Railway service from the same repository and set its Dockerfile path to `Dockerfile.worker`. Set `VIDEO_WORKER_TOKEN` to the same long random secret and `VIDEO_OUTPUT_DIR=/data/videos`. Attach a Railway Volume mounted at `/data`.

Optionally set `DATABASE_URL` on the worker to your existing Railway Postgres variable reference. The worker creates a separate table named `cineai_render_jobs`; it does not alter existing tables.

### Suggested starting resources
Start the worker at 2 vCPU, 4 GB RAM, one replica. This is a test configuration, not a guarantee of speed or included cost. Start with 1–3 scenes, 3–5 seconds each. Monitor Railway usage and set a spending limit.

## Local test
Install Python 3.11+ and FFmpeg.

Worker: `pip install -r requirements-worker.txt` then `uvicorn renderer.main:app --host 0.0.0.0 --port 8000`.
App: `pip install -r requirements.txt`, set `VIDEO_WORKER_URL=http://localhost:8000`, then `streamlit run app.py`.

## Security and production notes
- Set a strong random `VIDEO_WORKER_TOKEN` on both services. Do not commit secrets.
- The worker endpoint is synchronous. Use a durable queue/status polling before allowing many concurrent users.
- App currently downloads the MP4 response into memory. Large movies need a protected download endpoint or object storage.
- gTTS requires outbound internet. If it fails, rendering continues without narration.
- Railway worker volume is not shared automatically with the Streamlit service; the app receives MP4 bytes in the HTTP response.
- Review logs after deployment. No source package can guarantee deployment success without correct Railway variables, service configuration, available resources, and successful dependency installation.
