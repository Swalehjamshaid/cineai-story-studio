from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_blender_gpu_worker_files_and_secure_api_exist():
    worker = (ROOT / "blender-gpu-worker/main.py").read_text()
    docker = (ROOT / "blender-gpu-worker/Dockerfile").read_text()
    assert "compare_digest" in worker
    assert '"/health"' in worker
    assert '"/v1/jobs/{job_id}/video"' in worker
    assert "nvidia-smi" in worker
    assert "--gpus all" in (ROOT / "blender-gpu-worker/README.md").read_text()
    assert "nvidia/cuda" in docker
    assert "COPY cineai" in docker


def test_gpu_render_keeps_cycles_and_same_scene_builder():
    scene = (ROOT / "cineai/engines/blender_scene.py").read_text()
    worker = (ROOT / "blender-gpu-worker/main.py").read_text()
    assert 'scene.render.engine = "CYCLES"' in scene
    assert 'scene.cycles.device = "GPU"' in scene
    assert "render_3d_movie(" in worker
    assert "CINEAI_CYCLES_SAMPLES" in worker


def test_mp4_persistence_and_history_download_are_wired():
    app = (ROOT / "app.py").read_text()
    db = (ROOT / "cineai/database.py").read_text()
    assert 'CINEAI_EXPORT_DIR", "/data/exports"' in app
    assert "list_completed_jobs" in app
    assert "Download MP4" in app
    assert "output_path" in db
    assert "ORDER BY created_at DESC" in db


def test_same_scene_benchmark_and_gpu_preflight_exist():
    benchmark = (ROOT / "scripts/benchmark_blender_cpu_gpu.py").read_text()
    preflight = (ROOT / "scripts/blender_gpu_preflight.py").read_text()
    fixture = ROOT / "tests/fixtures/blender_gpu_benchmark_story.json"
    assert fixture.is_file()
    assert '"CPU"' in benchmark
    assert "SSIM" in benchmark or "ssim" in benchmark
    assert "CINEAI_CYCLES_GPU_READY=True" in preflight
