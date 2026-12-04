"""Pull the round wall in to a quarter of its radius.

The axis is the midpoint of Lucy's plan center (-1.25, 1.25) and the
opening center (-1.60, 1.60). The previous inner radius was 6.7051 m.
The new one is 1.676275 m. The wall is the far arc, 220 degrees, open
toward the camera so the statue stays in view. Ceiling and floor follow
that radius. Saves sample-4exp.blend only.
"""

import math

import bmesh
import bpy

AXIS = (-1.425, 1.425)
OPENING = (-1.60, 1.60)
RADIUS = 6.7051 / 4.0
THICKNESS = 0.20
HOLE_RADIUS = 0.98
FAR = 2.3882197819958386
HALF = math.radians(110.0)
WALL_Z = (0.0, 4.04)
CEILING_Z = (4.0, 4.2)
FLOOR_Z = (-0.2, 0.0)
ARC_SEGMENTS = 96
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


def arc(bm, radius, z, segments):
    a0 = FAR - HALF
    a1 = FAR + HALF
    verts = []
    for index in range(segments + 1):
        angle = a0 + (a1 - a0) * index / segments
        verts.append(bm.verts.new((
            AXIS[0] + radius * math.cos(angle),
            AXIS[1] + radius * math.sin(angle),
            z,
        )))
    return verts


def bridge(bm, a, b):
    for index in range(len(a) - 1):
        bm.faces.new((a[index], a[index + 1], b[index + 1], b[index]))


def build_wall(material):
    bm = bmesh.new()
    inner_bottom = arc(bm, RADIUS, WALL_Z[0], ARC_SEGMENTS)
    outer_bottom = arc(bm, RADIUS + THICKNESS, WALL_Z[0], ARC_SEGMENTS)
    inner_top = arc(bm, RADIUS, WALL_Z[1], ARC_SEGMENTS)
    outer_top = arc(bm, RADIUS + THICKNESS, WALL_Z[1], ARC_SEGMENTS)
    bridge(bm, inner_bottom, outer_bottom)
    bridge(bm, outer_top, inner_top)
    bridge(bm, inner_top, inner_bottom)
    bridge(bm, outer_bottom, outer_top)
    for end in (0, -1):
        bm.faces.new((
            inner_bottom[end],
            outer_bottom[end],
            outer_top[end],
            inner_top[end],
        ))
    return link_mesh("Round wall", bm, [material], True)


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


def build_ceiling(material):
    bm = bmesh.new()
    outer = RADIUS + 0.06
    inner_bottom = ring(bm, OPENING, HOLE_RADIUS, CEILING_Z[0], DISK_SEGMENTS)
    outer_bottom = ring(bm, AXIS, outer, CEILING_Z[0], DISK_SEGMENTS)
    inner_top = ring(bm, OPENING, HOLE_RADIUS, CEILING_Z[1], DISK_SEGMENTS)
    outer_top = ring(bm, AXIS, outer, CEILING_Z[1], DISK_SEGMENTS)
    loop(bm, outer_bottom, inner_bottom)
    loop(bm, inner_top, outer_top)
    loop(bm, inner_bottom, inner_top)
    loop(bm, outer_top, outer_bottom)
    return link_mesh("Round ceiling", bm, [material], True)


def build_floor(material):
    bm = bmesh.new()
    outer = RADIUS + THICKNESS
    center_bottom = bm.verts.new((AXIS[0], AXIS[1], FLOOR_Z[0]))
    center_top = bm.verts.new((AXIS[0], AXIS[1], FLOOR_Z[1]))
    bottom = ring(bm, AXIS, outer, FLOOR_Z[0], DISK_SEGMENTS)
    top = ring(bm, AXIS, outer, FLOOR_Z[1], DISK_SEGMENTS)
    for index in range(DISK_SEGMENTS):
        nxt = (index + 1) % DISK_SEGMENTS
        bm.faces.new((center_bottom, bottom[nxt], bottom[index]))
        bm.faces.new((center_top, top[index], top[nxt]))
    loop(bm, bottom, top)
    obj = link_mesh("Round floor", bm, [material], False)
    for face in obj.data.polygons:
        face.use_smooth = False
    return obj


def round_material():
    source = bpy.data.materials["ARCH | Warm Architectural Concrete.001"]
    material = source.copy()
    material.name = "ARCH | Round wall"
    group = bpy.data.node_groups["Photon receiver | left"].copy()
    group.name = "Photon receiver | round"
    for node in material.node_tree.nodes:
        if node.type == "GROUP" and node.node_tree and node.node_tree.name.startswith("Photon receiver"):
            node.node_tree = group
    image = next(node for node in group.nodes if node.type == "TEX_IMAGE")
    for link in list(image.inputs["Vector"].links):
        group.links.remove(link)
    tree = group
    geometry = tree.nodes.new("ShaderNodeNewGeometry")
    separate = tree.nodes.new("ShaderNodeSeparateXYZ")
    tree.links.new(geometry.outputs["Position"], separate.inputs["Vector"])
    dx = tree.nodes.new("ShaderNodeMath")
    dx.operation = "SUBTRACT"
    dx.inputs[1].default_value = AXIS[0]
    dy = tree.nodes.new("ShaderNodeMath")
    dy.operation = "SUBTRACT"
    dy.inputs[1].default_value = AXIS[1]
    tree.links.new(separate.outputs["X"], dx.inputs[0])
    tree.links.new(separate.outputs["Y"], dy.inputs[0])
    angle = tree.nodes.new("ShaderNodeMath")
    angle.operation = "ARCTAN2"
    tree.links.new(dy.outputs["Value"], angle.inputs[0])
    tree.links.new(dx.outputs["Value"], angle.inputs[1])
    delta = tree.nodes.new("ShaderNodeMath")
    delta.operation = "SUBTRACT"
    delta.inputs[1].default_value = FAR
    tree.links.new(angle.outputs["Value"], delta.inputs[0])
    sine = tree.nodes.new("ShaderNodeMath")
    sine.operation = "SINE"
    cosine = tree.nodes.new("ShaderNodeMath")
    cosine.operation = "COSINE"
    tree.links.new(delta.outputs["Value"], sine.inputs[0])
    tree.links.new(delta.outputs["Value"], cosine.inputs[0])
    wrapped = tree.nodes.new("ShaderNodeMath")
    wrapped.operation = "ARCTAN2"
    tree.links.new(sine.outputs["Value"], wrapped.inputs[0])
    tree.links.new(cosine.outputs["Value"], wrapped.inputs[1])
    unit = tree.nodes.new("ShaderNodeMath")
    unit.operation = "DIVIDE"
    unit.inputs[1].default_value = HALF
    tree.links.new(wrapped.outputs["Value"], unit.inputs[0])
    shifted = tree.nodes.new("ShaderNodeMath")
    shifted.operation = "ADD"
    shifted.inputs[1].default_value = 1.0
    tree.links.new(unit.outputs["Value"], shifted.inputs[0])
    param = tree.nodes.new("ShaderNodeMath")
    param.operation = "MULTIPLY"
    param.inputs[1].default_value = 0.5
    tree.links.new(shifted.outputs["Value"], param.inputs[0])
    column = tree.nodes.new("ShaderNodeMath")
    column.operation = "MULTIPLY_ADD"
    column.inputs[1].default_value = 255.0
    column.inputs[2].default_value = 256.0
    tree.links.new(param.outputs["Value"], column.inputs[0])
    xcoord = tree.nodes.new("ShaderNodeMath")
    xcoord.operation = "DIVIDE"
    xcoord.inputs[1].default_value = 768.0
    tree.links.new(column.outputs["Value"], xcoord.inputs[0])
    row = tree.nodes.new("ShaderNodeMath")
    row.operation = "DIVIDE"
    row.inputs[1].default_value = 4.0
    tree.links.new(separate.outputs["Z"], row.inputs[0])
    row_px = tree.nodes.new("ShaderNodeMath")
    row_px.operation = "MULTIPLY"
    row_px.inputs[1].default_value = 256.0 / 616.0
    tree.links.new(row.outputs["Value"], row_px.inputs[0])
    combine = tree.nodes.new("ShaderNodeCombineXYZ")
    tree.links.new(xcoord.outputs["Value"], combine.inputs["X"])
    tree.links.new(row_px.outputs["Value"], combine.inputs["Y"])
    tree.links.new(combine.outputs["Vector"], image.inputs["Vector"])
    print("MATERIAL", material.name, group.name, flush=True)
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
        xs = [vert.co.x for vert in obj.data.vertices]
        ys = [vert.co.y for vert in obj.data.vertices]
        print(
            "MOVED", obj.name,
            "x", round(min(xs), 3), round(max(xs), 3),
            "y", round(min(ys), 3), round(max(ys), 3),
            "v", len(obj.data.vertices),
            flush=True,
        )
    print("RADIUS", round(RADIUS, 6), "AXIS", AXIS, "FAR_DEG", round(math.degrees(FAR), 3), flush=True)
    bpy.ops.wm.save_mainfile()
    print("SAVED", bpy.data.filepath, flush=True)


if __name__ == "__main__":
    main()
