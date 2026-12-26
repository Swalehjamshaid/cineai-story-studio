# Legacy LTX-Video source archive

This user-supplied archive contains LTX-Video v0.9.8 source and configuration files, but it did not include a complete `main.py` service or its worker requirements. A misleading/incomplete LTX Dockerfile has therefore been removed from this deployment package. The selected and supported production path in this update is the separate `blender-gpu-worker/` using Blender Cycles NVIDIA GPU rendering. LTX source files are retained for future integration; do not configure `CINEAI_LTX_WORKER_URL` until a complete LTX worker has been built and tested.
