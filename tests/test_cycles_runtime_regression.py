from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_all_blender_entry_points_use_shared_cycles_runtime():
    scene = (ROOT / "cineai/engines/blender_scene.py").read_text()
    helper = (ROOT / "cineai/engines/cycles_runtime.py").read_text()
    preflight = (ROOT / "scripts/blender_cycles_preflight.py").read_text()
    renderer = (ROOT / "cineai/engines/blender_renderer.py").read_text()
    assert "ensure_cycles_cpu" in scene
    assert "ensure_cycles_cpu" in helper
    assert "ensure_cycles_cpu" in preflight
    assert "blender_cycles_preflight.py" in renderer


def test_shared_runtime_uses_engine_assignment_and_real_cpu_render():
    helper = (ROOT / "cineai/engines/cycles_runtime.py").read_text()
    assert 'scene.render.engine = "CYCLES"' in helper
    assert 'scene.cycles.device = "CPU"' in helper
    assert "bpy.ops.render.render(write_still=True)" in helper
    assert "CINEAI_CYCLES_CPU_READY=True" in helper


def test_no_early_enum_snapshot_gate_remains():
    for path in (
        ROOT / "cineai/engines/blender_renderer.py",
        ROOT / "cineai/engines/blender_scene.py",
        ROOT / "scripts/check_professional_runtime.py",
        ROOT / "Dockerfile",
    ):
        source = path.read_text()
        assert 'if "CYCLES" not in engines' not in source
        assert "assert 'CYCLES' in engines" not in source


def test_docker_runs_shared_preflight_as_runtime_user():
    docker = (ROOT / "Dockerfile").read_text()
    assert "USER cineai" in docker
    assert "/app/scripts/blender_cycles_preflight.py" in docker
    assert "CINEAI_EXPECTED_BLENDER_VERSION=5.2.5" in docker
