# Realistic live-action video setup

For photorealistic generated footage, select **ComfyUI (Open Source)** and connect a compatible video-generation workflow running on your own GPU host. The prompt builder adds character descriptions, action, camera direction, continuity instructions, and negative constraints for cartoon/illustration/slideshow output.

## Required before rendering

- ComfyUI server reachable from the Railway app over a private network or authenticated TLS proxy.
- A compatible video-generation model and all required text encoders/VAE/checkpoints installed on that GPU host.
- An exported **API-format** workflow that produces a video file.
- Correct positive prompt node ID and input key; optional negative prompt node ID/input.

See [`../gpu-worker/README.md`](../gpu-worker/README.md) for the setup sequence. The adapter cannot infer workflow node IDs and does not download model weights for you.

## Quality review

Use the checklist and prompt examples in [`REFERENCE_VIDEO_TARGET.md`](REFERENCE_VIDEO_TARGET.md). First generate a single 5-second scene and compare it with the reference. If anatomy, temporal consistency, action continuity, or camera motion are poor, revise the model/workflow before rendering a longer film.
