# CineAI Deepnote + Railway + Hugging Face setup

## Architecture

- Railway hosts the Streamlit CineAI studio and PostgreSQL database.
- Railway PostgreSQL stores screenplay jobs and processing status in `cineai_colab_jobs`.
- Deepnote runs `deepnote_worker.py` as a continuously running worker.
- The worker calls the Hugging Face Space `Jimygenious/cineai-wan21-gpu-worker` using the existing `/generate_video_and_voice` Gradio API.
- FFmpeg assembles returned short clips into the selected target duration and creates narration using Edge TTS.

## Supported remote-worker durations

| UI selection | Seconds | Estimated clip requests |
|---|---:|---:|
| 5 seconds | 5 | 3 |
| 20 seconds | 20 | 10 |
| 30 seconds | 30 | 14 |
| 1 minute | 60 | 28 |
| 2 minutes | 120 | 55 |
| 3 minutes | 180 | 82 |

The clip counts assume approximately 2.2 seconds per generated clip. Actual clip duration can vary. A job fails with a useful error if returned footage is too short rather than silently creating a false-duration movie.

## Railway deployment

1. Replace the Railway app code with this archive and deploy.
2. Keep the existing `DATABASE_URL` variable pointing to the same Railway PostgreSQL service.
3. On app startup, `init_db()` creates the additive `cineai_colab_jobs` table and queue index if missing. It does not drop or replace existing tables.
4. In the CineAI sidebar, select **Colab + Hugging Face (Remote Worker)** and choose one of the six durations.
5. Generate/review the screenplay and submit the job.

## Deepnote setup

Add these Deepnote project environment variables:

- `DATABASE_URL`: Railway PostgreSQL **public** connection URL. Do not use `railway.internal` from Deepnote.
- `HF_TOKEN`: Hugging Face token if required by the Space. Leave unset for a public Space if anonymous access is permitted.
- `HF_SPACE_ID`: `Jimygenious/cineai-wan21-gpu-worker` (optional; this is the default).
- `CINEAI_OUTPUT_DIR`: `/work/CineAI_Output` (optional).

Upload `deepnote_worker.py` to Deepnote, open it in a Python cell, and run the entire file. Keep the cell running while Railway submits jobs.

## Important limitations

- The Hugging Face Space must be in a running state. A manually paused Space must be resumed by its owner in the Hugging Face dashboard; the worker cannot guarantee that it can wake it.
- 82 requests for a 3-minute output can take substantial time and may exceed Space quota, availability, or queue limits.
- The worker uses the Space's short video output and assembles it; this is not a single 3-minute Wan inference.
- Current output files are saved in Deepnote's `/work/CineAI_Output` directory. Railway records their paths, but those paths are not accessible to the Railway web app. For in-app playback/download, add shared object storage (such as S3-compatible storage) or a secure worker download endpoint.
- The 20 languages use Edge TTS voice IDs; voice availability can vary by language/region. The 15 built-in styles plus the app's visual-direction aliases are prompt directions, not separate model checkpoints.
- This integration does not guarantee consistent character identity across independently generated clips.
