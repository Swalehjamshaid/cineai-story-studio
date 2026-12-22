# CineAI Story Studio — Railway Hobby Self-Contained Edition

This edition is designed for a single Railway Hobby application service and its existing Railway PostgreSQL database. It does not require ComfyUI, a separate GPU worker, Replicate, or another paid video-generation API.

## Deploy

1. Replace the contents of the GitHub repository `Swalehjamshaid/cineai-story-studio` with the contents of this ZIP.
2. Commit to the branch connected to Railway.
3. Redeploy the existing CineAI service.
4. Keep your existing `DATABASE_URL` reference to the CineAI PostgreSQL service. `GROQ_API_KEY` is optional and is used only for screenplay assistance if already configured.

The Dockerfile installs Blender, FFmpeg and eSpeak NG. Railway will build these packages during deployment. No additional video-service variables are required.

## Rendering engines

- **Fast Cinematic (CPU)** — default. Generates scene artwork, applies FFmpeg camera movement, adds narration when a supported local voice is installed, and assembles an MP4. This is the fastest self-contained option, but it is an illustrated motion-comic/storybook style, not photorealistic live-action or full character animation.
- **Blender 3D Movie** — procedural 3D scenes and animated camera/character actions. It is more computationally expensive and may render slowly on Railway Hobby CPU.
- **Illustrated Movie** — uses the same CPU-friendly illustrated production path.

External ComfyUI and Replicate choices are removed from the user interface so a user does not select an engine that needs an external service.

## Speed settings

Fast Cinematic defaults to a Railway-friendly 640×360 profile and 12 FPS, with FFmpeg `ultrafast` encoding. Longer runtimes and more scenes still require more CPU time. A ten-minute film is supported as a requested output duration, but completing it in five minutes is not guaranteed and should not be assumed on Railway Hobby.

## Important quality boundary

Railway Hobby CPU can produce self-contained illustrated motion videos and procedural 3D renders. It cannot provide Wan 2.1-class photorealistic text-to-video inference without suitable GPU compute. This package does not claim otherwise. It does not include model weights or hidden paid services.

## Environment

- `DATABASE_URL` — existing Railway PostgreSQL connection/reference.
- `GROQ_API_KEY` — optional screenplay-generation key, if you already use it.
- `GROQ_MODEL` — optional model name.
- `CINEAI_WIDTH`, `CINEAI_HEIGHT`, `CINEAI_FPS`, `CINEAI_MAX_SCENES` — optional render settings.

## Local tests

```bash
python -m compileall -q .
python -m unittest discover -s tests -v
```


## Railway Hobby fast-render update

This update adds 5-second and 30-second test durations, keeps Fast Cinematic (CPU) as the recommended default, improves the H.264 quality/size setting to CRF 25 while retaining the ultrafast encoder preset, and reduces Blender Eevee samples to 8 by default (override with `CINEAI_EEVEE_SAMPLES`).

For quick Railway CPU output, select **Fast Cinematic (CPU)**. This engine uses scene artwork with FFmpeg camera movement; it is not photorealistic text-to-video or full skeletal character animation. Select **Blender 3D Movie** only when you prefer procedural 3D character movement and can accept substantially longer render times.

The Fast Cinematic engine supports 5 seconds through 30 minutes. Runtime depends on Railway CPU allocation, resolution, FPS, number of scenes and narration. A 10-minute file can be produced, but no five-minute completion time or studio-grade live-action quality is guaranteed on Railway Hobby CPU.
