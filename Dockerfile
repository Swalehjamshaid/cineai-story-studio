
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1
ENV BLENDER_PATH=/usr/bin/blender

WORKDIR /app

# Install video, audio, image processing and 3D dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    blender \
    ffmpeg \
    espeak-ng \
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

# Verify Blender installation
RUN blender --version

# Install Python requirements
COPY requirements.txt .

RUN python -m pip install --upgrade pip \
    && pip install -r requirements.txt

# Copy CineAI application
COPY . .

# Create application user and writable directories
RUN useradd --create-home --uid 10001 cineai \
    && mkdir -p /app/exports \
                /app/assets \
                /app/renders \
                /app/temp \
    && chown -R cineai:cineai /app

ENV BLENDER_OUTPUT_DIR=/app/renders

USER cineai

EXPOSE 8080

CMD ["sh", "-c", "streamlit run app.py --server.address=0.0.0.0 --server.port=${PORT:-8080} --server.headless=true"]
