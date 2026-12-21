# CineAI Story Studio — Functional MVP

This is a runnable MVP for producing short narrated illustrated stories and exporting an MP4.
It is intentionally a first commercial prototype, not a full feature-length animation studio.

## What works
- Streamlit web interface.
- Story/scene plan generation using OpenAI (when `OPENAI_API_KEY` is configured).
- Scene image generation using OpenAI Images (when enabled and supported by your account).
- Narration audio using gTTS.
- FFmpeg assembly of scene images and narration into an MP4.
- PostgreSQL project record storage when `DATABASE_URL` is configured.
- Demo mode can assemble a sample story without OpenAI; generated demo artwork is placeholder artwork.

## Important limitations
- This creates narrated illustrated videos with still-image scenes, not fully animated character performances.
- AI video generation, lip-sync, user authentication, payments, multi-user job queues and durable cloud media storage are not included yet.
- Files written to the container filesystem may be ephemeral on Railway. Add S3-compatible object storage before offering durable customer downloads.
- gTTS uses an online service and is not a guaranteed production voice provider.
- Review provider terms, image rights, child privacy rules and content moderation before commercial launch.

## Deploy on Railway
1. Push this folder's contents to a GitHub repository.
2. In Railway, create a project and add PostgreSQL.
3. Add a service from the GitHub repository. Railway will build using the Dockerfile.
4. In the app service Variables, set:
   - `DATABASE_URL` = reference the PostgreSQL service's `DATABASE_URL`
   - `OPENAI_API_KEY` = your own OpenAI API key (needed for AI story and image generation)
   - Optional: `OPENAI_TEXT_MODEL` and `OPENAI_IMAGE_MODEL`
5. Deploy. Open the generated public domain.
6. The app should display the CineAI dashboard.

## Local run
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env  # Windows; edit values
streamlit run app.py
```

## Cost control
Image generation is charged by the provider and may require an enabled billing account. Start with one or two scenes per test and measure cost. Never promise unlimited generation until unit economics are known.

## Next production milestones
1. Add user authentication and project-level access control.
2. Add S3-compatible media storage and signed download links.
3. Add background worker and job progress tracking.
4. Add actual AI video clip generation and character reference continuity.
5. Add credits, payment provider integration, moderation, backups and admin reporting.
