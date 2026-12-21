FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1
ENV BLENDER_PATH=/usr/bin/blender
ENV BLENDER_OUTPUT_DIR=/app/renders

WORKDIR /app

# System packages: Blender, FFmpeg, eSpeak NG + voice data,
# fonts for Latin / Arabic-Urdu / Devanagari / Bengali,
# and shared libs required by Blender in headless containers.
RUN apt-get update && apt-get install -y --no-install-recommends \
    blender \
    ffmpeg \
    espeak-ng \
    espeak-ng-data \
    fonts-dejavu-core \
    fonts-noto-core \
    fonts-noto-extra \
    fonts-noto-naskh-arabic \
    fonts-noto-devanagari \
    fonts-noto-bengali \
    fonts-noto-cjk \
    libglib2.0-0 \
    libgomp1 \
    libgl1 \
    libegl1 \
    libxrender1 \
    libxkbcommon0 \
    libsm6 \
    libice6 \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Verify required tools
RUN blender --version && ffmpeg -version && espeak-ng --version

# Python dependencies
COPY requirements.txt .
RUN python -m pip install --upgrade pip \
    && pip install -r requirements.txt \
    && pip install --no-cache-dir arabic-reshaper python-bidi

# Copy application
COPY . .

# Application user and writable directories
RUN useradd --create-home --uid 10001 cineai \
    && mkdir -p /app/exports /app/assets /app/renders /app/temp \
    && chown -R cineai:cineai /app

USER cineai

EXPOSE 8080

CMD ["sh", "-c", "streamlit run app.py --server.address=0.0.0.0 --server.port=${PORT:-8080} --server.headless=true"]
