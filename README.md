# CineAI Story Studio — Railway CPU Edition

A single-service, CPU-based illustrated-film application using Python, Streamlit, Groq (optional screenplay assistance), Pillow, eSpeak NG and FFmpeg. It is designed for the existing Railway application service and existing Railway PostgreSQL database.

## Deployment intent
This package removes the separate video-worker dependency. There is no `VIDEO_WORKER_URL`, worker token, second Railway service, or Railway volume requirement. The application listens on Railway's injected `PORT`.

For the existing Railway project, the deployment prerequisites are the already-existing `DATABASE_URL` reference to the CineAI PostgreSQL service and (if AI screenplay generation is wanted) the existing `GROQ_API_KEY`. The app can create a fallback storyboard if Groq is unavailable. It creates only a new table named `cineai_render_jobs`; it does not alter other tables.

### One-time repository replacement (required)
1. Replace the contents of the existing `Swalehjamshaid/cineai-story-studio` repository with the contents of this ZIP (the files are at the ZIP root).
2. Commit/push to the connected `main` branch.
3. In the existing Railway app service, ensure the Dockerfile path is `Dockerfile` (not `Dockerfile.worker`) and deploy the new commit.
4. Keep the existing `DATABASE_URL` and `GROQ_API_KEY` variables. No new worker variables are needed.

A code archive cannot push itself to GitHub or change a Railway service's settings. Those are the only manual deployment actions if the repository is not already updated. Do not change or reuse the separate WhatsApp AI Agent database.

## What works in this edition
- Story/screenplay generation with Groq and strict JSON validation.
- Offline fallback storyboard when Groq is not configured.
- Illustrated scene generation using Pillow.
- Camera motion and H.264 MP4 encoding with FFmpeg.
- Local narration attempt with eSpeak NG; if the requested language voice is unavailable, the movie is still rendered without narration.
- PostgreSQL render-job metadata.
- Single-service deployment; no external render-worker URL.

## Capability boundary
This is an illustrated storybook / motion-comic renderer. It is not photorealistic AI text-to-video, advanced skeletal character animation, or a complete professional 3D animation suite. CPU-only Railway infrastructure cannot provide those capabilities simply by installing Python packages. This release is a stable foundation, not a claim that all planned international SaaS capabilities are complete.

## Cost and resource controls
- No paid video API, GPU API, external TTS API, or separate worker is used.
- Existing Railway app and database usage remain billable under the user's Railway plan.
- Video rendering consumes CPU and memory; larger scenes or concurrent renders can increase usage and may exceed the service's memory limit.
- The app limits scenes to 8, uses 720p by default, and renders synchronously in the existing app service.
- MP4 bytes are held in Streamlit session memory for preview/download. Keep early films short; this is not yet suitable for heavy public traffic or large concurrent exports.
- Use Railway usage controls and monitor actual metrics/invoices. No fixed monthly cost can be guaranteed from source code alone.

## Environment variables
- `DATABASE_URL`: existing Railway Postgres reference; optional for the UI, required for job-history writes.
- `GROQ_API_KEY`: optional; without it, fallback screenplay generation is used.
- `GROQ_MODEL`: optional; default `llama-3.3-70b-versatile`.
- `CINEAI_WIDTH`: default 1280.
- `CINEAI_HEIGHT`: default 720.
- `CINEAI_FPS`: default 24.
- `CINEAI_MAX_SCENES`: default 8.

## Local run
Install FFmpeg and eSpeak NG, then run `pip install -r requirements.txt` and `streamlit run app.py`.

## Tests
Run `python -m compileall -q .` and `python -m unittest discover -s tests -v`.

## International engineering baseline
See `docs/ENGINEERING_STANDARDS.md` for the OWASP, accessibility, privacy, internationalization and reliability baseline, including gaps that must be closed before public multi-tenant launch. See `docs/COST_AND_LIMITS.md` for cost drivers and capacity limits.

This package is not externally certified against OWASP ASVS, WCAG 2.2 AA, GDPR or any other standard. It documents a target and current controls honestly.


## AI video production (new)

CineAI includes an optional **AI Video (Replicate)** engine. It generates a video
clip for each screenplay scene, then normalizes, joins, and narrates the clips.
Configure `REPLICATE_API_TOKEN` and `REPLICATE_MODEL` in Railway. Model-specific
input fields can be supplied with `REPLICATE_INPUT_JSON`. Read
[`docs/AI_VIDEO_SETUP.md`](docs/AI_VIDEO_SETUP.md) before selecting a Replicate
model. AI video inference is performed by Replicate; Railway handles orchestration,
PostgreSQL job records, FFmpeg assembly, and the Streamlit interface.

Blender 3D and Illustrated Movie remain available as alternative engines. The
Blender engine is procedural 3D, not photorealistic AI video.

## Free / self-hosted video production options

- **Blender 3D Movie** is the default production engine and uses the Blender executable in the Docker image.
- **ComfyUI (Open Source)** is an optional integration for a ComfyUI server you control, using an exported API-format video workflow. Wan-compatible workflows can be used where hardware allows.
- **FFmpeg**, **OpenCV** and **Pillow** provide post-production and image processing.
- Voice generation uses Kokoro neural TTS when configured, then an optional local Piper model, then eSpeak NG as a fallback.

See [`docs/OPEN_SOURCE_VIDEO_SETUP.md`](docs/OPEN_SOURCE_VIDEO_SETUP.md) and [`docs/NEURAL_VOICE_UPGRADE.md`](docs/NEURAL_VOICE_UPGRADE.md). The ComfyUI/Wan path requires suitable GPU hardware outside the Railway CPU web service. No free-software label means compute is free.
