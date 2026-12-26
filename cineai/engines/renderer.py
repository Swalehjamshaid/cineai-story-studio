from __future__ import annotations
import subprocess, tempfile
from pathlib import Path
from cineai.config import settings
from cineai.duration import validate_video_duration
from cineai.engines.illustration import create_scene_art
from cineai.engines.audio import create_narration

def _run(command: list[str], timeout: int = 600) -> None:
    try:
        subprocess.run(command, check=True, capture_output=True, text=True, timeout=timeout)
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "FFmpeg failed")[-2500:]
        raise RuntimeError(detail) from exc
    except FileNotFoundError as exc:
        raise RuntimeError("FFmpeg is missing from the application container.") from exc

def render_movie(story: dict, output_path: Path, scene_seconds: int, style: str, language: str = "en") -> Path:
    if not shutil_which("ffmpeg"):
        raise RuntimeError("FFmpeg is not installed. Check the Docker image.")
    scenes = story.get("scenes", [])
    validate_video_duration(scene_seconds * max(1, len(scenes)))
    if not 1 <= len(scenes) <= settings.max_scenes:
        raise ValueError(f"Movie must contain 1 to {settings.max_scenes} scenes.")
    if not 3 <= scene_seconds <= 8:
        raise ValueError("Scene duration must be between 3 and 8 seconds.")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="cineai-render-") as temp:
        tempdir = Path(temp)
        clips = []
        for index, scene in enumerate(scenes):
            image_path = tempdir / f"scene_{index:02d}.png"
            clip_path = tempdir / f"clip_{index:02d}.mp4"
            create_scene_art(scene, style, index).save(image_path, optimize=True)
            # Gentle camera push-in; all clips use identical encoding for safe concat.
            vf = f"scale={settings.render_width}:{settings.render_height},zoompan=z='min(zoom+0.0006,1.045)':d=1:s={settings.render_width}x{settings.render_height}:fps={settings.render_fps},format=yuv420p"
            _run(["ffmpeg","-hide_banner","-loglevel","error","-y","-loop","1","-i",str(image_path),
                  "-vf",vf,"-t",str(scene_seconds),"-r",str(settings.render_fps),
                  "-c:v","libx264","-preset","ultrafast","-crf","25","-pix_fmt","yuv420p","-an",str(clip_path)],
                 timeout=max(180,scene_seconds*60))
            clips.append(clip_path)
        concat_file = tempdir / "concat.txt"
        concat_file.write_text("".join(f"file '{p.as_posix()}'\n" for p in clips), encoding="utf-8")
        silent = tempdir / "silent.mp4"
        _run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","concat","-safe","0","-i",str(concat_file),
              "-c","copy","-movflags","+faststart",str(silent)], timeout=180)
        narration_text = " ".join(s.get("narration","").strip() for s in scenes if s.get("narration","").strip())
        voice = tempdir / "narration.wav"
        if narration_text and create_narration(narration_text, voice, language):
            total_duration = scene_seconds * len(scenes)
            _run(["ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(silent),"-i",str(voice),
                  "-map","0:v:0","-map","1:a:0","-c:v","copy","-c:a","aac","-b:a","128k",
                  "-af","apad","-t",str(total_duration),"-movflags","+faststart",str(output_path)], timeout=180)
        else:
            output_path.write_bytes(silent.read_bytes())
    return output_path

def shutil_which(name: str) -> str | None:
    import shutil
    return shutil.which(name)
