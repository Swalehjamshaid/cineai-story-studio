# CineAI Professional 3D Film — Railway CPU Architecture

## What this build does
- Keeps Streamlit, job orchestration and PostgreSQL on Railway.
- Installs Blender and FFmpeg in the Railway image.
- Uses Blender Cycles in CPU mode (not Eevee and not Workbench).
- Exposes 1920x1080 Full HD and 24 FPS production settings.
- Uses a 3-second acceptance-test workflow before long renders.

## Important quality boundary
This is a professional 3D rendering pipeline, not a text-to-video diffusion model.
The current included procedural character assets are a starting point and are not
photorealistic human scans. To achieve genuinely realistic film characters, add
properly licensed rigged human character assets (for example MakeHuman exports,
CC0/CC-BY assets, or user-owned .blend files), high-quality PBR textures, hair,
clothing and facial rigs. The project does not silently download copyrighted
character packs.

## Railway deployment
1. Replace the GitHub repository with this project.
2. Keep the existing DATABASE_URL.
3. Deploy using the included Dockerfile.
4. Ensure the Railway service has enough memory and CPU allocation.
5. In CineAI select `Professional 3D Film (Cycles CPU)`.
6. First run a 3-second test at 640x360 and 12 FPS to verify assets and timing.
7. After visual approval, switch to 1920x1080 and 24 FPS.

## Environment variables
- BLENDER_PATH=/usr/bin/blender
- CINEAI_RENDER_ENGINE=cycles_cpu
- CINEAI_CYCLES_SAMPLES=16
- CINEAI_RENDER_THREADS=2
- DATABASE_URL: existing Railway PostgreSQL URL

## Why Full HD may be slow
A 3-second 24 FPS clip contains 72 frames. CPU path tracing computes lighting,
shadows and reflections for each frame. The actual render time depends on scene
complexity, CPU allocation, samples and assets. Full HD/24 is an output target,
not a real-time rendering guarantee.

## Quality workflow
- Preview: 640x360, 12 FPS, 8-16 samples.
- Review: character anatomy, clothing, lighting, animation, framing.
- Final: 1920x1080, 24 FPS, 16-64 samples based on runtime.
- FFmpeg handles final H.264/AAC packaging.
