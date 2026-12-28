# ============================================================
# FILE: cineai/engines/blender_scene.py
# PROJECT: CineAI Story Studio
# PURPOSE: Character-aware, scene-based Blender movie renderer
#
# CLI:
# blender -b --python blender_scene.py -- story.json output.mp4 scene_seconds fps width height
#
# Integrates:
#   cineai/engines/character_manager.py
#   cineai/engines/action_planner.py
#   cineai/engines/animation_library.py
#
# IMPORTANT:
# This is a procedural CPU-friendly renderer. It improves staging,
# character consistency, action execution, camera shots and scene
# visibility, but it does not replace professionally rigged 3D assets.
# ============================================================

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path
from typing import Any

import bpy
from mathutils import Vector


def enable_cycles_device():
    """Enable Cycles on CPU or a verified NVIDIA GPU (OptiX/CUDA)."""
    device = os.getenv("CINEAI_CYCLES_DEVICE", "CPU").strip().upper()
    if device == "CPU":
        scene = ensure_cycles_cpu(bpy.context.scene)
        scene.cycles.device = "CPU"
        print("CINEAI_CYCLES_DEVICE=CPU", flush=True)
        return scene

    import addon_utils
    scene = bpy.context.scene
    if not bool(getattr(bpy.app.build_options, "cycles", False)):
        raise RuntimeError("This Blender build does not include Cycles support.")
    bpy.utils.refresh_script_paths()
    addon_utils.enable("cycles", default_set=True, persistent=True)
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    requested = device if device in {"OPTIX", "CUDA"} else "OPTIX"
    try:
        prefs.compute_device_type = requested
        prefs.get_devices()
    except Exception as exc:
        raise RuntimeError(f"Could not initialize Cycles {requested}: {exc}") from exc
    devices = list(getattr(prefs, "devices", []) or [])
    gpu_devices = [d for d in devices if getattr(d, "type", "") in {"OPTIX", "CUDA"}]
    if not gpu_devices:
        raise RuntimeError(
            f"No NVIDIA {requested} device detected by Blender. Check NVIDIA driver, "
            "container GPU passthrough and Blender GPU support."
        )
    for item in devices:
        item.use = item in gpu_devices
    scene.cycles.device = "GPU"
    print(f"CINEAI_CYCLES_DEVICE=GPU:{requested}", flush=True)
    print("CINEAI_GPU_DEVICES=" + ",".join(getattr(d, "name", "GPU") for d in gpu_devices), flush=True)
    return scene

# Make the project package importable when Blender is launched from Railway.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from cineai.engines.cycles_runtime import ensure_cycles_cpu
from cineai.engines.video_output import configure_video_output

try:
    from cineai.engines.character_manager import (
        list_character_specs,
        get_character_spec,
        find_character_mentions,
    )
    from cineai.engines.action_planner import plan_story
    from cineai.engines.animation_library import apply_action
    CINEAI_MODULES_AVAILABLE = True
except Exception as exc:
    print(f"CINEAI_MODULE_IMPORT_WARNING: {exc}", flush=True)
    CINEAI_MODULES_AVAILABLE = False


def cli_args():
    if "--" not in sys.argv:
        raise RuntimeError("Expected arguments after Blender -- separator")
    return sys.argv[sys.argv.index("--") + 1:]


def clamp(value, low, high):
    return max(low, min(high, value))


def material(name, color, roughness=0.7, emission=0.0, metallic=0.0):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*color, 1)
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
        if emission:
            socket = bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission")
            if socket:
                socket.default_value = (*color, 1)
            strength = bsdf.inputs.get("Emission Strength")
            if strength:
                strength.default_value = emission
    return mat


def sphere(name, loc, scale, mat, parent=None, segments=24, rings=16):
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=segments, ring_count=rings, radius=1, location=loc
    )
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    obj.data.materials.append(mat)
    for poly in obj.data.polygons:
        poly.use_smooth = True
    if parent:
        obj.parent = parent
        obj.location = loc
    return obj


def cube(name, loc, dims, mat, bevel=0.04):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Rounded edges", "BEVEL")
        mod.width = bevel
        mod.segments = 3
    return obj


def cylinder(name, loc, radius, depth, mat, vertices=24):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=vertices, radius=radius, depth=depth, location=loc
    )
    obj = bpy.context.object
    obj.name = name
    obj.data.materials.append(mat)
    return obj


def cone(name, loc, radius, depth, mat):
    bpy.ops.mesh.primitive_cone_add(
        vertices=24, radius1=radius, radius2=0, depth=depth, location=loc
    )
    obj = bpy.context.object
    obj.name = name
    obj.data.materials.append(mat)
    return obj


def key_location(obj, frame, location):
    obj.location = location
    obj.keyframe_insert(data_path="location", frame=frame)


def key_rotation(obj, frame, rotation):
    obj.rotation_euler = rotation
    obj.keyframe_insert(data_path="rotation_euler", frame=frame)


def smooth_action(obj):
    anim = getattr(obj, "animation_data", None)
    action = getattr(anim, "action", None) if anim else None
    if not action:
        return
    try:
        for curve in action.fcurves:
            for point in curve.keyframe_points:
                point.interpolation = "BEZIER"
                point.handle_left_type = "AUTO_CLAMPED"
                point.handle_right_type = "AUTO_CLAMPED"
    except Exception:
        pass


def animate_visible(obj, start, end, total_frames):
    """Show an object only during its assigned scene, including its children."""
    stack, seen = [obj], set()
    while stack:
        current = stack.pop()
        if current.name in seen:
            continue
        seen.add(current.name)
        stack.extend(list(current.children))
        current.hide_render = True
        current.keyframe_insert(data_path="hide_render", frame=1)
        current.hide_render = False
        current.keyframe_insert(data_path="hide_render", frame=start)
        current.hide_render = False
        current.keyframe_insert(data_path="hide_render", frame=end)
        if end < total_frames:
            current.hide_render = True
            current.keyframe_insert(data_path="hide_render", frame=end + 1)
        smooth_action(current)


def track_new_objects(before_names):
    """Return all objects created since the supplied snapshot."""
    return [obj for obj in bpy.data.objects if obj.name not in before_names]


def set_scene_visibility(objects, start, end, total_frames):
    for obj in objects:
        animate_visible(obj, start, end, total_frames)


def parent_to(obj, root, local):
    obj.parent = root
    obj.location = local
    return obj


def make_puppy(name, x, y, z, start, end, total_frames):
    """Create a stylized puppy with independently moving legs, ears and tail."""
    gold = material(f"{name}_GoldenFur", (0.72, 0.37, 0.09), 0.9)
    light = material(f"{name}_MuzzleFur", (0.95, 0.68, 0.34), 0.9)
    dark = material(f"{name}_EyesNose", (0.035, 0.018, 0.012), 0.3)
    inner = material(f"{name}_EarInner", (0.32, 0.075, 0.045), 0.8)
    red = material(f"{name}_RedCollar", (0.75, 0.025, 0.035), 0.45)
    silver = material(f"{name}_Tag", (0.7, 0.75, 0.8), 0.25, metallic=0.65)

    root = bpy.data.objects.new(f"{name}_PuppyRoot", None)
    bpy.context.collection.objects.link(root)
    root.location = (x, y, z)

    body = sphere(f"{name}_Body", (0, 0, 0), (0.64, 0.36, 0.40), gold)
    parent_to(body, root, (0, 0, 0.62))
    chest = sphere(f"{name}_Chest", (0, 0, 0), (0.34, 0.34, 0.38), light)
    parent_to(chest, root, (0.38, -0.015, 0.62))
    head = sphere(f"{name}_Head", (0, 0, 0), (0.39, 0.35, 0.39), gold)
    parent_to(head, root, (0.68, -0.015, 0.98))
    muzzle = sphere(f"{name}_Muzzle", (0, 0, 0), (0.23, 0.25, 0.18), light)
    parent_to(muzzle, root, (0.94, -0.12, 0.86))
    nose = sphere(f"{name}_Nose", (0, 0, 0), (0.09, 0.075, 0.065), dark)
    parent_to(nose, root, (1.12, -0.20, 0.94))

    ears = []
    for side in (-1, 1):
        eye = sphere(f"{name}_Eye_{side}", (0, 0, 0), (0.055, 0.045, 0.07), dark)
        parent_to(eye, root, (0.83, side * 0.235, 1.08))
        ear = sphere(f"{name}_FloppyEar_{side}", (0, 0, 0), (0.16, 0.12, 0.30), gold)
        parent_to(ear, root, (0.53, side * 0.30, 0.93))
        ear.rotation_euler[1] = -0.35
        ears.append(ear)
        ear_inside = sphere(f"{name}_EarInner_{side}", (0, 0, 0), (0.095, 0.035, 0.20), inner)
        parent_to(ear_inside, root, (0.54, side * 0.395, 0.93))
        ear_inside.rotation_euler[1] = -0.35

    collar = cylinder(f"{name}_RedCollar", (0, 0, 0), 0.255, 0.09, red, 32)
    parent_to(collar, root, (0.42, 0, 0.88))
    collar.rotation_euler[1] = math.pi / 2
    tag = sphere(f"{name}_SilverTag", (0, 0, 0), (0.07, 0.035, 0.09), silver)
    parent_to(tag, root, (0.43, -0.285, 0.79))

    legs, paws = [], []
    for lx in (0.36, -0.38):
        for side in (-1, 1):
            leg = sphere(f"{name}_Leg_{lx}_{side}", (0, 0, 0),
                         (0.13, 0.13, 0.31), gold)
            parent_to(leg, root, (lx, side * 0.22, 0.28))
            paw = sphere(f"{name}_Paw_{lx}_{side}", (0, 0, 0),
                         (0.17, 0.14, 0.10), light)
            parent_to(paw, root, (lx + 0.04, side * 0.22, 0.09))
            legs.append(leg)
            paws.append(paw)

    tail = sphere(f"{name}_Tail", (0, 0, 0), (0.29, 0.12, 0.12), gold)
    parent_to(tail, root, (-0.60, 0, 0.79))
    tail.rotation_euler[1] = -0.55

    # Readable tail wag and alternating paw/leg movement.
    mid = (start + end) // 2
    for frame, angle in ((start, -0.55), (mid, 0.45), (end, -0.35)):
        key_rotation(tail, frame, (0, angle, 0))
    for i, leg in enumerate(legs):
        sign = 1 if i % 2 == 0 else -1
        for frame, angle in ((start, -0.08 * sign), (mid, 0.12 * sign), (end, -0.08 * sign)):
            key_rotation(leg, frame, (0, angle, 0))
    for ear in ears:
        for frame, angle in ((start, -0.35), (mid, -0.18), (end, -0.35)):
            key_rotation(ear, frame, (0, angle, 0))

    animate_visible(root, start, end, total_frames)
    return root


def make_girl(name, x, y, z, start, end, total_frames):
    """Create a stylized child in a raincoat with boots and a red umbrella."""
    skin = material(f"{name}_Skin", (0.76, 0.43, 0.27))
    hair = material(f"{name}_CurlyBrownHair", (0.12, 0.045, 0.018))
    yellow = material(f"{name}_YellowRaincoat", (1.0, 0.62, 0.025), 0.48)
    blue = material(f"{name}_BlueBoots", (0.035, 0.20, 0.65), 0.35)
    red = material(f"{name}_RedUmbrella", (0.78, 0.015, 0.035), 0.5)
    dark = material(f"{name}_Eyes", (0.025, 0.015, 0.01), 0.3)

    root = bpy.data.objects.new(f"{name}_GirlRoot", None)
    bpy.context.collection.objects.link(root)
    root.location = (x, y, z)
    coat = sphere(f"{name}_Raincoat", (0, 0, 0), (0.39, 0.26, 0.58), yellow)
    parent_to(coat, root, (0, 0, 1.05))
    head = sphere(f"{name}_Head", (0, 0, 0), (0.31, 0.29, 0.34), skin)
    parent_to(head, root, (0.02, -0.015, 1.82))
    hair_cap = sphere(f"{name}_HairCap", (0, 0, 0), (0.33, 0.31, 0.22), hair)
    parent_to(hair_cap, root, (0.02, 0.015, 2.04))
    for side in (-1, 1):
        sphere(f"{name}_Curl_{side}", (0, 0, 0), (0.16, 0.15, 0.17), hair,
               parent=root).location = (0.02, side * 0.25, 1.91)
        eye = sphere(f"{name}_Eye_{side}", (0, 0, 0), (0.035, 0.025, 0.045), dark)
        parent_to(eye, root, (0.13, side * 0.19, 1.84))

    legs = []
    for side in (-1, 1):
        leg = cylinder(f"{name}_Leg_{side}", (0, 0, 0), 0.085, 0.48, skin)
        parent_to(leg, root, (-0.02, side * 0.16, 0.40))
        boot = cube(f"{name}_BlueBoot_{side}", (0, 0, 0), (0.22, 0.30, 0.20), blue)
        parent_to(boot, root, (0.06, side * 0.16, 0.13))
        legs.append(leg)

    arm = cylinder(f"{name}_UmbrellaArm", (0, 0, 0), 0.075, 0.55, yellow)
    parent_to(arm, root, (0.34, -0.02, 1.30))
    arm.rotation_euler[1] = -0.65
    shaft = cylinder(f"{name}_UmbrellaShaft", (0, 0, 0), 0.025, 1.35, dark)
    parent_to(shaft, root, (0.75, -0.03, 2.30))
    canopy = cone(f"{name}_RedUmbrellaCanopy", (0, 0, 0), 0.92, 0.30, red)
    parent_to(canopy, root, (0.75, -0.03, 2.95))
    canopy.rotation_euler[0] = math.pi

    for frame, angle in ((start, 0.0), ((start + end) // 2, -0.08), (end, -0.03)):
        key_rotation(root, frame, (0, angle, 0))
    for i, leg in enumerate(legs):
        sign = 1 if i == 0 else -1
        for frame, angle in ((start, 0.0), ((start + end) // 2, 0.12 * sign), (end, 0.0)):
            key_rotation(leg, frame, (0, angle, 0))
    animate_visible(root, start, end, total_frames)
    return root


def make_generic_character(name, spec, x, y, z, start, end, total_frames):
    """Create a consistent stylized fallback person from CharacterSpec colours."""
    skin = material(f"{name}_Skin", tuple(spec.skin_rgb))
    clothes = material(f"{name}_Clothes", tuple(spec.clothing_rgb))
    accent = material(f"{name}_Accent", tuple(spec.accent_rgb))
    dark = material(f"{name}_Face", (0.025, 0.018, 0.014))
    root = bpy.data.objects.new(f"{name}_Root", None)
    bpy.context.collection.objects.link(root)
    root.location = (x, y, z)
    torso = sphere(f"{name}_Torso", (0, 0, 0), (0.43, 0.29, 0.65), clothes)
    parent_to(torso, root, (0, 0, 1.05))
    head = sphere(f"{name}_Head", (0, 0, 0), (0.32, 0.29, 0.36), skin)
    parent_to(head, root, (0.02, 0, 1.88))
    hair = sphere(f"{name}_Hair", (0, 0, 0), (0.33, 0.30, 0.19), accent)
    parent_to(hair, root, (0.02, 0.02, 2.12))
    for side in (-1, 1):
        eye = sphere(f"{name}_Eye_{side}", (0, 0, 0), (0.035, 0.025, 0.045), dark)
        parent_to(eye, root, (0.14, side * 0.18, 1.90))
    limbs = []
    for side in (-1, 1):
        arm = cylinder(f"{name}_Arm_{side}", (0, 0, 0), 0.085, 0.72, skin)
        parent_to(arm, root, (0.40, side * 0.03, 1.18))
        arm.rotation_euler[1] = -0.25 if side == 1 else 0.25
        leg = cylinder(f"{name}_Leg_{side}", (0, 0, 0), 0.10, 0.65, clothes)
        parent_to(leg, root, (-0.02, side * 0.16, 0.36))
        limbs.extend((arm, leg))
    root.scale = (spec.scale, spec.scale, spec.scale)
    animate_visible(root, start, end, total_frames)
    return root


def add_rain(start, end, total_frames, count=70):
    rain_mat = material("RainBlueWhite", (0.55, 0.72, 0.95), emission=0.35)
    for i in range(count):
        x = -7 + (i % 20) * 0.72
        y = -1.0 + ((i * 7) % 12) * 0.55
        z = 2.2 + (i % 9) * 0.55
        drop = cylinder(f"RainDrop_{start}_{i}", (x, y, z), 0.012, 0.28, rain_mat, 6)
        drop.rotation_euler[0] = math.radians(12)
        key_location(drop, start, (x, y, z))
        key_location(drop, end, (x - 0.25, y, z - 2.4))
        animate_visible(drop, start, end, total_frames)


def add_street_environment(index, start, end, total_frames):
    asphalt = material(f"WetStreet_{index}", (0.035, 0.055, 0.09), 0.18, metallic=0.25)
    wall = material(f"AlleyWall_{index}", (0.075, 0.09, 0.16), 0.85)
    pink = material(f"NeonPink_{index}", (0.95, 0.025, 0.32), emission=2.2)
    teal = material(f"NeonTeal_{index}", (0.02, 0.75, 0.85), emission=2.0)
    metal = material(f"AwningMetal_{index}", (0.12, 0.15, 0.19), 0.35, metallic=0.65)
    objects = []
    objects.append(cube(f"RainyAlleyGround_{index}", (0, 1, -0.22), (18, 18, 0.4), asphalt, 0))
    objects.append(cube(f"AlleyLeftWall_{index}", (-7.8, 3, 2.2), (1, 14, 5), wall, 0))
    objects.append(cube(f"AlleyRightWall_{index}", (7.8, 3, 2.2), (1, 14, 5), wall, 0))
    objects.append(cube(f"Awning_{index}", (-2.7, -0.1, 2.3), (3.2, 2.2, 0.16), metal))
    objects.append(cube(f"NeonPinkSign_{index}", (-6.9, 0.2, 3.0), (0.12, 1.6, 0.75), pink))
    objects.append(cube(f"NeonTealSign_{index}", (6.9, 1.0, 3.1), (0.12, 1.8, 0.7), teal))
    for j, x in enumerate((-5.0, 4.7)):
        puddle = cylinder(f"Puddle_{index}_{j}", (x, -1.2, 0.015), 0.75, 0.018,
                          teal if j else pink, 48)
        puddle.scale.y = 0.42
        objects.append(puddle)
    boxmat = material(f"Cardboard_{index}", (0.30, 0.16, 0.065))
    objects.append(cube(f"CardboardBox_{index}", (-3.4, -0.9, 0.22), (1.1, 0.8, 0.42), boxmat))
    add_rain(start, end, total_frames, 70)
    set_scene_visibility(objects, start, end, total_frames)


def add_home_environment(index, start, end, total_frames):
    floor = material(f"HomeFloor_{index}", (0.34, 0.19, 0.10), 0.8)
    wall = material(f"HomeWall_{index}", (0.88, 0.65, 0.39), 0.9)
    rug = material(f"HomeRug_{index}", (0.55, 0.12, 0.08), 0.9)
    sofa = material(f"HomeSofa_{index}", (0.22, 0.30, 0.42), 0.85)
    window = material(f"WindowNight_{index}", (0.025, 0.06, 0.13), emission=0.25)
    objects = [
        cube(f"HomeFloor_{index}", (0, 1, -0.22), (16, 14, 0.4), floor, 0),
        cube(f"HomeBackWall_{index}", (0, 6.5, 2.4), (16, 0.3, 5), wall, 0),
        cube(f"HomeSideWall_{index}", (-7.8, 1.5, 2.4), (0.3, 10, 5), wall, 0),
        cube(f"HomeWindow_{index}", (2.7, 6.28, 2.9), (3.0, 0.08, 2.0), window),
        cube(f"HomeRug_{index}", (0, -0.4, 0.015), (5.5, 3.4, 0.06), rug, 0.12),
        cube(f"HomeSofaBase_{index}", (-4.5, 2.0, 0.65), (2.7, 1.1, 0.7), sofa, 0.18),
        cube(f"HomeSofaBack_{index}", (-4.5, 2.45, 1.35), (2.7, 0.35, 1.2), sofa, 0.18),
    ]
    fire = material(f"FireGlow_{index}", (1.0, 0.24, 0.025), emission=3.0)
    objects.append(cube(f"FireplaceOpening_{index}", (5.2, 6.25, 1.1), (1.7, 0.08, 1.5), fire))
    set_scene_visibility(objects, start, end, total_frames)



def add_forest_environment(index, start, end, total_frames):
    """Build a distinct layered forest set with trunks, canopies and a path."""
    ground = material(f"ForestGround_{index}", (0.075, 0.22, 0.095), 0.95)
    bark = material(f"ForestBark_{index}", (0.20, 0.085, 0.035), 0.9)
    leaf_a = material(f"ForestLeafA_{index}", (0.055, 0.28, 0.11), 0.85)
    leaf_b = material(f"ForestLeafB_{index}", (0.12, 0.40, 0.16), 0.85)
    path = material(f"ForestPath_{index}", (0.42, 0.31, 0.18), 0.95)
    objects = [cube(f"ForestFloor_{index}", (0, 1, -0.25), (22, 22, 0.5), ground, 0),
               cube(f"ForestPath_{index}", (0, -0.2, 0.015), (3.0, 17, 0.05), path, 0)]
    for j, (x, y, h) in enumerate([(-7, 2, 5), (-5, 5, 6), (6, 3, 5.5), (8, 6, 6), (-8, 9, 5), (7, 11, 6)]):
        objects.append(cylinder(f"ForestTrunk_{index}_{j}", (x, y, h * .35), .25, h * .7, bark, 10))
        objects.append(cone(f"ForestCanopy_{index}_{j}", (x, y, h * .85), 1.45, h * .9, leaf_a if j % 2 else leaf_b))
    set_scene_visibility(objects, start, end, total_frames)


def add_castle_environment(index, start, end, total_frames):
    """Build a castle courtyard with walls, towers and a central gate."""
    stone = material(f"CastleStone_{index}", (0.34, 0.38, 0.48), .82)
    roof = material(f"CastleRoof_{index}", (0.28, 0.07, 0.09), .65)
    ground = material(f"CastleGround_{index}", (0.25, 0.24, 0.23), .9)
    gold = material(f"CastleGate_{index}", (0.55, 0.31, 0.09), .5, metallic=.35)
    objects = [cube(f"CastleCourtyard_{index}", (0, 1, -.22), (20, 20, .4), ground, 0),
               cube(f"CastleBackWall_{index}", (0, 6, 2.8), (16, .7, 5.6), stone, .08),
               cube(f"CastleGate_{index}", (0, 5.55, 1.3), (2.5, .18, 2.6), gold, .04)]
    for j, x in enumerate((-6.5, 6.5)):
        objects.append(cylinder(f"CastleTower_{index}_{j}", (x, 5.7, 3.6), 1.15, 7.2, stone, 16))
        objects.append(cone(f"CastleTurret_{index}_{j}", (x, 5.7, 7.7), 1.35, 2.0, roof))
    set_scene_visibility(objects, start, end, total_frames)


def add_beach_environment(index, start, end, total_frames):
    sand = material(f"BeachSand_{index}", (0.72, .57, .34), .95)
    sea = material(f"BeachSea_{index}", (.025, .30, .48), .28, metallic=.15)
    palm = material(f"BeachPalm_{index}", (.28, .13, .045), .9)
    leaf = material(f"BeachLeaf_{index}", (.10, .34, .12), .8)
    objects = [cube(f"BeachSand_{index}", (0, 1, -.24), (22, 22, .45), sand, 0),
               cube(f"BeachOcean_{index}", (0, 9, -.05), (22, 5, .12), sea, 0)]
    for j, x in enumerate((-6, 6)):
        objects.append(cylinder(f"PalmTrunk_{index}_{j}", (x, 2, 2.2), .18, 4.4, palm, 10))
        for k in range(4):
            frond = cone(f"PalmFrond_{index}_{j}_{k}", (x + math.cos(k*math.pi/2)*.85, 2 + math.sin(k*math.pi/2)*.55, 4.3), .55, 2.0, leaf)
            frond.rotation_euler[1] = math.cos(k*math.pi/2)*.8
            frond.rotation_euler[0] = math.sin(k*math.pi/2)*.45
            objects.append(frond)
    set_scene_visibility(objects, start, end, total_frames)


def add_desert_environment(index, start, end, total_frames):
    sand = material(f"DesertSand_{index}", (.62, .34, .15), .98)
    dune = material(f"DesertDune_{index}", (.82, .48, .22), .98)
    rock = material(f"DesertRock_{index}", (.30, .20, .15), .95)
    objects = [cube(f"DesertFloor_{index}", (0, 1, -.24), (24, 24, .45), sand, 0)]
    for j, x in enumerate((-7, -3, 4, 8)):
        objects.append(sphere(f"DesertDune_{index}_{j}", (x, 5 + (j%2)*2, .25), (4.0, 3.2, .9), dune, segments=16, rings=8))
    for j, x in enumerate((-5, 5)):
        objects.append(sphere(f"DesertRock_{index}_{j}", (x, -1, .45), (1.2, .8, .65), rock, segments=12, rings=8))
    set_scene_visibility(objects, start, end, total_frames)


def add_city_environment(index, start, end, total_frames):
    asphalt = material(f"CityRoad_{index}", (.055, .065, .09), .65)
    buildings = [(.17,.20,.28),(.24,.16,.18),(.12,.25,.29),(.29,.24,.14)]
    objects = [cube(f"CityGround_{index}", (0, 1, -.25), (24, 24, .5), asphalt, 0)]
    for j, (x, y, h) in enumerate([(-8,6,7),(-5,8,10),(5,8,8),(8,5,11),(-9,13,9),(9,13,7)]):
        facade = material(f"CityFacade_{index}_{j}", buildings[j%len(buildings)], .72)
        objects.append(cube(f"CityBuilding_{index}_{j}", (x,y,h/2), (2.7,2.8,h), facade, .05))
        window = material(f"CityWindow_{index}_{j}", (.8,.65,.25), .25, emission=.35)
        for floor in range(max(1,int(h//2))):
            objects.append(cube(f"CityWindow_{index}_{j}_{floor}", (x, y-1.42, 1+floor*1.8), (.48,.035,.55), window, .015))
    set_scene_visibility(objects, start, end, total_frames)


def add_story_environment(index, start, end, total_frames, text):
    """Select a story-relevant set instead of reusing the same street/home stage."""
    value = str(text or "").lower()
    if any(k in value for k in ("forest", "woods", "jungle", "trees", "woodland")):
        kind = "forest"; add_forest_environment(index, start, end, total_frames)
    elif any(k in value for k in ("castle", "kingdom", "palace", "fortress", "throne")):
        kind = "castle"; add_castle_environment(index, start, end, total_frames)
    elif any(k in value for k in ("beach", "ocean", "sea shore", "island", "coast")):
        kind = "beach"; add_beach_environment(index, start, end, total_frames)
    elif any(k in value for k in ("desert", "dunes", "oasis", "sandstorm")):
        kind = "desert"; add_desert_environment(index, start, end, total_frames)
    elif any(k in value for k in ("city", "downtown", "street", "alley", "market", "town")):
        kind = "city"; add_city_environment(index, start, end, total_frames)
    elif scene_is_home(value):
        kind = "home"; add_home_environment(index, start, end, total_frames)
    else:
        kind = "street"; add_street_environment(index, start, end, total_frames)
    print(f"CINEAI_ENVIRONMENT scene={index+1} type={kind}", flush=True)



def add_scene_props(index, start, end, total_frames, scene_item):
    """Create a small set of recognizable story props from screenplay prop cues."""
    raw = scene_item.get("props") or []
    if isinstance(raw, str):
        raw = [raw]
    text = " ".join(str(x) for x in raw).lower()
    if not text:
        text = get_scene_text(scene_item).lower()
    objects = []
    gold = material(f"StoryPropGold_{index}", (.82, .53, .12), .28, metallic=.55)
    wood = material(f"StoryPropWood_{index}", (.28, .12, .045), .72)
    glow = material(f"StoryPropGlow_{index}", (.10, .62, .95), .25, emission=1.5)
    stone = material(f"StoryPropStone_{index}", (.32, .36, .42), .85)
    # Props are staged in the foreground so the scene description changes the set.
    if any(k in text for k in ("sword", "blade", "dagger")):
        objects.append(cube(f"StorySwordBlade_{index}", (-2.0, -1.8, .85), (.12, .12, 1.5), stone, .025))
        objects.append(cube(f"StorySwordHilt_{index}", (-2.0, -1.8, .12), (.65, .18, .14), gold, .04))
    if any(k in text for k in ("key", "lock", "unlock")):
        objects.append(cylinder(f"StoryKeyRing_{index}", (1.8, -1.7, .48), .22, .07, gold, 24))
        objects.append(cube(f"StoryKeyStem_{index}", (2.08, -1.7, .48), (.48, .09, .09), gold, .025))
    if any(k in text for k in ("lantern", "lamp", "light")):
        objects.append(cube(f"StoryLanternBody_{index}", (2.2, -1.5, .8), (.42, .42, .62), gold, .06))
        objects.append(sphere(f"StoryLanternGlow_{index}", (2.2, -1.73, .8), (.18, .06, .25), glow))
    if any(k in text for k in ("book", "journal", "letter", "map")):
        objects.append(cube(f"StoryBook_{index}", (-2.0, -1.5, .22), (.9, .65, .14), wood, .04))
        objects.append(cube(f"StoryBookPages_{index}", (-2.0, -1.5, .30), (.82, .59, .035), stone, .015))
    if any(k in text for k in ("chest", "treasure", "box")):
        objects.append(cube(f"StoryTreasureChest_{index}", (0, -2.0, .45), (1.2, .8, .75), wood, .10))
        objects.append(cube(f"StoryTreasureLock_{index}", (0, -2.43, .48), (.18, .08, .22), gold, .02))
    if any(k in text for k in ("crystal", "gem", "magic stone")):
        gem = sphere(f"StoryCrystal_{index}", (0, -1.9, .75), (.34, .34, .55), glow, segments=12, rings=8)
        gem.rotation_euler[1] = .2
        objects.append(gem)
    if any(k in text for k in ("flower", "bouquet", "rose")):
        stem = cylinder(f"StoryFlowerStem_{index}", (1.7, -1.7, .5), .035, .9, leaf if 'leaf' in locals() else wood, 8)
        bloom = sphere(f"StoryFlowerBloom_{index}", (1.7, -1.7, .98), (.22, .22, .20), gold, segments=12, rings=8)
        objects.extend((stem, bloom))
    if objects:
        set_scene_visibility(objects, start, end, total_frames)
        print(f"CINEAI_PROPS scene={index+1} count={len(objects)}", flush=True)


def add_camera(scene):
    bpy.ops.object.camera_add(location=(0, -10, 4.5))
    cam = bpy.context.object
    cam.name = "CineAI_Story_Camera"
    cam.data.lens = 48
    scene.camera = cam
    return cam


def camera_shot(camera, start, end, shot, focus=(0, 0.5, 1.1)):
    """Apply a simple scene-specific camera composition and movement."""
    presets = {
        "wide": ((0.0, -12.5, 5.5), 38),
        "medium": ((0.0, -9.0, 4.0), 48),
        "close_up": ((0.9, -5.5, 2.8), 62),
        "tracking": ((-3.0, -8.0, 3.8), 45),
    }
    loc, lens = presets.get(str(shot), presets["medium"])
    camera.data.lens = lens
    camera.data.keyframe_insert(data_path="lens", frame=start)
    camera.location = loc
    direction = Vector(focus) - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    camera.keyframe_insert(data_path="location", frame=start)
    camera.keyframe_insert(data_path="rotation_euler", frame=start)
    # A restrained push-in during the shot.
    end_loc = (loc[0] * 0.94, loc[1] * 0.94, loc[2] * 0.97)
    camera.location = end_loc
    direction = Vector(focus) - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    camera.keyframe_insert(data_path="location", frame=end)
    camera.keyframe_insert(data_path="rotation_euler", frame=end)
    camera.data.keyframe_insert(data_path="lens", frame=end)
    smooth_action(camera)


def scene_is_home(text):
    words = ("home", "living room", "fireplace", "indoors", "inside the house", "bedroom")
    return any(word in text.lower() for word in words)


def get_scene_text(item):
    return " ".join(str(item.get(key, "") or "") for key in (
        "title", "description", "visual", "visual_prompt", "narration", "action"
    ))


def make_scene_title(title, index, start, end, total_frames):
    data = bpy.data.curves.new(f"SceneTitleData_{index}", "FONT")
    data.body = str(title)[:48]
    data.size = 0.30
    data.extrude = 0.003
    obj = bpy.data.objects.new(f"SceneTitle_{index}", data)
    bpy.context.collection.objects.link(obj)
    obj.location = (-5.5, -0.8, 4.3)
    obj.rotation_euler = (math.radians(75), 0, 0)
    data.materials.append(material(f"TitleMat_{index}", (1.0, 0.82, 0.48), emission=0.4))
    animate_visible(obj, start, end, total_frames)


def build_character_for_key(key, spec, index, start, end, total_frames, is_home):
    """Choose a recognisable procedural model for known puppy/child roles."""
    name = f"Scene{index + 1}_{spec.display_name.replace(' ', '_')}"
    role_text = f"{spec.role} {spec.description} {spec.outfit}".lower()
    key_text = f"{key} {spec.display_name}".lower()
    if any(word in key_text + " " + role_text for word in ("puppy", "dog", "pip")):
        return make_puppy(name, -1.4 if not is_home else -0.9, -1.0, 0,
                          start, end, total_frames)
    if any(word in key_text + " " + role_text for word in ("girl", "child", "mother", "lila")):
        return make_girl(name, 2.0 if not is_home else 1.1, -0.7, 0,
                         start, end, total_frames)
    x = -1.6 if key == "first" else 1.8
    return make_generic_character(name, spec, x, -0.7, 0, start, end, total_frames)


def execute_scene_actions(plan, roots_by_key, start, end):
    """Execute planner actions using the existing animation_library dispatcher."""
    if not isinstance(plan, dict):
        return
    for action_item in plan.get("characters", []) or []:
        if not isinstance(action_item, dict):
            continue
        key = str(action_item.get("character", ""))
        root = roots_by_key.get(key)
        if root is None:
            continue
        action = str(action_item.get("action", "idle"))
        try:
            distance = 1.1 if action == "walk" else 1.8
            applied = apply_action(root, action, start, end, distance=distance)
            if not applied:
                print(f"CINEAI_ACTION_SKIPPED character={key} action={action}", flush=True)
            else:
                print(f"CINEAI_ACTION_APPLIED character={key} action={action}", flush=True)
        except Exception as exc:
            print(f"CINEAI_ACTION_WARNING character={key} action={action}: {exc}", flush=True)


def main():
    args = cli_args()
    if len(args) != 6:
        raise RuntimeError("Expected: story.json output.mp4 scene_seconds fps width height")

    story_path = Path(args[0])
    output_path = Path(args[1]).resolve()
    seconds, fps, width, height = map(int, args[2:])
    seconds = clamp(seconds, 2, 12)
    fps = clamp(fps, 6, 24)
    width = clamp(width, 320, 1920)
    height = clamp(height, 180, 1080)

    story = json.loads(story_path.read_text(encoding="utf-8"))
    scenes = [item for item in (story.get("scenes") or [])[:60] if isinstance(item, dict)]
    if not scenes:
        raise RuntimeError("No scenes supplied in story.json")

    # Enable Cycles in this Blender process before checking available engines.
    # Startup preflight and the movie-render subprocess are separate processes.
    scene = enable_cycles_device()

    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    requested_samples = max(1, min(64, int(os.getenv("CINEAI_CYCLES_SAMPLES", "8"))))
    scene.cycles.samples = requested_samples

    # Adaptive sampling concentrates work in noisy areas without lowering
    # resolution, frame rate, or scene detail.
    try:
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = float(os.getenv("CINEAI_ADAPTIVE_THRESHOLD", "0.03"))
        if hasattr(scene.cycles, "adaptive_min_samples"):
            scene.cycles.adaptive_min_samples = min(16, requested_samples)
    except Exception as exc:
        print(f"CINEAI_ADAPTIVE_SAMPLING_UNAVAILABLE={exc}", flush=True)

    # Prefer NVIDIA OptiX denoising on GPU; use OIDN if OptiX denoising
    # is unavailable in this Blender build.
    try:
        scene.cycles.use_denoising = True
        if os.getenv("CINEAI_CYCLES_DEVICE", "CPU").strip().upper() in {"OPTIX", "CUDA"}:
            try:
                scene.cycles.denoiser = "OPTIX"
                print("CINEAI_DENOISER=OPTIX", flush=True)
            except Exception:
                scene.cycles.denoiser = "OPENIMAGEDENOISE"
                print("CINEAI_DENOISER=OPENIMAGEDENOISE", flush=True)
    except Exception as exc:
        print(f"CINEAI_DENOISING_CONFIG_WARNING={exc}", flush=True)

    # Reuse scene data between frames to avoid rebuilding unchanged resources.
    try:
        scene.render.use_persistent_data = True
    except Exception:
        pass

    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.render.image_settings.color_mode = "RGB"
    scene.render.threads_mode = "FIXED"
    scene.render.threads = max(1, min(int(os.getenv("CINEAI_RENDER_THREADS", "4")), os.cpu_count() or 2, 8))
    # Fixed thread count is used by Cycles CPU rendering and Blender scene preparation.

    scene.view_settings.view_transform = "Standard"
    try:
        scene.view_settings.look = "Medium High Contrast"
    except Exception:
        pass
    world = bpy.data.worlds.new("CineAI_World") if not scene.world else scene.world
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.012, 0.02, 0.055, 1)
        bg.inputs["Strength"].default_value = 0.45

    bpy.ops.object.light_add(type="AREA", location=(-3, -4, 7))
    key_light = bpy.context.object
    key_light.name = "CineAI_KeyLight"
    key_light.data.energy = 1250
    key_light.data.shape = "DISK"
    key_light.data.size = 6
    bpy.ops.object.light_add(type="AREA", location=(4, 2, 5))
    fill_light = bpy.context.object
    fill_light.name = "CineAI_FillLight"
    fill_light.data.energy = 600
    fill_light.data.size = 5

    frames_per_scene = max(2, seconds * fps)
    total_frames = frames_per_scene * len(scenes)
    scene.frame_start = 1
    scene.frame_end = total_frames
    camera = add_camera(scene)

    # Build one story-level character registry and one action plan.
    specs = []
    action_plan = {"scenes": []}
    if CINEAI_MODULES_AVAILABLE:
        try:
            specs = list_character_specs(story)
            action_plan = plan_story(story)
            print(
                f"CINEAI_PLANNER_READY characters={len(specs)} "
                f"planned_scenes={len(action_plan.get('scenes', []))}",
                flush=True,
            )
        except Exception as exc:
            print(f"CINEAI_PLANNER_WARNING: {exc}", flush=True)

    if not specs:
        # Fallback character entries for stories without a structured character bible.
        try:
            raw = story.get("characters") or story.get("character_bible") or []
            if isinstance(raw, dict):
                raw = [{"name": k, **(v if isinstance(v, dict) else {})} for k, v in raw.items()]
            for entry in raw if isinstance(raw, list) else []:
                if isinstance(entry, dict) and entry.get("name"):
                    specs.append(get_character_spec(entry["name"], entry))
        except Exception:
            pass

    for index, item in enumerate(scenes):
        start = index * frames_per_scene + 1
        end = (index + 1) * frames_per_scene
        text = get_scene_text(item)
        is_home = scene_is_home(text)
        add_story_environment(index, start, end, total_frames, text)
        add_scene_props(index, start, end, total_frames, item)

        scene_plan = {}
        planned_scenes = action_plan.get("scenes", []) if isinstance(action_plan, dict) else []
        if index < len(planned_scenes) and isinstance(planned_scenes[index], dict):
            scene_plan = planned_scenes[index]

        # Resolve the characters named in the planner, then create only those actors.
        roots_by_key = {}
        mentioned_keys = [
            str(entry.get("character"))
            for entry in (scene_plan.get("characters", []) or [])
            if isinstance(entry, dict) and entry.get("character")
        ]
        if not mentioned_keys and specs:
            mentioned_keys = [spec.key for spec in specs[:2]]

        spec_by_key = {spec.key: spec for spec in specs}
        for key in mentioned_keys[:4]:
            spec = spec_by_key.get(key)
            if spec is None:
                # Resolve names from scene text where possible; otherwise create stable generic spec.
                try:
                    spec = get_character_spec(key.replace("_", " ").title())
                except Exception:
                    continue
            root = build_character_for_key(
                key, spec, index, start, end, total_frames, is_home
            )
            roots_by_key[key] = root

        # If no character data exists, retain a visible but clearly labelled fallback actor.
        if not roots_by_key:
            fallback_spec = get_character_spec("Story Character")
            root = make_generic_character(
                f"Scene{index + 1}_StoryCharacter", fallback_spec,
                0, -0.7, 0, start, end, total_frames
            )
            roots_by_key["story_character"] = root

        execute_scene_actions(scene_plan, roots_by_key, start, end)

        camera_mode = str(scene_plan.get("camera") or "medium")
        focus = (0.0, 0.0, 1.2)
        camera_shot(camera, start, end, camera_mode, focus)
        make_scene_title(item.get("title") or f"Scene {index + 1}",
                         index, start, end, total_frames)

        print(
            f"CINEAI_SCENE_READY index={index + 1} "
            f"title={str(item.get('title') or '')[:48]!r} "
            f"setting={'home' if is_home else 'street'} "
            f"actors={len(roots_by_key)} camera={camera_mode}",
            flush=True,
        )

    for obj in bpy.data.objects:
        smooth_action(obj)

    scene.frame_set(1)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    configure_video_output(scene, output_path)
    scene.use_nodes = False

    print(
        f"CINEAI_RENDER_START scenes={len(scenes)} frames={total_frames} "
        f"resolution={width}x{height} fps={fps}",
        flush=True,
    )
    bpy.ops.render.render(animation=True)
    print(f"CINEAI_BLENDER_RENDER_COMPLETE {output_path}", flush=True)


if __name__ == "__main__":
    main()
