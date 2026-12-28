from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_renderer_prefers_bundled_blender_and_does_not_default_to_usr_bin():
    source = (ROOT / "cineai/engines/blender_renderer.py").read_text()
    assert 'Path("/opt/blender/blender")' in source
    assert 'os.getenv("BLENDER_PATH", "/usr/bin/blender")' not in source
    assert "_verify_cycles_runtime(blender)" in source


def test_dockerfile_uses_valid_single_backslash_continuations():
    lines = (ROOT / "Dockerfile").read_text().splitlines()
    assert all(len(line) - len(line.rstrip("\\")) <= 1 for line in lines)


def test_dockerfile_pins_and_checks_blender_cycles():
    docker = (ROOT / "Dockerfile").read_text()
    assert "ARG BLENDER_VERSION=5.2.5" in docker
    assert "CINEAI_CYCLES_AVAILABLE" in docker
    assert "Unexpected Blender version" in docker
    assert "/opt/blender/blender --background" in docker


def test_acceptance_render_script_exists():
    assert (ROOT / "scripts/acceptance_render.py").is_file()
