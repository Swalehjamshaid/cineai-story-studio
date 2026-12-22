# Open-source video generation setup

CineAI now has two free-software-first production routes:

- **Blender 3D Movie** — bundled into the Docker image through the distribution's Blender package. It creates procedural 3D scenes, animation and camera movement on CPU. It is the dependable default for Railway CPU deployments, but complex 3D rendering can be slow.
- **ComfyUI (Open Source)** — calls a ComfyUI server running on a computer you control. You can use compatible open video workflows such as Wan workflows. Model inference is local; no paid video inference API is needed. A suitable GPU is strongly recommended and the GPU computer must be reachable from CineAI.

Other free tools included or supported:

- **FFmpeg** — video normalization, concatenation, audio muxing and export.
- **OpenCV** — image/video processing utilities.
- **Pillow** — scene artwork and image processing.
- **KokoroTTS / Piper** — neural narration when configured; see `NEURAL_VOICE_UPGRADE.md`.
- **eSpeak NG** — last-resort offline speech fallback, not the premium voice option.

## ComfyUI setup

1. Install ComfyUI on a local GPU computer using its official instructions: https://github.com/Comfy-Org/ComfyUI
2. Install a compatible video workflow and its required model files. Wan 2.1 is one possible open model family: https://github.com/Wan-Video/Wan2.1. Read the model card and licence for the exact checkpoint before commercial use.
3. Open the workflow in ComfyUI and make sure it produces a video output (for example, a VHS Video Combine output). Export the workflow in **API format**. The normal UI workflow JSON is not the same as the API prompt format.
4. Put the exported JSON where the CineAI rendering process can read it, for example `comfyui_workflow_api.json`.
5. Identify the text-prompt node ID and its prompt input name in the API JSON.
6. Configure CineAI:

```env
COMFYUI_URL=http://YOUR_GPU_HOST:8188
COMFYUI_WORKFLOW_JSON=/absolute/path/comfyui_workflow_api.json
COMFYUI_PROMPT_NODE_ID=6
COMFYUI_PROMPT_INPUT=text
COMFYUI_TIMEOUT=1800
COMFYUI_POLL_INTERVAL=3
```

Replace `6` and `text` with the actual node ID and input key from your exported workflow. Do not expose an unauthenticated ComfyUI server to the public internet. Prefer a private network or VPN. If CineAI is deployed on Railway and ComfyUI runs on a home computer, you need a secure network path; `127.0.0.1` inside Railway refers to the Railway container, not your computer.

## Workflow compatibility notes

ComfyUI workflows differ. CineAI injects the scene prompt into one configured text node and expects a video file output from a node whose history output contains a `videos` or `gifs` file entry. A workflow that only emits individual images is not a compatible video workflow. Some custom nodes use different output structures and may need an adapter change.

The adapter currently generates one ComfyUI job per screenplay scene, downloads each video output, normalizes it to 1280x720 / 24 FPS and joins the clips. Test with a 2-scene story before attempting a long movie.

## Cost and quality reality

The source code and model weights may be free, but the GPU, electricity, storage and network connection are not necessarily free. Wan-class video diffusion is not practical on a typical Railway CPU container. Keep Railway for CineAI orchestration and PostgreSQL; use a local GPU computer for ComfyUI when available. Blender remains the CPU-compatible route.

Free models do not automatically guarantee professional quality. Use consistent character references, carefully written prompts, scene review, licensed assets and human quality checks. Do not market output as studio-grade without evaluating actual generated films.
