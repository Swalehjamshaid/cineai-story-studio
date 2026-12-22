import shutil
import subprocess
import sys

def version(binary, args):
    path = shutil.which(binary)
    if not path:
        print(f"MISSING: {binary}")
        return False
    result = subprocess.run([path, *args], capture_output=True, text=True, timeout=30)
    output = (result.stdout + result.stderr).strip().splitlines()
    print(f"FOUND: {binary}: {output[0] if output else path}")
    return result.returncode == 0

ok = version("blender", ["--version"]) and version("ffmpeg", ["-version"])
if ok:
    print("CINEAI_PROFESSIONAL_RUNTIME=READY")
else:
    print("CINEAI_PROFESSIONAL_RUNTIME=INCOMPLETE")
    sys.exit(1)
