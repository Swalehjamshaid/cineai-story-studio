FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \\
    PYTHONUNBUFFERED=1 \\
    PIP_NO_CACHE_DIR=1 \\
    BLENDER_OUTPUT_DIR=/app/renders \\
    BLENDER_PATH=/opt/blender/blender \\
    CINEAI_RENDER_ENGINE=cycles_cpu \\
    CINEAI_CYCLES_SAMPLES=16 \\
    CINEAI_WIDTH=640 \\
    CINEAI_HEIGHT=360 \\
    CINEAI_FPS=24

WORKDIR /app

# Use the official Blender LTS Linux archive, not Debian's Blender package.
# Some distro packages omit optional features; this avoids the missing-Cycles build.
ARG BLENDER_VERSION=5.2.5
RUN apt-get update && apt-get install -y --no-install-recommends \\
    ca-certificates curl xz-utils ffmpeg espeak-ng espeak-ng-data \\
    fonts-dejavu-core fonts-noto-core libglib2.0-0 libgomp1 \\
    libsm6 libxext6 libxrender1 libxkbcommon0 libegl1 libgl1 \\
    && mkdir -p /opt/blender \\
    && curl -fL --retry 3 \\
      "https://download.blender.org/release/Blender5.2/blender-${BLENDER_VERSION}-linux-x64.tar.xz" \\
      -o /tmp/blender.tar.xz \\
    && tar -xJf /tmp/blender.tar.xz --strip-components=1 -C /opt/blender \\
    && rm /tmp/blender.tar.xz \\
    && /opt/blender/blender --background --factory-startup --python-expr \\
      "import bpy; assert 'CYCLES' in {e.identifier for e in bpy.context.scene.render.bl_rna.properties['engine'].enum_items}; print('CINEAI_CYCLES_AVAILABLE')" \\
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN python -m pip install --upgrade pip && pip install -r requirements.txt

COPY . .
RUN useradd --create-home --uid 10001 cineai \\
    && mkdir -p /app/exports /app/assets /app/renders /app/temp \\
    && chown -R cineai:cineai /app
USER cineai

EXPOSE 8080
CMD ["sh", "-c", "streamlit run app.py --server.address=0.0.0.0 --server.port=${PORT:-8080} --server.headless=true"]
