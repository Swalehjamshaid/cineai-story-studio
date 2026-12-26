"""Run inside the NVIDIA GPU worker to prove Blender Cycles GPU rendering."""
import os
import sys
import bpy
import addon_utils

backend = os.getenv("CINEAI_BLENDER_GPU_BACKEND", "OPTIX").upper()
if not bpy.app.build_options.cycles:
    raise RuntimeError("Blender build has no Cycles support")
bpy.utils.refresh_script_paths()
addon_utils.enable("cycles", default_set=True, persistent=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = backend
prefs.get_devices()
devices = list(prefs.devices)
gpus = [d for d in devices if getattr(d, "type", "") in {"OPTIX", "CUDA"}]
if not gpus:
    raise RuntimeError(f"No Cycles {backend} GPU device found: {[(d.name, d.type) for d in devices]}")
for device in devices:
    device.use = device in gpus
scene.cycles.device = "GPU"
scene.cycles.samples = 1
scene.render.resolution_x = 32
scene.render.resolution_y = 32
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
out = os.getenv("CINEAI_GPU_PREFLIGHT_OUTPUT", "/workspace/outputs/gpu-preflight.png")
scene.render.filepath = out
bpy.ops.mesh.primitive_cube_add()
bpy.ops.render.render(write_still=True)
if not os.path.isfile(out) or os.path.getsize(out) < 100:
    raise RuntimeError("Cycles GPU test render did not create an image")
print(f"CINEAI_CYCLES_GPU_READY=True backend={backend} devices={[d.name for d in gpus]}", flush=True)
