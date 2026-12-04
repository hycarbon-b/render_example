"""Render sample 003 caustic schemes. Does not touch sample 002.

  blender --background samples/sample-003/sample-003.blend --python samples/sample-003/render_schemes.py -- mnee

Schemes: mnee, guiding, brute, lightsheet.
The overhead spot is the only caustic light. The G lights stay for the statue.
Cached emission from sample 002 is turned off in memory and is not required
for these schemes.
"""

import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path("/workspace/samples/sample-003")
ADDON = ROOT / "addons"
OUT = ROOT / "renders"
OUT.mkdir(parents=True, exist_ok=True)

RECEIVERS = (
    "floor",
    "left",
    "back",
    "Lucy pedestal",
    "Lucy | marmo statuario",
)
CASTERS = ("glass", "Water")


def argv():
    if "--" not in sys.argv:
        return ["mnee"]
    return sys.argv[sys.argv.index("--") + 1 :]


def silence_cache():
    linked = 0
    for material in bpy.data.materials:
        if not material.use_nodes:
            continue
        tree = material.node_tree
        for node in tree.nodes:
            if node.type != "EMISSION":
                continue
            strength = node.inputs.get("Strength")
            if strength is None:
                continue
            for link in list(strength.links):
                tree.links.remove(link)
            strength.default_value = 0.0
            linked += 1
    print("CACHE_OFF", linked, flush=True)


def shade_smooth(obj):
    for poly in obj.data.polygons:
        poly.use_smooth = True
    obj.data.update()


def overhead_spot():
    light = bpy.data.lights.new("Caustic overhead", "SPOT")
    obj = bpy.data.objects.new("Caustic overhead", light)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = (-1.60, 1.65, 5.85)
    aim = Vector((-1.60, 1.25, 0.25)) - Vector(obj.location)
    obj.rotation_euler = aim.to_track_quat("-Z", "Y").to_euler()
    light.energy = 280.0
    light.spot_size = 1.10
    light.spot_blend = 0.35
    light.shadow_soft_size = 0.02
    light.color = (1.0, 0.96, 0.88)
    return obj


def clear_caustic_flags(spot):
    for obj in bpy.data.objects:
        if hasattr(obj.cycles, "is_caustics_caster"):
            obj.cycles.is_caustics_caster = False
            obj.cycles.is_caustics_receiver = False
        data = getattr(obj, "data", None)
        cycles = getattr(data, "cycles", None)
        if cycles is not None and hasattr(cycles, "is_caustics_light"):
            cycles.is_caustics_light = False
    spot.data.cycles.is_caustics_light = False


def prepare():
    silence_cache()
    for name in CASTERS:
        shade_smooth(bpy.data.objects[name])
    spot = overhead_spot()
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.cycles.transmission_bounces = 12
    scene.cycles.transparent_max_bounces = 12
    scene.render.resolution_x = 960
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.frame_set(240)
    return spot


def render_to(name, samples):
    scene = bpy.context.scene
    scene.cycles.samples = samples
    scene.render.filepath = str(OUT / f"{name}.png")
    print("RENDER_START", name, samples, flush=True)
    bpy.ops.render.render(write_still=True)
    print("RENDER_DONE", scene.render.filepath, flush=True)


def scheme_mnee(spot, samples):
    clear_caustic_flags(spot)
    for name in CASTERS:
        bpy.data.objects[name].cycles.is_caustics_caster = True
    for name in RECEIVERS:
        obj = bpy.data.objects.get(name)
        if obj is not None:
            obj.cycles.is_caustics_receiver = True
    spot.data.cycles.is_caustics_light = True
    scene = bpy.context.scene
    scene.cycles.use_guiding = False
    scene.cycles.caustics_refractive = True
    scene.cycles.caustics_reflective = False
    scene.cycles.blur_glossy = 0.0
    render_to("mnee", samples)


def scheme_guiding(spot, samples):
    clear_caustic_flags(spot)
    scene = bpy.context.scene
    scene.cycles.use_guiding = True
    scene.cycles.use_surface_guiding = True
    scene.cycles.guiding_training_samples = 16
    scene.cycles.caustics_refractive = True
    scene.cycles.caustics_reflective = False
    scene.cycles.blur_glossy = 0.0
    render_to("guiding", samples)


def scheme_brute(spot, samples):
    clear_caustic_flags(spot)
    scene = bpy.context.scene
    scene.cycles.use_guiding = False
    scene.cycles.caustics_refractive = True
    scene.cycles.caustics_reflective = False
    scene.cycles.blur_glossy = 0.0
    render_to("brute", samples)


def scheme_lightsheet(spot, samples):
    clear_caustic_flags(spot)
    for name in CASTERS:
        mat = bpy.data.objects[name].active_material
        principled = mat.node_tree.nodes.get("Principled BSDF")
        principled.inputs["Roughness"].default_value = 0.0
    sys.path.insert(0, str(ADDON))
    import lightsheet
    lightsheet.register()
    for obj in bpy.data.objects:
        obj.select_set(False)
    spot.select_set(True)
    bpy.context.view_layer.objects.active = spot
    result = bpy.ops.lightsheet.create("EXEC_DEFAULT", resolution=48)
    print("LIGHTSHEET_CREATE", result, flush=True)
    sheets = [obj for obj in bpy.data.objects if obj.parent == spot and obj.type == "MESH"]
    for obj in bpy.data.objects:
        obj.select_set(False)
    for sheet in sheets:
        sheet.select_set(True)
    bpy.context.view_layer.objects.active = sheets[0]
    result = bpy.ops.lightsheet.trace("EXEC_DEFAULT", max_bounces=6)
    print("LIGHTSHEET_TRACE", result, "sheets", len(sheets), flush=True)
    caustics = [obj for obj in bpy.data.objects if obj.name.startswith("Caustic")]
    print("LIGHTSHEET_OBJECTS", len(caustics), flush=True)
    scene = bpy.context.scene
    scene.cycles.use_guiding = False
    scene.cycles.caustics_refractive = False
    scene.cycles.caustics_reflective = False
    render_to("lightsheet", samples)
    return len(caustics)


def main():
    scheme = argv()[0]
    samples = int(argv()[1]) if len(argv()) > 1 else 24
    spot = prepare()
    print("OVERHEAD", [round(v, 3) for v in spot.location], "W", spot.data.energy, flush=True)
    if scheme == "mnee":
        scheme_mnee(spot, samples)
    elif scheme == "guiding":
        scheme_guiding(spot, samples)
    elif scheme == "brute":
        scheme_brute(spot, samples)
    elif scheme == "lightsheet":
        scheme_lightsheet(spot, samples)
    else:
        raise SystemExit(f"unknown scheme {scheme}")
    if "--save" in argv():
        bpy.ops.wm.save_mainfile()
        print("BLEND_SAVED", bpy.data.filepath, flush=True)


if __name__ == "__main__":
    main()
