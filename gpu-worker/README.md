# CineAI GPU worker (self-hosted, open-source path)

This folder contains a GPU diagnostic and a safe loopback launcher for an independently installed ComfyUI server. It deliberately does **not** bundle ComfyUI, Wan weights, custom nodes, CUDA drivers, or a ready-made workflow: those are large, hardware- and workflow-version-specific components and cannot be safely guessed or redistributed in this app ZIP.

## Host requirements

- NVIDIA GPU supported by the chosen PyTorch/CUDA build.
- For Wan 2.1 I2V/T2V workflows, 24 GB VRAM is a practical starting point for selected quantized/offloaded workflows; higher VRAM (48–80 GB) gives more headroom. Exact needs depend on model variant, precision, resolution, frames, and custom nodes. No GPU guarantees a particular render speed.
- Recent NVIDIA driver, matching CUDA-enabled PyTorch, ComfyUI, the exact Wan checkpoint(s), VAE/text encoders, and all custom nodes required by your selected workflow.
- FFmpeg on the CineAI application container for final assembly.

## Setup

1. Install ComfyUI from its official repository and follow its current installation instructions: https://github.com/Comfy-Org/ComfyUI
2. Install a Wan 2.1 workflow and its required checkpoints/custom nodes using the model publisher's instructions: https://github.com/Wan-Video/Wan2.1
3. Start ComfyUI and verify the UI works locally.
4. Run `python gpu-worker/check_gpu.py` from an environment with the same CUDA-enabled PyTorch that ComfyUI uses.
5. Export the workflow using **Save/Export API format**. Put that JSON in the CineAI app at the path configured by `COMFYUI_WORKFLOW_JSON`.
6. Configure the exact positive prompt node ID/input and optional negative prompt node from that exported API JSON. Node IDs differ by workflow; this package intentionally does not fabricate them.
7. Expose ComfyUI to Railway only through a private VPN/overlay network or an authenticated TLS reverse proxy. Never expose the unauthenticated ComfyUI port directly to the public internet. The supplied launcher binds to loopback by default.

## Connect to Railway

Set these on the CineAI Railway app service:

```env
COMFYUI_URL=https://YOUR_PRIVATE_GPU_HOST
COMFYUI_WORKFLOW_JSON=/app/workflows/wan21_api.json
COMFYUI_PROMPT_NODE_ID=YOUR_REAL_NODE_ID
COMFYUI_PROMPT_INPUT=text
COMFYUI_NEGATIVE_PROMPT_NODE_ID=YOUR_NEGATIVE_NODE_ID
COMFYUI_NEGATIVE_PROMPT_INPUT=text
COMFYUI_TIMEOUT=3600
COMFYUI_POLL_INTERVAL=3
```

Only set the negative-node variables if your workflow has that node. Mount/include the exported workflow in the Railway app image at the configured path. If your proxy uses bearer authentication, set `COMFYUI_API_TOKEN` as a Railway secret. Do not put credentials in the ZIP, source control, or chat.

## 5-second acceptance test

Start with one scene, 5 seconds, 832x480 or the nearest supported workflow dimensions, and a modest frame count. Confirm ComfyUI's history contains a video output (`videos` or `gifs`) with an MP4/WebM/MOV/MKV filename. The CineAI adapter currently expects that output shape. Only after the 5-second test works should you increase duration, resolution, or scene count.

A 10-minute film is not expected to render in five minutes on a single consumer GPU. Long films require many clips, retries, audio, editing, storage, and quality review. Keep Railway for the web app/database/orchestration; keep inference on the GPU host.
