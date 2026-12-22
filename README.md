# CineAI Story Studio — Railway CPU Edition

This ZIP is prepared for deployment as a single Railway service using your existing Railway PostgreSQL database. It does not require RunPod, an NVIDIA GPU, ComfyUI, Blender, Replicate, or another external video service.

## Deploy to Railway

1. Extract this ZIP.
2. Replace the contents of your GitHub repository `Swalehjamshaid/cineai-story-studio` with the contents of the `cineai-story-studio-main` folder.
3. Commit and push to the branch connected to Railway.
4. Railway builds using the included Dockerfile and starts Streamlit on Railway's `$PORT`.
5. Keep your existing `DATABASE_URL` variable/reference unchanged.
6. Optionally retain `GROQ_API_KEY` and `GROQ_MODEL` if you already use Groq for screenplay generation.

No GPU-worker variables are required. If you previously added `CINEAI_GPU_WORKER_URL` or `CINEAI_GPU_TOKEN`, remove them from this CPU-only deployment to avoid showing an unavailable GPU option.

## Engines

- **Character Animation (CPU)** — default. Draws illustrated characters with per-frame arm/leg movement, walking cycles and action poses; encodes an MP4 with FFmpeg. This is the best self-contained option here when visible moving characters matter.
- **Fast Cinematic (CPU)** — faster illustrated scene art with camera movement; it is not full character animation.
- **Illustrated Movie** — illustrated scene-based production.

The first duration is set to **3 seconds** for a quick acceptance test. The CPU character engine supports 3 seconds and longer outputs, subject to Railway's memory, CPU and request limits.

## Quality boundary

This package can run on Railway CPU and produce stylized 2D animated characters. It does **not** generate photorealistic human actors or diffusion-model video. Wan 2.1 inference requires a compatible NVIDIA GPU and is deliberately not included in this Railway-only package. A 3-second CPU acceptance test validates that the application, character renderer and MP4 encoding work; it does not validate photorealistic AI-video quality.

## Railway variables

Required:

- `DATABASE_URL` — keep the existing Railway PostgreSQL reference.

Optional:

- `GROQ_API_KEY`
- `GROQ_MODEL`
- `CINEAI_WIDTH` (default 640)
- `CINEAI_HEIGHT` (default 360)
- `CINEAI_FPS` (default 8)
- `CINEAI_MAX_SCENES` (default 60)

The Dockerfile installs FFmpeg, eSpeak NG and Noto fonts. No Blender package is installed, keeping the CPU deployment smaller.

## Validation

Run locally:

```bash
python -m compileall -q .
pytest -q
```

After Railway deployment, select **3 seconds** and **Character Animation (CPU)**. Check Railway logs for `[CINEAI CHAR] start` and `[CINEAI CHAR] complete`, then inspect the MP4 before increasing duration.
