"""Assemble sample 001 from code/geometry OBJ files and the Lucy export JSON."""

import json
import traceback
from pathlib import Path

import bpy
from mathutils import Matrix

ROOT = Path("/workspace")
CODE = ROOT / "rendercomp/rendercomp/code"
EXPORT = ROOT / "rendercomp/rendercomp/Lucy_RayTracer_Export"
OUT = ROOT / "samples/sample-001"
OUT.mkdir(parents=True, exist_ok=True)

scene_data = json.loads((EXPORT / "scene.json").read_text())
camera_data = json.loads((EXPORT / "camera.json").read_text())
lights_data = json.loads((EXPORT / "lights.json").read_text())
materials_data = json.loads((EXPORT / "materials.json").read_text())["materials"]

log = []


def note(message):
    print(message)
    log.append(message)


def socket_map(node):
    values = {}
    for item in node.get("inputs") or []:
        if isinstance(item, list) and len(item) >= 2:
            values[item[0]] = item[1]
    return values


def material_params(name):
    record = materials_data[name]
    color = None
    roughness = 0.5
    metallic = 0.0
    transmission = 0.0
    ior = 1.5
    emission_color = [0.0, 0.0, 0.0, 1.0]
    emission_strength = 0.0
    for node in record["nodes"]:
        if node.get("type") != "ShaderNodeGroup":
            continue
        values = socket_map(node)
        candidate = values.get("Socket_0")
        if isinstance(candidate, list) and len(candidate) >= 3:
            color = candidate
        break
    for node in record["nodes"]:
        if node.get("type") != "ShaderNodeBsdfPrincipled":
            continue
        values = socket_map(node)
        if color is None and isinstance(values.get("Base Color"), list):
            color = values["Base Color"]
        roughness = float(values.get("Roughness", roughness))
        metallic = float(values.get("Metallic", metallic))
        transmission = float(values.get("Transmission Weight", transmission))
        ior = float(values.get("IOR", ior))
        if isinstance(values.get("Emission Color"), list):
            emission_color = values["Emission Color"]
        emission_strength = float(values.get("Emission Strength", emission_strength))
        break
    if color is None:
        color = record["summary"]["base_linear"]
    return {
        "color": color,
        "roughness": roughness,
        "metallic": metallic,
        "transmission": transmission,
        "ior": ior,
        "emission_color": emission_color,
        "emission_strength": emission_strength,
    }


made = {}


def blender_material(name):
    if name in made:
        return made[name]
    params = material_params(name)
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    color = list(params["color"])
    if len(color) == 3:
        color.append(1.0)
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = params["roughness"]
    bsdf.inputs["Metallic"].default_value = params["metallic"]
    bsdf.inputs["IOR"].default_value = params["ior"]
    bsdf.inputs["Transmission Weight"].default_value = params["transmission"]
    emission = list(params["emission_color"])
    if len(emission) == 3:
        emission.append(1.0)
    bsdf.inputs["Emission Color"].default_value = emission
    bsdf.inputs["Emission Strength"].default_value = params["emission_strength"]
    if params["transmission"] > 0.0:
        mat.use_screen_refraction = True
    made[name] = mat
    note(
        "material {0}: base=({1:.3f},{2:.3f},{3:.3f}) rough={4:.3f} metal={5:.3f} trans={6:.3f} ior={7:.3f} emit={8:.3f}".format(
            name,
            color[0],
            color[1],
            color[2],
            params["roughness"],
            params["metallic"],
            params["transmission"],
            params["ior"],
            params["emission_strength"],
        )
    )
    return mat


def import_obj(path):
    before = set(bpy.data.objects)
    bpy.ops.wm.obj_import(filepath=str(path), forward_axis="Y", up_axis="Z")
    created = [obj for obj in bpy.data.objects if obj not in before and obj.type == "MESH"]
    if len(created) != 1:
        raise RuntimeError("expected 1 mesh from {0}, got {1}".format(path.name, len(created)))
    return created[0]


def assign_materials(obj, names):
    if not names:
        return
    if len(obj.material_slots) == 0:
        for name in names:
            obj.data.materials.append(blender_material(name))
        return
    count = min(len(obj.material_slots), len(names))
    for index in range(count):
        obj.material_slots[index].material = blender_material(names[index])
    for name in names[count:]:
        obj.data.materials.append(blender_material(name))


def bounds(obj):
    points = [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]
    lows = [min(point[axis] for point in points) for axis in range(3)]
    highs = [max(point[axis] for point in points) for axis in range(3)]
    return lows, highs


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

loaded = 0
for entry in scene_data["objects"]:
    path = CODE / entry["path"]
    if not path.exists() or path.read_text(errors="replace")[:40].startswith("version https://git-lfs"):
        note("SKIP {0}: mesh file is missing or still an LFS pointer ({1})".format(entry["name"], entry["path"]))
        continue
    obj = import_obj(path)
    obj.name = entry["name"]
    assign_materials(obj, entry.get("materials") or [])
    lows, highs = bounds(obj)
    expect = entry["bbox"]
    note(
        "object {0}: verts={1} slots={2} bbox=({3:.3f},{4:.3f},{5:.3f})-({6:.3f},{7:.3f},{8:.3f}) listed=({9:.3f},{10:.3f},{11:.3f})-({12:.3f},{13:.3f},{14:.3f})".format(
            entry["name"],
            len(obj.data.vertices),
            len(obj.material_slots),
            lows[0],
            lows[1],
            lows[2],
            highs[0],
            highs[1],
            highs[2],
            expect[0][0],
            expect[0][1],
            expect[0][2],
            expect[1][0],
            expect[1][1],
            expect[1][2],
        )
    )
    loaded += 1

camera = bpy.data.cameras.new(camera_data["name"])
camera_obj = bpy.data.objects.new(camera_data["name"], camera)
scene.collection.objects.link(camera_obj)
camera_obj.matrix_world = Matrix(camera_data["blender"]["local_to_world"])
settings = camera_data["settings"]
camera.lens = settings["lens"]
camera.sensor_width = settings["sensor_width"]
camera.sensor_height = settings["sensor_height"]
camera.sensor_fit = settings["sensor_fit"]
camera.shift_x = settings["shift_x"]
camera.shift_y = settings["shift_y"]
camera.clip_start = settings["clip_start"]
camera.clip_end = settings["clip_end"]
scene.camera = camera_obj
position = camera_obj.matrix_world.translation
note(
    "camera {0}: location=({1:.6f},{2:.6f},{3:.6f}) lens={4:.3f}mm shift_y={5:.6f}".format(
        camera_obj.name,
        position.x,
        position.y,
        position.z,
        camera.lens,
        camera.shift_y,
    )
)

for entry in lights_data:
    settings = entry["settings"]
    light = bpy.data.lights.new(entry["name"], settings["type"])
    if settings.get("use_temperature"):
        color = settings["temperature_color"]
    else:
        color = settings["color"]
    light.color = color[:3]
    light.energy = settings["energy"]
    if settings["type"] == "SPOT":
        light.spot_size = settings["spot_size"]
        light.spot_blend = settings["spot_blend"]
        light.shadow_soft_size = settings.get("shadow_soft_size", 0.0)
    elif settings["type"] == "AREA":
        light.shape = settings.get("shape") or "SQUARE"
        light.size = settings["size"]
    light_obj = bpy.data.objects.new(entry["name"], light)
    light_obj.matrix_world = Matrix(entry["blender"]["local_to_world"])
    hidden = bool(entry.get("hidden")) or settings["energy"] == 0
    light_obj.hide_render = hidden
    light_obj.hide_viewport = hidden
    scene.collection.objects.link(light_obj)
    location = light_obj.matrix_world.translation
    note(
        "light {0}: type={1} energy={2} hidden={3} location=({4:.3f},{5:.3f},{6:.3f})".format(
            entry["name"],
            settings["type"],
            settings["energy"],
            hidden,
            location.x,
            location.y,
            location.z,
        )
    )

world = bpy.data.worlds.new("Sample 001 World")
scene.world = world
world.use_nodes = True
background = world.node_tree.nodes["Background"]
background_node = scene_data["world"]["nodes"][1]
background_values = socket_map(background_node)
background.inputs["Color"].default_value = background_values["Color"]
background.inputs["Strength"].default_value = background_values["Strength"]
note(
    "world color={0} strength={1}".format(
        background_values["Color"], background_values["Strength"]
    )
)

scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 128
scene.cycles.use_denoising = False
scene.cycles.max_bounces = 8
scene.cycles.transmission_bounces = 8
scene.cycles.caustics_reflective = False
scene.cycles.caustics_refractive = False
scene.render.resolution_x = 3840
scene.render.resolution_y = 2160
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = str(OUT / "render-3840x2160.png")
scene.view_settings.view_transform = "Filmic"
scene.view_settings.look = "None"
scene.view_settings.exposure = 0.0

blend_path = OUT / "sample-001.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
note("saved {0}".format(blend_path))
note("loaded_meshes {0}".format(loaded))

try:
    bpy.ops.render.render(write_still=True)
    note("rendered {0}".format(scene.render.filepath))
except Exception:
    note("RENDER_FAILED")
    note(traceback.format_exc())

(OUT / "build_log.txt").write_text("\n".join(log) + "\n")
