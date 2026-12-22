import os
import shutil
import subprocess
import sys

blender = os.getenv("BLENDER_PATH", "/opt/blender/blender")
if not (os.path.isfile(blender) and os.access(blender, os.X_OK)):
    blender = shutil.which("blender") or blender

if not os.path.isfile(blender):
    print(f"BLENDER_MISSING: {blender}")
    sys.exit(1)

expr = (
    "import bpy; "
    "engines={e.identifier for e in bpy.context.scene.render.bl_rna.properties['engine'].enum_items}; "
    "print('AVAILABLE_ENGINES='+','.join(sorted(engines))); "
    "assert 'CYCLES' in engines, 'Cycles is missing'; "
    "bpy.context.scene.render.engine='CYCLES'; "
    "bpy.context.scene.cycles.device='CPU'; "
    "print('CINEAI_CYCLES_CPU_READY')"
)
result = subprocess.run(
    [blender, "--background", "--factory-startup", "--python-expr", expr],
    capture_output=True, text=True, timeout=120
)
print(result.stdout)
if result.stderr:
    print(result.stderr[-4000:])
sys.exit(result.returncode)
