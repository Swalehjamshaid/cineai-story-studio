```dockerfile
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1
ENV BLENDER_PATH=/usr/bin/blender
ENV BLENDER_OUTPUT_DIR=/app/renders

WORKDIR /app

# Install Blender, FFmpeg and multilingual narration dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    blender \
    ffmpeg \
    espeak-ng \
    espeak-ng-data \
    fonts-dejavu-core \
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

# Verify Blender, FFmpeg and eSpeak NG installations
RUN blender --version \
    && ffmpeg -version \
    && espeak-ng --version \
    && espeak-ng --voices=en

# Install Python dependencies
COPY requirements.txt .

RUN python -m pip install --upgrade pip \
    && pip install -r requirements.txt

# Copy CineAI application and engine files
COPY . .

# Create application user and writable directories
RUN useradd --create-home --uid 10001 cineai \
    && mkdir -p /app/exports \
                /app/assets \
                /app/renders \
                /app/temp \
    && chown -R cineai:cineai /app

USER cineai

EXPOSE 8080

CMD ["sh", "-c", "streamlit run app.py --server.address=0.0.0.0 --server.port=${PORT:-8080} --server.headless=true"]
```
