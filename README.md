# CineAI Story Studio — Open-source-first Railway + GPU edition

CineAI is a Python/Streamlit film-production application designed to use an existing Railway PostgreSQL database for job metadata and a separately hosted, self-controlled ComfyUI GPU worker for neural video generation. It also includes Blender procedural 3D, Pillow-based illustrated output, FFmpeg post-production, and local speech fallbacks.

## What this ZIP does—and does not do

**Included:** CineAI app, PostgreSQL job metadata integration, ComfyUI HTTP adapter, cinematic prompt direction, Blender/illustration engines, FFmpeg assembly, setup diagnostics, tests, and GPU-worker setup instructions.

**Not bundled:** GPU hardware, CUDA drivers, ComfyUI itself, Wan 2.1 model weights, custom ComfyUI nodes, or a workflow-specific API JSON. These are large/version-specific and must be installed on the GPU host. A compatible API workflow must be exported and configured before photorealistic AI video generation can run.

The application does not call a paid hosted video-generation API. Groq screenplay assistance is optional and is a hosted external service; use the built-in fallback screenplay path if you require the entire generation chain to stay self-hosted. The GPU video path uses ComfyUI and whichever open model/checkpoint you have lawfully installed. Check each model and node licence before commercial use.

## Architecture

- **Railway app service:** Streamlit UI, screenplay workflow, PostgreSQL job metadata, render orchestration.
- **GPU host:** ComfyUI + Wan-compatible workflow + model files.
- **Post-production:** FFmpeg normalizes and joins generated clips; local narration is attempted when scene narration is present.
- **Database:** keeps using the existing `DATABASE_URL`; the app creates/uses its CineAI render-job table and does not need to replace your database.

Railway's CPU service is not the Wan inference engine. Do not put the video diffusion workload on the Railway Hobby CPU service and expect high-speed photorealism.

## Deploy to your existing Railway project

1. Back up the current repository.
2. Replace the repository contents with the contents of this ZIP (the project files are inside `cineai-story-studio/`).
3. Commit and push to the branch connected to your Railway app service.
4. Keep the existing CineAI PostgreSQL `DATABASE_URL` reference. Do not substitute the database used by any other application.
5. Keep `GROQ_API_KEY` only if you want optional hosted screenplay assistance. Without it, use the fallback screenplay path.
6. Deploy and verify the Streamlit app health/logs.

The ZIP cannot log in to GitHub or Railway and cannot change deployment settings for you.

## Connect the open-source GPU engine

Follow [`gpu-worker/README.md`](gpu-worker/README.md) and [`docs/OPEN_SOURCE_VIDEO_SETUP.md`](docs/OPEN_SOURCE_VIDEO_SETUP.md). You must provide a running ComfyUI server, compatible video workflow exported in API format, real prompt-node ID/input, and a secure network route from Railway to that host.

Configure the variables shown in `.env.comfyui.example`. The workflow file must exist inside the deployed app container at `COMFYUI_WORKFLOW_JSON`. Node IDs are workflow-specific and cannot be filled in until the actual workflow JSON is available.

## First test

Use one scene and a 5-second output at a modest resolution (e.g. 832x480 if supported by your workflow). Confirm the ComfyUI workflow emits an MP4/WebM/MOV/MKV output in its history. The adapter currently recognizes video outputs under `videos` or `gifs` fields. Review [`docs/REFERENCE_VIDEO_TARGET.md`](docs/REFERENCE_VIDEO_TARGET.md) against your supplied reference clip before increasing quality settings.

## Speed and quality reality

- A stronger GPU and sufficient VRAM can improve throughput, but the workflow, model precision, resolution, frame count, and offloading settings also matter.
- 24 GB VRAM is a practical starting point for selected quantized/offloaded Wan workflows, not a universal guarantee. 48–80 GB offers more headroom for larger workflows.
- A 10-minute finished movie in five minutes is not a realistic guaranteed target on one consumer GPU. It requires many generated shots plus editing, audio, retries, and quality control.
- No source ZIP can guarantee “world-class” output. Validate the actual 5-second sample first.

## Tests

From the project directory:

```bash
python -m compileall -q .
python -m unittest discover -s tests -v
```

These are code-level tests and do not validate a real GPU, model weights, external ComfyUI workflow, or final visual quality. See `docs/TEST_REPORT.md` for the original package notes and run the tests again in your deployment environment.
