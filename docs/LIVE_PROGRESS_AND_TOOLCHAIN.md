# CineAI live production progress and open-source toolchain

## What the portal now shows

The sidebar's **Open-source toolchain status** reports whether the application can
find/configure Blender, FFmpeg, FFprobe, Piper, eSpeak NG, ComfyUI, a compatible
Wan workflow, Kokoro TTS, and OpenToonz. Green means an executable or required
configuration was detected; it does not certify that a full render will succeed.

## Progress and ETA

- Blender progress is read from Blender's frame output and mapped to the actual
  frame count for the selected scene duration and FPS.
- The portal displays percentage, elapsed time, estimated remaining time, frame
  count, and observed frames/second.
- ComfyUI and hosted-provider modes report scene-level progress; the ETA is
  recalculated from elapsed time and completed scenes.
- ETA is an estimate, not a promise. It becomes more useful after the first
  frames/scenes complete. Audio synthesis, captions, muxing, storage, and machine
  load can change the remaining time.
- The progress display is process-local while Streamlit is rendering. It is not
  a durable cross-worker job monitor; use a dedicated worker + persisted job
  events for multi-replica production.

## Important deployment facts

Blender, FFmpeg, FFprobe, Piper and eSpeak NG must be installed in the runtime
container to be detected. Piper also requires a compatible voice model file.
Kokoro requires a reachable self-hosted endpoint configured with `KOKORO_TTS_URL`.
ComfyUI requires a reachable local/GPU host, an API-format workflow JSON, and
prompt-node configuration. Wan is a model/workflow used through compatible
ComfyUI nodes; it is not automatically installed by setting a URL. OpenToonz is
an optional 2D animation application and is not currently part of the automated
Blender rendering path.

The app does not automatically run all video engines in parallel. They are
different production pipelines with different hardware and model requirements.
CineAI keeps Blender as its default free renderer and exposes optional engines
when configured. This avoids launching several memory-heavy generators at once
on a small Railway container.

## Speed guidance

Use 640x360, 8–12 FPS, 2–3 scenes for a smoke test. Move to 1280x720 and 24 FPS
after successful validation. AI diffusion video models such as Wan are practical
on a suitable GPU host, not a CPU-only Railway Hobby container.
