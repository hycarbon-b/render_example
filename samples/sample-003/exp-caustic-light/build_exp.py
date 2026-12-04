"""Turn the baked caustic emission into a mesh light.

The atlas stays the one packed in sample 003. This file does not trace photons
and does not write back to sample-003.blend or sample 002.

    blender --background samples/sample-003/sample-003.blend \
        --python samples/sample-003/exp-caustic-light/build_exp.py -- smoke

    blender --background samples/sample-003/sample-003.blend \
        --python samples/sample-003/exp-caustic-light/build_exp.py -- all

smoke: witness camera, form lights off, 16 samples, 480x360.
all: witness and hero cameras, lights off and on.

The blend saved here is the open-gate state: emission strength is 1 for every
ray, so the baked radiance lights other surfaces through their own BSDF.
"""

import json
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

ROOT = Path("/workspace/samples/sample-003/exp-caustic-light")
ROOT.mkdir(parents=True, exist_ok=True)
BLEND = ROOT / "exp-caustic-light.blend"

FORM_LIGHTS = ("Spot", "Spot arm", "Skylight form", "Form fill")
OVERHEAD = "Caustic overhead"
WITNESS_SPECS = (
    ("Exp witness matte", (0.75, 0.75, 0.75, 1.0), 1.0, 0.5),
    ("Exp witness glossy", (0.03, 0.03, 0.03, 1.0), 0.05, 1.0),
    ("Exp witness green", (0.12, 0.42, 0.16, 1.0), 0.85, 0.5),
)


def argv():
    if "--" not in sys.argv:
        return ["all"]
    return sys.argv[sys.argv.index("--") + 1 :]


def receiver_materials():
    found = []
    for material in bpy.data.materials:
        if not material.use_nodes:
            continue
        if material.node_tree.nodes.get("Cached light weight") is None:
            continue
        found.append(material)
    return found


def gate_socket(tree):
    for node in tree.nodes:
        if node.type == "MATH" and node.operation == "MAXIMUM":
            return node.outputs[0]
    raise RuntimeError("caustic ray gate was not found")


def emission_node(tree):
    for node in tree.nodes:
        if node.type == "EMISSION":
            return node
    raise RuntimeError("emission node was not found")


def set_gate(open_light, weight):
    changed = 0
    for material in receiver_materials():
        tree = material.node_tree
        gain = tree.nodes["Cached light weight"]
        gain.inputs[0].default_value = float(weight)
        strength = emission_node(tree).inputs["Strength"]
        for link in list(strength.links):
            tree.links.remove(link)
        tree.links.new(gain.outputs[0], strength)
        for link in list(gain.inputs[1].links):
            tree.links.remove(link)
        if open_light:
            gain.inputs[1].default_value = 1.0
            material.cycles.emission_sampling = "FRONT_BACK"
        else:
            tree.links.new(gate_socket(tree), gain.inputs[1])
            material.cycles.emission_sampling = "NONE"
        changed += 1
    print("GATE", "open" if open_light else "camera-glossy", "weight", weight, "materials", changed, flush=True)
    if changed != 4:
        raise RuntimeError("expected 4 caustic receiver materials, found %s" % changed)


def set_form_lights(on):
    for name in FORM_LIGHTS:
        obj = bpy.data.objects[name]
        obj.hide_render = not on
    overhead = bpy.data.objects[OVERHEAD]
    overhead.hide_render = True
    overhead.data.energy = 0.0
    print(
        "FORM_LIGHTS",
        "on" if on else "off",
        [(name, round(bpy.data.objects[name].data.energy, 2), bpy.data.objects[name].hide_render) for name in FORM_LIGHTS],
        flush=True,
    )


def add_witnesses():
    old = bpy.data.collections.get("Exp witnesses")
    if old is not None:
        for obj in list(old.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.collections.remove(old)
    collection = bpy.data.collections.new("Exp witnesses")
    bpy.context.scene.collection.children.link(collection)

    pedestal = bpy.data.objects["Lucy pedestal"]
    camera = bpy.context.scene.camera
    center = pedestal.matrix_world.translation
    toward = Vector((camera.location.x - center.x, camera.location.y - center.y, 0.0))
    toward.normalize()
    side = Vector((-toward.y, toward.x, 0.0))
    origin = center + toward * 1.32
    origin.z = 0.12
    print(
        "WITNESS_ORIGIN",
        [round(v, 3) for v in origin],
        "pedestal",
        [round(v, 3) for v in center],
        flush=True,
    )
    for index, (name, color, roughness, specular) in enumerate(WITNESS_SPECS):
        for obj in bpy.data.objects:
            obj.select_set(False)
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=48,
            ring_count=24,
            radius=0.12,
            location=origin + side * (index - 1) * 0.34,
        )
        obj = bpy.context.active_object
        obj.name = name
        obj.data.name = name
        for parent in obj.users_collection:
            parent.objects.unlink(obj)
        collection.objects.link(obj)
        for poly in obj.data.polygons:
            poly.use_smooth = True
        material = bpy.data.materials.new(name)
        material.use_nodes = True
        principled = material.node_tree.nodes.get("Principled BSDF")
        principled.inputs["Base Color"].default_value = color
        principled.inputs["Roughness"].default_value = roughness
        principled.inputs["Specular IOR Level"].default_value = specular
        obj.data.materials.append(material)
        print("WITNESS", name, [round(v, 3) for v in obj.location], "rough", roughness, flush=True)


def add_witness_camera():
    name = "Exp witness camera"
    existing = bpy.data.objects.get(name)
    if existing is not None:
        bpy.data.objects.remove(existing, do_unlink=True)
    camera = bpy.data.cameras.new(name)
    obj = bpy.data.objects.new(name, camera)
    bpy.context.scene.collection.objects.link(obj)
    target = Vector((-0.3, 0.5, 0.16))
    glossy = bpy.data.objects.get("Exp witness glossy")
    if glossy is not None:
        target = Vector(glossy.location)
    obj.location = target + Vector((1.55, -1.35, 0.42))
    direction = target - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    camera.lens = 50.0
    camera.sensor_fit = "HORIZONTAL"
    camera.sensor_width = 36.0
    print("WITNESS_CAMERA", [round(v, 3) for v in obj.location], "target", [round(v, 3) for v in target], flush=True)
    return obj


def atlas_stats():
    image = bpy.data.images.get("Optical irradiance | animated atlas")
    width, height = image.size
    pixels = np.array(image.pixels[:], dtype=np.float32).reshape(height, width, 4)
    rgb = pixels[:, :, :3]
    print(
        "ATLAS",
        width,
        height,
        "max",
        [round(float(v), 5) for v in rgb.reshape(-1, 3).max(axis=0)],
        "mean",
        [round(float(v), 5) for v in rgb.reshape(-1, 3).mean(axis=0)],
        "nonzero",
        int((rgb.max(axis=2) > 1e-4).sum()),
        flush=True,
    )


def configure_render(width, height, samples):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(samples)
    scene.cycles.use_denoising = False
    scene.cycles.use_light_tree = True
    scene.cycles.caustics_refractive = False
    scene.cycles.caustics_reflective = False
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.render.resolution_x = int(width)
    scene.render.resolution_y = int(height)
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.frame_set(240)


def render_still(name, camera, width, height, samples):
    scene = bpy.context.scene
    configure_render(width, height, samples)
    scene.camera = camera
    if (ROOT / name).exists():
        print("RENDER_SKIP", name, flush=True)
        return 0.0
    scene.render.filepath = str(ROOT / name)
    print("RENDER_START", name, samples, width, height, camera.name, flush=True)
    started = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    elapsed = time.perf_counter() - started
    print("RENDER_DONE", name, round(elapsed, 2), flush=True)
    return elapsed


def load_rgb(path):
    image = bpy.data.images.load(str(path), check_existing=False)
    width, height = image.size
    pixels = np.array(image.pixels[:], dtype=np.float32).reshape(height, width, 4)
    bpy.data.images.remove(image)
    return pixels[::-1, :, :3]


def luma(rgb):
    return rgb[:, :, 0] * 0.2126 + rgb[:, :, 1] * 0.7152 + rgb[:, :, 2] * 0.0722


def save_difference(left_name, right_name, out_name):
    left = load_rgb(ROOT / left_name)
    right = load_rgb(ROOT / right_name)
    delta = np.abs(right - left)
    gain = 4.0
    shown = np.clip(delta * gain, 0.0, 1.0)
    height, width, _ = shown.shape
    image = bpy.data.images.new(out_name, width, height, alpha=False, float_buffer=True)
    packed = np.ones((height, width, 4), dtype=np.float32)
    packed[:, :, :3] = shown[::-1]
    image.pixels.foreach_set(np.ascontiguousarray(packed).ravel())
    image.filepath_raw = str(ROOT / out_name)
    scene = bpy.context.scene
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    image.save_render(str(ROOT / out_name), scene=scene)
    bpy.data.images.remove(image)
    left_l = luma(left)
    right_l = luma(right)
    stats = {
        "left": left_name,
        "right": right_name,
        "difference": out_name,
        "difference_gain": gain,
        "left_mean": round(float(left_l.mean()), 5),
        "right_mean": round(float(right_l.mean()), 5),
        "abs_mean": round(float(np.abs(right_l - left_l).mean()), 5),
        "abs_p99": round(float(np.percentile(np.abs(right_l - left_l), 99)), 5),
    }
    print("DIFF", json.dumps(stats), flush=True)
    return stats


def note():
    text = bpy.data.texts.get("EXP")
    if text is None:
        text = bpy.data.texts.new("EXP")
    text.clear()
    text.write(
        "\n".join(
            [
                "exp-caustic-light",
                "Baked caustic emission is a mesh light.",
                "Cached light weight input 0 is 1.",
                "Input 1 is 1 and is not gated, so diffuse rays see the emission.",
                "emission_sampling is FRONT_BACK on the four receiver materials.",
                "Caustic overhead is hidden and its energy is 0.",
                "Exp witnesses are Principled only: matte, glossy, green.",
                "build_exp.py can put the camera/glossy gate back for the control renders.",
            ]
        )
    )


def main():
    mode = argv()[0]
    print("SOURCE", bpy.data.filepath, "MODE", mode, flush=True)
    atlas_stats()
    add_witnesses()
    witness_camera = add_witness_camera()
    hero = bpy.data.objects["03 Close"]
    note()
    world = bpy.context.scene.world
    background = next(node for node in world.node_tree.nodes if node.type == "BACKGROUND")
    print("WORLD_STRENGTH", round(background.inputs[1].default_value, 4), flush=True)

    report = {"mode": mode, "renders": []}
    if mode == "smoke":
        jobs = [
            ("smoke-gated-off.png", witness_camera, False, False, 480, 360, 16),
            ("smoke-open-off.png", witness_camera, True, False, 480, 360, 16),
        ]
    else:
        jobs = [
            ("witness-gated-off.png", witness_camera, False, False, 960, 720, 48),
            ("witness-open-off.png", witness_camera, True, False, 960, 720, 96),
            ("hero-gated-off.png", hero, False, False, 960, 720, 32),
            ("hero-open-off.png", hero, True, False, 960, 720, 64),
            ("hero-gated-on.png", hero, False, True, 960, 720, 32),
            ("hero-open-on.png", hero, True, True, 960, 720, 48),
        ]

    for name, camera, open_light, lights_on, width, height, samples in jobs:
        set_gate(open_light, 1.0)
        set_form_lights(lights_on)
        elapsed = render_still(name, camera, width, height, samples)
        report["renders"].append(
            {
                "file": name,
                "seconds": round(elapsed, 2),
                "samples": samples,
                "open": open_light,
                "lights": lights_on,
            }
        )

    if mode == "smoke":
        report["difference"] = save_difference("smoke-gated-off.png", "smoke-open-off.png", "smoke-difference.png")
    else:
        report["witness_difference"] = save_difference("witness-gated-off.png", "witness-open-off.png", "witness-difference.png")
        report["hero_off_difference"] = save_difference("hero-gated-off.png", "hero-open-off.png", "hero-off-difference.png")
        report["hero_on_difference"] = save_difference("hero-gated-on.png", "hero-open-on.png", "hero-on-difference.png")

    set_gate(True, 1.0)
    set_form_lights(True)
    bpy.context.scene.camera = hero
    configure_render(960, 720, 48)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND))
    print("BLEND_SAVED", BLEND, flush=True)
    (ROOT / "report.json").write_text(json.dumps(report, indent=2))
    print("REPORT", ROOT / "report.json", flush=True)


if __name__ == "__main__":
    main()
