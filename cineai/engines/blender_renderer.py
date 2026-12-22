from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Callable

from cineai.engines.audio import create_narration, detect_script_language
from cineai.engines.action_planner import plan_story

BLENDER_PATH = os.getenv("BLENDER_PATH", "/opt/blender/blender")
SCENE_SCRIPT = Path(__file__).with_name("blender_scene.py")

ProgressCallback = Callable[[int, int, str], None] | None


def _find_executable(configured: str, label: str) -> str:
    """Resolve an explicitly configured executable; never silently use distro Blender."""
    candidate = Path(configured).expanduser()
    if candidate.is_absolute():
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
        raise RuntimeError(
            f"{label} executable not found or not executable: {configured!r}. "
            "Check the Railway BLENDER_PATH variable and rebuild the Docker image."
        )
    found = shutil.which(configured)
    if found:
        return found
    raise RuntimeError(f"{label} executable not found: {configured!r}")


def _verify_cycles_runtime(blender: str) -> None:
    """
    Initialize and prove Cycles CPU rendering in the exact Blender executable
    that will render the movie. Blender's startup process and render process
    are separate, so this check explicitly enables the add-on every time.
    """
    expression = r"""
import bpy
import addon_utils
import sys
import traceback

def cineai_log(key, value):
    print("CINEAI_" + key + "=" + str(value), flush=True)

cineai_log("BLENDER_VERSION", bpy.app.version_string)
cineai_log("BLENDER_EXECUTABLE", bpy.app.binary_path)
cineai_log("CYCLES_COMPILED", getattr(bpy.app.build_options, "cycles", False))
cineai_log("PYTHON_VERSION", sys.version.split()[0])

if not getattr(bpy.app.build_options, "cycles", False):
    raise RuntimeError("This Blender binary was built without Cycles support.")

try:
    # Blender 5.x may ship Cycles in addons_core. Refresh the add-on
    # registry before enabling it in this fresh --factory-startup process.
    bpy.utils.refresh_script_paths()
    modules = addon_utils.modules(refresh=True)
    cycles_module = next(
        (module for module in modules if module.__name__ == "cycles"),
        None,
    )
    cineai_log("CYCLES_MODULE_FOUND", cycles_module is not None)
    cineai_log(
        "CYCLES_MODULE_PATH",
        getattr(cycles_module, "__file__", "not-found") if cycles_module else "not-found",
    )

    if cycles_module is None:
        raise RuntimeError(
            "Cycles is compiled into Blender but its Python add-on "
            "could not be discovered by addon_utils."
        )

    # First use Blender's supported preferences operator, then addon_utils
    # as a fallback. Both operate inside this exact Blender process.
    enable_error = None
    try:
        bpy.ops.preferences.addon_enable(module="cycles")
    except Exception as exc:
        enable_error = repr(exc)
        cineai_log("PREFERENCES_ENABLE_ERROR", enable_error)

    try:
        addon_utils.enable("cycles", default_set=True, persistent=True)
    except Exception as exc:
        cineai_log("ADDON_UTILS_ENABLE_ERROR", repr(exc))
        if enable_error is not None:
            raise RuntimeError(
                "Both Blender add-on enable methods failed. "
                f"preferences={enable_error}; addon_utils={exc!r}"
            ) from exc

    # Import after enabling so registration side effects have run.
    import cycles
    cineai_log("CYCLES_IMPORT_PATH", getattr(cycles, "__file__", "unknown"))

    scene = bpy.context.scene
    engines = {
        item.identifier
        for item in scene.render.bl_rna.properties["engine"].enum_items
    }
    cineai_log("BLENDER_ENGINES", ",".join(sorted(engines)))
    cineai_log("CYCLES_ADDON_ENABLED", addon_utils.check("cycles"))

    if "CYCLES" not in engines:
        raise RuntimeError(
            "Cycles module loaded but did not register the CYCLES render engine. "
            f"Available engines: {sorted(engines)}"
        )

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 1
    scene.render.resolution_x = 32
    scene.render.resolution_y = 32
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = "/tmp/cineai_cycles_preflight.png"

    # This is the decisive test: actually invoke Cycles on CPU.
    bpy.ops.render.render(write_still=True)
    cineai_log("CYCLES_CPU_READY", True)

except Exception:
    traceback.print_exc()
    raise
"""
    try:
        result = subprocess.run(
            [
                blender,
                "--background",
                "--factory-startup",
                "--python-expr",
                expression,
            ],
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            "Blender Cycles CPU preflight timed out after 180 seconds."
        ) from exc

    output = (result.stdout or "") + "\n" + (result.stderr or "")
    for line in output.splitlines():
        if "CINEAI_" in line:
            print(line, flush=True)

    if result.returncode != 0 or "CINEAI_CYCLES_CPU_READY=True" not in output:
        raise RuntimeError(
            "The configured Blender executable could not initialize and render "
            "with the Cycles CPU engine. "
            f"Executable: {blender}. Runtime output: {output[-12000:]}"
        )


def _run(command: list[str], timeout: int, label: str) -> subprocess.CompletedProcess:
    """Run a media command and expose useful diagnostics in Railway Deploy Logs."""
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired as exc:
        partial = exc.stderr or exc.stdout or ""
        if isinstance(partial, bytes):
            partial = partial.decode("utf-8", errors="replace")
        raise RuntimeError(
            f"{label} exceeded its {timeout}-second time limit. "
            f"Last output: {str(partial)[-5000:]}"
        ) from exc

    stdout = result.stdout or ""
    stderr = result.stderr or ""
    if stdout.strip():
        print(f"[{label}] STDOUT:\n{stdout[-5000:]}", flush=True)
    if stderr.strip():
        print(f"[{label}] STDERR:\n{stderr[-5000:]}", flush=True)

    if result.returncode != 0:
        log = (stdout + "\n" + stderr)[-10000:]
        raise RuntimeError(f"{label} failed (exit {result.returncode}):\n{log}")
    return result




def _run_blender_with_progress(command: list[str], timeout: int, label: str,
                              total_frames: int, progress_callback=None) -> None:
    """Stream Blender frame output and report real frame-based progress."""
    import re
    import time
    started = time.monotonic()
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, bufsize=1, universal_newlines=True)
    last_frame = 0
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.rstrip()
            if line:
                print(f"[{label}] {line}", flush=True)
            match = re.search(r"\bFra:\s*(\d+)", line)
            if match:
                last_frame = max(last_frame, min(total_frames, int(match.group(1))))
                if progress_callback:
                    try:
                        progress_callback(last_frame, total_frames,
                                          f"Blender rendering frame {last_frame}/{total_frames}")
                    except Exception:
                        pass
            if time.monotonic() - started > timeout:
                proc.kill()
                raise TimeoutError(f"{label} exceeded {timeout} seconds.")
        code = proc.wait(timeout=30)
    except Exception:
        if proc.poll() is None:
            proc.kill()
        raise
    if code != 0:
        raise RuntimeError(f"{label} failed with exit code {code}. Review Railway deployment logs.")


def _locate_blender_output(expected: Path, search_root: Path) -> Path | None:
    """Find Blender's MP4 if the installed Blender build appended an extension."""
    if expected.is_file() and expected.stat().st_size >= 1024:
        return expected

    candidates = []
    for candidate in search_root.rglob("*"):
        if not candidate.is_file() or candidate.suffix.lower() != ".mp4":
            continue
        try:
            size = candidate.stat().st_size
            modified = candidate.stat().st_mtime
        except OSError:
            continue
        if size >= 1024:
            candidates.append((candidate.name.startswith(expected.stem), modified, size, candidate))

    if not candidates:
        return None

    candidates.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
    return candidates[0][3]


def _make_silent_wav(path: Path, duration_sec: float, ffmpeg: str) -> Path:
    """Create a silent stereo WAV fallback."""
    dur = max(1.0, float(duration_sec))
    _run(
        [
            ffmpeg, "-y",
            "-f", "lavfi", "-i", f"anullsrc=r=44100:cl=stereo",
            "-t", f"{dur:.2f}",
            "-c:a", "pcm_s16le",
            str(path),
        ],
        60,
        "Silent audio generation",
    )
    return path


def _make_soft_tone_wav(path: Path, duration_sec: float, ffmpeg: str) -> Path:
    """Optional gentle background tone so the MP4 is never completely silent."""
    dur = max(1.0, float(duration_sec))
    _run(
        [
            ffmpeg, "-y",
            "-f", "lavfi",
            "-i", f"sine=frequency=220:sample_rate=44100",
            "-t", f"{dur:.2f}",
            "-af", "volume=0.04",
            "-c:a", "pcm_s16le",
            str(path),
        ],
        60,
        "Background tone generation",
    )
    return path


def render_3d_movie(
    story: dict[str, Any],
    output_path: str | Path,
    scene_seconds: int = 3,
    fps: int = 8,
    width: int = 640,
    height: int = 360,
    threads: int | None = None,
    language: str = "en",
    narration_language: str | None = None,
    narration_speed: int = 150,
    narration_enabled: bool = True,
    progress_callback: ProgressCallback = None,
    burn_captions: bool = True,
) -> Path:
    """Render Blender video, synthesize narration, overlay captions, mux AAC audio."""
    output_path = Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if not SCENE_SCRIPT.is_file():
        raise RuntimeError(f"Blender scene script is missing: {SCENE_SCRIPT}")

    scenes = (story or {}).get("scenes") or []
    if not scenes:
        raise RuntimeError("The screenplay contains no scenes.")
    scenes = scenes[:6]

    lang = narration_language or language or "en"
    all_narration = " ".join(
        str(item.get("narration", "")).strip()
        for item in scenes
        if str(item.get("narration", "")).strip()
    )
    lang = detect_script_language(all_narration, lang)

    bundled_blender = Path("/opt/blender/blender")
    configured_blender = str(bundled_blender) if bundled_blender.is_file() else os.getenv("BLENDER_PATH", BLENDER_PATH)
    blender = _find_executable(configured_blender, "Blender")
    _verify_cycles_runtime(blender)
    ffmpeg = _find_executable(os.getenv("FFMPEG_PATH", "ffmpeg"), "FFmpeg")
    cpu_threads = max(1, min(int(threads or os.getenv("CINEAI_RENDER_THREADS", "2")), 4))
    safe_fps = max(8, min(int(fps), 24))
    safe_seconds = max(2, min(int(scene_seconds), 8))
    safe_width = max(320, min(int(width), 1920))
    safe_height = max(180, min(int(height), 1080))

    def _report(scene_idx: int, stage: str):
        if progress_callback:
            try:
                progress_callback(scene_idx, len(scenes), stage)
            except Exception:
                pass

    with tempfile.TemporaryDirectory(prefix="cineai-blender-") as temp_dir:
        temp = Path(temp_dir)
        story_file = temp / "story.json"
        silent_video = temp / "silent.mp4"

        # Convert screenplay text into structured character actions before Blender starts.
        # The Blender scene script consumes this plan to select character movement,
        # reactions, prop interactions and camera direction.
        try:
            action_plan = plan_story({**story, "scenes": scenes})
            if not isinstance(action_plan, (dict, list)):
                raise TypeError("plan_story() must return a dictionary or list.")
            print(
                f"[CineAI] Action plan generated for {len(scenes)} scenes.",
                flush=True,
            )
        except Exception as exc:
            raise RuntimeError(
                "Could not create the animation action plan. "
                "Check cineai/engines/action_planner.py and its imports. "
                f"Details: {exc}"
            ) from exc

        render_payload = {
            **story,
            "scenes": scenes,
            "action_plan": action_plan,
            "render_settings": {
                "scene_seconds": safe_seconds,
                "fps": safe_fps,
                "width": safe_width,
                "height": safe_height,
                "threads": cpu_threads,
            },
        }
        story_file.write_text(
            json.dumps(render_payload, ensure_ascii=False, default=str),
            encoding="utf-8",
        )

        _report(0, "starting Blender")
        command = [
            blender, "--background", "--factory-startup",
            "--threads", str(cpu_threads),
            "--python", str(SCENE_SCRIPT), "--",
            str(story_file), str(silent_video),
            str(safe_seconds), str(safe_fps),
            str(safe_width), str(safe_height),
        ]
        timeout = max(300, len(scenes) * safe_seconds * safe_fps * 12)
        print(
            "[CineAI] Starting Blender:",
            f"executable={blender}",
            f"scene_script={SCENE_SCRIPT}",
            f"expected_output={silent_video}",
            f"timeout={timeout}s",
            flush=True,
        )
        total_frames = len(scenes) * safe_seconds * safe_fps
        _run_blender_with_progress(command, timeout, "Blender rendering", total_frames, progress_callback)

        rendered_video = _locate_blender_output(silent_video, temp)
        if rendered_video is None:
            found_files = [
                f"{p.relative_to(temp)} ({p.stat().st_size} bytes)"
                for p in temp.rglob("*")
                if p.is_file()
            ]
            raise RuntimeError(
                "Blender exited without producing a usable MP4. "
                f"Expected: {silent_video}. Files found in render folder: "
                f"{found_files or 'none'}. Check the Blender STDERR/STDOUT above "
                "for the underlying render error."
            )

        if rendered_video != silent_video:
            print(
                f"[CineAI] Blender output filename was {rendered_video.name}; "
                f"normalizing to {silent_video.name}.",
                flush=True,
            )
            shutil.copy2(rendered_video, silent_video)

        print(
            f"[CineAI] Blender MP4 verified: {silent_video.stat().st_size} bytes",
            flush=True,
        )
        _report(len(scenes), "Blender render complete")

        # -------- Narration (optional, failure tolerant) --------
        narration_files: list[Path] = []
        _report(len(scenes), "Generating narration and dialogue")
        if narration_enabled:
            for index, item in enumerate(scenes, start=1):
                narration = str(item.get("narration", "")).strip()
                if not narration:
                    continue
                wav = temp / f"narration_{index:02d}.wav"
                try:
                    create_narration(narration, wav, lang, narration_speed)
                    if wav.is_file() and wav.stat().st_size > 512:
                        narration_files.append(wav)
                        _report(index, "narration ready")
                except Exception:
                    # Skip this scene; keep rendering
                    continue

        total_video_duration = float(len(scenes) * safe_seconds)

        if narration_files:
            print(
                f"[CineAI] Narration generated for {len(narration_files)} scene(s) "
                f"using language={lang!r}.",
                flush=True,
            )
            # Concatenate narration clips
            concat_file = temp / "audio_list.txt"
            concat_file.write_text(
                "".join(f"file '{p.as_posix()}'\n" for p in narration_files),
                encoding="utf-8",
            )
            raw_narration = temp / "narration_concat.wav"
            _run(
                [
                    ffmpeg, "-y", "-f", "concat", "-safe", "0",
                    "-i", str(concat_file),
                    "-c:a", "pcm_s16le",
                    str(raw_narration),
                ],
                180,
                "Narration concatenation",
            )
            # Pad to video duration
            audio_track = temp / "audio_final.wav"
            _run(
                [
                    ffmpeg, "-y",
                    "-i", str(raw_narration),
                    "-af", "loudnorm=I=-16:TP=-1.5:LRA=11,apad",
                    "-t", f"{total_video_duration:.2f}",
                    "-c:a", "pcm_s16le",
                    str(audio_track),
                ],
                180,
                "Narration padding",
            )
        else:
            print(
                "[CineAI] No narration audio was generated; using fallback tone.",
                flush=True,
            )
            # Fallback: soft background tone or silence
            audio_track = temp / "audio_final.wav"
            _make_soft_tone_wav(audio_track, total_video_duration, ffmpeg)
            _report(len(scenes), "fallback audio (no narration)")

        # -------- Build FFmpeg caption overlays --------
        inputs: list[str] = ["-i", str(silent_video)]
        caption_pngs: list[Path] = []
        caption_enable: list[str] = []

        if burn_captions:
            try:
                from cineai.engines.text_overlay import make_caption_png
            except Exception:
                make_caption_png = None  # type: ignore

            if make_caption_png is not None:
                for i, item in enumerate(scenes):
                    narration = str(item.get("narration", "")).strip()
                    if not narration:
                        continue
                    cap_path = temp / f"caption_{i:02d}.png"
                    try:
                        make_caption_png(
                            narration, lang, cap_path,
                            safe_width, height=min(150, max(90, safe_height // 3)),
                        )
                        if cap_path.is_file():
                            caption_pngs.append(cap_path)
                            start = i * safe_seconds
                            end = start + safe_seconds
                            caption_enable.append(
                                f"between(t,{start},{end})"
                            )
                            inputs += ["-i", str(cap_path)]
                    except Exception:
                        continue

        # Add audio input last so its index is predictable
        audio_input_index = sum(1 for _ in range(len(caption_pngs))) + 1
        inputs += ["-i", str(audio_track)]

        # Build filter_complex
        filter_parts: list[str] = []
        last_label = "0:v"
        caption_idx = 1

        for i in range(len(caption_pngs)):
            out_label = f"v{i}"
            filter_parts.append(
                f"[{last_label}][{caption_idx}:v]"
                f"overlay=0:H-h-28:enable='{caption_enable[i]}'"
                f"[{out_label}]"
            )
            last_label = out_label
            caption_idx += 1

        cmd = [ffmpeg, "-y", *inputs]
        if filter_parts:
            cmd += ["-filter_complex", ";".join(filter_parts)]
            cmd += ["-map", f"[{last_label}]"]
        else:
            cmd += ["-map", "0:v:0"]

        cmd += [
            "-map", f"{audio_input_index}:a:0",
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "128k",
            "-shortest",
            "-movflags", "+faststart",
            str(output_path),
        ]

        _report(len(scenes), "Muxing audio, captions and final video")
        _run(cmd, 240, "Audio/video muxing")

    if not output_path.is_file() or output_path.stat().st_size < 1500:
        raise RuntimeError("Final MP4 was not created.")

    # Verify an audio stream exists
    ffprobe = shutil.which(os.getenv("FFPROBE_PATH", "ffprobe"))
    if ffprobe:
        probe = subprocess.run(
            [
                ffprobe, "-v", "error",
                "-select_streams", "a:0",
                "-show_entries", "stream=codec_name",
                "-of", "default=nw=1",
                str(output_path),
            ],
            capture_output=True, text=True, timeout=20, check=False,
        )
        if probe.returncode != 0 or not (probe.stdout or "").strip():
            raise RuntimeError("Final MP4 has no audio stream; mux verification failed.")

    return output_path
