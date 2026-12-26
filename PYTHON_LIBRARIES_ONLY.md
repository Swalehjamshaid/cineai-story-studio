# CineAI — Python-controlled open-source production stack

This build keeps application logic, scene construction, animation, image processing,
audio processing, database access and orchestration in Python libraries. Blender is
controlled through its bundled Python API (`bpy`); Panda3D, ModernGL, NumPy, SciPy,
trimesh, OpenCV, Pillow, PyAV, librosa and soundfile provide additional Python APIs.

## Important distinction

This is **not** a pure-Python renderer. Blender, Panda3D and media codecs contain native
compiled components. Blender is an external executable invoked by the Python app;
FFmpeg is used by the existing production path. A request for 100% Python libraries
can reasonably mean no paid video APIs and Python-controlled open-source components,
but it cannot mean that the 3D rendering and codec implementations are written only
in Python. Removing Blender/FFmpeg binaries would require replacing the existing
renderer and encoding pipeline and would reduce compatibility/performance.

## Install / deploy

The Docker build installs `requirements-cartoon-extra.txt` in addition to the base
requirements. Blender is installed in the image and called by Python. No GPU worker or
paid video-generation service is required for the Blender CPU path. Groq remains an
optional external screenplay API; set up a local model separately if you also want
text generation without an external API.

## Check Railway's actual environment

Run:

```bash
python scripts/python_graphics_benchmark.py
```

This reports installed package versions, import times, CPU count and process memory.
It is a dependency diagnostic, not a measured full-film rendering benchmark. For actual
render speed, use `scripts/benchmark_blender_cpu_gpu.py` and the app's acceptance render.

## Railway constraints

The current renderer remains Blender Cycles CPU. Panda3D/ModernGL are included as
Python-accessible graphics options but are not silently substituted into production;
they need a separately validated scene renderer and headless graphics backend.
