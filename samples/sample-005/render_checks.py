"""Close-up and room stills for one sample 005 file. Does not save the blend.

  blender --background samples/sample-005/sample-005-square.blend \
      --python samples/sample-005/render_checks.py -- /tmp/s05/square torch disc
"""

import sys
from pathlib import Path

import bpy
from mathutils import Vector


def aim(camera, eye, target):
    camera.location = Vector(eye)
    direction = Vector(target) - Vector(eye)
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def center_of(obj):
    points = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    return sum(points, Vector()) / 8


def shots(kind):
    crystal = bpy.data.objects["Torch crystal"]
    flame = center_of(crystal)
    disc = bpy.data.objects["Lucy pedestal"]
    disc_center = center_of(disc)
    toward = Vector((1.0, -1.0, 0.0)).normalized()
    edge = disc_center + toward * 0.92
    opening = Vector((-1.60, 1.60, 4.02))
    catalog = {
        "torch": (flame + Vector((0.42, -0.34, 0.05)), flame, 48, 720, 540),
        "disc": (edge + toward * 0.72 + Vector((0, 0, 0.26)), edge + Vector((0, 0, 0.02)), 32, 720, 540),
        "opening": (Vector((-1.60, 0.05, 3.15)), Vector((-1.60, 0.62, 4.02)), 32, 720, 540),
        "room": (None, None, 20, 960, 720),
    }
    if kind == "square":
        catalog["corner"] = (Vector((-2.25, 2.25, 3.05)), Vector((-2.98, 2.98, 3.82)), 32, 720, 540)
    else:
        catalog["corner"] = (Vector((-1.55, 1.55, 2.55)), Vector((-2.61, 2.61, 3.92)), 32, 720, 540)
    return catalog


def render_one(scene, camera, eye, target, samples, width, height, destination):
    if eye is not None:
        aim(camera, eye, target)
    scene.camera = camera
    scene.cycles.samples = samples
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.filepath = str(destination)
    print("RENDER_START", destination.name, samples, width, height, flush=True)
    bpy.ops.render.render(write_still=True)
    print("RENDER_DONE", destination.name, flush=True)


def main():
    path = Path(bpy.data.filepath)
    if "sample-005" not in path.name:
        raise RuntimeError(f"refusing to render {path}")
    argv = sys.argv[sys.argv.index("--") + 1:]
    out = Path(argv[0])
    out.mkdir(parents=True, exist_ok=True)
    kind = "round" if "round" in path.name else "square"
    wanted = argv[1:] or ["torch", "disc", "opening", "corner", "room"]
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.cycles.caustics_refractive = False
    scene.cycles.caustics_reflective = False
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.frame_set(240)
    original = bpy.data.objects["03 Close"]
    catalog = shots(kind)
    before = path.stat()
    for name in wanted:
        eye, target, samples, width, height = catalog[name]
        camera = original if name == "room" else original.copy()
        if name != "room":
            camera.data = original.data.copy()
            bpy.context.scene.collection.objects.link(camera)
        render_one(scene, camera, eye, target, samples, width, height, out / f"{name}.png")
        if name != "room":
            bpy.data.objects.remove(camera, do_unlink=True)
    scene.camera = original
    after = path.stat()
    if after.st_size != before.st_size or after.st_mtime != before.st_mtime:
        raise RuntimeError("the blend was saved by the render")
    print("RENDER_ALL", kind, ",".join(wanted), flush=True)


if __name__ == "__main__":
    main()
