# CineAI Railway + Deepnote + Hugging Face deployment

## Architecture

- Railway runs the CineAI Streamlit app and PostgreSQL database.
- Railway is the source of truth for movie requests. The app inserts each request into `cineai_colab_jobs`.
- Deepnote runs `deepnote_worker.py`, connects to the same Railway PostgreSQL database, claims queued rows, and calls the Hugging Face Space.
- Hugging Face Space: `Jimygenious/cineai-wan21-gpu-worker`.
- Space API endpoint: `/generate_video_and_voice`.
- Deepnote assembles the clips and narration with FFmpeg, then updates the same PostgreSQL job row.

## Railway deployment

1. Deploy this ZIP to the existing CineAI Railway app service.
2. Keep `DATABASE_URL` connected to the Railway PostgreSQL service. Railway's app service can use its normal internal Railway database URL.
3. Optional Railway variable: `HF_SPACE_ID=Jimygenious/cineai-wan21-gpu-worker`.
4. The app's startup `init_db()` creates the queue table if absent and adds missing queue columns with additive `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` statements. It does not drop tables or delete existing rows.
5. In CineAI select **Colab + Hugging Face (Remote Worker)**. The screenplay, selected genre/style, duration and language are placed in the Railway queue.

## Deepnote project secrets

Set these in Deepnote project environment variables/secrets:

- `DATABASE_URL`: the Railway PostgreSQL **public** connection URL. Do not use a `railway.internal` hostname from Deepnote.
- `HF_TOKEN`: Hugging Face token if the Space requires authentication. Keep it in Deepnote secrets; never paste it into chat or commit it.
- `HF_SPACE_ID`: `Jimygenious/cineai-wan21-gpu-worker` (optional; this is the default).
- `CINEAI_OUTPUT_DIR`: `/work/CineAI_Output` (optional).
- `CINEAI_WORKER_ID`: `deepnote-cineai-worker` (optional).
- `CINEAI_POLL_SECONDS`: `8` (optional).

Upload `deepnote_worker.py` to Deepnote, paste/run the complete file in one Python cell, and leave that cell running. It installs its Python dependencies, verifies the queue schema, connects to the Space, and polls Railway.

## Data contract

The app writes these fields to `cineai_colab_jobs`: `prompt` (JSON screenplay payload), `genre`, `duration_seconds`, `language`, `voice`, `aspect_ratio`, `status`.

The worker reads those same fields and updates `status`, `progress`, `total_scenes`, `completed_scenes`, `output_video`, `output_audio`, `error`, `worker_id`, `started_at`, `completed_at`, and `updated_at`.

Supported durations: 5, 20, 30, 60, 120 and 180 seconds. Estimated scene counts are 3, 10, 14, 28, 55 and 82. Counts are estimates based on a nominal 2.2-second Space clip; actual generation length can vary and the worker validates final footage length.

## Important limitations

- A successful connection does not prove a complete render. Test with a 5-second job first.
- Hugging Face Space availability, ZeroGPU/GPU quotas, API schema, queueing and generation times are external dependencies; no ZIP can guarantee error-free live generation.
- Deepnote's local `/work/CineAI_Output` files are not directly accessible to Railway. This build stores their paths in PostgreSQL. For Railway in-app playback/download, configure shared object storage (S3-compatible/R2) or a secure file-delivery endpoint.
- Edge TTS voice availability can change. The selected language is mapped to a matching default voice; a manually supplied voice takes precedence.
