FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    BLENDER_OUTPUT_DIR=/app/renders \
    BLENDER_PATH=/opt/blender/blender \
    CINEAI_BLENDER_EXECUTABLE=/opt/blender/blender \
    CINEAI_RENDER_ENGINE=cycles_cpu \
    CINEAI_CYCLES_SAMPLES=8 \
    CINEAI_WIDTH=640 \
    CINEAI_HEIGHT=360 \
    CINEAI_FPS=8 \
    CINEAI_RENDER_THREADS=2

WORKDIR /app

# Install runtime libraries and the official Blender Linux archive.
# The build intentionally fails if this Blender executable does not expose Cycles.
ARG BLENDER_VERSION=5.2.5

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
    && chmod +x /opt/blender/blender \
    && /opt/blender/blender --background --factory-startup --python-expr \
       "import bpy, importlib.util; print('CINEAI_BUILD_BLENDER_VERSION=' + bpy.app.version_string); print('CINEAI_BUILD_BLENDER_BINARY=' + bpy.app.binary_path); engines={e.identifier for e in bpy.context.scene.render.bl_rna.properties['engine'].enum_items}; print('CINEAI_BUILD_ENGINES=' + ','.join(sorted(engines))); print('CINEAI_CYCLES_MODULE=' + str(importlib.util.find_spec('cycles'))); assert bpy.app.version_string.startswith('5.2.5'), 'Unexpected Blender version'; assert 'CYCLES' in engines, 'Cycles engine is missing from this Blender build'; import cycles; bpy.context.scene.render.engine='CYCLES'; bpy.context.scene.cycles.device='CPU'; print('CINEAI_BUILD_CYCLES_CPU_READY')" \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies.
COPY requirements.txt .
RUN python -m pip install --upgrade pip \
    && python -m pip install -r requirements.txt

# Copy the CineAI application.
COPY . .

# Create a non-root runtime user and writable application directories.
RUN useradd --create-home --uid 10001 cineai \
    && mkdir -p /app/exports /app/assets /app/renders /app/temp \
    && chown -R cineai:cineai /app /opt/blender

USER cineai

EXPOSE 8080

# Verify the exact Blender binary again at startup, then launch Streamlit.
# If Cycles is missing, the container exits with a clear error instead of
# allowing a movie-render request to fail later.
CMD ["sh", "-c", "/opt/blender/blender --background --factory-startup --python-expr \"import bpy, importlib.util; print('CINEAI_STARTUP_BLENDER=' + bpy.app.version_string); print('CINEAI_STARTUP_EXECUTABLE=' + bpy.app.binary_path); engines={e.identifier for e in bpy.context.scene.render.bl_rna.properties['engine'].enum_items}; print('CINEAI_STARTUP_ENGINES=' + ','.join(sorted(engines))); print('CINEAI_STARTUP_CYCLES_MODULE=' + str(importlib.util.find_spec('cycles'))); assert 'CYCLES' in engines, 'Cycles engine missing'; import cycles; bpy.context.scene.render.engine='CYCLES'; bpy.context.scene.cycles.device='CPU'; print('CINEAI_STARTUP_CYCLES_CPU_READY')\" && exec streamlit run app.py --server.address=0.0.0.0 --server.port=${PORT:-8080} --server.headless=true"]
