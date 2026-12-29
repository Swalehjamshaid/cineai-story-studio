# CineAI — Railway + Hugging Face Wan 2.1

## Architecture
- Railway Streamlit app: screenplay, orchestration, FFmpeg assembly, final MP4.
- Railway PostgreSQL: job metadata and production history (keep `DATABASE_URL` unchanged).
- Hugging Face Space: Wan 2.1 short scene generation and Piper narration.
- Railway Volume at `/data`: recommended for durable local exports.

## Railway application service variables
Set these on the **CineAI application service**, not the PostgreSQL service:

- `HF_SPACE_ID=Jimygenious/cineai-wan21-gpu-worker`
- `HF_TOKEN=<your Hugging Face access token>` (optional if the Space is public; keep private)
- `CINEAI_EXPORT_DIR=/data/exports`

Do not change `DATABASE_URL`. Do not put database credentials in Hugging Face.

## Deploy
1. Replace the existing Railway project files with this ZIP and redeploy.
2. Add the variables above to the CineAI application service.
3. Attach a Railway Volume mounted at `/data` if you want MP4 files to survive container redeploys.
4. In CineAI choose **Hugging Face Wan 2.1 + Voice** and render a short test.
5. Check the Railway logs and PostgreSQL production history.

## Important limits
The Space currently returns a short clip (17/25/33 frames, with 33 frames about 2.2 seconds at 15 FPS) plus optional narration WAV. This Railway adapter requests several scene clips, joins the narration, and assembles a short 3–10 second MP4. It is not a 2–5 minute film pipeline yet. Free Hugging Face ZeroGPU quota, queue availability, and model memory can cause generation failures or delays.

The PostgreSQL database stores job records and metadata; it should not be used as a binary video-file store. MP4 files are written to the Railway export directory/Volume.
