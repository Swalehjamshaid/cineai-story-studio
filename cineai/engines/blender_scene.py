# CineAI Story Studio - improved Blender scene renderer
# Executed by Blender's bundled Python runtime.
# Compatible CLI:
# blender -b --python blender_scene.py -- story.json output.mp4 scene_seconds fps width height

from __future__ import annotations

import bpy
import json
import math
import random
import sys
from pathlib import Path
from mathutils import Vector

# The action plan is created by blender_renderer.py and passed in story.json.
# Keep the scene script self-contained if an optional animation import fails.
try:
    from cineai.engines.animation_library import apply_action
except Exception:
    apply_action = None

# ---------------------------- CLI / configuration ----------------------------

def args_after_separator():
    if "--" not in sys.argv:
        raise RuntimeError("Expected arguments after Blender -- separator")
    return sys.argv[sys.argv.index("--") + 1:]


def safe_text(value, fallback=""):
    return str(value or fallback).strip()


def clamp(value, low, high):
    return max(low, min(high, value))


# ------------------------------- Scene helpers ------------------------------

def make_material(name, color, roughness=0.78, emission=0.0):
    material = bpy.data.materials.new(name)
    material.diffuse_color = (*color, 1.0)
    material.use_nodes = True
    bsdf = material.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
        bsdf.inputs["Roughness"].default_value = roughness
        if emission:
            if "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = (*color, 1.0)
            elif "Emission" in bsdf.inputs:
                bsdf.inputs["Emission"].default_value = (*color, 1.0)
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = emission
    return material


def assign_material(obj, material):
    obj.data.materials.append(material)
    return obj


def smooth(obj):
    if hasattr(obj.data, "polygons"):
        for polygon in obj.data.polygons:
            polygon.use_smooth = True
    return obj


def add_uv_sphere(name, location, scale, material, segments=16, rings=10):
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=segments, ring_count=rings, radius=1, location=location
    )
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    assign_material(obj, material)
    smooth(obj)
    return obj


def add_cube(name, location, dimensions, material, bevel=0.04):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dimensions
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    assign_material(obj, material)
    if bevel:
        modifier = obj.modifiers.new("Soft rounded edges", "BEVEL")
        modifier.width = bevel
        modifier.segments = 2
    return obj


def add_cylinder(name, location, radius, depth, material, vertices=12):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=vertices, radius=radius, depth=depth, location=location
    )
    obj = bpy.context.object
    obj.name = name
    assign_material(obj, material)
    return obj


def add_cone(name, location, radius, depth, material, vertices=9):
    bpy.ops.mesh.primitive_cone_add(
        vertices=vertices, radius1=radius, radius2=0, depth=depth, location=location
    )
    obj = bpy.context.object
    obj.name = name
    assign_material(obj, material)
    return obj


def add_parented_sphere(
    name, parent, local_location, scale, material, segments=16, rings=10
):
    """Create a sphere and attach it to a character rig pivot."""
    obj = add_uv_sphere(
        name, (0, 0, 0), scale, material, segments=segments, rings=rings
    )
    obj.parent = parent
    obj.location = local_location
    return obj


def add_parented_cube(name, parent, local_location, dimensions, material, bevel=0.03):
    obj = add_cube(name, (0, 0, 0), dimensions, material, bevel)
    obj.parent = parent
    obj.location = local_location
    return obj


def animate_visibility(obj, start, end, total_frames):
    # Keyframe every child: hide_render on an Empty does not reliably hide its rig.
    stack = [obj]
    seen = set()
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


def linearize_animation(obj):
    animation = obj.animation_data
    if not animation or not animation.action:
        return
    # Blender 4.x actions may expose layered channel bags; tolerate both APIs.
    try:
        curves = animation.action.fcurves
    except Exception:
        curves = []
    for curve in curves:
        for point in curve.keyframe_points:
            point.interpolation = "BEZIER"
            point.handle_left_type = "AUTO_CLAMPED"
            point.handle_right_type = "AUTO_CLAMPED"


# ------------------------------- Character rig ------------------------------

def make_character(index, start, end, x_position, skin, hair, shirt, trousers, shoes, accent):
    """Create a lightweight stylized character with shoulder/hip pivot animation."""
    root = bpy.data.objects.new(f"Actor_{index}_Root", None)
    bpy.context.collection.objects.link(root)
    root.location = (x_position, 0.0, 0.0)

    # Torso and neck
    torso = add_uv_sphere(
        f"Actor_{index}_Body", (0, 0, 0), (0.40, 0.27, 0.57), shirt
    )
    torso.parent = root
    torso.location = (0, 0, 1.43)

    neck = add_cylinder(f"Actor_{index}_Neck", (0, 0, 0), 0.105, 0.20, skin)
    neck.parent = root
    neck.location = (0, -0.005, 1.98)

    head = add_uv_sphere(
        f"Actor_{index}_Head", (0, 0, 0), (0.32, 0.30, 0.36), skin, 20, 12
    )
    head.parent = root
    head.location = (0, -0.025, 2.25)

    # Hair cap and side locks
    hair_cap = add_uv_sphere(
        f"Actor_{index}_Hair", (0, 0, 0), (0.33, 0.31, 0.19), hair, 16, 8
    )
    hair_cap.parent = root
    hair_cap.location = (0, 0.005, 2.49)
    for side in (-1, 1):
        lock = add_uv_sphere(
            f"Actor_{index}_HairLock_{side}", (0, 0, 0),
            (0.085, 0.12, 0.18), hair, 10, 8
        )
        lock.parent = root
        lock.location = (side * 0.255, -0.02, 2.36)

    # Eyes face toward camera (-Y). Small highlights improve readability.
    for side in (-1, 1):
        eye = add_uv_sphere(
            f"Actor_{index}_Eye_{side}", (0, 0, 0),
            (0.043, 0.025, 0.052), make_material(f"EyeWhite_{index}_{side}", (0.96, 0.94, 0.86)),
            10, 6
        )
        eye.parent = root
        eye.location = (side * 0.115, -0.298, 2.29)
        pupil = add_uv_sphere(
            f"Actor_{index}_Pupil_{side}", (0, 0, 0),
            (0.020, 0.014, 0.028), make_material(f"Pupil_{index}_{side}", (0.035, 0.025, 0.02)),
            8, 6
        )
        pupil.parent = root
        pupil.location = (side * 0.115, -0.320, 2.285)

    nose = add_uv_sphere(
        f"Actor_{index}_Nose", (0, 0, 0), (0.045, 0.055, 0.065), skin, 10, 6
    )
    nose.parent = root
    nose.location = (0, -0.315, 2.20)

    mouth = add_cube(
        f"Actor_{index}_Smile", (0, 0, 0), (0.105, 0.018, 0.018),
        make_material(f"MouthMat_{index}", (0.20, 0.045, 0.035)), 0.008
    )
    mouth.parent = root
    mouth.location = (0, -0.302, 2.105)

    # Clothing detail: belt and shirt buttons
    belt = add_cube(
        f"Actor_{index}_Belt", (0, 0, 0), (0.38, 0.285, 0.065), accent, 0.015
    )
    belt.parent = root
    belt.location = (0, 0, 1.02)
    for z in (1.57, 1.40, 1.23):
        button = add_uv_sphere(
            f"Actor_{index}_Button_{z}", (0, 0, 0), (0.025, 0.018, 0.025),
            accent, 8, 6
        )
        button.parent = root
        button.location = (0, -0.265, z)

    # Arms rotate around shoulder pivots, with hands attached to the forearms.
    arm_pivots = []
    for side in (-1, 1):
        pivot = bpy.data.objects.new(f"Actor_{index}_Shoulder_{side}", None)
        bpy.context.collection.objects.link(pivot)
        pivot.parent = root
        pivot.location = (side * 0.36, 0, 1.78)
        arm_pivots.append((pivot, side))

        upper = add_parented_sphere(
            f"Actor_{index}_UpperArm_{side}", pivot,
            (side * 0.03, 0, -0.22), (0.145, 0.17, 0.30), shirt
        )
        forearm = add_parented_sphere(
            f"Actor_{index}_Forearm_{side}", pivot,
            (side * 0.05, -0.005, -0.48), (0.115, 0.13, 0.25), skin
        )
        hand = add_parented_sphere(
            f"Actor_{index}_Hand_{side}", pivot,
            (side * 0.055, -0.015, -0.66), (0.105, 0.095, 0.105), skin, 10, 8
        )

    # Legs rotate around hip pivots; shoes are parented to each leg.
    leg_pivots = []
    for side in (-1, 1):
        pivot = bpy.data.objects.new(f"Actor_{index}_Hip_{side}", None)
        bpy.context.collection.objects.link(pivot)
        pivot.parent = root
        pivot.location = (side * 0.16, 0, 1.00)
        leg_pivots.append((pivot, side))

        add_parented_sphere(
            f"Actor_{index}_Leg_{side}", pivot,
            (0, 0, -0.34), (0.14, 0.16, 0.42), trousers
        )
        add_parented_cube(
            f"Actor_{index}_Shoe_{side}", pivot,
            (0, -0.075, -0.72), (0.22, 0.34, 0.15), shoes, 0.045
        )

    # Walk cycle: four poses, repeated by keyframing over the scene duration.
    mid = (start + end) // 2
    quarter = max(start + 1, (start + mid) // 2)
    three_quarter = max(mid + 1, (mid + end) // 2)
    poses = [
        (start, -0.32),
        (quarter, 0.32),
        (mid, -0.32),
        (three_quarter, 0.32),
        (end, -0.32),
    ]
    for frame, phase in poses:
        for pivot, side in arm_pivots:
            pivot.rotation_euler[1] = phase * side * 0.85
            pivot.keyframe_insert(data_path="rotation_euler", frame=frame)
        for pivot, side in leg_pivots:
            pivot.rotation_euler[1] = -phase * side
            pivot.keyframe_insert(data_path="rotation_euler", frame=frame)
        root.location.x = x_position + 0.65 * math.sin(
            (frame - start) / max(1, end - start) * math.pi
        )
        root.location.z = 0.045 if frame in (quarter, three_quarter) else 0.0
        root.keyframe_insert(data_path="location", frame=frame)

    return [root]


def add_toy_car(index, x=-0.15, y=-0.45, z=0.32):
    """Create a clearly readable small wooden toy car prop."""
    wood = make_material(f"ToyCarWood_{index}", (0.48, 0.20, 0.065), roughness=0.48)
    dark = make_material(f"ToyCarWheels_{index}", (0.025, 0.03, 0.045))
    trim = make_material(f"ToyCarTrim_{index}", (0.95, 0.62, 0.12), emission=0.08)
    body = add_cube(f"ToyCarBody_{index}", (x, y, z), (1.05, 0.48, 0.32), wood, 0.09)
    cabin = add_cube(f"ToyCarCabin_{index}", (x - 0.08, y, z + 0.25), (0.48, 0.40, 0.25), trim, 0.07)
    wheels = []
    for wx in (-0.34, 0.34):
        for wy in (-0.25, 0.25):
            wheel = add_cylinder(f"ToyCarWheel_{index}_{wx}_{wy}",
                                 (x + wx, y + wy, z - 0.16), 0.115, 0.07, dark, 12)
            wheel.rotation_euler[0] = math.radians(90)
            wheels.append(wheel)
    return [body, cabin, *wheels]


# ------------------------------ Environment ----------------------------------

def add_tree(name, x, y, scale, trunk_mat, leaf_mat):
    trunk = add_cylinder(
        f"{name}_Trunk", (x, y, 0.78 * scale), 0.13 * scale,
        1.55 * scale, trunk_mat, 9
    )
    crown = add_uv_sphere(
        f"{name}_Crown", (x, y, 1.72 * scale), (0.72 * scale, 0.62 * scale, 0.85 * scale),
        leaf_mat, 12, 8
    )
    return [trunk, crown]


def add_environment(index, start, end, total_frames, scene_item, palette):
    ground_color, skin_color, shirt_color = palette
    ground_mat = make_material(f"Ground_{index}", ground_color)
    hill_mat = make_material(
        f"Hills_{index}",
        tuple(clamp(c * 0.70 + 0.10, 0, 1) for c in ground_color)
    )
    trunk_mat = make_material(f"TreeTrunk_{index}", (0.19, 0.095, 0.045))
    leaf_mat = make_material(f"TreeLeaves_{index}", (0.055, 0.27, 0.13))
    prop_mat = make_material(f"PropAccent_{index}", (0.95, 0.55, 0.13), emission=0.08)

    objects = []
    ground = add_cube(
        f"GroundPlane_{index}", (0, 2.5, -0.24), (28, 22, 0.45), ground_mat, 0
    )
    objects.append(ground)

    # Layered hills in the background create depth without expensive geometry.
    for j, x in enumerate((-9, -5, 0, 5, 9)):
        hill = add_cone(
            f"BackdropHill_{index}_{j}", (x, 7.0, 1.15),
            2.4 if j % 2 == 0 else 1.9, 3.0 + (j % 2) * 0.7, hill_mat, 8
        )
        objects.append(hill)

    for j, x in enumerate((-6.0, 6.0)):
        objects.extend(add_tree(f"Tree_{index}_{j}", x, 2.4, 1.0, trunk_mat, leaf_mat))

    # A few scene props add visual context. Keyword selection is intentionally simple.
    description = " ".join([
        safe_text(scene_item.get("title", "")),
        safe_text(scene_item.get("description", "")),
        safe_text(scene_item.get("visual", "")),
    ]).lower()

    if any(word in description for word in ("city", "street", "town", "market", "school")):
        building_mat = make_material(f"Building_{index}", (0.30, 0.38, 0.52))
        for j, x in enumerate((-7, -3.5, 3.5, 7)):
            building = add_cube(
                f"Building_{index}_{j}", (x, 5.4, 1.55),
                (2.0, 1.6, 3.1 + (j % 2) * 0.8), building_mat, 0.08
            )
            objects.append(building)
    elif any(word in description for word in ("space", "planet", "moon", "star")):
        sky_mat = make_material(f"Planet_{index}", (0.22, 0.38, 0.78), emission=0.12)
        objects.append(add_uv_sphere(
            f"Planet_{index}", (4.8, 5.0, 4.0), (1.15, 1.15, 1.15), sky_mat, 16, 10
        ))
        for j in range(7):
            star = add_uv_sphere(
                f"Star_{index}_{j}", (-6 + j * 1.8, 5.2, 4.1 + (j % 3) * 0.55),
                (0.07, 0.07, 0.07), prop_mat, 8, 6
            )
            objects.append(star)
    else:
        # Small rocks and flowers for a storybook outdoor setting.
        for j, x in enumerate((-3.8, 3.8)):
            rock = add_uv_sphere(
                f"Rock_{index}_{j}", (x, 0.8, 0.12),
                (0.38, 0.28, 0.18), hill_mat, 10, 6
            )
            objects.append(rock)

    for obj in objects:
        animate_visibility(obj, start, end, total_frames)
    return objects


# -------------------------------- Camera -------------------------------------

def aim_camera(camera, target):
    direction = Vector(target) - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def add_camera(total_frames, scene):
    bpy.ops.object.camera_add(location=(6.6, -12.5, 5.3))
    camera = bpy.context.object
    camera.name = "CineAI_Cinematic_Camera"
    camera.data.lens = 48
    camera.data.dof.use_dof = False
    scene.camera = camera

    camera.location = (6.6, -12.5, 5.3)
    aim_camera(camera, (0, 0.2, 1.35))
    camera.keyframe_insert(data_path="location", frame=1)
    camera.keyframe_insert(data_path="rotation_euler", frame=1)

    camera.location = (5.0, -11.2, 4.7)
    aim_camera(camera, (0.25, 0.3, 1.35))
    camera.keyframe_insert(data_path="location", frame=total_frames)
    camera.keyframe_insert(data_path="rotation_euler", frame=total_frames)
    return camera


# --------------------------------- Main --------------------------------------

def main():
    args = args_after_separator()
    if len(args) != 6:
        raise RuntimeError("Expected: story.json output.mp4 scene_seconds fps width height")

    story_path = Path(args[0])
    output_path = Path(args[1]).resolve()
    seconds, fps, width, height = map(int, args[2:])

    seconds = clamp(seconds, 2, 12)
    fps = clamp(fps, 6, 24)
    width = clamp(width, 480, 1920)
    height = clamp(height, 270, 1080)

    story = json.loads(story_path.read_text(encoding="utf-8"))
    scenes = (story.get("scenes") or [])[:8]
    if not scenes:
        raise RuntimeError("No scenes supplied in story.json")

    # Clean startup scene.
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)

    scene = bpy.context.scene
    available_engines = {
        item.identifier for item in scene.render.bl_rna.properties["engine"].enum_items
    }
    if "BLENDER_EEVEE_NEXT" in available_engines:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    elif "BLENDER_EEVEE" in available_engines:
        scene.render.engine = "BLENDER_EEVEE"
    else:
        scene.render.engine = "BLENDER_WORKBENCH"

    # CPU-friendly settings: avoid costly cycles, high samples and heavy effects.
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 85 if width >= 1280 else 100
    scene.render.fps = fps
    scene.render.fps_base = 1.0
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False
    scene.render.use_file_extension = True
    scene.render.threads_mode = "FIXED"
    scene.render.threads = max(1, min(4, __import__("os").cpu_count() or 2))

    try:
        scene.eevee.taa_render_samples = 8
        scene.eevee.use_gtao = False
        scene.eevee.use_soft_shadows = False
    except Exception:
        pass

    # Simple color management keeps output consistent across Blender versions.
    try:
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "Medium High Contrast"
        scene.view_settings.exposure = 0
        scene.view_settings.gamma = 1
    except Exception:
        pass

    world = bpy.data.worlds.new("CineAI_World") if not scene.world else scene.world
    scene.world = world
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background")
    if background:
        background.inputs["Color"].default_value = (0.025, 0.035, 0.075, 1)
        background.inputs["Strength"].default_value = 0.55

    # Soft key and fill lights.
    bpy.ops.object.light_add(type="AREA", location=(-3.5, -5.5, 7.0))
    key = bpy.context.object
    key.name = "CineAI_Key_Light"
    key.data.energy = 1050
    key.data.shape = "DISK"
    key.data.size = 6.0
    aim_camera(key, (0, 0, 1.3))

    bpy.ops.object.light_add(type="AREA", location=(5.0, 1.0, 4.5))
    fill = bpy.context.object
    fill.name = "CineAI_Fill_Light"
    fill.data.energy = 480
    fill.data.size = 5.0

    frames_per_scene = max(2, seconds * fps)
    total_frames = frames_per_scene * len(scenes)
    scene.frame_start = 1
    scene.frame_end = total_frames
    add_camera(total_frames, scene)

    palettes = [
        ((0.10, 0.20, 0.31), (0.72, 0.40, 0.24), (0.10, 0.43, 0.55)),
        ((0.13, 0.24, 0.17), (0.76, 0.49, 0.30), (0.45, 0.25, 0.62)),
        ((0.25, 0.16, 0.12), (0.82, 0.58, 0.38), (0.18, 0.38, 0.66)),
        ((0.12, 0.17, 0.29), (0.70, 0.43, 0.28), (0.22, 0.52, 0.36)),
    ]

    for index, item in enumerate(scenes):
        start = index * frames_per_scene + 1
        end = (index + 1) * frames_per_scene
        ground_color, skin_color, shirt_color = palettes[index % len(palettes)]

        skin = make_material(f"SkinMat_{index}", skin_color)
        shirt = make_material(f"ClothesMat_{index}", shirt_color)
        hair = make_material(f"HairMat_{index}", (0.055, 0.035, 0.025))
        trousers = make_material(
            f"TrousersMat_{index}",
            tuple(clamp(c * 0.62 + 0.08, 0, 1) for c in shirt_color)
        )
        shoes = make_material(f"ShoesMat_{index}", (0.045, 0.055, 0.075))
        accent = make_material(f"AccentMat_{index}", (0.95, 0.68, 0.20))

        add_environment(index, start, end, total_frames, item, palettes[index % len(palettes)])
        # Read the renderer's structured action plan. Each planned character gets
        # a separate actor root, so the scene can stage more than one participant.
        plan_root = story.get("action_plan") or {}
        plan_scenes = plan_root.get("scenes", []) if isinstance(plan_root, dict) else []
        plan = plan_scenes[index] if index < len(plan_scenes) and isinstance(plan_scenes[index], dict) else {}
        planned_characters = plan.get("characters") or []
        if not planned_characters:
            planned_characters = [{"character": "hero", "action": "idle", "emotion": "neutral"}]
        # Limit actors to three for Railway CPU rendering.
        planned_characters = planned_characters[:3]
        actor_roots = []
        actor_x = [-2.0, 0.0, 2.0]
        actor_palette = [
            (skin, hair, shirt, trousers, shoes, accent),
            (make_material(f"SkinAlt_{index}", (0.62, 0.36, 0.23)),
             make_material(f"HairAlt_{index}", (0.12, 0.055, 0.025)),
             make_material(f"ClothesAlt_{index}", (0.62, 0.18, 0.20)),
             trousers, shoes, accent),
            (make_material(f"SkinAlt2_{index}", (0.82, 0.58, 0.39)),
             make_material(f"HairAlt2_{index}", (0.20, 0.12, 0.06)),
             make_material(f"ClothesAlt2_{index}", (0.12, 0.32, 0.62)),
             trousers, shoes, accent),
        ]
        for actor_i, character_plan in enumerate(planned_characters):
            mats = actor_palette[actor_i]
            actor = make_character(
                f"{index}_{actor_i}", start, end, actor_x[actor_i],
                mats[0], mats[1], mats[2], mats[3], mats[4], mats[5]
            )[0]
            actor_roots.append(actor)
            animate_visibility(actor, start, end, total_frames)
            action_name = safe_text(character_plan.get("action"), "idle").lower()
            if apply_action and action_name in {"walk", "run", "jump", "talk", "react"}:
                try:
                    apply_action(actor, action_name, start, end,
                                 distance=1.25 if action_name == "run" else 0.65)
                except Exception as exc:
                    print(f"CINEAI_ACTION_WARNING actor={actor_i} action={action_name}: {exc}", flush=True)

        # Add a story prop when the planner detects a lift action.
        prop_plan = plan.get("prop_action") or {}
        if isinstance(prop_plan, dict) and prop_plan.get("action") == "lift":
            car_parts = add_toy_car(index, x=-0.15, y=-0.55, z=0.42)
            for part in car_parts:
                animate_visibility(part, start, end, total_frames)
            if apply_action and actor_roots:
                try:
                    apply_action(actor_roots[0], "lift", start, end, target=car_parts[0])
                except Exception as exc:
                    print(f"CINEAI_PROP_WARNING scene={index}: {exc}", flush=True)

        print(
            f"CINEAI_SCENE_PLAN index={index + 1} camera={plan.get('camera', 'medium')} "
            f"actors={len(actor_roots)} prop={bool(prop_plan)}",
            flush=True,
        )

        # Scene heading is a 3D title placed above the environment.
        title_text = safe_text(item.get("title"), f"Scene {index + 1}")[:54]
        title_data = bpy.data.curves.new(f"SceneTitleCurve_{index}", "FONT")
        title_data.body = title_text
        title_data.size = 0.34
        title_data.extrude = 0.002
        title_obj = bpy.data.objects.new(f"SceneTitle_{index}", title_data)
        bpy.context.collection.objects.link(title_obj)
        title_obj.location = (-4.9, -0.55, 3.55)
        title_obj.rotation_euler = (math.radians(72), 0, 0)
        title_data.materials.append(
            make_material(f"TitleMat_{index}", (1.0, 0.83, 0.48), emission=0.22)
        )
        animate_visibility(title_obj, start, end, total_frames)

        # Small subtitle, if the story engine provides a short description.
        subtitle = safe_text(item.get("description"), "")[:95]
        if subtitle:
            subtitle_data = bpy.data.curves.new(f"SubtitleCurve_{index}", "FONT")
            subtitle_data.body = subtitle
            subtitle_data.size = 0.16
            subtitle_obj = bpy.data.objects.new(f"SceneSubtitle_{index}", subtitle_data)
            bpy.context.collection.objects.link(subtitle_obj)
            subtitle_obj.location = (-4.9, -0.50, 3.22)
            subtitle_obj.rotation_euler = (math.radians(72), 0, 0)
            subtitle_data.materials.append(
                make_material(f"SubtitleMat_{index}", (0.92, 0.93, 0.98), emission=0.12)
            )
            animate_visibility(subtitle_obj, start, end, total_frames)

    # Keyframe interpolation and render output.
    for obj in bpy.data.objects:
        linearize_animation(obj)

    scene.frame_set(1)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(output_path)
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
    scene.render.ffmpeg.ffmpeg_preset = "REALTIME"
    scene.render.ffmpeg.audio_codec = "AAC"

    # Disable expensive compositor and motion blur unless explicitly configured.
    scene.use_nodes = False
    try:
        scene.render.use_motion_blur = False
    except Exception:
        pass

    print(
        "CINEAI_RENDER_START",
        f"scenes={len(scenes)}",
        f"frames={total_frames}",
        f"resolution={scene.render.resolution_x}x{scene.render.resolution_y}",
        f"fps={fps}",
        flush=True,
    )
    bpy.ops.render.render(animation=True)
    print("CINEAI_BLENDER_RENDER_COMPLETE", str(output_path), flush=True)


if __name__ == "__main__":
    main()
