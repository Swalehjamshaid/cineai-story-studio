#!/usr/bin/env bash
set -euo pipefail
: "${COMFYUI_DIR:?Set COMFYUI_DIR to the path of your ComfyUI installation}"
cd "$COMFYUI_DIR"
python main.py --listen 127.0.0.1 --port 8188
