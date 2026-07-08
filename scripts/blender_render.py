"""Blender-side scene assembly + Cycles render. Runs inside Blender only:

    blender --background --factory-startup --python scripts/blender_render.py -- \
        --scene out/scene.json --glb out/model.glb --out out/render.png \
        --samples 64 --resolution 1280x720 --denoise

Everything is scripted from the scene graph — no hand-authored .blend files
(spec §5). Node names produced by hugostrange.geometry.build (wall__L1__W1,
floor__L1__R2, roof__L1) drive the default material palette; room types come
from the scene JSON.

This file is executed by Blender's bundled Python and must not import the
hugostrange package.
"""

import argparse
import json
import math
import sys

import bpy
from mathutils import Vector

MM_TO_M = 0.001

# Default palette: (base_color RGBA, roughness). Deliberately restrained —
# this is Phase 1 massing, not the Phase 4 PBR library.
WALL_MATERIAL = ((0.92, 0.90, 0.86, 1.0), 0.9)   # warm white plaster
ROOF_MATERIAL = ((0.35, 0.33, 0.31, 1.0), 0.8)   # dark grey
FLOOR_MATERIALS = {
    "living": ((0.55, 0.38, 0.24, 1.0), 0.45),    # wood
    "dining": ((0.55, 0.38, 0.24, 1.0), 0.45),
    "bedroom": ((0.60, 0.42, 0.28, 1.0), 0.5),
    "study": ((0.60, 0.42, 0.28, 1.0), 0.5),
    "kitchen": ((0.75, 0.74, 0.72, 1.0), 0.25),   # tile
    "bathroom": ((0.72, 0.74, 0.75, 1.0), 0.2),
    "utility": ((0.72, 0.74, 0.75, 1.0), 0.2),
}
FLOOR_DEFAULT = ((0.62, 0.61, 0.59, 1.0), 0.6)    # concrete


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--scene", required=True)
    parser.add_argument("--glb", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--samples", type=int, default=64)
    parser.add_argument("--resolution", default="1280x720")
    parser.add_argument("--denoise", action="store_true")
    parser.add_argument("--camera-id", default=None)
    return parser.parse_args(argv)


def make_material(name: str, color, roughness: float) -> bpy.types.Material:
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    return mat


def room_types_by_id(scene_data: dict) -> dict:
    out = {}
    for level in scene_data.get("levels", []):
        for room in level.get("rooms", []):
            out[room["room_id"]] = room.get("room_type", "unknown")
    return out


def assign_materials(scene_data: dict) -> None:
    room_types = room_types_by_id(scene_data)
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        parts = obj.name.split("__")
        if parts[0] == "wall":
            mat = make_material("hs_wall", *WALL_MATERIAL)
        elif parts[0] == "roof":
            mat = make_material("hs_roof", *ROOF_MATERIAL)
        elif parts[0] == "floor" and len(parts) >= 3:
            room_type = room_types.get(parts[2], "unknown")
            color, rough = FLOOR_MATERIALS.get(room_type, FLOOR_DEFAULT)
            mat = make_material(f"hs_floor_{room_type}", color, rough)
        else:
            continue
        obj.data.materials.clear()
        obj.data.materials.append(mat)


def scale_to_meters() -> None:
    for obj in bpy.data.objects:
        if obj.parent is None:
            obj.scale = (MM_TO_M, MM_TO_M, MM_TO_M)
    bpy.context.view_layer.update()


def scene_bounds() -> tuple[Vector, Vector]:
    lo = Vector((math.inf,) * 3)
    hi = Vector((-math.inf,) * 3)
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        for corner in obj.bound_box:
            world = obj.matrix_world @ Vector(corner)
            lo = Vector(map(min, lo, world))
            hi = Vector(map(max, hi, world))
    return lo, hi


def setup_lighting(scene_data: dict) -> None:
    north = (scene_data.get("site") or {}).get("north_orientation_deg") or 0.0
    world = bpy.data.worlds.new("hs_world")
    bpy.context.scene.world = world
    world.use_nodes = True
    tree = world.node_tree
    tree.nodes.clear()
    sky = tree.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "NISHITA"
    sky.sun_elevation = math.radians(50.0)
    # Late-morning sun from the south-east, corrected for plan north.
    sky.sun_rotation = math.radians(135.0 - north)
    background = tree.nodes.new("ShaderNodeBackground")
    output = tree.nodes.new("ShaderNodeOutputWorld")
    tree.links.new(sky.outputs["Color"], background.inputs["Color"])
    tree.links.new(background.outputs["Background"], output.inputs["Surface"])

    sun_data = bpy.data.lights.new("hs_sun", type="SUN")
    sun_data.energy = 3.0
    sun_data.angle = math.radians(1.5)
    sun = bpy.data.objects.new("hs_sun", sun_data)
    bpy.context.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(40.0), 0.0, math.radians(135.0 - north))


def setup_camera(scene_data: dict, camera_id: str | None) -> None:
    cam_data = bpy.data.cameras.new("hs_camera")
    cam = bpy.data.objects.new("hs_camera", cam_data)
    bpy.context.collection.objects.link(cam)
    bpy.context.scene.camera = cam

    declared = None
    for entry in scene_data.get("cameras", []):
        if camera_id is None or entry.get("camera_id") == camera_id:
            declared = entry
            break
    if declared and declared.get("position") and declared.get("look_at"):
        position = Vector(declared["position"]) * MM_TO_M
        target = Vector(declared["look_at"]) * MM_TO_M
        cam_data.angle = math.radians(declared.get("fov_deg", 50.0))
    else:
        # Auto-frame a 3/4 aerial from the model bounds.
        lo, hi = scene_bounds()
        target = (lo + hi) / 2.0
        diagonal = (hi - lo).length or 10.0
        distance = diagonal * 1.6
        azimuth = math.radians(45.0)
        elevation = math.radians(30.0)
        position = target + Vector(
            (
                distance * math.cos(elevation) * math.cos(azimuth),
                distance * math.cos(elevation) * math.sin(azimuth),
                distance * math.sin(elevation),
            )
        )
        cam_data.angle = math.radians(50.0)
    cam.location = position
    cam.rotation_euler = (target - position).to_track_quat("-Z", "Y").to_euler()
    cam_data.clip_end = max(1000.0, (target - position).length * 10.0)


def setup_cycles(samples: int, resolution: str, denoise: bool, out_path: str) -> None:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = denoise
    try:  # Prefer GPU when the host has one configured; CPU renders fine for drafts.
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for device_type in ("METAL", "OPTIX", "CUDA", "HIP"):
            try:
                prefs.compute_device_type = device_type
                break
            except TypeError:
                continue
        prefs.get_devices()
        for device in prefs.devices:
            device.use = True
        scene.cycles.device = "GPU"
    except Exception:
        scene.cycles.device = "CPU"
    width, height = resolution.lower().split("x")
    scene.render.resolution_x = int(width)
    scene.render.resolution_y = int(height)
    scene.render.filepath = out_path
    scene.render.image_settings.file_format = "PNG"


def main() -> None:
    args = parse_args()
    with open(args.scene, encoding="utf-8") as fh:
        scene_data = json.load(fh)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=args.glb)
    scale_to_meters()
    assign_materials(scene_data)
    setup_lighting(scene_data)
    setup_camera(scene_data, args.camera_id)
    setup_cycles(args.samples, args.resolution, args.denoise, args.out)
    bpy.ops.render.render(write_still=True)
    print(f"hugostrange: wrote {args.out}")


if __name__ == "__main__":
    main()
