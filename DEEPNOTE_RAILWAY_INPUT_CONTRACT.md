# CineAI Railway → Deepnote → Hugging Face input contract

## Authoritative input source
The user enters the screenplay/story, genre, duration, language, animation style, characters and aspect ratio in the CineAI Streamlit app hosted on Railway. Railway serializes the screenplay payload as JSON in `cineai_colab_jobs.prompt` and writes the other queue fields to Railway PostgreSQL. Deepnote must not ask the user to re-enter a story or movie settings.

## Queue
The existing queue table name is retained for compatibility: `cineai_colab_jobs`. The name is historical; the worker runs in Deepnote, not Google Colab.

Railway writes: `prompt`, `genre`, `duration_seconds`, `language`, `voice`, `aspect_ratio`, and `status='queued'`. Deepnote claims queued rows with `FOR UPDATE SKIP LOCKED`, reads those values, generates the scenes, and updates status/progress/output/error fields in the same PostgreSQL database.

## Supported remote durations
5, 20, 30, 60, 120 and 180 seconds. Scene-count planning is performed by the Deepnote worker.

## Deepnote worker
Run `deepnote_worker.py` in a persistent Deepnote Python cell. Configure `DATABASE_URL` with the Railway PostgreSQL public connection URL and `HF_TOKEN` as Deepnote project secrets. Configure `HF_SPACE_ID` as `Jimygenious/cineai-wan21-gpu-worker` if using the default Space. Keep the cell running while Railway submits jobs.

## Important limitations
The queue and input handoff can be verified independently of model inference. Successful database connection does not prove that the Hugging Face Space returns a video file. If the Space API returns an empty file output, inspect its actual Gradio API schema/response and align the worker adapter to that schema. Deepnote local filesystem paths are not directly accessible to Railway; configure shared object storage or a secure delivery endpoint for in-app playback/download.
