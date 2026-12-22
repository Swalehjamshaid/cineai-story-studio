FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    BLENDER_OUTPUT_DIR=/app/renders \
    BLENDER_PATH=/usr/bin/blender \
    CINEAI_RENDER_ENGINE=cycles_cpu \
    CINEAI_CYCLES_SAMPLES=16 \
    CINEAI_WIDTH=640 \
    CINEAI_HEIGHT=360 \
    CINEAI_FPS=24

WORKDIR /app

# Professional 3D CPU runtime: Blender Cycles CPU, FFmpeg and multilingual fonts.
RUN apt-get update && apt-get install -y --no-install-recommends \
    blender ffmpeg espeak-ng espeak-ng-data fonts-dejavu-core fonts-noto-core \
    ca-certificates libglib2.0-0 libgomp1 libsm6 libxext6 libxrender1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN python -m pip install --upgrade pip && pip install -r requirements.txt

COPY . .
RUN useradd --create-home --uid 10001 cineai \
    && mkdir -p /app/exports /app/assets /app/renders /app/temp \
    && chown -R cineai:cineai /app
USER cineai

EXPOSE 8080
CMD ["sh", "-c", "streamlit run app.py --server.address=0.0.0.0 --server.port=${PORT:-8080} --server.headless=true"]
