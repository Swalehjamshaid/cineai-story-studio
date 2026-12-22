# CineAI Story Studio — 3D CPU Feature-Film Pipeline

This project uses Railway PostgreSQL for screenplay and render-job metadata, Groq (optional) for screenplay generation, Blender Cycles CPU for procedural 3D scene rendering, local speech synthesis for narration, and FFmpeg for final MP4/audio assembly.

## Feature-film target

The studio now defaults to a 3-minute production plan: 15 scenes × 12 seconds, 1280×720, 24 FPS = 4,320 frames. The renderer no longer truncates the feature to six/eight scenes or silently shortens each scene to eight seconds. Scene audio is padded and aligned to its corresponding 12-second scene. The storyboard prompt asks for varied story-relevant locations, props, actions and camera choices.

## Important compute limitation

A 3-minute 720p/24 FPS Cycles CPU render is a heavy workload. On Railway Hobby it may take many hours and may exceed practical service/request limits. The application still runs the render synchronously; this package does **not** claim resumable rendering, distributed workers, persistent output storage, or guaranteed completion on Railway Hobby. For reliable long-form production, use a dedicated Railway worker service and persistent Railway Volume, then add a PostgreSQL-backed job queue and per-scene checkpoints.

The renderer is procedural stylized 3D, not a diffusion-based AI video generator or a professionally rigged character asset library. It builds scene sets from story cues (home, city, forest, castle, beach and desert), simple character models, camera movement and selected story props. It cannot promise Pixar-level character animation or photorealism. Wan/ComfyUI-style generative video requires a compatible GPU and is not part of this CPU-only pipeline.

## Deploy

1. Replace the contents of the GitHub repository with this folder.
2. Keep the existing Railway `DATABASE_URL` reference.
3. Keep `GROQ_API_KEY` and `GROQ_MODEL` if using AI screenplay generation.
4. Deploy through Railway.
5. First run a 3–5 second preview at 640×360 and 8 FPS. Inspect the result before attempting the 3-minute 720p/24 FPS feature.

## Main settings

- `CINEAI_WIDTH`, `CINEAI_HEIGHT`, `CINEAI_FPS`: fallback render defaults.
- `CINEAI_CYCLES_SAMPLES`: Cycles CPU samples (default 4 in Docker).
- `CINEAI_RENDER_THREADS`: CPU thread limit.
- `DATABASE_URL`: existing Railway PostgreSQL connection.

## Validation

```bash
python -m compileall -q app.py cineai scripts tests
python -m pytest -q
```

Python tests do not replace a real Blender render, Docker build, or Railway deployment test.
