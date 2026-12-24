#!/usr/bin/env python3
"""Render the exact same short CineAI scene on Cycles CPU and NVIDIA GPU.

Run inside the Blender GPU worker image with a story JSON file. The script
keeps resolution, FPS, samples, scene duration and screenplay identical.
It reports elapsed time and FFmpeg SSIM (visual similarity) for comparison.
"""
from __future__ import annotations
import argparse, json, os, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from cineai.engines.blender_renderer import render_3d_movie


def run_one(story, output, device, args):
    os.environ["CINEAI_CYCLES_DEVICE"] = device
    os.environ["CINEAI_CYCLES_SAMPLES"] = str(args.samples)
    os.environ["CINEAI_SKIP_RENDER_PREFLIGHT"] = "1"
    started = time.perf_counter()
    render_3d_movie(story, output, scene_seconds=args.scene_seconds, fps=args.fps,
                    width=args.width, height=args.height, threads=args.threads,
                    language=args.language, narration_enabled=False, burn_captions=False)
    return time.perf_counter() - started


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("story_json", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("/workspace/benchmark"))
    parser.add_argument("--scene-seconds", type=int, default=3)
    parser.add_argument("--fps", type=int, default=12)
    parser.add_argument("--width", type=int, default=640)
    parser.add_argument("--height", type=int, default=360)
    parser.add_argument("--samples", type=int, default=4)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--language", default="en")
    args = parser.parse_args()
    story = json.loads(args.story_json.read_text(encoding="utf-8"))
    if len(story.get("scenes") or []) != 1:
        raise SystemExit("Benchmark input must contain exactly one scene for an apples-to-apples comparison.")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    cpu = args.output_dir / "same_scene_cpu.mp4"
    gpu = args.output_dir / "same_scene_gpu.mp4"
    cpu_seconds = run_one(story, cpu, "CPU", args)
    gpu_seconds = run_one(story, gpu, os.getenv("CINEAI_BLENDER_GPU_BACKEND", "OPTIX"), args)
    ffmpeg = os.getenv("FFMPEG_PATH", "ffmpeg")
    compare = subprocess.run([ffmpeg, "-hide_banner", "-i", str(cpu), "-i", str(gpu),
        "-lavfi", "[0:v][1:v]ssim", "-f", "null", "-"], capture_output=True, text=True)
    report = {
        "scene": story.get("title", "same scene"), "settings": vars(args) | {"story_json": str(args.story_json), "output_dir": str(args.output_dir)},
        "cpu_seconds": round(cpu_seconds, 3), "gpu_seconds": round(gpu_seconds, 3),
        "speedup": round(cpu_seconds / gpu_seconds, 3) if gpu_seconds else None,
        "cpu_mp4_bytes": cpu.stat().st_size, "gpu_mp4_bytes": gpu.stat().st_size,
        "ssim_log": (compare.stderr + compare.stdout)[-4000:],
        "note": "Both renders use the same scene, resolution, FPS, Cycles samples and animation. Inspect both clips visually as well as reviewing SSIM."
    }
    report_path = args.output_dir / "cpu_gpu_benchmark.json"
    report_path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(json.dumps(report, indent=2, default=str))
    if compare.returncode != 0:
        raise SystemExit("FFmpeg SSIM comparison failed; see report.")

if __name__ == "__main__":
    main()
