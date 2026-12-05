"""Build sample 004 from the locked sample 003 file. Does not save sample 003.

Marble follows the notes: subsurface weight 0.9, scale 8 mm, warm radius,
roughness centered at 0.33, sheen, a thin coat, and a 0.2 mm bump.
The skylight glass and water are smooth-shaded, the water tint is pulled
toward white, and a backdrop lamp sits above the water so the opening reads
as a bright rippled panel. The old reveal is moved onto the current opening.
The two visible walls get meter UVs, a shallow cut joint every 2 m, and a
darker band in the concrete shader.

  blender --background samples/sample-003/sample-003.blend \
      --python samples/sample-004/build_sample004.py
"""

import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

ROOT = Path("/workspace")
DEST = ROOT / "samples/sample-004/sample-004.blend"


def shade_smooth_field(obj, angle):
    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    for face in bm.faces:
        face.smooth = True
    for edge in bm.edges:
        if len(edge.link_faces) == 2 and edge.calc_face_angle(0.0) < angle:
            edge.smooth = True
        else:
            edge.smooth = False
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    smooth = sum(1 for poly in mesh.polygons if poly.use_smooth)
    print("SMOOTH", obj.name, smooth, "/", len(mesh.polygons), flush=True)


def set_input(node, name, value):
    sock = node.inputs[name]
    sock.default_value = value


def tune_marble():
    group = bpy.data.node_groups["LUCY | Natural Aged Marble"]
    bsdf = next(node for node in group.nodes if node.type == "BSDF_PRINCIPLED")
    set_input(bsdf, "Subsurface Weight", 0.9)
    set_input(bsdf, "Subsurface Scale", 0.008)
    set_input(bsdf, "Subsurface Radius", (1.0, 0.4, 0.18))
    set_input(bsdf, "Transmission Weight", 0.0)
    set_input(bsdf, "Specular IOR Level", 0.35)
    set_input(bsdf, "Sheen Weight", 0.2)
    set_input(bsdf, "Sheen Roughness", 0.6)
    set_input(bsdf, "Sheen Tint", (0.90, 0.86, 0.78, 1.0))
    set_input(bsdf, "Coat Weight", 0.08)
    set_input(bsdf, "Coat Roughness", 0.03)
    ao = next(node for node in group.nodes if node.type == "AMBIENT_OCCLUSION")
    ao.inputs["Distance"].default_value = 0.008
    group.nodes["Math.006"].inputs[1].default_value = 0.06
    group.nodes["Math.007"].inputs[0].default_value = 0.94
    group.nodes["Math.013"].inputs[0].default_value = 0.03
    inst = next(
        node
        for node in bpy.data.materials["LUCY | Natural Aged Marble.001"].node_tree.nodes
        if node.type == "GROUP" and node.node_tree == group
    )
    inst.inputs[0].default_value = (0.86, 0.83, 0.76)
    inst.inputs[1].default_value = 0.06
    inst.inputs[4].default_value = 0.33
    inst.inputs[5].default_value = 0.035
    inst.inputs[6].default_value = 0.08
    inst.inputs[7].default_value = 0.0002
    print(
        "MARBLE",
        "sss", bsdf.inputs["Subsurface Weight"].default_value,
        "scale", bsdf.inputs["Subsurface Scale"].default_value,
        "rough_center", inst.inputs[4].default_value,
        "bump_m", inst.inputs[7].default_value,
        flush=True,
    )


def tune_opening():
    shade_smooth_field(bpy.data.objects["glass"], math.radians(40))
    shade_smooth_field(bpy.data.objects["Water"], math.radians(40))
    for name in ("OPTICS | Clear Glass", "Water to glass | Scene"):
        bsdf = next(node for node in bpy.data.materials[name].node_tree.nodes if node.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Roughness"].default_value = 0.012
    water = bpy.data.materials["OPTICS | Pale Blue Water"]
    tint = next(node for node in water.node_tree.nodes if node.type == "GROUP")
    tint.inputs[0].default_value = (0.93, 0.95, 0.97, 1.0)
    tint.inputs[1].default_value = 0.12
    water_bsdf = next(node for node in water.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    water_bsdf.inputs["Roughness"].default_value = 0.02
    reveal = bpy.data.objects["Skylight | recessed graphite reveal"]
    reveal.location = (0.4, -0.4, 0.0)
    light_data = bpy.data.lights.new("Skylight backdrop", "AREA")
    light_data.shape = "SQUARE"
    light_data.size = 1.7
    light_data.energy = 280.0
    light_data.color = (1.0, 0.98, 0.94)
    lamp = bpy.data.objects.new("Skylight backdrop", light_data)
    lamp.location = (-1.6, 1.6, 4.16)
    bpy.context.scene.collection.objects.link(lamp)
    form = bpy.data.objects["Skylight form"]
    form.data.energy = 24.0
    print(
        "OPENING",
        "reveal", tuple(round(v, 3) for v in reveal.location),
        "backdrop", lamp.location.z, light_data.energy,
        "form", form.data.energy,
        "water_mix", tint.inputs[1].default_value,
        flush=True,
    )


def cut_groove(wall_name, location, scale):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location)
    cutter = bpy.context.active_object
    cutter.name = "joint cutter"
    cutter.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    wall = bpy.data.objects[wall_name]
    modifier = wall.modifiers.new("joint", "BOOLEAN")
    modifier.operation = "DIFFERENCE"
    modifier.solver = "EXACT"
    modifier.object = cutter
    bpy.ops.object.select_all(action="DESELECT")
    wall.select_set(True)
    bpy.context.view_layer.objects.active = wall
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    bpy.data.objects.remove(cutter, do_unlink=True)


def meter_uv(obj, kind):
    mesh = obj.data
    layer = mesh.uv_layers.active
    count = 0
    for poly in mesh.polygons:
        normal = poly.normal
        if kind == "left" and normal.x < 0.9:
            continue
        if kind == "back" and normal.y > -0.9:
            continue
        for loop_index in poly.loop_indices:
            vertex = mesh.vertices[mesh.loops[loop_index].vertex_index].co
            if kind == "left":
                layer.data[loop_index].uv = (vertex.y + 3.0, vertex.z)
            else:
                layer.data[loop_index].uv = (vertex.x + 3.2, vertex.z)
        count += 1
    print("UV", obj.name, kind, "faces", count, flush=True)


def math_node(group, operation, a, b, x, y):
    node = group.nodes.new("ShaderNodeMath")
    node.operation = operation
    node.location = (x, y)
    if isinstance(a, float):
        node.inputs[0].default_value = a
    else:
        group.links.new(a, node.inputs[0])
    if isinstance(b, float):
        node.inputs[1].default_value = b
    else:
        group.links.new(b, node.inputs[1])
    return node.outputs[0]


def add_joint_shader():
    source = bpy.data.node_groups["ARCH | Warm Architectural Concrete"]
    group = source.copy()
    group.name = "ARCH | Corner wall"
    scale_node = next(node for node in group.nodes if node.type == "VECT_MATH" and node.operation == "SCALE")
    scale_input = scale_node.inputs["Scale"]
    if not scale_input.is_linked:
        raise RuntimeError("the concrete color has no scale input")
    incoming = scale_input.links[0]
    scale = incoming.from_node
    group.links.remove(incoming)
    target = scale_input
    uv = group.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "UVMap"
    uv.location = (-980, -560)
    separate = group.nodes.new("ShaderNodeSeparateXYZ")
    separate.location = (-780, -560)
    group.links.new(uv.outputs["UV"], separate.inputs["Vector"])
    wrapped = math_node(group, "MODULO", separate.outputs["X"], 2.0, -560, -480)
    low = math_node(group, "LESS_THAN", wrapped, 0.011, -360, -420)
    high = math_node(group, "GREATER_THAN", wrapped, 1.989, -360, -540)
    vertical = math_node(group, "MAXIMUM", low, high, -160, -480)
    above = math_node(group, "GREATER_THAN", separate.outputs["Y"], 3.90, -360, -680)
    below = math_node(group, "LESS_THAN", separate.outputs["Y"], 3.94, -360, -800)
    ceiling = math_node(group, "MULTIPLY", above, below, -160, -720)
    mask = math_node(group, "MAXIMUM", vertical, ceiling, 40, -600)
    dark = math_node(group, "MULTIPLY", mask, 0.18, 220, -600)
    factor = math_node(group, "SUBTRACT", 1.0, dark, 400, -600)
    multiply = group.nodes.new("ShaderNodeMath")
    multiply.operation = "MULTIPLY"
    multiply.location = (580, scale.location[1])
    group.links.new(scale.outputs[0], multiply.inputs[0])
    group.links.new(factor, multiply.inputs[1])
    group.links.new(multiply.outputs[0], target)
    for material_name in (
        "ARCH | Warm Architectural Concrete.001",
        "ARCH | Warm Architectural Concrete.002",
    ):
        material = bpy.data.materials[material_name]
        node = next(
            item
            for item in material.node_tree.nodes
            if item.type == "GROUP" and item.node_tree == source
        )
        node.node_tree = group
    print("JOINTS group", group.name, flush=True)


def tune_walls():
    cut_groove("left", (-3.004, -1.0, 2.0), (0.012, 0.018, 3.7))
    cut_groove("left", (-3.004, 1.0, 2.0), (0.012, 0.018, 3.7))
    cut_groove("back", (-1.2, 3.004, 2.0), (0.018, 0.012, 3.7))
    cut_groove("back", (0.8, 3.004, 2.0), (0.018, 0.012, 3.7))
    meter_uv(bpy.data.objects["left"], "left")
    meter_uv(bpy.data.objects["back"], "back")
    add_joint_shader()
    print(
        "WALLS",
        "left", len(bpy.data.objects["left"].data.polygons),
        "back", len(bpy.data.objects["back"].data.polygons),
        flush=True,
    )


def main():
    if not bpy.data.filepath.endswith("sample-003.blend"):
        raise RuntimeError("open sample-003.blend; this script saves a copy")
    before = Path(bpy.data.filepath).stat()
    tune_marble()
    tune_opening()
    tune_walls()
    scene = bpy.context.scene
    scene["sample"] = "004"
    scene.cycles.samples = 128
    scene.cycles.use_denoising = False
    scene.cycles.caustics_refractive = False
    scene.cycles.caustics_reflective = False
    DEST.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(DEST), copy=True, compress=True)
    after = Path(bpy.data.filepath).stat()
    if after.st_size != before.st_size or after.st_mtime != before.st_mtime:
        raise RuntimeError("sample 003 was saved")
    if Path(bpy.data.filepath).name != "sample-003.blend":
        raise RuntimeError("the open file changed")
    print("SAVED", DEST, DEST.stat().st_size, "source", after.st_size, flush=True)


if __name__ == "__main__":
    main()
