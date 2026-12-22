FROM python:3.11-slim

# ---------------------------------------------------------------------------
# CineAI runtime configuration
# ---------------------------------------------------------------------------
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
    BLENDER_USER_SCRIPTS=/home/cineai/.config/blender/scripts \
    PATH=/usr/local/bin:/usr/local/sbin:/usr/sbin:/usr/bin:/sbin:/bin

WORKDIR /app

# ---------------------------------------------------------------------------
# System packages and official Blender distribution
# ---------------------------------------------------------------------------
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
    && chmod 755 /opt/blender/blender \
    && rm -rf /var/lib/apt/lists/*

# ---------------------------------------------------------------------------
# Python dependencies
# Install as root before switching to the non-root runtime user.
# python -m streamlit is used at startup so PATH lookup is not required.
# ---------------------------------------------------------------------------
COPY requirements.txt /app/requirements.txt

RUN python -m pip install --upgrade pip setuptools wheel \
    && python -m pip install -r /app/requirements.txt \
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
       /home/cineai/.config/blender \
       /home/cineai/.config/blender/scripts \
    && chown -R cineai:cineai /app /opt/blender /home/cineai

# ---------------------------------------------------------------------------
# Blender/Cycles preflight: enable the bundled add-on and render a tiny image.
# The build stops here with a clear error if Cycles CPU is not usable.
# ---------------------------------------------------------------------------
RUN cat > /tmp/cineai_cycles_preflight.py <<'PY'
import bpy
import addon_utils
import os

print("CINEAI_PREFLIGHT_VERSION=" + bpy.app.version_string)
print("CINEAI_PREFLIGHT_BINARY=" + bpy.app.binary_path)
print("CINEAI_PREFLIGHT_CYCLES_COMPILED=" + str(bpy.app.build_options.cycles))

if not bpy.app.build_options.cycles:
    raise RuntimeError("Blender was built without Cycles support")

addon_utils.enable("cycles", default_set=True, persistent=True)
import cycles

engines = {
    item.identifier
    for item in bpy.context.scene.render.bl_rna.properties["engine"].enum_items
}
print("CINEAI_PREFLIGHT_ENGINES=" + ",".join(sorted(engines)))
print("CINEAI_CYCLES_MODULE=" + str(getattr(cycles, "__file__", "loaded")))

if "CYCLES" not in engines:
    raise RuntimeError("Cycles add-on did not register the CYCLES engine")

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

os.makedirs(os.environ["BLENDER_USER_CONFIG"], exist_ok=True)
bpy.ops.wm.save_userpref()
bpy.ops.render.render(write_still=True)

if not os.path.isfile(scene.render.filepath):
    raise RuntimeError("Cycles CPU test did not create its output image")

print("CINEAI_CYCLES_CPU_RENDER_SUCCESS")
PY

USER cineai

RUN /opt/blender/blender --background --factory-startup \
    --python /tmp/cineai_cycles_preflight.py \
    && python -m streamlit --version

EXPOSE 8080

# Verify the runtime Blender executable and launch Streamlit using the same
# Python interpreter into which requirements were installed.
CMD ["sh", "-c", "/opt/blender/blender --background --python-expr \"import bpy, addon_utils; print('CINEAI_STARTUP_VERSION=' + bpy.app.version_string); print('CINEAI_STARTUP_BINARY=' + bpy.app.binary_path); print('CINEAI_STARTUP_CYCLES_COMPILED=' + str(bpy.app.build_options.cycles)); assert bpy.app.build_options.cycles, 'Blender build has no Cycles support'; addon_utils.enable('cycles', default_set=True, persistent=True); import cycles; bpy.context.scene.render.engine='CYCLES'; bpy.context.scene.cycles.device='CPU'; print('CINEAI_STARTUP_ENGINE=' + bpy.context.scene.render.engine); print('CINEAI_STARTUP_CYCLES_CPU_READY')\" && exec python -m streamlit run /app/app.py --server.address=0.0.0.0 --server.port=${PORT:-8080} --server.headless=true"]
