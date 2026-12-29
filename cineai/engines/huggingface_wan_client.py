"""Railway client for CineAI's Hugging Face Wan 2.1 + Piper worker."""
from __future__ import annotations

import math
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Callable


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (str, int, float)):
        return str(value).strip()
    return ""


def _scene_prompt(story: dict, scene: dict, index: int, total: int) -> str:
    characters = story.get("characters") or []
    cast = "; ".join(
        f"{c.get('name', 'Character')}: {c.get('description', '')}"
        for c in characters if isinstance(c, dict)
    )
    parts = [
        "Create a cinematic animated film shot. Maintain consistent character designs across scenes.",
        f"Film: {_text(story.get('title'))}",
        f"Scene {index + 1} of {total}: {_text(scene.get('title'))}",
        _text(scene.get("visual_prompt") or scene.get("visual")),
        f"Action: {_text(scene.get('action'))}",
        f"Camera: {_text(scene.get('camera'))}",
        f"Characters: {cast}",
        "High-quality cinematic composition, coherent motion, detailed environment, expressive lighting.",
    ]
    return "\n".join(p for p in parts if p and not p.endswith(": "))[:3500]


def _run_ffmpeg(args: list[str]) -> None:
    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise RuntimeError(f"FFmpeg is unavailable: {exc}") from exc
    result = subprocess.run([ffmpeg, "-y", *args], capture_output=True, text=True, timeout=900)
    if result.returncode:
        raise RuntimeError("FFmpeg assembly failed: " + (result.stderr or "")[-1800:])


def render_huggingface_wan(
    story: dict,
    output_path: str | Path,
    target_seconds: int,
    language: str = "en",
    progress_callback: Callable[[int, str], None] | None = None,
) -> Path:
    """Generate scene clips on HF, then assemble video and narration on Railway."""
    space_id = os.getenv("HF_SPACE_ID", "Jimygenious/cineai-wan21-gpu-worker").strip()
    token = os.getenv("HF_TOKEN", "").strip() or None
    if not space_id:
        raise RuntimeError("Set HF_SPACE_ID in the Railway CineAI application service.")
    try:
        from gradio_client import Client
    except Exception as exc:
        raise RuntimeError("gradio-client is missing. Redeploy after updating requirements.txt.") from exc

    scenes = story.get("scenes") if isinstance(story, dict) else None
    scenes = [s for s in scenes if isinstance(s, dict)] if isinstance(scenes, list) else []
    if not scenes:
        scenes = [{"title": story.get("title", "CineAI scene"), "visual_prompt": story.get("logline", "A cinematic story scene"), "narration": story.get("logline", "")}]

    # HF worker currently produces 33 frames at 15 FPS (~2.2 seconds) per call.
    # Keep the number of calls bounded to the requested 3–10 second short-film limit.
    clip_count = max(2, min(5, math.ceil(int(target_seconds) / 2.2)))
    chosen = [scenes[min(len(scenes) - 1, round(i * (len(scenes) - 1) / max(1, clip_count - 1)))] for i in range(clip_count)]
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="cineai_hf_") as temp_dir:
        work = Path(temp_dir)
        client = Client(space_id, hf_token=token, verbose=False)
        video_files: list[Path] = []
        audio_files: list[Path] = []
        for index, scene in enumerate(chosen):
            prompt = _scene_prompt(story, scene, index, clip_count)
            narration = _text(scene.get("narration"))
            seed_base = int(os.getenv("CINEAI_HF_SEED", "42"))
            seed = seed_base + index
            if progress_callback:
                progress_callback(int(index * 80 / clip_count), f"Hugging Face Wan 2.1: generating scene {index + 1}/{clip_count}")
            try:
                result = client.predict(
                    prompt,
                    "blurry, flickering, distorted anatomy, low quality, watermark, text",
                    narration,
                    seed,
                    480,
                    352,
                    33,
                    10,
                    api_name="/generate_video_and_voice",
                )
            except Exception as exc:
                raise RuntimeError(f"Hugging Face scene {index + 1}/{clip_count} failed: {exc}") from exc
            if not isinstance(result, (tuple, list)) or len(result) < 2:
                raise RuntimeError(f"Hugging Face returned an unexpected result for scene {index + 1}: {result!r}")
            video_value, audio_value = result[0], result[1]
            video_source = video_value.get("path") if isinstance(video_value, dict) else video_value
            audio_source = audio_value.get("path") if isinstance(audio_value, dict) else audio_value
            if not video_source or not Path(str(video_source)).is_file():
                raise RuntimeError(f"Hugging Face did not return a downloadable MP4 for scene {index + 1}.")
            video_copy = work / f"scene_{index:02d}.mp4"
            shutil.copyfile(str(video_source), video_copy)
            video_files.append(video_copy)
            if audio_source and Path(str(audio_source)).is_file():
                audio_copy = work / f"voice_{index:02d}.wav"
                shutil.copyfile(str(audio_source), audio_copy)
                audio_files.append(audio_copy)

        concat_file = work / "videos.txt"
        concat_file.write_text("".join(f"file '{p.as_posix()}'\n" for p in video_files), encoding="utf-8")
        joined_video = work / "joined.mp4"
        _run_ffmpeg(["-f", "concat", "-safe", "0", "-i", str(concat_file), "-an", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(joined_video)])

        if audio_files:
            audio_list = work / "audio.txt"
            audio_list.write_text("".join(f"file '{p.as_posix()}'\n" for p in audio_files), encoding="utf-8")
            joined_audio = work / "joined.wav"
            _run_ffmpeg(["-f", "concat", "-safe", "0", "-i", str(audio_list), "-c:a", "pcm_s16le", str(joined_audio)])
            _run_ffmpeg(["-i", str(joined_video), "-i", str(joined_audio), "-t", str(int(target_seconds)), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(destination)])
        else:
            _run_ffmpeg(["-i", str(joined_video), "-t", str(int(target_seconds)), "-an", "-c:v", "copy", "-movflags", "+faststart", str(destination)])

    if not destination.is_file() or destination.stat().st_size < 1024:
        raise RuntimeError("Railway did not produce a valid assembled MP4.")
    if progress_callback:
        progress_callback(100, "Railway assembled the scenes and narration into the final MP4.")
    return destination
