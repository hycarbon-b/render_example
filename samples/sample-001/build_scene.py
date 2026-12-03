"""Assemble sample 001 from code/geometry OBJ files and the Lucy export JSON.

Materials and node groups are rebuilt from the recorded nodes, socket defaults
and links. Blender 4.0.2 does not have every socket from the newer exporter
(noise Offset/Gain, Principled Thin Wall, Thin Film). Those defaults are the
exporter's own defaults, so they are skipped when the socket is absent.
"""

import sys
import traceback
from pathlib import Path

import bpy
from mathutils import Matrix

ROOT = Path("/workspace")
CODE = ROOT / "rendercomp/rendercomp/code"
EXPORT = ROOT / "rendercomp/rendercomp/Lucy_RayTracer_Export"
OUT = ROOT / "samples/sample-001"
OUT.mkdir(parents=True, exist_ok=True)

import json

scene_data = json.loads((EXPORT / "scene.json").read_text())
camera_data = json.loads((EXPORT / "camera.json").read_text())
lights_data = json.loads((EXPORT / "lights.json").read_text())
material_file = json.loads((EXPORT / "materials.json").read_text())
materials_data = material_file["materials"]
groups_data = material_file["groups"]

log = []
CHECK = "--check" in sys.argv


def note(message):
    print(message)
    log.append(message)


SKIP_SETTINGS = {
    "type",
    "location",
    "location_absolute",
    "width",
    "height",
    "dimensions",
    "warning_propagation",
    "use_custom_color",
    "color",
    "color_tag",
    "select",
    "show_options",
    "show_preview",
    "show_texture",
    "name",
    "parent",
    "node_tree",
}


def find_socket(sockets, name):
    for sock in sockets:
        if sock.identifier == name or sock.name == name:
            return sock
    return None


def apply_settings(node, settings):
    for key, value in settings.items():
        if key in SKIP_SETTINGS or key.startswith("bl_"):
            continue
        if not hasattr(node, key):
            note("skip setting {0}.{1}: not in Blender 4.0".format(node.name, key))
            continue
        try:
            setattr(node, key, value)
        except Exception as exc:
            note("skip setting {0}.{1}: {2}".format(node.name, key, exc))
    node.label = settings.get("label") or ""
    node.mute = bool(settings.get("mute", False))
    node.hide = bool(settings.get("hide", False))
    if "width" in settings:
        node.width = settings["width"]
    location = settings.get("location")
    if isinstance(location, list) and len(location) >= 2:
        node.location = (location[0], location[1])


def set_input_defaults(node, inputs):
    for name, value in inputs or []:
        sock = find_socket(node.inputs, name)
        if sock is None or not hasattr(sock, "default_value"):
            if sock is None:
                note("skip input {0}.{1}: socket not in Blender 4.0".format(node.name, name))
            continue
        try:
            if isinstance(value, list):
                try:
                    width = len(sock.default_value)
                except TypeError:
                    width = None
                if width is not None and len(value) != width:
                    # The export stores colors as RGBA even on vector sockets.
                    fitted = list(value[:width])
                    if len(fitted) < width:
                        fitted.extend([1.0] * (width - len(fitted)))
                    value = fitted
            sock.default_value = value
        except Exception as exc:
            note("skip input {0}.{1}: {2}".format(node.name, name, exc))


def socket_index(name):
    if not name.startswith("Socket_"):
        raise RuntimeError("unexpected interface socket {0}".format(name))
    return int(name.split("_", 1)[1])


def interface_socket_type(bl_idname):
    if bl_idname.startswith("NodeSocketFloat"):
        return "NodeSocketFloat"
    if bl_idname.startswith("NodeSocketVector"):
        return "NodeSocketVector"
    if bl_idname in ("NodeSocketColor", "NodeSocketShader", "NodeSocketGeometry", "NodeSocketBool", "NodeSocketInt", "NodeSocketString"):
        return bl_idname
    raise RuntimeError("no interface type for {0}".format(bl_idname))


def build_interface(tree, links, created):
    specs = {}
    for src_name, src_sock, dst_name, dst_sock in links:
        if src_name == "Group Input":
            dest = find_socket(created[dst_name].inputs, dst_sock)
            if dest is None:
                raise RuntimeError("interface source {0} has no input {1}".format(dst_name, dst_sock))
            specs[socket_index(src_sock)] = ("INPUT", interface_socket_type(dest.bl_idname))
        if dst_name == "Group Output":
            source = find_socket(created[src_name].outputs, src_sock)
            if source is None:
                raise RuntimeError("interface target {0} has no output {1}".format(src_name, src_sock))
            specs[socket_index(dst_sock)] = ("OUTPUT", interface_socket_type(source.bl_idname))
    if not specs:
        return
    for index in range(max(specs) + 1):
        if index not in specs:
            raise RuntimeError("missing interface socket Socket_{0}".format(index))
        direction, socket_type = specs[index]
        tree.interface.new_socket(
            name="Socket_{0}".format(index),
            in_out=direction,
            socket_type=socket_type,
        )
    made = [
        sock.identifier
        for sock in tree.interface.items_tree
        if getattr(sock, "identifier", "").startswith("Socket_")
    ]
    expected = ["Socket_{0}".format(index) for index in range(max(specs) + 1)]
    if sorted(made, key=socket_index) != expected:
        raise RuntimeError("interface identifiers {0} != {1}".format(made, expected))


def make_links(tree, links, created):
    made = 0
    for src_name, src_sock, dst_name, dst_sock in links:
        source = find_socket(created[src_name].outputs, src_sock)
        dest = find_socket(created[dst_name].inputs, dst_sock)
        if source is None or dest is None:
            note(
                "MISSING LINK {0}.{1} -> {2}.{3}".format(src_name, src_sock, dst_name, dst_sock)
            )
            continue
        tree.links.new(source, dest)
        made += 1
    return made


def new_node(tree, spec, group_lookup, atlas):
    node = tree.nodes.new(spec["type"])
    node.name = spec["name"]
    if spec["type"] == "ShaderNodeGroup":
        node.node_tree = group_lookup[spec["group"]]
    if spec["type"] == "ShaderNodeTexImage" and spec.get("image"):
        node.image = atlas
    apply_settings(node, spec.get("settings") or {})
    set_input_defaults(node, spec.get("inputs") or [])
    return node


def build_tree(tree, record, group_lookup, atlas, is_group):
    created = {}
    for spec in record["nodes"]:
        if spec["type"] in ("NodeGroupInput", "NodeGroupOutput"):
            continue
        created[spec["name"]] = new_node(tree, spec, group_lookup, atlas)
    if is_group:
        build_interface(tree, record["links"], created)
        for spec in record["nodes"]:
            if spec["type"] not in ("NodeGroupInput", "NodeGroupOutput"):
                continue
            created[spec["name"]] = new_node(tree, spec, group_lookup, atlas)
    made = make_links(tree, record["links"], created)
    return made, len(record["links"]), len(created)


def tree_kind(record):
    for spec in record["nodes"]:
        if spec["type"].startswith("GeometryNode"):
            return "GeometryNodeTree"
    return "ShaderNodeTree"


atlas = None
group_lookup = {}


def prepare_atlas():
    global atlas
    exr = OUT / "cache" / "irradiance_0240.exr"
    if exr.exists():
        atlas = bpy.data.images.load(str(exr))
        atlas.name = "Optical irradiance | animated atlas"
        atlas.colorspace_settings.name = "Non-Color"
        atlas.pack()
        note(
            "atlas loaded {0} {1}x{2} Non-Color".format(
                exr.name, atlas.size[0], atlas.size[1]
            )
        )
        return
    atlas = bpy.data.images.new(
        "Optical irradiance | animated atlas",
        768,
        616,
        alpha=False,
        float_buffer=True,
    )
    atlas.colorspace_settings.name = "Non-Color"
    atlas.pixels.foreach_set([0.0] * (768 * 616 * 4))
    note("atlas placeholder 768x616 Non-Color; cache/irradiance_0240.exr is not built yet")


def build_groups():
    shader_groups = []
    geometry_groups = []
    for name, record in groups_data.items():
        kind = tree_kind(record)
        group = bpy.data.node_groups.new(name, kind)
        group_lookup[name] = group
        if kind == "GeometryNodeTree":
            geometry_groups.append(name)
        else:
            shader_groups.append(name)
    for name, record in groups_data.items():
        made, total, nodes = build_tree(group_lookup[name], record, group_lookup, atlas, True)
        note("group {0}: nodes={1} links={2}/{3}".format(name, nodes, made, total))
    note("shader groups {0}".format(len(shader_groups)))
    note("geometry groups {0}".format(len(geometry_groups)))


built_materials = {}


def blender_material(name):
    # OBJ import creates a default Principled material for each usemtl name.
    # Reuse that datablock, but always replace its node tree from the JSON.
    if name in built_materials:
        return built_materials[name]
    record = materials_data[name]
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.node_tree.nodes.clear()
    made, total, nodes = build_tree(mat.node_tree, record, group_lookup, atlas, False)
    for node in record["nodes"]:
        if node["type"] != "ShaderNodeBsdfPrincipled":
            continue
        values = {item[0]: item[1] for item in node["inputs"]}
        transmission = values.get("Transmission Weight", 0.0)
        if isinstance(transmission, (int, float)) and transmission > 0.0:
            mat.use_screen_refraction = True
    built_materials[name] = mat
    note("material {0}: nodes={1} links={2}/{3}".format(name, nodes, made, total))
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


def set_if_present(datablock, key, value):
    if hasattr(datablock, key):
        setattr(datablock, key, value)
        return True
    note("skip light setting {0}: not in Blender 4.0".format(key))
    return False


try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = scene_data["unit_system"]
    scene.unit_settings.scale_length = scene_data["unit_scale"]
    prepare_atlas()
    build_groups()
    if any(line.startswith("MISSING LINK") for line in log):
        raise RuntimeError("node group links were not all created")

    loaded = 0
    worst = 0.0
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
        for axis in range(3):
            worst = max(worst, abs(lows[axis] - expect[0][axis]), abs(highs[axis] - expect[1][axis]))
        note(
            "object {0}: verts={1} slots={2} bbox=({3:.3f},{4:.3f},{5:.3f})-({6:.3f},{7:.3f},{8:.3f})".format(
                entry["name"],
                len(obj.data.vertices),
                len(obj.material_slots),
                lows[0],
                lows[1],
                lows[2],
                highs[0],
                highs[1],
                highs[2],
            )
        )
        loaded += 1
    note("loaded_meshes {0} worst_bbox_abs {1:.6f}".format(loaded, worst))

    camera = bpy.data.cameras.new(camera_data["name"])
    camera_obj = bpy.data.objects.new(camera_data["name"], camera)
    scene.collection.objects.link(camera_obj)
    camera_obj.matrix_world = Matrix(camera_data["blender"]["local_to_world"])
    settings = camera_data["settings"]
    camera.type = settings.get("type") or "PERSP"
    camera.lens = settings["lens"]
    camera.sensor_width = settings["sensor_width"]
    camera.sensor_height = settings["sensor_height"]
    camera.sensor_fit = settings["sensor_fit"]
    camera.shift_x = settings["shift_x"]
    camera.shift_y = settings["shift_y"]
    camera.clip_start = settings["clip_start"]
    camera.clip_end = settings["clip_end"]
    camera.dof.use_dof = bool(camera_data["dof"]["use_dof"])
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
            light.color = settings["temperature_color"][:3]
        else:
            light.color = settings["color"][:3]
        light.energy = settings["energy"]
        for key in (
            "specular_factor",
            "diffuse_factor",
            "transmission_factor",
            "volume_factor",
            "use_shadow",
            "shadow_soft_size",
            "use_soft_falloff",
            "show_cone",
        ):
            if key in settings:
                set_if_present(light, key, settings[key])
        if settings["type"] == "SPOT":
            light.spot_size = settings["spot_size"]
            light.spot_blend = settings["spot_blend"]
        elif settings["type"] == "AREA":
            light.shape = settings.get("shape") or "SQUARE"
            light.size = settings["size"]
            light.size_y = settings.get("size_y", light.size)
            if "spread" in settings:
                set_if_present(light, "spread", settings["spread"])
        if "cycles" in entry:
            light.cycles.max_bounces = entry["cycles"]["max_bounces"]
            light.cycles.use_multiple_importance_sampling = entry["cycles"]["use_multiple_importance_sampling"]
        light_obj = bpy.data.objects.new(entry["name"], light)
        light_obj.matrix_world = Matrix(entry["blender"]["local_to_world"])
        visibility = entry["visibility"]
        light_obj.visible_camera = visibility["camera"]
        light_obj.visible_diffuse = visibility["diffuse"]
        light_obj.visible_glossy = visibility["glossy"]
        light_obj.visible_transmission = visibility["transmission"]
        light_obj.visible_shadow = visibility["shadow"]
        hidden = bool(entry.get("hidden")) or settings["energy"] == 0
        light_obj.hide_render = hidden
        light_obj.hide_viewport = hidden
        scene.collection.objects.link(light_obj)
        location = light_obj.matrix_world.translation
        note(
            "light {0}: type={1} energy={2} hidden={3} color=({4:.3f},{5:.3f},{6:.3f}) glossy={7} transmission={8} location=({9:.3f},{10:.3f},{11:.3f})".format(
                entry["name"],
                settings["type"],
                settings["energy"],
                hidden,
                light.color[0],
                light.color[1],
                light.color[2],
                light_obj.visible_glossy,
                light_obj.visible_transmission,
                location.x,
                location.y,
                location.z,
            )
        )
        if settings["type"] == "AREA":
            note(
                "area {0}: shape={1} size={2:.3f} size_y={3:.3f}".format(
                    entry["name"], light.shape, light.size, light.size_y
                )
            )

    world = bpy.data.worlds.new("Sample 001 World")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes.clear()
    made, total, nodes = build_tree(world.node_tree, scene_data["world"], group_lookup, atlas, False)
    note("world nodes={0} links={1}/{2}".format(nodes, made, total))

    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 128
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 8
    scene.cycles.transmission_bounces = 8
    scene.cycles.caustics_reflective = False
    scene.cycles.caustics_refractive = False
    resolution = camera_data["resolution"]
    scene.render.resolution_x = int(resolution[0])
    scene.render.resolution_y = int(resolution[1])
    scene.render.resolution_percentage = int(resolution[2])
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(OUT / "render-3840x2160.png")
    scene.view_settings.view_transform = "Filmic"
    scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0

    for group in group_lookup.values():
        if group.users == 0:
            group.use_fake_user = True
            note("fake user on unused group {0}".format(group.name))
    glass = bpy.data.materials["OPTICS | Clear Glass"].node_tree
    glass_bsdf = next(node for node in glass.nodes if node.type == "BSDF_PRINCIPLED")
    glass_transmission = float(glass_bsdf.inputs["Transmission Weight"].default_value)
    floor = bpy.data.materials["ARCH | Satin Polished Concrete"].node_tree
    floor_groups = [node.node_tree.name for node in floor.nodes if node.type == "GROUP"]
    floor_group = next(node for node in floor.nodes if node.type == "GROUP")
    floor_color = [float(channel) for channel in floor_group.inputs["Socket_0"].default_value]
    note("glass transmission {0:.3f}".format(glass_transmission))
    note("floor groups {0} base=({1:.3f},{2:.3f},{3:.3f})".format(floor_groups, floor_color[0], floor_color[1], floor_color[2]))
    if glass_transmission < 0.5 or not floor_groups or max(floor_color) < 0.05:
        raise RuntimeError("materials were left as OBJ defaults or base color collapsed")
    missing = [line for line in log if line.startswith("MISSING LINK")]
    note("missing_links {0}".format(len(missing)))
    if missing:
        raise RuntimeError("node links were not all created")

    blend_path = OUT / "sample-001.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    note("saved {0}".format(blend_path))

    if CHECK:
        scene.render.resolution_x = 960
        scene.render.resolution_y = 540
        scene.cycles.samples = 32
        scene.render.filepath = str(OUT / "render-check.png")
        bpy.ops.render.render(write_still=True)
        note("check render {0} samples {1}".format(scene.render.filepath, scene.cycles.samples))
except Exception:
    note("BUILD_FAILED")
    note(traceback.format_exc())
    (OUT / "build_log.txt").write_text("\n".join(log) + "\n")
    sys.exit(1)
finally:
    (OUT / "build_log.txt").write_text("\n".join(log) + "\n")
