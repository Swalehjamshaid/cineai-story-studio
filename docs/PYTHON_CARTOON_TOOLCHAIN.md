# CineAI Python-first 3D cartoon toolchain

## Production path

- **Blender + its Python API (`bpy`)** is the authoritative film renderer. The Docker image bundles Blender; `bpy` must be imported by Blender's own Python runtime, not installed from ordinary PyPI into the Streamlit interpreter.
- **Panda3D** is included as a Python-controlled real-time 3D engine for future/experimental rendering and performance comparisons. It is not silently selected as the production renderer because headless OpenGL/EGL availability and software-rendering speed vary by Railway host.
- **ModernGL / glcontext** provide optional custom shader and graphics experiments. They require a working OpenGL context and are not required for the Blender render path.
- **trimesh / pygltflib** support procedural mesh generation, GLB/glTF asset inspection and interchange.
- **NumPy / SciPy / scikit-image / OpenCV / Pillow** support geometry, image processing, compositing and texture workflows.
- **PyAV / imageio / FFmpeg** support video/frame encoding and assembly.
- **soundfile** supports audio I/O; existing narration flow remains in place.

## Cartoon quality approach

The `3D Cartoon Film (Blender + Python)` option uses the existing Blender scene pipeline, with Python controlling scene construction, character creation, animation, lighting, camera and output. The current project includes procedural character builders; these are a foundation, not a library of production-grade authored characters. Higher quality still requires detailed, licensed character/prop/environment assets and proper rigs. Do not describe procedural primitives as Pixar-quality.

## Railway limits

Railway Hobby CPU rendering is constrained. Cycles CPU is reliable but can be slow; Panda3D and ModernGL may need a functioning EGL/OpenGL context. This build does not claim GPU acceleration or guarantee a particular render time. Use the 3-second acceptance render and benchmark both paths on the deployed Railway instance before changing the default renderer.

## Installation

The Dockerfile installs `requirements-cartoon-extra.txt`. Blender is downloaded separately and version-checked. `bpy` is therefore provided by the bundled Blender executable, not the web app's Python environment.
