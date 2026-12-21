# This file is executed by Blender, not by the normal CineAI Python process.
import bpy
import json
import math
import sys
from pathlib import Path
from mathutils import Vector


def args_after_separator():
    if "--" not in sys.argv:
        raise RuntimeError("Expected arguments after Blender -- separator")
    return sys.argv[sys.argv.index("--") + 1:]


def material(name, color, roughness=0.82, emission=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
        bsdf.inputs["Roughness"].default_value = roughness
        if emission:
            bsdf.inputs["Emission Color"].default_value = (*color, 1.0)
            bsdf.inputs["Emission Strength"].default_value = emission
    return mat


def add_cube(name, location, scale, mat, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Soft edges", "BEVEL")
        mod.width = bevel
        mod.segments = 1
    return obj


def add_sphere(name, location, scale, mat):
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=12, ring_count=6, radius=1, location=location
    )
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    obj.data.materials.append(mat)
    bpy.ops.object.shade_smooth()
    return obj


def add_character(prefix, x, ground_z, body_mat, skin_mat, accent_mat):
    # A deliberately stylized, low-poly placeholder character.
    body = add_sphere(
        prefix + "_body", (x, 0, ground_z + 1.25), (0.42, 0.30, 0.62), body_mat
    )
    head = add_sphere(
        prefix + "_head", (x, -0.01, ground_z + 2.05), (0.34, 0.32, 0.36), skin_mat
    )
    left_leg = add_cube(
        prefix + "_left_leg", (x - 0.16, 0, ground_z + 0.48),
        (0.18, 0.22, 0.78), accent_mat, 0.06
    )
    right_leg = add_cube(
        prefix + "_right_leg", (x + 0.16, 0, ground_z + 0.48),
        (0.18, 0.22, 0.78), accent_mat, 0.06
    )
    left_arm = add_cube(
        prefix + "_left_arm", (x - 0.48, 0, ground_z + 1.25),
        (0.17, 0.20, 0.72), skin_mat, 0.05
    )
    right_arm = add_cube(
        prefix + "_right_arm", (x + 0.48, 0, ground_z + 1.25),
        (0.17, 0.20, 0.72), skin_mat, 0.05
    )

    # Gentle walk-cycle movement using keyframed limb rotation.
    for frame, angle in ((1, -0.28), (12, 0.28), (24, -0.28)):
        left_leg.rotation_euler[1] = angle
        right_leg.rotation_euler[1] = -angle
        left_arm.rotation_euler[1] = -angle
        right_arm.rotation_euler[1] = angle
        for obj in (left_leg, right_leg, left_arm, right_arm):
            obj.keyframe_insert(data_path="rotation_euler", frame=frame)
    return [body, head, left_leg, right_leg, left_arm, right_arm]


def animate_visibility(objects, start_frame, end_frame, total_frames):
    for obj in objects:
        obj.hide_render = True
        obj.keyframe_insert(data_path="hide_render", frame=1)
        obj.hide_render = False
        obj.keyframe_insert(data_path="hide_render", frame=start_frame)
        obj.hide_render = False
        obj.keyframe_insert(data_path="hide_render", frame=end_frame)
        obj.hide_render = True
        obj.keyframe_insert(data_path="hide_render", frame=min(total_frames, end_frame + 1))


def add_text(text, location, size, mat, name):
    curve = bpy.data.curves.new(name=name, type="FONT")
    curve.body = text[:70]
    curve.size = size
    curve.extrude = 0.002
    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = (math.radians(72), 0, 0)
    obj.data.materials.append(mat)
    return obj


def main():
    args = args_after_separator()
    if len(args) != 6:
        raise RuntimeError(
            "Expected: story.json output.mp4 scene_seconds fps width height"
        )

    story_path = Path(args[0])
    output_path = Path(args[1]).resolve()
    scene_seconds, fps, width, height = map(int, args[2:])

    story = json.loads(story_path.read_text(encoding="utf-8"))
    scenes = story.get("scenes") or []
    if not scenes:
        raise RuntimeError("The screenplay contains no scenes.")

    # Clear the startup scene.
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)

    scene = bpy.context.scene
    # Select a render engine supported by the installed Blender version.
    available_engines = {
        item.identifier
        for item in scene.render.bl_rna.properties["engine"].enum_items
    }
    if "BLENDER_EEVEE_NEXT" in available_engines:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    elif "BLENDER_EEVEE" in available_engines:
        scene.render.engine = "BLENDER_EEVEE"
    elif "BLENDER_WORKBENCH" in available_engines:
        scene.render.engine = "BLENDER_WORKBENCH"
    else:
        raise RuntimeError(
            "No supported Eevee or Workbench render engine is available in this Blender build."
        )
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 85
    scene.render.fps = fps
    scene.frame_start = 1
    frames_per_scene = max(1, scene_seconds * fps)
    total_frames = frames_per_scene * len(scenes)
    scene.frame_end = total_frames
    scene.render.image_settings.color_mode = "RGB"
    scene.render.film_transparent = False
    scene.render.filepath = str(output_path)
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
    scene.render.ffmpeg.ffmpeg_preset = "REALTIME"

    # CPU-friendly settings for small Railway containers.
    try:
        scene.eevee.taa_render_samples = 8
    except Exception:
        pass
    try:
        scene.eevee.use_gtao = False
        scene.eevee.use_soft_shadows = False
    except Exception:
        pass
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 2
    scene.render.resolution_percentage = 85

    world = bpy.data.worlds.new("CineAI World") if not scene.world else scene.world
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (
        0.035, 0.045, 0.085, 1
    )
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.7

    # Shared cinematic lighting.
    bpy.ops.object.light_add(type="AREA", location=(1, -5, 8))
    key_light = bpy.context.object
    key_light.name = "CineAI_Key_Light"
    key_light.data.energy = 1800
    key_light.data.shape = "DISK"
    key_light.data.size = 7
    key_light.rotation_euler = (math.radians(25), 0, math.radians(10))

    bpy.ops.object.light_add(type="AREA", location=(-5, 1, 5))
    fill_light = bpy.context.object
    fill_light.name = "CineAI_Fill_Light"
    fill_light.data.energy = 900
    fill_light.data.size = 6
    fill_light.rotation_euler = (math.radians(35), 0, math.radians(-35))

    # Camera with a gentle animated cinematic push-in.
    bpy.ops.object.camera_add(location=(8, -13, 7))
    camera = bpy.context.object
    camera.name = "CineAI_Camera"
    camera.data.lens = 42
    scene.camera = camera

    def point_camera(target):
        direction = Vector(target) - camera.location
        camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    point_camera((0, 0, 1.2))
    camera.keyframe_insert(data_path="location", frame=1)
    camera.keyframe_insert(data_path="rotation_euler", frame=1)
    camera.location = (6.8, -11.5, 5.8)
    point_camera((0, 0, 1.2))
    camera.keyframe_insert(data_path="location", frame=total_frames)
    camera.keyframe_insert(data_path="rotation_euler", frame=total_frames)

    palette = [
        ((0.10, 0.23, 0.34), (0.85, 0.48, 0.22), (0.12, 0.52, 0.48)),
        ((0.18, 0.16, 0.32), (0.78, 0.35, 0.28), (0.30, 0.42, 0.75)),
        ((0.12, 0.28, 0.20), (0.80, 0.62, 0.30), (0.28, 0.52, 0.30)),
        ((0.28, 0.18, 0.12), (0.72, 0.42, 0.25), (0.55, 0.34, 0.22)),
    ]

    for index, item in enumerate(scenes):
        start = index * frames_per_scene + 1
        end = (index + 1) * frames_per_scene
        title = str(item.get("title", f"Scene {index + 1}"))
        description = str(item.get("description", ""))
        prompt = str(item.get("visual_prompt", ""))

        ground_color, skin_color, accent_color = palette[index % len(palette)]
        ground_mat = material(f"Ground_{index}", ground_color)
        skin_mat = material(f"Skin_{index}", skin_color)
        body_mat = material(f"Clothing_{index}", accent_color)
        accent_mat = material(
            f"CharacterAccent_{index}",
            tuple(min(1.0, c * 0.72 + 0.18) for c in accent_color),
        )
        mountain_mat = material(
            f"Mountain_{index}",
            tuple(min(1, c * 0.68 + 0.08) for c in ground_color),
        )
        title_mat = material(
            f"Title_{index}", (0.95, 0.86, 0.62), emission=0.25
        )

        env_objects = []
        env_objects.append(
            add_cube(
                f"Ground_{index}",
                (0, 0, -0.15),
                (24, 18, 0.3),
                ground_mat,
            )
        )

        # Distant stylized mountains / skyline.
        for m in range(4):
            x = -9 + m * 4.5
            bpy.ops.mesh.primitive_cone_add(
                vertices=6,
                radius1=2.4,
                radius2=0.0,
                depth=3.0 + (m % 3) * 0.8,
                location=(x, 5.5, 1.2),
            )
            mountain = bpy.context.object
            mountain.name = f"Backdrop_{index}_{m}"
            mountain.data.materials.append(mountain_mat)
            env_objects.append(mountain)

        # A few simple props to give each scene depth.
        for p in range(2):
            tree_x = -5 + p * 5
            trunk_mat = material(
                f"Trunk_{index}_{p}", (0.22, 0.12, 0.07)
            )
            leaf_mat = material(
                f"Leaves_{index}_{p}", (0.08, 0.32, 0.20)
            )
            trunk = add_cube(
                f"TreeTrunk_{index}_{p}",
                (tree_x, 2.2, 0.75),
                (0.25, 0.25, 1.5),
                trunk_mat,
            )
            leaves = add_sphere(
                f"TreeLeaves_{index}_{p}",
                (tree_x, 2.2, 1.8),
                (0.9, 0.8, 1.0),
                leaf_mat,
            )
            env_objects.extend([trunk, leaves])

        character_objects = add_character(
            f"Character_{index}",
            x=-1.2,
            ground_z=0,
            body_mat=body_mat,
            skin_mat=skin_mat,
            accent_mat=accent_mat,
        )

        # Character crosses a short distance during this scene.
        for obj in character_objects:
            obj.location.x = -1.2
            obj.keyframe_insert(data_path="location", frame=start)
            obj.location.x = 1.2
            obj.keyframe_insert(data_path="location", frame=end)

        label = add_text(
            title,
            (-4.8, -0.8, 3.3),
            0.55,
            title_mat,
            f"SceneTitle_{index}",
        )
        env_objects.append(label)

        # Add a subtle floating light/orb as a cinematic accent.
        orb_mat = material(
            f"OrbMat_{index}", (0.25, 0.65, 1.0), emission=1.5
        )
        orb = add_sphere(
            f"FloatingOrb_{index}",
            (3.0, 0.0, 2.8),
            (0.32, 0.32, 0.32),
            orb_mat,
        )
        orb.keyframe_insert(data_path="location", frame=start)
        orb.location.z = 3.4
        orb.keyframe_insert(data_path="location", frame=end)
        env_objects.append(orb)

        animate_visibility(
            env_objects + character_objects,
            start,
            end,
            total_frames,
        )

    # Smooth interpolation for camera and character movement.
    for obj in bpy.data.objects:
        animation = obj.animation_data
        if animation and animation.action:
            for curve in animation.action.fcurves:
                for key in curve.keyframe_points:
                    key.interpolation = "BEZIER"

    scene.frame_set(1)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.render.render(animation=True)
    print("CINEAI_BLENDER_RENDER_COMPLETE", str(output_path))


if __name__ == "__main__":
    main()
