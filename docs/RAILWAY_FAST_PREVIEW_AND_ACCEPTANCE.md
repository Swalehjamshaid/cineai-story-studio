# Railway fast preview and acceptance test

## Recommended first render

Use the default preview settings in the app:

- Runtime: 3 seconds
- Resolution: 640 × 360
- Frame rate: 8 FPS
- Cycles samples: 8
- CPU threads: 2
- Engine: Professional 3D Film (Cycles CPU)

This is a short diagnostic render, not a photorealism benchmark. Full HD/24 FPS increases CPU work significantly and should only be selected after the preview succeeds.

## Blender binary and Cycles verification

The Docker image installs the official Blender 5.2.5 Linux archive at `/opt/blender/blender`. The image build fails if the exact version or Cycles engine check fails. The container startup repeats the check and prints:

- `CINEAI_STARTUP_BLENDER=5.2.5`
- `CINEAI_STARTUP_EXECUTABLE=/opt/blender/blender`
- `CINEAI_STARTUP_CYCLES_CPU_READY`

The application renderer prefers `/opt/blender/blender` and does not silently fall back to `/usr/bin/blender`.

## Three-second acceptance video

After the service starts, run this in a Railway shell/console if available:

```bash
python scripts/check_professional_runtime.py
python scripts/acceptance_render.py
```

The second command creates `/app/exports/cineai_acceptance_3sec.mp4` and validates it with FFprobe. A successful result prints `CINEAI_ACCEPTANCE_VIDEO_READY`.

## Performance note

Railway Hobby CPU is not a real-time 3D render farm. Preview time depends on allocated CPU, scene complexity, and memory. Do not expect 1080p/24 FPS final renders to complete as quickly as the 3-second preview. For substantially faster photorealistic AI video, a dedicated GPU worker is required; Railway can remain the app/database host.
