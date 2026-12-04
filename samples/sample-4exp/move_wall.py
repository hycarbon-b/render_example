"""Keep the round-wall radius and move its center.

The radius stays 6.7051 m. The center moves along the line through Lucy
and the opening, toward the camera, until the far inner wall is one
quarter of the old radial distance from their midpoint: 1.676275 m.
The camera stays inside the circle. Saves sample-4exp.blend only.
"""

import math

import bmesh
import bpy

CENTER = (2.13091626, -2.13091626)
OPENING = (-1.60, 1.60)
RADIUS = 6.7051
THICKNESS = 0.20
HOLE_RADIUS = 0.98
WALL_Z = (0.0, 4.04)
CEILING_Z = (4.0, 4.2)
FLOOR_Z = (-0.2, 0.0)
SEGMENTS = 160
DISK_SEGMENTS = 80


def link_mesh(name, bm, materials, smooth):
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    for face in bm.faces:
        face.smooth = smooth
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    for material in materials:
        obj.data.materials.append(material)
    return obj


def drop(name):
    obj = bpy.data.objects.get(name)
    if obj is None:
        return
    mesh = obj.data
    bpy.data.objects.remove(obj, do_unlink=True)
    if mesh.users == 0:
        bpy.data.meshes.remove(mesh)


def ring(bm, center, radius, z, segments):
    verts = []
    for index in range(segments):
        angle = 2.0 * math.pi * index / segments
        verts.append(bm.verts.new((
            center[0] + radius * math.cos(angle),
            center[1] + radius * math.sin(angle),
            z,
        )))
    return verts


def loop(bm, a, b):
    count = len(a)
    for index in range(count):
        nxt = (index + 1) % count
        bm.faces.new((a[index], a[nxt], b[nxt], b[index]))


def build_wall(material):
    bm = bmesh.new()
    inner_bottom = ring(bm, CENTER, RADIUS, WALL_Z[0], SEGMENTS)
    outer_bottom = ring(bm, CENTER, RADIUS + THICKNESS, WALL_Z[0], SEGMENTS)
    inner_top = ring(bm, CENTER, RADIUS, WALL_Z[1], SEGMENTS)
    outer_top = ring(bm, CENTER, RADIUS + THICKNESS, WALL_Z[1], SEGMENTS)
    loop(bm, inner_bottom, outer_bottom)
    loop(bm, outer_top, inner_top)
    loop(bm, inner_top, inner_bottom)
    loop(bm, outer_bottom, outer_top)
    return link_mesh("Round wall", bm, [material], True)


def build_ceiling(material):
    bm = bmesh.new()
    outer = RADIUS + 0.06
    inner_bottom = ring(bm, OPENING, HOLE_RADIUS, CEILING_Z[0], DISK_SEGMENTS)
    outer_bottom = ring(bm, CENTER, outer, CEILING_Z[0], DISK_SEGMENTS)
    inner_top = ring(bm, OPENING, HOLE_RADIUS, CEILING_Z[1], DISK_SEGMENTS)
    outer_top = ring(bm, CENTER, outer, CEILING_Z[1], DISK_SEGMENTS)
    loop(bm, outer_bottom, inner_bottom)
    loop(bm, inner_top, outer_top)
    loop(bm, inner_bottom, inner_top)
    loop(bm, outer_top, outer_bottom)
    return link_mesh("Round ceiling", bm, [material], True)


def build_floor(material):
    bm = bmesh.new()
    outer = RADIUS + THICKNESS
    center_bottom = bm.verts.new((CENTER[0], CENTER[1], FLOOR_Z[0]))
    center_top = bm.verts.new((CENTER[0], CENTER[1], FLOOR_Z[1]))
    bottom = ring(bm, CENTER, outer, FLOOR_Z[0], DISK_SEGMENTS)
    top = ring(bm, CENTER, outer, FLOOR_Z[1], DISK_SEGMENTS)
    for index in range(DISK_SEGMENTS):
        nxt = (index + 1) % DISK_SEGMENTS
        bm.faces.new((center_bottom, bottom[nxt], bottom[index]))
        bm.faces.new((center_top, top[index], top[nxt]))
    loop(bm, bottom, top)
    obj = link_mesh("Round floor", bm, [material], False)
    for face in obj.data.polygons:
        face.use_smooth = False
    return obj


def wire_angle(group):
    """Map the full circle around CENTER into the left-wall atlas tile."""
    image = next(node for node in group.nodes if node.type == "TEX_IMAGE")
    for link in list(image.inputs["Vector"].links):
        group.links.remove(link)
    geometry = group.nodes.new("ShaderNodeNewGeometry")
    separate = group.nodes.new("ShaderNodeSeparateXYZ")
    group.links.new(geometry.outputs["Position"], separate.inputs["Vector"])
    dx = group.nodes.new("ShaderNodeMath")
    dx.operation = "SUBTRACT"
    dx.inputs[1].default_value = CENTER[0]
    dy = group.nodes.new("ShaderNodeMath")
    dy.operation = "SUBTRACT"
    dy.inputs[1].default_value = CENTER[1]
    group.links.new(separate.outputs["X"], dx.inputs[0])
    group.links.new(separate.outputs["Y"], dy.inputs[0])
    angle = group.nodes.new("ShaderNodeMath")
    angle.operation = "ARCTAN2"
    group.links.new(dy.outputs["Value"], angle.inputs[0])
    group.links.new(dx.outputs["Value"], angle.inputs[1])
    shifted = group.nodes.new("ShaderNodeMath")
    shifted.operation = "ADD"
    shifted.inputs[1].default_value = math.pi
    group.links.new(angle.outputs["Value"], shifted.inputs[0])
    param = group.nodes.new("ShaderNodeMath")
    param.operation = "DIVIDE"
    param.inputs[1].default_value = 2.0 * math.pi
    group.links.new(shifted.outputs["Value"], param.inputs[0])
    column = group.nodes.new("ShaderNodeMath")
    column.operation = "MULTIPLY_ADD"
    column.inputs[1].default_value = 255.0
    column.inputs[2].default_value = 256.0
    group.links.new(param.outputs["Value"], column.inputs[0])
    xcoord = group.nodes.new("ShaderNodeMath")
    xcoord.operation = "DIVIDE"
    xcoord.inputs[1].default_value = 768.0
    group.links.new(column.outputs["Value"], xcoord.inputs[0])
    row = group.nodes.new("ShaderNodeMath")
    row.operation = "DIVIDE"
    row.inputs[1].default_value = 4.0
    group.links.new(separate.outputs["Z"], row.inputs[0])
    row_px = group.nodes.new("ShaderNodeMath")
    row_px.operation = "MULTIPLY"
    row_px.inputs[1].default_value = 256.0 / 616.0
    group.links.new(row.outputs["Value"], row_px.inputs[0])
    combine = group.nodes.new("ShaderNodeCombineXYZ")
    group.links.new(xcoord.outputs["Value"], combine.inputs["X"])
    group.links.new(row_px.outputs["Value"], combine.inputs["Y"])
    group.links.new(combine.outputs["Vector"], image.inputs["Vector"])


def round_material():
    material = bpy.data.materials.get("ARCH | Round wall")
    if material is None:
        material = bpy.data.materials["ARCH | Warm Architectural Concrete.001"].copy()
        material.name = "ARCH | Round wall"
    group = bpy.data.node_groups.get("Photon receiver | round")
    if group is None:
        group = bpy.data.node_groups["Photon receiver | left"].copy()
        group.name = "Photon receiver | round"
    for node in material.node_tree.nodes:
        if node.type == "GROUP" and node.node_tree and "Photon" in node.node_tree.name:
            node.node_tree = group
    wire_angle(group)
    return material


def main():
    if not bpy.data.filepath.endswith("sample-4exp.blend"):
        raise RuntimeError(bpy.data.filepath)
    for name in ("Round wall", "Round ceiling", "Round floor"):
        drop(name)
    wall = build_wall(round_material())
    ceiling = build_ceiling(bpy.data.materials["ARCH | Warm Concrete Ceiling"])
    floor = build_floor(bpy.data.materials["ARCH | Satin Polished Concrete.001"])
    for obj in (wall, ceiling, floor):
        print("MOVED", obj.name, "v", len(obj.data.vertices), flush=True)
    print(
        "RADIUS", RADIUS,
        "CENTER", tuple(round(v, 5) for v in CENTER),
        "FAR_GAP", round(RADIUS / 4.0, 6),
        flush=True,
    )
    bpy.ops.wm.save_mainfile()
    print("SAVED", bpy.data.filepath, flush=True)


if __name__ == "__main__":
    main()
