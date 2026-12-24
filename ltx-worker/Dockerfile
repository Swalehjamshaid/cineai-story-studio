# Deploy this service on an NVIDIA GPU host (not the Railway web container).
FROM pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    LTX_REPO=/app/LTX-Video \
    LTX_OUTPUT_DIR=/workspace/outputs \
    HF_HOME=/workspace/huggingface

WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg git libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
COPY ltx-worker/requirements.txt /app/requirements.txt
RUN python -m pip install --upgrade pip setuptools wheel \
    && python -m pip install -r /app/requirements.txt
COPY ltx-worker/LTX-Video /app/LTX-Video
RUN python -m pip install --no-deps -e /app/LTX-Video
COPY ltx-worker/main.py /app/main.py
RUN mkdir -p /workspace/outputs /workspace/huggingface
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn main:APP --host 0.0.0.0 --port ${PORT:-8000}"]
