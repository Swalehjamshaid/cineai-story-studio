"""
Small, reusable Blender keyframe animation helpers for CineAI.

These are procedural blocking animations, not motion-capture-quality performances.
They animate Blender objects / Empty roots and can be used by blender_scene.py.
"""

from __future__ import annotations

import math
from typing import Any


def _key(obj: Any, data_path: str, frame: int) -> None:
    obj.keyframe_insert(data_path=data_path, frame=frame)


def _set_interpolation(obj: Any, interpolation: str = "BEZIER") -> None:
    animation = getattr(obj, "animation_data", None)
    action = getattr(animation, "action", None) if animation else None
    if not action:
        return
    try:
        curves = action.fcurves
    except Exception:
        return
    for curve in curves:
        for point in curve.keyframe_points:
            point.interpolation = interpolation
            if interpolation == "BEZIER":
                point.handle_left_type = "AUTO_CLAMPED"
                point.handle_right_type = "AUTO_CLAMPED"


def animate_walk(root: Any, start: int, end: int, distance: float = 1.0,
                 cycles: int = 2, bounce: float = 0.045) -> None:
    """Move a character root forward with a simple vertical bounce."""
    start, end = int(start), max(int(start) + 1, int(end))
    base = root.location.copy()
    cycles = max(1, int(cycles))
    steps = cycles * 2
    for step in range(steps + 1):
        t = step / steps
        frame = round(start + (end - start) * t)
        root.location.x = base.x + distance * t
        root.location.z = base.z + (bounce if step % 2 else 0.0)
        _key(root, "location", frame)
    root.location = base
    _set_interpolation(root)


def animate_run(root: Any, start: int, end: int, distance: float = 2.0) -> None:
    """Faster root movement with a slightly larger bounce."""
    animate_walk(root, start, end, distance=distance, cycles=4, bounce=0.075)


def animate_jump(root: Any, start: int, end: int, height: float = 0.8) -> None:
    """Animate a simple jump and return to the original height."""
    start, end = int(start), max(int(start) + 2, int(end))
    base_z = root.location.z
    mid = (start + end) // 2
    root.location.z = base_z
    _key(root, "location", start)
    root.location.z = base_z + max(0.1, float(height))
    _key(root, "location", mid)
    root.location.z = base_z
    _key(root, "location", end)
    _set_interpolation(root)


def animate_talk(root: Any, start: int, end: int, amount: float = 0.08) -> None:
    """Subtle body/ head-root nod for dialogue blocking."""
    start, end = int(start), max(int(start) + 2, int(end))
    base = root.rotation_euler.copy()
    mid1 = start + (end - start) // 3
    mid2 = start + 2 * (end - start) // 3
    for frame, tilt in ((start, 0.0), (mid1, amount), (mid2, -amount * 0.45), (end, 0.0)):
        root.rotation_euler.y = base.y + tilt
        _key(root, "rotation_euler", frame)
    root.rotation_euler = base
    _set_interpolation(root)


def animate_lift(character_root: Any, prop: Any, start: int, end: int,
                 lift_height: float = 1.0) -> None:
    """Animate a prop rising near a character; prop should be a separate object."""
    start, end = int(start), max(int(start) + 2, int(end))
    base = prop.location.copy()
    mid = start + (end - start) // 2
    prop.location = base
    _key(prop, "location", start)
    prop.location.z = base.z + max(0.1, float(lift_height))
    _key(prop, "location", mid)
    prop.location.z = base.z + max(0.1, float(lift_height))
    _key(prop, "location", end)
    _set_interpolation(prop)


def animate_react(root: Any, start: int, end: int, amount: float = 0.12) -> None:
    """A quick surprised reaction using a small body tilt and bounce."""
    start, end = int(start), max(int(start) + 2, int(end))
    base_loc = root.location.copy()
    base_rot = root.rotation_euler.copy()
    mid = (start + end) // 2
    for frame, zoff, tilt in (
        (start, 0.0, 0.0),
        (mid, 0.12, -amount),
        (end, 0.0, 0.0),
    ):
        root.location.z = base_loc.z + zoff
        root.rotation_euler.y = base_rot.y + tilt
        _key(root, "location", frame)
        _key(root, "rotation_euler", frame)
    root.location = base_loc
    root.rotation_euler = base_rot
    _set_interpolation(root)


def apply_action(root: Any, action: str, start: int, end: int,
                 target: Any = None, distance: float = 1.0) -> bool:
    """Dispatch a planned action to the available procedural animation."""
    action = str(action or "idle").lower().strip()
    if action == "walk":
        animate_walk(root, start, end, distance=distance)
    elif action == "run":
        animate_run(root, start, end, distance=max(1.5, distance))
    elif action == "jump":
        animate_jump(root, start, end)
    elif action == "talk":
        animate_talk(root, start, end)
    elif action == "react":
        animate_react(root, start, end)
    elif action == "lift" and target is not None:
        animate_lift(root, target, start, end)
    else:
        return False
    return True
