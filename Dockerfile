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
    CINEAI_RENDER_THREADS=2 \
    BLENDER_USER_CONFIG=/home/cineai/.config/blender \
    BLENDER_USER_SCRIPTS=/home/cineai/.config/blender/scripts

WORKDIR /app

ARG BLENDER_VERSION=5.2.5

# Install Blender runtime dependencies and the official Linux archive.
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl xz-utils ffmpeg espeak-ng espeak-ng-data \
    fonts-dejavu-core fonts-noto-core \
    libglib2.0-0 libgomp1 libsm6 libice6 libx11-6 libxext6 \
    libxrender1 libxfixes3 libxkbcommon0 libxrandr2 libxinerama1 \
    libxcursor1 libxi6 libxxf86vm1 libegl1 libgl1 libdbus-1-3 \
    libfontconfig1 libfreetype6 \
    && mkdir -p /opt/blender \
    && curl -fL --retry 3 --retry-delay 2 \
       "https://download.blender.org/release/Blender5.2/blender-${BLENDER_VERSION}-linux-x64.tar.xz" \
       -o /tmp/blender.tar.xz \
    && tar -xJf /tmp/blender.tar.xz --strip-components=1 -C /opt/blender \
    && rm -f /tmp/blender.tar.xz \
    && chmod +x /opt/blender/blender \
    && rm -rf /var/lib/apt/lists/*

# Create the non-root runtime user before preparing its Blender preferences.
RUN useradd --create-home --uid 10001 cineai \
    && mkdir -p /app/exports /app/assets /app/renders /app/temp \
       /home/cineai/.config/blender \
    && chown -R cineai:cineai /app /opt/blender /home/cineai

# This bootstrap explicitly loads Blender's bundled Cycles add-on, verifies
# that the engine is registered, saves preferences for the runtime user,
# and performs a tiny real CPU render (not just an engine-name check).
RUN cat > /tmp/cineai_cycles_preflight.py <<'PY'
import bpy
import addon_utils
import os
import sys

print("CINEAI_PREFLIGHT_VERSION=" + bpy.app.version_string)
print("CINEAI_PREFLIGHT_BINARY=" + bpy.app.binary_path)
print("CINEAI_PREFLIGHT_CYCLES_COMPILED=" + str(bpy.app.build_options.cycles))

if not bpy.app.build_options.cycles:
    raise RuntimeError(
        "This Blender binary was compiled without Cycles. "
        "Use an official Blender Linux build that includes Cycles."
    )

# In Blender versions where Cycles is packaged as an add-on, it must be
# enabled before its render engine appears in the engine enum.
try:
    addon_utils.enable("cycles", default_set=True, persistent=True)
except Exception as exc:
    print("CINEAI_CYCLES_ADDON_ENABLE_ERROR=" + repr(exc))
    raise

import cycles

engines = {
    item.identifier
    for item in bpy.context.scene.render.bl_rna.properties["engine"].enum_items
}
print("CINEAI_PREFLIGHT_ENGINES=" + ",".join(sorted(engines)))
print("CINEAI_CYCLES_MODULE=" + str(getattr(cycles, "__file__", "loaded")))

if "CYCLES" not in engines:
    raise RuntimeError("Cycles add-on loaded but CYCLES engine is not registered")

scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 1
scene.render.resolution_x = 32
scene.render.resolution_y = 32
scene.render.resolution_percentage = 100
scene.render.threads_mode = "FIXED"
scene.render.threads = 1
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = "/tmp/cineai_cycles_preflight.png"

# Persist enabled add-on preferences for subsequent Blender processes.
os.makedirs(os.environ.get("BLENDER_USER_CONFIG", "/home/cineai/.config/blender"), exist_ok=True)
bpy.ops.wm.save_userpref()

bpy.ops.render.render(write_still=True)

if not os.path.exists(scene.render.filepath):
    raise RuntimeError("Cycles CPU test render did not produce an output image")

print("CINEAI_CYCLES_CPU_RENDER_SUCCESS")
PY

# Run preflight as the same non-root user that will run CineAI.
USER cineai
RUN /opt/blender/blender --background --factory-startup \
    --python /tmp/cineai_cycles_preflight.py

COPY requirements.txt .
RUN python -m pip install --upgrade pip \
    && python -m pip install -r requirements.txt

COPY . .

EXPOSE 8080

# Recheck the runtime binary and saved Cycles preference on every container
# start, then launch Streamlit. The renderer's own Blender process must also
# load/enable the cycles add-on if it uses --factory-startup or a clean config.
CMD ["sh", "-c", "/opt/blender/blender --background --python-expr \"import bpy, addon_utils; print('CINEAI_STARTUP_VERSION=' + bpy.app.version_string); print('CINEAI_STARTUP_BINARY=' + bpy.app.binary_path); print('CINEAI_STARTUP_CYCLES_COMPILED=' + str(bpy.app.build_options.cycles)); assert bpy.app.build_options.cycles, 'Blender build has no Cycles support'; addon_utils.enable('cycles', default_set=True, persistent=True); import cycles; bpy.context.scene.render.engine='CYCLES'; bpy.context.scene.cycles.device='CPU'; print('CINEAI_STARTUP_ENGINE=' + bpy.context.scene.render.engine); print('CINEAI_STARTUP_CYCLES_CPU_READY')\" && exec streamlit run app.py --server.address=0.0.0.0 --server.port=${PORT:-8080} --server.headless=true"]
