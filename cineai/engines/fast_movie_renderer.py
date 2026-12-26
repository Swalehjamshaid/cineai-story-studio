"""CPU-friendly long-form renderer: illustrated scenes + FFmpeg camera motion.
This is intentionally not advertised as full character animation or AI video.
"""
from __future__ import annotations
import os, shutil, subprocess, tempfile, time
from pathlib import Path
from typing import Callable
from cineai.engines.illustration import create_scene_art
from cineai.engines.audio import create_narration, detect_script_language
from cineai.duration import validate_video_duration

Progress = Callable[[int, int, str], None] | None

def _run(cmd: list[str], timeout: int = 1800) -> None:
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=timeout)
    except subprocess.CalledProcessError as exc:
        detail=(exc.stderr or exc.stdout or "FFmpeg failed")[-4000:]
        raise RuntimeError(detail) from exc
    except FileNotFoundError as exc:
        raise RuntimeError("FFmpeg is not installed in this Railway service.") from exc

def render_fast_movie(story: dict, output_path: str | Path, duration_seconds: int = 600,
                      style: str = "Cinematic storybook", language: str = "en",
                      width: int = 640, height: int = 360, fps: int = 12,
                      progress_callback: Progress = None) -> Path:
    ffmpeg=shutil.which(os.getenv("FFMPEG_PATH","ffmpeg"))
    if not ffmpeg: raise RuntimeError("FFmpeg executable was not found.")
    scenes=story.get("scenes") or []
    if not scenes: raise ValueError("The screenplay contains no scenes.")
    duration_seconds=validate_video_duration(duration_seconds)
    width=max(320,min(int(width),1280)); height=max(180,min(int(height),720))
    fps=max(6,min(int(fps),24))
    output=Path(output_path).resolve(); output.parent.mkdir(parents=True,exist_ok=True)
    # Distribute exact target duration across authored scenes.
    base, remainder=divmod(duration_seconds,len(scenes))
    scene_durations=[base+(1 if i<remainder else 0) for i in range(len(scenes))]
    started=time.monotonic()
    total_frames = duration_seconds * fps
    print(f"[CineAI FAST] start duration={duration_seconds}s scenes={len(scenes)} "
          f"resolution={width}x{height} fps={fps} frames={total_frames}", flush=True)
    with tempfile.TemporaryDirectory(prefix="cineai-fast-") as td:
        tmp=Path(td); clips=[]
        for i,(scene,secs) in enumerate(zip(scenes,scene_durations)):
            image=tmp/f"scene_{i:03d}.png"; clip=tmp/f"clip_{i:03d}.mp4"
            create_scene_art(scene,style,i).convert("RGB").save(image,optimize=True)
            # One FFmpeg invocation per scene; zoompan adds gentle camera movement.
            frames=secs*fps
            zoom=("1+0.035*on/" + str(max(1,frames-1)))
            vf=(f"scale={width}:{height}:force_original_aspect_ratio=increase,"
                f"crop={width}:{height},zoompan=z='{zoom}':d=1:s={width}x{height}:fps={fps},"
                "format=yuv420p")
            _run([ffmpeg,"-hide_banner","-loglevel","error","-y","-loop","1","-i",str(image),
                  "-vf",vf,"-frames:v",str(frames),"-an","-c:v","libx264","-preset","ultrafast",
                  "-tune","stillimage","-crf","25","-threads",str(max(1,min(os.cpu_count() or 2,4))),
                  "-pix_fmt","yuv420p",str(clip)],timeout=max(120,secs*30))
            clips.append(clip)
            if progress_callback:
                progress_callback(i+1,len(scenes),f"Fast scene render {i+1}/{len(scenes)}")
        concat=tmp/"concat.txt"
        concat.write_text("".join(f"file '{c.as_posix()}'\n" for c in clips),encoding="utf-8")
        silent=tmp/"silent.mp4"
        _run([ffmpeg,"-hide_banner","-loglevel","error","-y","-f","concat","-safe","0",
              "-i",str(concat),"-c","copy","-movflags","+faststart",str(silent)],timeout=300)
        narration=" ".join(str(s.get("narration","")).strip() for s in scenes if s.get("narration"))
        voice=tmp/"voice.wav"
        if narration and create_narration(narration,voice,detect_script_language(narration,language)):
            _run([ffmpeg,"-hide_banner","-loglevel","error","-y","-i",str(silent),"-i",str(voice),
                  "-map","0:v:0","-map","1:a:0","-c:v","copy","-c:a","aac","-b:a","96k",
                  "-af","apad","-t",str(duration_seconds),"-movflags","+faststart",str(output)],timeout=300)
        else:
            shutil.copyfile(silent,output)
    if not output.exists() or output.stat().st_size<1024: raise RuntimeError("Fast renderer produced no valid MP4.")
    elapsed = max(0.001, time.monotonic() - started)
    print(f"[CINEAI FAST] complete bytes={output.stat().st_size} elapsed={elapsed:.2f}s "
          f"realtime_factor={duration_seconds/elapsed:.3f}x", flush=True)
    return output
