"""Reliable Cycles CPU initialization shared by CineAI's Blender entry points."""
from __future__ import annotations

import importlib
import os
import traceback
from pathlib import Path


def _engine_ids(scene):
    try:
        return {
            item.identifier
            for item in scene.render.bl_rna.properties["engine"].enum_items
        }
    except Exception:
        return set()


def ensure_cycles_cpu(scene=None, *, render_test=False, test_output=None):
    """Enable/register Cycles and optionally prove it with a real CPU render."""
    import bpy
    import addon_utils

    scene = scene or bpy.context.scene
    build_cycles = bool(getattr(bpy.app.build_options, "cycles", False))
    print(f"CINEAI_CYCLES_AVAILABLE={build_cycles}", flush=True)
    print(f"CINEAI_BLENDER_VERSION={bpy.app.version_string}", flush=True)
    print(f"CINEAI_BLENDER_BINARY={bpy.app.binary_path}", flush=True)
    expected_version = os.getenv("CINEAI_EXPECTED_BLENDER_VERSION", "").strip()
    if expected_version and not bpy.app.version_string.startswith(expected_version):
        raise RuntimeError(
            f"Unexpected Blender version: expected {expected_version}, "
            f"got {bpy.app.version_string}"
        )
    if not build_cycles:
        raise RuntimeError("This Blender binary was built without Cycles support.")

    # Blender 4.2+ stores bundled extensions under addons_core. Refresh paths
    # before discovery, then enable the official Cycles add-on.
    try:
        bpy.utils.refresh_script_paths()
    except Exception:
        pass

    modules = addon_utils.modules(refresh=True)
    cycles_module = next((m for m in modules if m.__name__ == "cycles"), None)
    print(
        "CINEAI_CYCLES_MODULE_PATH="
        + str(getattr(cycles_module, "__file__", "not-found")),
        flush=True,
    )
    if cycles_module is None:
        raise RuntimeError(
            "Cycles is compiled into Blender, but addon_utils cannot discover "
            "the bundled cycles add-on. Check the Blender archive and script paths."
        )

    enable_error = None
    try:
        addon_utils.enable("cycles", default_set=True, persistent=True)
    except Exception as exc:
        enable_error = exc
        print(f"CINEAI_CYCLES_ENABLE_ERROR={exc!r}", flush=True)

    try:
        cycles = importlib.import_module("cycles")
    except Exception as exc:
        raise RuntimeError(f"Could not import the Cycles add-on: {exc!r}") from exc

    # Some packaged builds expose the module but leave registration incomplete.
    # Only call register() if the engine is still absent, avoiding double-register.
    engines = _engine_ids(scene)
    if "CYCLES" not in engines:
        register = getattr(cycles, "register", None)
        if callable(register):
            try:
                register()
            except Exception as exc:
                print(f"CINEAI_CYCLES_REGISTER_ERROR={exc!r}", flush=True)

    engines = _engine_ids(scene)
    print(f"CINEAI_BLENDER_ENGINES={','.join(sorted(engines))}", flush=True)
    try:
        enabled_state = addon_utils.check("cycles")
    except Exception as exc:
        enabled_state = ("check-error", repr(exc))
    print(f"CINEAI_CYCLES_ADDON_STATE={enabled_state}", flush=True)

    # Setting the engine is the definitive API test; do not rely on an
    # enum snapshot taken before add-on registration.
    try:
        scene.render.engine = "CYCLES"
    except Exception as exc:
        detail = f"; addon_enable_error={enable_error!r}" if enable_error else ""
        raise RuntimeError(
            "Cycles add-on was found but Blender rejected render.engine='CYCLES'. "
            f"Registered engines={sorted(engines)}; assignment_error={exc!r}{detail}"
        ) from exc

    if scene.render.engine != "CYCLES":
        raise RuntimeError(
            f"Blender did not retain Cycles as the render engine: "
            f"{scene.render.engine!r}; engines={sorted(_engine_ids(scene))}"
        )
    if not hasattr(scene, "cycles"):
        raise RuntimeError("Cycles render engine selected but scene.cycles is unavailable.")

    scene.cycles.device = "CPU"
    print("CINEAI_CYCLES_ENGINE_SELECTED=CYCLES", flush=True)
    print("CINEAI_CYCLES_DEVICE=CPU", flush=True)

    if render_test:
        target = Path(test_output or "/tmp/cineai_cycles_acceptance.png")
        target.parent.mkdir(parents=True, exist_ok=True)
        scene.render.resolution_x = 32
        scene.render.resolution_y = 32
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.render.filepath = str(target)
        scene.cycles.samples = 1
        scene.render.threads_mode = "FIXED"
        scene.render.threads = 1
        bpy.ops.render.render(write_still=True)
        if not target.is_file() or target.stat().st_size <= 0:
            raise RuntimeError(f"Cycles CPU render did not create {target}")
        print(f"CINEAI_CYCLES_CPU_READY=True", flush=True)
        print(f"CINEAI_CYCLES_TEST_OUTPUT={target}", flush=True)
    return scene
