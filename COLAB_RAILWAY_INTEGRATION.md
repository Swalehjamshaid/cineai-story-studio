# CineAI Railway + Google Colab + Hugging Face

## What this package contains
- Existing Streamlit CineAI application and engine implementations from the supplied archive.
- Root `requirements.txt` (the supplied ZIP's Dockerfile referenced this file but it was absent).
- `colab_worker.py`: Colab worker polling `cineai_colab_jobs`, calling Hugging Face Inference Providers using explicit `fal-ai`, assembling MP4/audio, and recording status in PostgreSQL.
- The worker uses the already-existing `cineai_colab_jobs` table and does not drop or replace existing tables.

## Important current integration boundary
The existing Streamlit UI in this supplied project currently renders locally through its provider hub and is limited to 3–10 seconds. This archive includes the Colab worker, but does not silently replace the UI's local rendering flow with a new production queue because the supplied app has no existing Colab enqueue/status UI and the destination storage contract is not established.

To enqueue a test job after the worker is running, use the SQL below in Railway PostgreSQL (or the Colab notebook after connection). `prompt` must be JSON text containing the screenplay object:
```sql
INSERT INTO cineai_colab_jobs
(prompt, genre, duration_seconds, language, voice, aspect_ratio, status)
VALUES (
  '{"title":"CineAI test","prompt":"A small cinematic test","scenes":[{"title":"Opening","visual_prompt":"A cinematic sunrise over a city","action":"Camera slowly moves forward","narration":"A new story begins."}]}',
  'Drama', 5, 'en', 'en-US-AriaNeural', '16:9', 'queued'
);
```

## Colab setup
1. Open a Google Colab notebook.
2. Upload `colab_worker.py` from this ZIP to `/content/`.
3. Add Colab Secrets named `HF_TOKEN` and `DATABASE_URL`; turn notebook access ON.
   - `HF_TOKEN`: Hugging Face token with Inference Providers permission.
   - `DATABASE_URL`: full Railway Postgres **Public Network** connection URL from Postgres > Connect.
4. Run: `!python /content/colab_worker.py`
5. Keep the Colab runtime active.

## Output storage caveat
Generated files are stored in Google Drive at `MyDrive/CineAI/job_<id>/`. PostgreSQL stores these Drive runtime paths. Railway's web container cannot directly read a Colab/Google Drive filesystem path. A shared delivery mechanism (Google Drive API share/download integration or S3-compatible object storage) must be configured before the Railway website can directly serve these files.

## Model and billing caveats
- Set `CINEAI_HF_MODEL` and `CINEAI_HF_PROVIDER` in Colab environment only if you have verified that model/provider route is available to your HF account.
- Video inference can incur provider charges and can be rate-limited.
- A 10-minute request can require up to 120 scene calls; it may take substantial time and cost. Returned clip durations are model/provider-dependent and are not guaranteed to equal five seconds.
- This worker reports failures in `cineai_colab_jobs`; it does not promise error-free inference or 10-minute feature-film output.
