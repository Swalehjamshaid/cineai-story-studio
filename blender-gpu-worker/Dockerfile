FROM nvidia/cuda:12.4.1-runtime-ubuntu22.04
ENV DEBIAN_FRONTEND=noninteractive PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    PATH=/opt/venv/bin:$PATH BLENDER_PATH=/opt/blender/blender CINEAI_CYCLES_DEVICE=OPTIX CINEAI_SKIP_RENDER_PREFLIGHT=1 \
    CINEAI_GPU_OUTPUT_DIR=/workspace/outputs BLENDER_USER_CONFIG=/workspace/blender-config
WORKDIR /workspace
ARG BLENDER_VERSION=5.2.5
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-pip python3-venv curl xz-utils ffmpeg espeak-ng espeak-ng-data \
    ca-certificates libglib2.0-0 libgomp1 libsm6 libice6 libx11-6 libxext6 libxrender1 \
    libxfixes3 libxkbcommon0 libxrandr2 libxinerama1 libxcursor1 libxi6 libxxf86vm1 \
    libegl1 libgl1 libdbus-1-3 libfontconfig1 libfreetype6 \
    && mkdir -p /opt/blender /workspace/outputs /workspace/blender-config \
    && curl -fL --retry 3 --retry-delay 2 \
       "https://download.blender.org/release/Blender5.2/blender-${BLENDER_VERSION}-linux-x64.tar.xz" -o /tmp/blender.tar.xz \
    && tar -xJf /tmp/blender.tar.xz --strip-components=1 -C /opt/blender \
    && rm -f /tmp/blender.tar.xz && chmod 755 /opt/blender/blender \
    && rm -rf /var/lib/apt/lists/*
COPY blender-gpu-worker/requirements.txt /workspace/requirements.txt
RUN python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip setuptools wheel \
    && /opt/venv/bin/pip install -r /workspace/requirements.txt
COPY cineai /workspace/cineai
COPY scripts /workspace/scripts
COPY blender-gpu-worker/main.py /workspace/main.py
RUN chmod -R a+rX /workspace /opt/blender
EXPOSE 8000
CMD ["python3", "-m", "uvicorn", "main:APP", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
