from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def test_docker_uses_official_blender_archive_not_distro_package():
    docker = (ROOT / "Dockerfile").read_text()
    assert "download.blender.org/release/Blender5.2" in docker
    assert "blender-${BLENDER_VERSION}-linux-x64.tar.xz" in docker
    assert "apt-get install" in docker
    assert "blender ffmpeg" not in docker

def test_docker_checks_cycles_during_build():
    docker = (ROOT / "Dockerfile").read_text()
    assert "CINEAI_CYCLES_AVAILABLE" in docker
    assert "CYCLES" in docker

def test_professional_scene_uses_cycles_cpu():
    scene = (ROOT / "cineai/engines/blender_scene.py").read_text()
    assert 'scene.render.engine = "CYCLES"' in scene
    assert 'scene.cycles.device = "CPU"' in scene

def test_full_hd_24fps_choices_exist():
    app = (ROOT / "app.py").read_text()
    assert "1920 × 1080 (Full HD)" in app
    assert "[6, 8, 12, 15, 24]" in app

def test_acceptance_docs_exist():
    assert (ROOT / "docs/PROFESSIONAL_3D_RAILWAY_ARCHITECTURE.md").is_file()
    assert (ROOT / "scripts/check_professional_runtime.py").is_file()
