# Fast Railway Hobby mode

Fast Cinematic (CPU) is the default self-contained renderer. It uses Pillow-generated scene art, FFmpeg zoom/camera motion, optional local narration and MP4 assembly. It is optimized for low CPU cost and quick turnaround compared with Blender 3D.

It is not photorealistic AI text-to-video and does not animate full 3D character skeletons. The 10-minute duration option controls output runtime; it does not promise rendering in five minutes. Actual render time depends on Railway CPU allocation, number of scenes, voice synthesis and service load.

For actual Wan-class photorealistic video, dedicated GPU inference is required. This Hobby edition intentionally does not expose ComfyUI or paid hosted video engines in the interface.
