FROM python:3.11-slim

# ---------------------------------------------------------------------------
# CineAI runtime configuration
# ---------------------------------------------------------------------------
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    BLENDER_OUTPUT_DIR=/app/renders \
    CINEAI_EXPORT_DIR=/data/exports \
    BLENDER_PATH=/opt/blender/blender \
    CINEAI_BLENDER_EXECUTABLE=/opt/blender/blender \
    CINEAI_RENDER_ENGINE=cycles_cpu \
    CINEAI_SKIP_RENDER_PREFLIGHT=1 \
    CINEAI_FFMPEG_PRESET=ultrafast \
    CINEAI_CYCLES_AVAILABLE=required \
    CINEAI_EXPECTED_BLENDER_VERSION=5.2.5 \
    CINEAI_CYCLES_SAMPLES=8 \
    CINEAI_WIDTH=640 \
    CINEAI_HEIGHT=360 \
    CINEAI_FPS=8 \
    CINEAI_RENDER_THREADS=4 \
    BLENDER_USER_CONFIG=/home/cineai/.config/blender \
    BLENDER_USER_SCRIPTS=/home/cineai/.config/blender/scripts \
    PATH=/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin

WORKDIR /app

# ---------------------------------------------------------------------------
# System packages and official Blender distribution
# ---------------------------------------------------------------------------
ARG BLENDER_VERSION=5.2.5
# Unexpected Blender version is rejected by the shared preflight's build metadata check.

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    xz-utils \
    ffmpeg \
    espeak-ng \
    espeak-ng-data \
    fonts-dejavu-core \
    fonts-noto-core \
    libglib2.0-0 \
    libgomp1 \
    libsm6 \
    libice6 \
    libx11-6 \
    libxext6 \
    libxrender1 \
    libxfixes3 \
    libxkbcommon0 \
    libxrandr2 \
    libxinerama1 \
    libxcursor1 \
    libxi6 \
    libxxf86vm1 \
    libegl1 \
    libgl1 \
    libdbus-1-3 \
    libfontconfig1 \
    libfreetype6 \
    && mkdir -p /opt/blender \
    && curl -fL --retry 3 --retry-delay 2 \
       "https://download.blender.org/release/Blender5.2/blender-${BLENDER_VERSION}-linux-x64.tar.xz" \
       -o /tmp/blender.tar.xz \
    && tar -xJf /tmp/blender.tar.xz --strip-components=1 -C /opt/blender \
    && rm -f /tmp/blender.tar.xz \
    && chmod 755 /opt/blender/blender \
    && rm -rf /var/lib/apt/lists/*

# ---------------------------------------------------------------------------
# Python dependencies
# Install as root before switching to the non-root runtime user.
# python -m streamlit is used at startup so PATH lookup is not required.
# ---------------------------------------------------------------------------
COPY requirements.txt /app/requirements.txt
COPY requirements-cartoon-extra.txt /app/requirements-cartoon-extra.txt

RUN python -m pip install --upgrade pip setuptools wheel \
    && python -m pip install -r /app/requirements.txt \
    && python -m pip install -r /app/requirements-cartoon-extra.txt \
    && python -m pip install "streamlit==1.41.1" \
    && python -m pip show streamlit \
    && python -m streamlit --version

# ---------------------------------------------------------------------------
# Application files and non-root runtime user
# ---------------------------------------------------------------------------
COPY . /app

RUN useradd --create-home --uid 10001 cineai \
    && mkdir -p \
       /app/exports \
       /app/assets \
       /app/renders \
       /app/temp \
       /data/exports \
       /home/cineai/.config/blender \
       /home/cineai/.config/blender/scripts \
    && chown -R cineai:cineai /app /opt/blender /home/cineai /data

# ---------------------------------------------------------------------------
# Blender/Cycles acceptance test: run as the same non-root user as production.
# The shared script performs an actual 32x32 Cycles CPU render, not just import.
# ---------------------------------------------------------------------------
USER cineai

RUN /opt/blender/blender --background --factory-startup \
    --python /app/scripts/blender_cycles_preflight.py \
    && python -m streamlit --version

EXPOSE 8080

# Blender Cycles CPU acceptance test runs during image build; duplicate per-job preflight is disabled.
CMD ["sh", "-c", "exec python -m streamlit run /app/app.py --server.address=0.0.0.0 --server.port=${PORT:-8080} --server.headless=true"]
