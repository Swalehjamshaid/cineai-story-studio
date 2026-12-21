# Executed by Blender's Python runtime.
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

def mat(name, color, roughness=0.8, emission=0.0):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*color, 1)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*color, 1)
        bsdf.inputs["Roughness"].default_value = roughness
        if emission:
            bsdf.inputs["Emission Color"].default_value = (*color, 1)
            bsdf.inputs["Emission Strength"].default_value = emission
    return m

def sphere(name, loc, scale, material):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=1, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    obj.data.materials.append(material)
    for poly in obj.data.polygons:
        poly.use_smooth = True
    return obj

def cube(name, loc, scale, material, bevel=0.06):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(material)
    if bevel:
        mod = obj.modifiers.new("Rounded edges", "BEVEL")
        mod.width = bevel
        mod.segments = 2
    return obj

def key_linear(obj):
    ad = obj.animation_data
    if ad and ad.action:
        for fc in ad.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "BEZIER"

def character(index, start, end, x, body_mat, skin_mat, trim_mat):
    # A deliberately stylized full-body character with independently animated limbs.
    torso = sphere(f"Hero_{index}_torso", (x, 0, 1.42), (0.43, 0.29, 0.62), body_mat)
    head = sphere(f"Hero_{index}_head", (x, -0.015, 2.18), (0.34, 0.33, 0.36), skin_mat)
    hair = sphere(f"Hero_{index}_hair", (x, 0.0, 2.43), (0.35, 0.33, 0.16), trim_mat)
    legs = []
    arms = []
    for side, sign in (("L", -1), ("R", 1)):
        leg = cube(f"Hero_{index}_{side}_leg", (x + sign*0.16, 0, 0.48), (0.19, 0.23, 0.82), trim_mat)
        arm = cube(f"Hero_{index}_{side}_arm", (x + sign*0.49, 0, 1.48), (0.18, 0.22, 0.72), skin_mat)
        legs.append(leg); arms.append(arm)
    # Swing around approximate hip/shoulder pivots and move the character across frame.
    for frame, phase in ((start, -0.35), ((start+end)//2, 0.35), (end, -0.35)):
        legs[0].rotation_euler[1] = phase
        legs[1].rotation_euler[1] = -phase
        arms[0].rotation_euler[1] = -phase * 0.8
        arms[1].rotation_euler[1] = phase * 0.8
        for obj in legs + arms:
            obj.keyframe_insert("rotation_euler", frame=frame)
    for obj in (torso, head, hair, *legs, *arms):
        obj.location.x = x - 0.9
        obj.keyframe_insert("location", frame=start)
        obj.location.x = x + 0.9
        obj.keyframe_insert("location", frame=end)
    return [torso, head, hair] + legs + arms

def main():
    args = args_after_separator()
    if len(args) != 6:
        raise RuntimeError("Expected story.json output.mp4 scene_seconds fps width height")
    story_path, output_path = Path(args[0]), Path(args[1]).resolve()
    seconds, fps, width, height = map(int, args[2:])
    story = json.loads(story_path.read_text(encoding="utf-8"))
    scenes = (story.get("scenes") or [])[:6]
    if not scenes:
        raise RuntimeError("No scenes supplied.")
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    scene = bpy.context.scene
    engines = {e.identifier for e in scene.render.bl_rna.properties["engine"].enum_items}
    scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engines else (
        "BLENDER_EEVEE" if "BLENDER_EEVEE" in engines else "BLENDER_WORKBENCH"
    )
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.frame_start = 1
    frames_per_scene = max(2, seconds * fps)
    total_frames = frames_per_scene * len(scenes)
    scene.frame_end = total_frames
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
    scene.render.ffmpeg.ffmpeg_preset = "REALTIME"
    scene.render.filepath = str(output_path)
    try:
        scene.eevee.taa_render_samples = 8
        scene.eevee.use_gtao = False
        scene.eevee.use_soft_shadows = False
    except Exception:
        pass
    scene.render.threads_mode = "FIXED"
    scene.render.threads = 2
    world = bpy.data.worlds.new("CineAI World") if not scene.world else scene.world
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.025, 0.035, 0.075, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.65

    bpy.ops.object.light_add(type="AREA", location=(0, -5, 8))
    key = bpy.context.object
    key.data.energy = 1500
    key.data.shape = "DISK"
    key.data.size = 7
    key.rotation_euler = (math.radians(25), 0, 0)
    bpy.ops.object.light_add(type="AREA", location=(-5, 1, 5))
    fill = bpy.context.object
    fill.data.energy = 650
    fill.data.size = 6

    bpy.ops.object.camera_add(location=(7, -13, 6))
    camera = bpy.context.object
    camera.data.lens = 48
    scene.camera = camera
    def aim(target):
        camera.rotation_euler = (Vector(target)-camera.location).to_track_quat("-Z", "Y").to_euler()
    aim((0, 0, 1.3))
    camera.keyframe_insert("location", frame=1)
    camera.keyframe_insert("rotation_euler", frame=1)
    camera.location = (5.8, -11.5, 5.0)
    aim((0.2, 0, 1.25))
    camera.keyframe_insert("location", frame=total_frames)
    camera.keyframe_insert("rotation_euler", frame=total_frames)

    palettes = [
        ((0.10,0.20,0.31),(0.72,0.40,0.24),(0.10,0.43,0.55)),
        ((0.13,0.24,0.17),(0.76,0.49,0.30),(0.45,0.25,0.62)),
        ((0.25,0.16,0.12),(0.82,0.58,0.38),(0.18,0.38,0.66)),
        ((0.12,0.17,0.29),(0.70,0.43,0.28),(0.22,0.52,0.36)),
    ]
    for i, item in enumerate(scenes):
        start, end = i*frames_per_scene+1, (i+1)*frames_per_scene
        ground_c, skin_c, clothes_c = palettes[i % len(palettes)]
        ground_m = mat(f"GroundMat_{i}", ground_c)
        skin_m = mat(f"SkinMat_{i}", skin_c)
        clothes_m = mat(f"ClothesMat_{i}", clothes_c)
        trim_m = mat(f"TrimMat_{i}", tuple(min(1,c*0.7+0.2) for c in clothes_c))
        mountain_m = mat(f"MountainMat_{i}", tuple(min(1,c*0.7+0.08) for c in ground_c))
        ground = cube(f"Ground_{i}", (0,0,-0.2), (24,18,0.4), ground_m, 0)
        for j in range(4):
            bpy.ops.mesh.primitive_cone_add(vertices=7, radius1=2.2, radius2=0,
                depth=3.2+(j%2)*0.7, location=(-8+j*5,5.5,1.3))
            bpy.context.object.data.materials.append(mountain_m)
        # Scene props: stylized trees.
        trunk_m = mat(f"TrunkMat_{i}", (0.20,0.10,0.055))
        leaf_m = mat(f"LeafMat_{i}", (0.06,0.30,0.16))
        for j, tx in enumerate((-5, 5)):
            cube(f"TreeTrunk_{i}_{j}", (tx,2,0.8), (0.25,0.25,1.6), trunk_m)
            sphere(f"TreeCanopy_{i}_{j}", (tx,2,1.9), (0.95,0.85,1.05), leaf_m)
        hero = character(i, start, end, 0, clothes_m, skin_m, trim_m)
        # Scene objects appear only during their own scene.
        for obj in [ground] + hero:
            obj.hide_render = True
            obj.keyframe_insert("hide_render", frame=1)
            obj.hide_render = False
            obj.keyframe_insert("hide_render", frame=start)
            obj.hide_render = False
            obj.keyframe_insert("hide_render", frame=end)
            if end < total_frames:
                obj.hide_render = True
                obj.keyframe_insert("hide_render", frame=end+1)
        # Keep props and backdrop visible; use scene title as a small overlay.
        title_curve = bpy.data.curves.new(f"TitleCurve_{i}", "FONT")
        title_curve.body = str(item.get("title", f"Scene {i+1}"))[:48]
        title_curve.size = 0.38
        title_obj = bpy.data.objects.new(f"SceneTitle_{i}", title_curve)
        bpy.context.collection.objects.link(title_obj)
        title_obj.location = (-4.8,-0.9,3.4)
        title_obj.rotation_euler = (math.radians(72),0,0)
        title_curve.materials.append(mat(f"TitleMat_{i}", (0.95,0.85,0.62), emission=0.3))
    for obj in bpy.data.objects:
        key_linear(obj)
    scene.frame_set(1)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.render.render(animation=True)
    print("CINEAI_BLENDER_RENDER_COMPLETE", str(output_path))

if __name__ == "__main__":
    main()
