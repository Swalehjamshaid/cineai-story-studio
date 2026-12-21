# CineAI Story Studio - character-aware Blender scene renderer
# CLI:
# blender -b --python blender_scene.py -- story.json output.mp4 scene_seconds fps width height

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def cli_args():
    if "--" not in sys.argv:
        raise RuntimeError("Expected arguments after Blender -- separator")
    return sys.argv[sys.argv.index("--") + 1:]


def clamp(value, low, high):
    return max(low, min(high, value))


def material(name, color, roughness=0.7, emission=0.0, metallic=0.0):
    mat = bpy.data.materials.new(name)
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


def sphere(name, loc, scale, mat, parent=None, segments=20, rings=12):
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


def cylinder(name, loc, radius, depth, mat, vertices=20):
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


def animate_visible(obj, start, end, total):
    # Key visibility on each child because hiding an Empty does not hide its children.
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
        if end < total:
            current.hide_render = True
            current.keyframe_insert(data_path="hide_render", frame=end + 1)


def parent_to(obj, root, local):
    obj.parent = root
    obj.location = local
    return obj


def make_puppy(name, x, y, z, start, end):
    """Create a recognizable stylized four-legged golden puppy with floppy ears."""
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

    for side in (-1, 1):
        eye = sphere(f"{name}_Eye_{side}", (0, 0, 0), (0.055, 0.045, 0.07), dark)
        parent_to(eye, root, (0.83, side * 0.235, 1.08))
        ear = sphere(f"{name}_FloppyEar_{side}", (0, 0, 0), (0.16, 0.12, 0.30), gold)
        parent_to(ear, root, (0.53, side * 0.30, 0.93))
        ear.rotation_euler[1] = -0.35
        ear_inside = sphere(f"{name}_EarInner_{side}", (0, 0, 0), (0.095, 0.035, 0.20), inner)
        parent_to(ear_inside, root, (0.54, side * 0.395, 0.93))
        ear_inside.rotation_euler[1] = -0.35

    collar = cylinder(f"{name}_RedCollar", (0, 0, 0), 0.255, 0.09, red, 32)
    parent_to(collar, root, (0.42, 0, 0.88))
    collar.rotation_euler[1] = math.pi / 2
    tag = sphere(f"{name}_SilverTag", (0, 0, 0), (0.07, 0.035, 0.09), silver)
    parent_to(tag, root, (0.43, -0.285, 0.79))

    legs = []
    for lx in (0.36, -0.38):
        for side in (-1, 1):
            leg = sphere(
                f"{name}_Leg_{lx}_{side}", (0, 0, 0),
                (0.13, 0.13, 0.31), gold
            )
            parent_to(leg, root, (lx, side * 0.22, 0.28))
            paw = sphere(
                f"{name}_Paw_{lx}_{side}", (0, 0, 0),
                (0.17, 0.14, 0.10), light
            )
            parent_to(paw, root, (lx + 0.04, side * 0.22, 0.09))
            legs.append(leg)

    tail = sphere(f"{name}_Tail", (0, 0, 0), (0.29, 0.12, 0.12), gold)
    parent_to(tail, root, (-0.60, 0, 0.79))
    tail.rotation_euler[1] = -0.55

    # A small shiver and tail wag; motion is deliberately readable at preview FPS.
    for frame, tilt in ((start, -0.08), ((start + end)//2, 0.08), (end, -0.08)):
        key_rotation(root, frame, (0, tilt, 0))
        key_rotation(tail, frame, (0, -0.55 + (0.55 if frame == (start + end)//2 else -0.25), 0))
    for i, leg in enumerate(legs):
        for frame, angle in ((start, -0.08), ((start + end)//2, 0.08), (end, -0.08)):
            key_rotation(leg, frame, (0, angle if i % 2 == 0 else -angle, 0))

    animate_visible(root, start, end, end)
    return root


def make_girl(name, x, y, z, start, end):
    """Create a recognizable child in a yellow raincoat with boots and red umbrella."""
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
        curl = sphere(f"{name}_Curl_{side}", (0, 0, 0), (0.16, 0.15, 0.17), hair)
        parent_to(curl, root, (0.02, side * 0.25, 1.91))
        eye = sphere(f"{name}_Eye_{side}", (0, 0, 0), (0.035, 0.025, 0.045), dark)
        parent_to(eye, root, (0.13, side * 0.19, 1.84))

    legs = []
    for side in (-1, 1):
        leg = cylinder(f"{name}_Leg_{side}", (0, 0, 0), 0.085, 0.48, skin)
        parent_to(leg, root, (-0.02, side * 0.16, 0.40))
        boot = cube(f"{name}_BlueBoot_{side}", (0, 0, 0), (0.22, 0.30, 0.20), blue)
        parent_to(boot, root, (0.06, side * 0.16, 0.13))
        legs.append(leg)

    # Arms and umbrella are parented to the girl's root for a stable held-prop pose.
    arm = cylinder(f"{name}_UmbrellaArm", (0, 0, 0), 0.075, 0.55, yellow)
    parent_to(arm, root, (0.34, -0.02, 1.30))
    arm.rotation_euler[1] = -0.65
    shaft = cylinder(f"{name}_UmbrellaShaft", (0, 0, 0), 0.025, 1.35, dark)
    parent_to(shaft, root, (0.75, -0.03, 2.30))
    canopy = cone(f"{name}_RedUmbrellaCanopy", (0, 0, 0), 0.92, 0.30, red)
    parent_to(canopy, root, (0.75, -0.03, 2.95))
    canopy.rotation_euler[0] = math.pi
    for frame, angle in ((start, 0.0), (end, -0.12)):
        key_rotation(root, frame, (0, angle, 0))
    animate_visible(root, start, end, end)
    return root


def add_rain(start, end, count=100):
    rain_mat = material("RainBlueWhite", (0.55, 0.72, 0.95), emission=0.35)
    for i in range(count):
        x = -7 + (i % 20) * 0.72
        y = -1.0 + ((i * 7) % 12) * 0.55
        z = 2.2 + (i % 9) * 0.55
        drop = cylinder(f"RainDrop_{i}", (x, y, z), 0.012, 0.28, rain_mat, 6)
        drop.rotation_euler[0] = math.radians(12)
        key_location(drop, start, (x, y, z))
        key_location(drop, end, (x - 0.25, y, z - 2.4))
        animate_visible(drop, start, end, end)


def add_street_environment(index, start, end):
    asphalt = material(f"WetStreet_{index}", (0.035, 0.055, 0.09), 0.18, metallic=0.25)
    wall = material(f"AlleyWall_{index}", (0.075, 0.09, 0.16), 0.85)
    pink = material(f"NeonPink_{index}", (0.95, 0.025, 0.32), emission=2.2)
    teal = material(f"NeonTeal_{index}", (0.02, 0.75, 0.85), emission=2.0)
    metal = material(f"AwningMetal_{index}", (0.12, 0.15, 0.19), 0.35, metallic=0.65)
    ground = cube(f"RainyAlleyGround_{index}", (0, 1, -0.22), (18, 18, 0.4), asphalt, 0)
    cube(f"AlleyLeftWall_{index}", (-7.8, 3, 2.2), (1, 14, 5), wall, 0)
    cube(f"AlleyRightWall_{index}", (7.8, 3, 2.2), (1, 14, 5), wall, 0)
    cube(f"Awning_{index}", (-2.7, -0.1, 2.3), (3.2, 2.2, 0.16), metal, 0.04)
    cube(f"NeonPinkSign_{index}", (-6.9, 0.2, 3.0), (0.12, 1.6, 0.75), pink, 0.02)
    cube(f"NeonTealSign_{index}", (6.9, 1.0, 3.1), (0.12, 1.8, 0.7), teal, 0.02)
    for j, x in enumerate((-5.0, 4.7)):
        puddle = cylinder(f"Puddle_{index}_{j}", (x, -1.2, 0.015), 0.75, 0.018,
                          teal if j else pink, 48)
        puddle.scale.y = 0.42
    boxmat = material(f"Cardboard_{index}", (0.30, 0.16, 0.065))
    cube(f"CardboardBox_{index}", (-3.4, -0.9, 0.22), (1.1, 0.8, 0.42), boxmat, 0.03)
    add_rain(start, end, 90)
    return ground


def add_home_environment(index):
    floor = material(f"HomeFloor_{index}", (0.34, 0.19, 0.10), 0.8)
    wall = material(f"HomeWall_{index}", (0.88, 0.65, 0.39), 0.9)
    rug = material(f"HomeRug_{index}", (0.55, 0.12, 0.08), 0.9)
    sofa = material(f"HomeSofa_{index}", (0.22, 0.30, 0.42), 0.85)
    window = material(f"WindowNight_{index}", (0.025, 0.06, 0.13), emission=0.25)
    cube(f"HomeFloor_{index}", (0, 1, -0.22), (16, 14, 0.4), floor, 0)
    cube(f"HomeBackWall_{index}", (0, 6.5, 2.4), (16, 0.3, 5), wall, 0)
    cube(f"HomeSideWall_{index}", (-7.8, 1.5, 2.4), (0.3, 10, 5), wall, 0)
    cube(f"HomeWindow_{index}", (2.7, 6.28, 2.9), (3.0, 0.08, 2.0), window, 0.03)
    cube(f"HomeRug_{index}", (0, -0.4, 0.015), (5.5, 3.4, 0.06), rug, 0.12)
    cube(f"HomeSofaBase_{index}", (-4.5, 2.0, 0.65), (2.7, 1.1, 0.7), sofa, 0.18)
    cube(f"HomeSofaBack_{index}", (-4.5, 2.45, 1.35), (2.7, 0.35, 1.2), sofa, 0.18)
    # Warm fireplace glow represented by an emissive firebox and orange area light.
    fire = material(f"FireGlow_{index}", (1.0, 0.24, 0.025), emission=3.0)
    cube(f"FireplaceOpening_{index}", (5.2, 6.25, 1.1), (1.7, 0.08, 1.5), fire, 0.04)
    return floor


def add_camera(scene, total_frames, scene_count):
    bpy.ops.object.camera_add(location=(5.8, -10.8, 5.2))
    cam = bpy.context.object
    cam.name = "CineAI_Story_Camera"
    cam.data.lens = 48
    scene.camera = cam
    for frame, loc, target in (
        (1, (5.8, -10.8, 5.2), (0, 0.6, 1.2)),
        (total_frames, (3.8, -9.2, 4.0), (0.2, 0.8, 1.2)),
    ):
        cam.location = loc
        direction = Vector(target) - cam.location
        cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        cam.keyframe_insert(data_path="location", frame=frame)
        cam.keyframe_insert(data_path="rotation_euler", frame=frame)
    return cam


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
    scenes = (story.get("scenes") or [])[:8]
    if not scenes:
        raise RuntimeError("No scenes supplied in story.json")

    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    scene = bpy.context.scene

    engines = {item.identifier for item in scene.render.bl_rna.properties["engine"].enum_items}
    if "BLENDER_EEVEE_NEXT" in engines:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    elif "BLENDER_EEVEE" in engines:
        scene.render.engine = "BLENDER_EEVEE"
    else:
        scene.render.engine = "BLENDER_WORKBENCH"

    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.render.image_settings.color_mode = "RGB"
    scene.render.threads_mode = "FIXED"
    scene.render.threads = max(1, min(4, os.cpu_count() or 2))
    try:
        scene.eevee.taa_render_samples = 8
    except Exception:
        pass

    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "Medium High Contrast"
    world = bpy.data.worlds.new("CineAI_World") if not scene.world else scene.world
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.012, 0.02, 0.055, 1)
        bg.inputs["Strength"].default_value = 0.45

    bpy.ops.object.light_add(type="AREA", location=(-3, -4, 7))
    key = bpy.context.object
    key.data.energy = 1250
    key.data.shape = "DISK"
    key.data.size = 6
    bpy.ops.object.light_add(type="AREA", location=(4, 2, 5))
    fill = bpy.context.object
    fill.data.energy = 600
    fill.data.size = 5

    frames_per_scene = max(2, seconds * fps)
    total_frames = frames_per_scene * len(scenes)
    scene.frame_start = 1
    scene.frame_end = total_frames
    add_camera(scene, total_frames, len(scenes))

    for index, item in enumerate(scenes):
        start = index * frames_per_scene + 1
        end = (index + 1) * frames_per_scene
        description = " ".join(
            str(item.get(k, "")) for k in ("title", "description", "visual", "visual_prompt")
        ).lower()
        is_home = any(word in description for word in ("home", "living room", "fireplace", "indoors"))
        if is_home:
            add_home_environment(index)
        else:
            add_street_environment(index, start, end)

        # For Rainy Paws, explicitly stage the puppy and girl. For other stories,
        # this renderer remains a stylized prototype and can be extended with assets.
        if any(word in description for word in ("puppy", "pip", "dog", "paws", "rain")):
            puppy = make_puppy(f"Scene{index+1}_Pip", -1.6 if not is_home else -0.8, -1.0, 0, start, end)
            if is_home:
                girl = make_girl(f"Scene{index+1}_Lila", 1.2, -0.8, 0, start, end)
                # Lila leans slightly toward Pip in the home scene.
                key_rotation(girl, start, (0, 0.0, 0))
                key_rotation(girl, end, (0, -0.10, 0))
            else:
                # Pip's body gently trembles under the rain.
                key_rotation(puppy, start, (0, -0.08, 0))
                key_rotation(puppy, end, (0, 0.08, 0))
                girl = make_girl(f"Scene{index+1}_Lila", 2.0, -0.7, 0, start, end)
        else:
            # Generic fallback for stories that do not describe a puppy.
            fallback_mat = material(f"FallbackActor_{index}", (0.25, 0.48, 0.72))
            sphere(f"FallbackActor_{index}", (0, 0, 1.0), (0.45, 0.35, 0.9), fallback_mat)

        title = str(item.get("title") or f"Scene {index+1}")[:48]
        text_data = bpy.data.curves.new(f"SceneTitle_{index}", "FONT")
        text_data.body = title
        text_data.size = 0.32
        text_obj = bpy.data.objects.new(f"SceneTitle_{index}", text_data)
        bpy.context.collection.objects.link(text_obj)
        text_obj.location = (-5.5, -0.8, 4.3)
        text_obj.rotation_euler = (math.radians(75), 0, 0)
        text_data.materials.append(material(f"TitleMat_{index}", (1.0, 0.82, 0.48), emission=0.4))
        animate_visible(text_obj, start, end, total_frames)

        print(
            f"CINEAI_SCENE_READY index={index+1} title={title!r} "
            f"setting={'home' if is_home else 'street'}",
            flush=True,
        )

    for obj in bpy.data.objects:
        anim = obj.animation_data
        if anim and anim.action:
            try:
                for curve in anim.action.fcurves:
                    for point in curve.keyframe_points:
                        point.interpolation = "BEZIER"
                        point.handle_left_type = "AUTO_CLAMPED"
                        point.handle_right_type = "AUTO_CLAMPED"
            except Exception:
                pass

    scene.frame_set(1)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(output_path)
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
    scene.render.ffmpeg.ffmpeg_preset = "REALTIME"
    scene.render.ffmpeg.audio_codec = "AAC"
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
