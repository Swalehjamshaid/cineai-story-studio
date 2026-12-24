# Railway Hobby performance profile

## What this release changes
- Adds 5-second and 30-second preview durations.
- Keeps the Fast Cinematic CPU engine as the recommended default.
- Caps the Fast Cinematic preview frame rate at 8 FPS by default to reduce frame count.
- Uses H.264 ultrafast encoding and CRF 25 for a better quality/size balance than the previous CRF 28.
- Reduces Blender Eevee temporal samples from 32 to 8 by default; override with `CINEAI_EEVEE_SAMPLES`.
- Adds render duration/frame/realtime-factor logs.

## Important capability boundary
The Fast Cinematic CPU engine uses original scene artwork with FFmpeg camera movement. It is not photorealistic text-to-video and does not create full skeletal character animation. Blender mode creates procedural 3D animation but can be very slow on Railway CPU. No software setting can simultaneously preserve identical quality and make CPU rendering arbitrarily faster.

## Recommended validation
1. Generate a 5-second preview.
2. Check the MP4 duration, image quality and audio.
3. Generate a 30-second preview and compare elapsed time.
4. Only then attempt 1–10 minute outputs.

A 10-minute MP4 can be assembled by the Fast Cinematic renderer, but generation time depends on CPU quota, scene count, narration and encoding load. No fixed completion time is guaranteed. Railway Hobby CPU cannot run Wan-class photorealistic video diffusion efficiently.
