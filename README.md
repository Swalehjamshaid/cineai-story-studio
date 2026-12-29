# CineAI Story Studio — Railway + Groq + LTX-Video

CineAI is a Railway-hosted creative studio. Groq generates a structured screenplay and shot plan; Railway PostgreSQL stores job metadata; a separate authenticated NVIDIA GPU worker runs the official LTX-Video model; FFmpeg validates and packages the final MP4. CPU renderers remain available as previews/fallbacks.

## Architecture

1. **Railway Web service:** Streamlit UI, Groq screenplay generation, orchestration and MP4 download.
2. **Railway PostgreSQL:** job records, status, engine, duration, output path and error details. PostgreSQL stores metadata, not video blobs.
3. **LTX GPU worker:** deploy `ltx-worker/Dockerfile` on an NVIDIA GPU host. It runs the official LTX-Video v0.9.8 inference code included under `ltx-worker/LTX-Video`.
4. **Persistent storage:** attach a volume to the Railway app at `/app/exports` if you want to retain exported MP4 files beyond the current Streamlit session. Attach a separate persistent volume to the GPU worker at `/workspace` to cache model weights and inference outputs.
5. **Audio:** the existing local neural TTS / Kokoro / Piper / eSpeak fallback pipeline remains available to CPU renderers. LTX-Video v0.9.x in this uploaded source generates video frames; it does not provide the newer native synchronized audio-video generation.

## Railway web-service variables

Set these in the CineAI Railway web service:

- `DATABASE_URL` — reference the Railway PostgreSQL service's `DATABASE_URL`.
- `GROQ_API_KEY` — your Groq API key.
- `GROQ_MODEL` — a model currently enabled for your Groq account (default: `openai/gpt-oss-120b`).
- `CINEAI_LTX_WORKER_URL` — public HTTPS base URL of the LTX GPU worker.
- `CINEAI_LTX_TOKEN` — long random secret; must match `CINEAI_LTX_TOKEN` on the worker.
- `CINEAI_LTX_TIMEOUT` — optional, default 10800 seconds.
- `CINEAI_EXPORT_DIR` — optional persistent output directory and set `CINEAI_EXPORT_DIR=/app/exports` to retain exported MP4s.

Do not commit API keys or tokens to GitHub.

## GPU worker deployment

Build from the repository root using `ltx-worker/Dockerfile` as the Dockerfile path and repository root as the build context. The worker requires an NVIDIA CUDA GPU. It is not the Railway web service and should not be deployed onto a CPU-only container.

Set these worker variables:

- `CINEAI_LTX_TOKEN` — same value as the Railway web service's `CINEAI_LTX_TOKEN`.
- `HF_HOME=/workspace/huggingface` — model cache.
- `LTX_WIDTH=768`, `LTX_HEIGHT=512`, `LTX_FPS=24` — conservative quality-first starting resolution.
- `LTX_OFFLOAD_TO_CPU=auto` — automatic offload for GPUs with less than 30 GB VRAM.
- `LTX_FFMPEG_CRF=18`, `LTX_FFMPEG_PRESET=medium`.

Attach a persistent GPU-worker volume at `/workspace`; otherwise model weights may download again after redeployment. Set `HF_TOKEN` only if Hugging Face requires authentication for the model files you select.

## Quality profiles

- **13B Dev — Highest Quality:** official `ltxv-13b-0.9.8-dev.yaml`; slower and memory intensive. Use the strongest GPU available.
- **13B Distilled — Balanced:** official 13B distilled config; faster with some quality trade-off.
- **2B Distilled — Faster:** lower memory and faster iteration; lower visual fidelity than the 13B profile.

The initial resolution defaults to 768×512 at 24 FPS for broad GPU compatibility. For high-memory GPUs, increase `LTX_WIDTH`/`LTX_HEIGHT` (up to 1216×704 in this worker) after validating VRAM and output quality. Higher resolution and longer duration increase inference time and memory use. A 10-second output is not guaranteed to render in 10 seconds.

## Important source/version note

The supplied archive is **LTX-Video v0.9.x**, not LTX-2.5. The upstream LTX-Video repository says it is legacy and points new projects to the separate LTX-2 repository. This package integrates the exact supplied source rather than silently replacing it. For a new production deployment, evaluate and migrate to the current LTX model after checking its code and model licence and adapting its inference API.

## Local validation

```bash
python -m compileall -q app.py cineai ltx-worker/main.py
python -m pytest -q
```

The worker health endpoint is `/health`. A real quality acceptance test must be run on the actual target GPU with the chosen model weights; Python unit tests cannot prove cinematic output quality.


## NVIDIA Blender GPU production (quality-preserving)

For professional Cycles rendering at higher speed, deploy the separate NVIDIA worker in [`blender-gpu-worker/`](blender-gpu-worker/README.md). The Railway app remains on Railway with PostgreSQL; configure `CINEAI_BLENDER_GPU_URL`, `CINEAI_BLENDER_GPU_TOKEN`, and a Railway Volume mounted at `/data` (`CINEAI_EXPORT_DIR=/data/exports`). The worker keeps the same Blender scene builder, Cycles engine, samples, FPS, resolution, character animation and narration pipeline; only the compute device changes to OptiX/CUDA.

See [`docs/BLENDER_GPU_RAILWAY_DEPLOYMENT.md`](docs/BLENDER_GPU_RAILWAY_DEPLOYMENT.md) for deployment, GPU preflight, persistent MP4 recovery and same-scene CPU/GPU benchmarking. A real GPU benchmark cannot be run in a CPU-only development container.


## Kaggle Wan 2.1 integration

The Wan 2.1 client is wired into the Streamlit app, but the original archive
only described a generic NVIDIA Docker worker; it did not provide a Kaggle
launcher or Cloudflare Quick Tunnel setup. See `gpu-worker/KAGGLE_SETUP.md`
and run `gpu-worker/kaggle_start.py` in a Kaggle GPU notebook. Configure
`CINEAI_GPU_WORKER_URL` and `CINEAI_GPU_TOKEN` in Railway. Kaggle sessions and
Quick Tunnel URLs are temporary; this is suitable for testing, not always-on
production hosting.


## Wan 2.1 text-to-video and image-to-video

This project includes a separate authenticated `gpu-worker/` service. Railway continues to run CineAI and PostgreSQL. Set `CINEAI_GPU_WORKER_URL` and `CINEAI_GPU_TOKEN` in Railway to expose the Wan engine in the app. Text-to-video uses Wan 2.1 T2V 1.3B. Image-to-video is wired through the app and worker but uses the larger Wan 2.1 I2V 14B checkpoint and requires a high-memory NVIDIA GPU. See `gpu-worker/README.md` and `docs/PROFESSIONAL_3D_RAILWAY_ARCHITECTURE.md`.

The Railway app does not run Wan inference on its CPU. It submits authenticated jobs to the separate GPU worker and saves completed/failed render records in the existing PostgreSQL `cineai_render_jobs` table.


## Google Colab + Hugging Face queue integration (added)
This archive adds a selectable **Colab + Hugging Face (Remote Worker)** production engine to the Streamlit UI. When selected, CineAI inserts the approved screenplay into the existing additive `cineai_colab_jobs` queue. The bundled `colab_worker.py` polls that queue and uses Hugging Face Inference Providers (default provider `fal-ai`, model `Wan-AI/Wan2.2-TI2V-5B`) to generate scenes, assembles MP4/audio, and writes job status and Drive output paths back to PostgreSQL.

See `COLAB_RAILWAY_INTEGRATION.md` for setup and important storage/model limitations. The original `cineai_projects` and `cineai_render_jobs` tables are retained; no existing rows are deleted or rewritten.


## Deepnote + Railway + Hugging Face (extended durations)

See `DEEPNOTE_RAILWAY_HUGGINGFACE_SETUP.md`. The Streamlit UI supports 5s, 20s, 30s, 1m, 2m and 3m jobs through the `cineai_colab_jobs` PostgreSQL queue. Run `deepnote_worker.py` in Deepnote. Existing local render engines retain their short-duration validation.

## Central configuration (35-point project specification)

See [`CINEAI_CONFIGURATION_GUIDE.md`](CINEAI_CONFIGURATION_GUIDE.md). Common settings are centralized in `cineai/config.py`; environment variables in Railway/Deepnote override defaults. The confirmed live-progress refresh target is one second, with dynamic ETA, activity/error/retry details, website/email notification settings, automatic retry/fallback settings, and one-job-at-a-time configuration. Configuration flags do not by themselves implement unfinished application workflows; consult the guide for the current implementation boundary.
