"""Model edits for one sample 005 file.

The open file must be sample-005-square.blend or sample-005-round.blend,
copied from sample 004 or sample 4exp. This script saves that copy only.

Shared by both rooms: the scanned flame and the octagonal plinth are cut
out of Lucy, the statue drops until the rock sits on the large disc, a
lowpoly crystal replaces the flame, and the disc gets an aged stone shader
plus a gold inlay.

The shell differs. The square copy recesses the rectangular skylight trim
and adds concave UV joints on the left/back corner. The round copy does the
same to the circular trim and the wall-ceiling ring.
"""

import json
import math
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

OPENING = (-1.60, 1.60)
GLASS_X = (-2.6, -0.6)
GLASS_Y = (0.6, 2.6)
HOLE_GROW = 0.078
TRIM_CLEAR = 0.012
TRIM_Z = (4.013, 4.046)
ROUND_HOLE = 1.075
ROUND_TRIM = (1.016, 1.075)
FLAME_Z = 2.785
FLAME_RADIUS = 0.090
PLINTH_Z = 0.255
DISC_TOP = 0.061
CORNER = (-3.0, 3.0)
SHOULDER = 0.0048
THROAT = 0.0010
SURFACE_GAP = 0.0006


def scheme_of():
    wall = bpy.data.objects.get("Round wall")
    if wall is not None and not wall.hide_render:
        return "round"
    return "square"


def world_positions(obj):
    count = len(obj.data.vertices)
    flat = np.empty(count * 3, dtype=np.float64)
    obj.data.vertices.foreach_get("co", flat)
    local = flat.reshape(-1, 3)
    hom = np.concatenate([local, np.ones((count, 1))], axis=1)
    world = hom @ np.array(obj.matrix_world, dtype=np.float64).T
    return world[:, :3]


def delete_vertices(obj, mask):
    indices = np.nonzero(mask)[0]
    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.verts.ensure_lookup_table()
    geom = [bm.verts[int(index)] for index in indices]
    bmesh.ops.delete(bm, geom=geom, context="VERTS")
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    return int(indices.size)


def link_object(obj, sibling):
    dest = sibling.users_collection[0] if sibling.users_collection else bpy.context.scene.collection
    dest.objects.link(obj)
    obj.hide_render = False
    obj.hide_viewport = False


def replace_mesh(obj, bm, smooth):
    for face in bm.faces:
        face.smooth = smooth
    mesh = bpy.data.meshes.new(obj.name + " s05")
    bm.to_mesh(mesh)
    bm.free()
    for slot in obj.material_slots:
        if slot.material is not None:
            mesh.materials.append(slot.material)
    old = obj.data
    obj.data = mesh
    if old.users == 0:
        bpy.data.meshes.remove(old)
    return mesh


def new_object(name, bm, material, sibling, smooth):
    for face in bm.faces:
        face.smooth = smooth
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    link_object(obj, sibling)
    return obj


def finish_normals(bm, expect, index=None):
    bm.normal_update()
    bm.faces.ensure_lookup_table()
    if not bm.faces:
        return
    face = bm.faces[len(bm.faces) // 2 if index is None else index]
    sample = expect(face.calc_center_median()) if callable(expect) else expect
    if face.normal.dot(sample) < 0:
        bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
        bm.normal_update()


def annulus(center, r0, r1, z0, z1, segments):
    bm = bmesh.new()
    cx, cy = center

    def ring(radius, z):
        verts = []
        for index in range(segments):
            angle = index * 2 * math.pi / segments
            verts.append(bm.verts.new((
                cx + math.cos(angle) * radius,
                cy + math.sin(angle) * radius,
                z,
            )))
        return verts

    bottom_in, bottom_out = ring(r0, z0), ring(r1, z0)
    top_in, top_out = ring(r0, z1), ring(r1, z1)
    for index in range(segments):
        nxt = (index + 1) % segments
        bm.faces.new((bottom_out[index], bottom_in[index], bottom_in[nxt], bottom_out[nxt]))
        bm.faces.new((top_in[index], top_out[index], top_out[nxt], top_in[nxt]))
        bm.faces.new((bottom_in[index], top_in[index], top_in[nxt], bottom_in[nxt]))
        bm.faces.new((bottom_out[index], bottom_out[nxt], top_out[nxt], top_out[index]))
    finish_normals(bm, Vector((0, 0, -1)), 0)
    return bm


def cut_lucy(obj):
    world = world_positions(obj)
    order = np.argsort(world[:, 2])
    tip = order[-400:]
    if float(world[tip, 2].min()) < 2.94:
        raise RuntimeError("the top vertices are not the flame tip")
    axis = world[tip, :2].mean(axis=0)
    if abs(axis[0] + 1.528) > 0.06 or abs(axis[1] - 0.734) > 0.06:
        raise RuntimeError(f"flame axis {axis} is not the torch")
    distance = np.hypot(world[:, 0] - axis[0], world[:, 1] - axis[1])
    flame = (world[:, 2] > FLAME_Z) & (distance < FLAME_RADIUS)
    plinth = world[:, 2] < PLINTH_Z
    flame_n = int(flame.sum())
    plinth_n = int(plinth.sum())
    if not 2000 <= flame_n <= 60000:
        raise RuntimeError(f"flame vertex count {flame_n}")
    if not 1000 <= plinth_n <= 250000:
        raise RuntimeError(f"plinth vertex count {plinth_n}")
    cup_band = (world[:, 2] > FLAME_Z - 0.05) & (world[:, 2] <= FLAME_Z) & (distance < 0.055)
    if int(cup_band.sum()) < 20:
        raise RuntimeError("torch cup band is empty")
    cup = world[cup_band].mean(axis=0)
    delete_vertices(obj, flame | plinth)
    remain = world_positions(obj)
    new_min = float(remain[:, 2].min())
    delta = DISC_TOP - new_min
    if not -0.30 <= delta <= -0.08:
        raise RuntimeError(f"statue drop {delta:.4f} m is outside the expected range")
    matrix = obj.matrix_world.copy()
    matrix.translation.z += delta
    obj.matrix_world = matrix
    low = remain[:, 2] < new_min + 0.04
    plan = remain[low, :2]
    center = plan.mean(axis=0)
    radial = np.hypot(plan[:, 0] - center[0], plan[:, 1] - center[1])
    radius_ratio = float(radial.max() / max(radial.min(), 1e-6))
    report = {
        "flame_verts": flame_n,
        "plinth_verts": plinth_n,
        "remaining_verts": int(len(remain)),
        "flame_axis": [round(float(axis[0]), 4), round(float(axis[1]), 4)],
        "cup": [round(float(v), 4) for v in cup],
        "plinth_cut_z": PLINTH_Z,
        "new_min_z_before_drop": round(new_min, 4),
        "drop_m": round(delta, 4),
        "bottom_band_z": [
            round(float(np.percentile(remain[low, 2], p)), 4) for p in (0, 10, 50)
        ],
        "bottom_radius_m": [round(float(radial.min()), 4), round(float(radial.max()), 4)],
        "bottom_radius_ratio": round(radius_ratio, 3),
    }
    report["base_boundary_verts"] = 0
    base_z = float(cup[2]) + delta - 0.008
    return report, (float(axis[0]), float(axis[1]), base_z)


def build_crystal():
    sides = 6
    levels = (
        (0.000, 0.016),
        (0.022, 0.028),
        (0.068, 0.046),
        (0.118, 0.038),
        (0.168, 0.021),
        (0.208, 0.008),
    )
    bm = bmesh.new()
    rings = []
    for level, (height, radius) in enumerate(levels):
        twist = (math.pi / sides) if level % 2 else 0.0
        ring = []
        for index in range(sides):
            angle = twist + index * 2 * math.pi / sides
            wobble = 1.0 + 0.07 * math.sin(3 * angle + level * 0.6)
            ring.append(bm.verts.new((
                math.cos(angle) * radius * wobble,
                math.sin(angle) * radius * wobble * 0.90,
                height,
            )))
        rings.append(ring)
    tip = bm.verts.new((0.0, 0.0, 0.236))
    bottom = bm.verts.new((0.0, 0.0, 0.0))
    for index in range(sides):
        nxt = (index + 1) % sides
        bm.faces.new((bottom, rings[0][nxt], rings[0][index]))
    for lower, upper in zip(rings, rings[1:]):
        for index in range(sides):
            nxt = (index + 1) % sides
            bm.faces.new((lower[index], lower[nxt], upper[nxt], upper[index]))
    for index in range(sides):
        nxt = (index + 1) % sides
        bm.faces.new((rings[-1][index], rings[-1][nxt], tip))
    finish_normals(bm, Vector((0, 0, 1)))
    return bm


def crystal_material():
    material = bpy.data.materials.new("Torch | lowpoly crystal")
    material.use_nodes = True
    tree = material.node_tree
    bsdf = tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.93, 0.96, 0.98, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.035
    bsdf.inputs["IOR"].default_value = 1.50
    bsdf.inputs["Transmission Weight"].default_value = 1.0
    bsdf.inputs["Specular IOR Level"].default_value = 0.55
    return material


def stone_material(material, center, radius):
    tree = material.node_tree
    tree.nodes.clear()
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
    coord = tree.nodes.new("ShaderNodeTexCoord")
    shift = tree.nodes.new("ShaderNodeMapping")
    shift.inputs["Location"].default_value = (-center[0], -center[1], -center[2])
    stain = tree.nodes.new("ShaderNodeTexNoise")
    stain.inputs["Scale"].default_value = 1.15
    stain.inputs["Detail"].default_value = 5.0
    stain.inputs["Roughness"].default_value = 0.5
    grain = tree.nodes.new("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value = 5.5
    grain.inputs["Detail"].default_value = 2.0
    grain.inputs["Roughness"].default_value = 0.45
    stain_gate = tree.nodes.new("ShaderNodeMapRange")
    stain_gate.inputs["From Min"].default_value = 0.58
    stain_gate.inputs["From Max"].default_value = 0.90
    stain_gate.inputs["To Min"].default_value = 0.0
    stain_gate.inputs["To Max"].default_value = 1.0
    stain_gate.clamp = True
    mix_stain = tree.nodes.new("ShaderNodeMix")
    mix_stain.data_type = "RGBA"
    mix_stain.inputs["A"].default_value = (0.90, 0.86, 0.80, 1.0)
    mix_stain.inputs["B"].default_value = (0.70, 0.64, 0.56, 1.0)
    mix_dirt = tree.nodes.new("ShaderNodeMix")
    mix_dirt.data_type = "RGBA"
    mix_dirt.inputs["B"].default_value = (0.55, 0.49, 0.42, 1.0)
    dirt_scale = tree.nodes.new("ShaderNodeMath")
    dirt_scale.operation = "MULTIPLY"
    dirt_scale.inputs[1].default_value = 0.16
    rough = tree.nodes.new("ShaderNodeMath")
    rough.operation = "MULTIPLY_ADD"
    rough.inputs[1].default_value = 0.10
    rough.inputs[2].default_value = 0.28
    bump = tree.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.015
    bump.inputs["Distance"].default_value = 0.0003
    tree.links.new(coord.outputs["Object"], shift.inputs["Vector"])
    tree.links.new(shift.outputs["Vector"], stain.inputs["Vector"])
    tree.links.new(shift.outputs["Vector"], grain.inputs["Vector"])
    tree.links.new(stain.outputs["Fac"], stain_gate.inputs["Value"])
    tree.links.new(stain_gate.outputs["Result"], mix_stain.inputs["Factor"])
    tree.links.new(mix_stain.outputs["Result"], mix_dirt.inputs["A"])
    tree.links.new(grain.outputs["Fac"], dirt_scale.inputs[0])
    tree.links.new(dirt_scale.outputs["Value"], mix_dirt.inputs["Factor"])
    tree.links.new(mix_dirt.outputs["Result"], bsdf.inputs["Base Color"])
    tree.links.new(grain.outputs["Fac"], rough.inputs[0])
    tree.links.new(rough.outputs["Value"], bsdf.inputs["Roughness"])
    tree.links.new(grain.outputs["Fac"], bump.inputs["Height"])
    tree.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    tree.links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])
    bsdf.inputs["IOR"].default_value = 1.50
    material["s05_radius"] = radius


def gold_material():
    material = bpy.data.materials.new("Pedestal | aged gold")
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
    coord = tree.nodes.new("ShaderNodeTexCoord")
    noise = tree.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 18.0
    noise.inputs["Detail"].default_value = 4.0
    mix = tree.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.inputs["A"].default_value = (0.93, 0.72, 0.33, 1.0)
    mix.inputs["B"].default_value = (0.58, 0.40, 0.16, 1.0)
    rough = tree.nodes.new("ShaderNodeMath")
    rough.operation = "MULTIPLY_ADD"
    rough.inputs[1].default_value = 0.20
    rough.inputs[2].default_value = 0.18
    tree.links.new(coord.outputs["Object"], noise.inputs["Vector"])
    tree.links.new(noise.outputs["Fac"], mix.inputs["Factor"])
    tree.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    tree.links.new(noise.outputs["Fac"], rough.inputs[0])
    tree.links.new(rough.outputs["Value"], bsdf.inputs["Roughness"])
    tree.links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])
    bsdf.inputs["Metallic"].default_value = 1.0
    bsdf.inputs["IOR"].default_value = 1.45
    return material


def restyle_disc(sibling):
    disc = bpy.data.objects["Lucy pedestal"]
    world = world_positions(disc)
    center = world.mean(axis=0)
    radius = float(np.hypot(world[:, 0] - center[0], world[:, 1] - center[1]).max())
    top = float(world[:, 2].max())
    stone_material(bpy.data.materials["Pedestal stone"], center, radius)
    inner = radius - 0.032
    outer = radius - 0.002
    band = annulus(center[:2], inner, outer, top - 0.002, top + 0.005, 80)
    ring = new_object("Pedestal | gold inlay", band, gold_material(), sibling, True)
    return {
        "center": [round(float(v), 4) for v in center],
        "radius_m": round(radius, 4),
        "top_z": round(top, 4),
        "gold_inner_m": round(inner, 4),
        "gold_outer_m": round(outer, 4),
        "gold_z": [round(top - 0.002, 4), round(top + 0.005, 4)],
        "gold_object": ring.name,
    }


def move_world_verts(obj, fn):
    inverse = obj.matrix_world.inverted()
    mesh = obj.data
    moved = 0
    for vert in mesh.vertices:
        world = obj.matrix_world @ vert.co
        updated = fn(world)
        if updated is None:
            continue
        vert.co = inverse @ Vector(updated)
        moved += 1
    mesh.update()
    return moved


def box_mesh(boxes, inverse):
    bm = bmesh.new()
    for x0, x1, y0, y1, z0, z1 in boxes:
        corners = (
            (x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
            (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1),
        )
        verts = [bm.verts.new(inverse @ Vector(point)) for point in corners]
        faces = (
            (0, 3, 2, 1),
            (4, 5, 6, 7),
            (0, 1, 5, 4),
            (1, 2, 6, 5),
            (2, 3, 7, 6),
            (3, 0, 4, 7),
        )
        for face in faces:
            bm.faces.new([verts[index] for index in face])
    finish_normals(bm, Vector((0, 0, 1)))
    return bm


def bounds_of(obj):
    world = world_positions(obj)
    return (
        float(world[:, 0].min()), float(world[:, 0].max()),
        float(world[:, 1].min()), float(world[:, 1].max()),
        float(world[:, 2].min()), float(world[:, 2].max()),
    )


def recess_square():
    x0, x1 = GLASS_X
    y0, y1 = GLASS_Y
    hole = (x0 - HOLE_GROW, x1 + HOLE_GROW, y0 - HOLE_GROW, y1 + HOLE_GROW)
    moved = {}
    west = bpy.data.objects["ceiling west"]
    east = bpy.data.objects["ceiling east"]
    moved["ceiling west"] = move_world_verts(
        west, lambda p: (hole[0], p.y, p.z) if abs(p.x - x0) < 0.004 else None)
    moved["ceiling east"] = move_world_verts(
        east, lambda p: (hole[1], p.y, p.z) if abs(p.x - x1) < 0.004 else None)
    if moved["ceiling west"] != 4 or moved["ceiling east"] != 4:
        raise RuntimeError(f"ceiling side edges did not move cleanly: {moved}")
    for name in ("ceiling south", "ceiling north"):
        obj = bpy.data.objects[name]
        xmin, xmax, ymin, ymax, zmin, zmax = bounds_of(obj)
        if name.endswith("south"):
            edge = ymax
            retreat = edge - HOLE_GROW
            boxes = (
                (xmin, hole[0], ymin, edge, zmin, zmax),
                (hole[0], hole[1], ymin, retreat, zmin, zmax),
                (hole[1], xmax, ymin, edge, zmin, zmax),
            )
        else:
            edge = ymin
            retreat = edge + HOLE_GROW
            boxes = (
                (xmin, hole[0], edge, ymax, zmin, zmax),
                (hole[0], hole[1], retreat, ymax, zmin, zmax),
                (hole[1], xmax, edge, ymax, zmin, zmax),
            )
        replace_mesh(obj, box_mesh(boxes, obj.matrix_world.inverted()), False)
        moved[name] = "rebuilt"
    reveal = bpy.data.objects["Skylight | recessed graphite reveal"]
    inner = (x0 - TRIM_CLEAR, x1 + TRIM_CLEAR, y0 - TRIM_CLEAR, y1 + TRIM_CLEAR)
    frame = frame_mesh(hole, inner, TRIM_Z, reveal.matrix_world.inverted())
    replace_mesh(reveal, frame, False)
    verts = world_positions(reveal)
    if float(verts[:, 2].min()) < 4.005:
        raise RuntimeError("square trim still hangs below the soffit")
    return {
        "ceiling": moved,
        "hole": [round(v, 4) for v in hole],
        "trim_inner": [round(v, 4) for v in inner],
        "trim_z": list(TRIM_Z),
        "trim_min_z": round(float(verts[:, 2].min()), 4),
    }


def frame_mesh(outer, inner, span, inverse):
    bm = bmesh.new()
    z0, z1 = span

    def ring(rect, z):
        x0, x1, y0, y1 = rect
        return [bm.verts.new(inverse @ Vector(point)) for point in (
            (x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z))]

    outer_bottom, inner_bottom = ring(outer, z0), ring(inner, z0)
    outer_top, inner_top = ring(outer, z1), ring(inner, z1)
    for index in range(4):
        nxt = (index + 1) % 4
        bm.faces.new((outer_bottom[index], inner_bottom[index], inner_bottom[nxt], outer_bottom[nxt]))
        bm.faces.new((outer_top[index], outer_top[nxt], inner_top[nxt], inner_top[index]))
        bm.faces.new((outer_bottom[index], outer_bottom[nxt], outer_top[nxt], outer_top[index]))
        bm.faces.new((inner_bottom[index], inner_top[index], inner_top[nxt], inner_bottom[nxt]))
    finish_normals(bm, Vector((0, 0, -1)), 0)
    return bm


def recess_round():
    ceiling = bpy.data.objects["Round ceiling"]
    moved = move_world_verts(ceiling, push_round_hole)
    if moved != 160:
        raise RuntimeError(f"round ceiling inner ring moved {moved} verts, expected 160")
    reveal = bpy.data.objects["Round reveal"]
    band = annulus(OPENING, ROUND_TRIM[0], ROUND_TRIM[1], TRIM_Z[0], TRIM_Z[1], 80)
    # annulus() is in world space. Convert if this object carries a transform.
    inverse = reveal.matrix_world.inverted()
    if inverse != Matrix.Identity(4):
        bm = bmesh.new()
        bm.from_mesh(reveal.data)
        # Rebuild directly in local space from the world annulus.
        band_world = band
        local = bmesh.new()
        mapping = {}
        band_world.verts.ensure_lookup_table()
        for vert in band_world.verts:
            mapping[vert.index] = local.verts.new(inverse @ vert.co)
        local.verts.ensure_lookup_table()
        for face in band_world.faces:
            local.faces.new([mapping[vert.index] for vert in face.verts])
        band_world.free()
        band = local
    replace_mesh(reveal, band, False)
    verts = world_positions(reveal)
    if float(verts[:, 2].min()) < 4.005:
        raise RuntimeError("round trim still hangs below the soffit")
    return {
        "ceiling_inner_verts": moved,
        "hole_radius_m": ROUND_HOLE,
        "trim_radius_m": list(ROUND_TRIM),
        "trim_z": list(TRIM_Z),
        "trim_min_z": round(float(verts[:, 2].min()), 4),
    }


def push_round_hole(point):
    dx = point.x - OPENING[0]
    dy = point.y - OPENING[1]
    radius = math.hypot(dx, dy)
    if abs(radius - 0.98) > 0.025:
        return None
    scale = ROUND_HOLE / radius
    return (OPENING[0] + dx * scale, OPENING[1] + dy * scale, point.z)


def wall_group(kind):
    material_name = "ARCH | Round wall" if kind == "round" else "ARCH | Warm Architectural Concrete.001"
    material = bpy.data.materials[material_name]
    for node in material.node_tree.nodes:
        if node.type != "GROUP" or node.node_tree is None:
            continue
        if "Photon" in node.node_tree.name or "receiver" in node.node_tree.name:
            continue
        return node.node_tree
    return bpy.data.node_groups["ARCH | Warm Architectural Concrete"]


def joint_material(kind):
    material = bpy.data.materials.new("ARCH | Concave joint")
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    output = tree.nodes.new("ShaderNodeOutputMaterial")
    group = tree.nodes.new("ShaderNodeGroup")
    group.node_tree = wall_group(kind)
    uv = tree.nodes.new("ShaderNodeUVMap")
    uv.uv_map = "Joint"
    separate = tree.nodes.new("ShaderNodeSeparateXYZ")
    radians = tree.nodes.new("ShaderNodeMath")
    radians.operation = "MULTIPLY"
    radians.inputs[1].default_value = math.pi
    throat = tree.nodes.new("ShaderNodeMath")
    throat.operation = "SINE"
    # The darkening stays on along the joint and falls off in the last 5.5%
    # of the UV, which is the rounded end of the cove.
    invert = tree.nodes.new("ShaderNodeMath")
    invert.operation = "SUBTRACT"
    invert.inputs[0].default_value = 1.0
    near_end = tree.nodes.new("ShaderNodeMath")
    near_end.operation = "MINIMUM"
    end_fade = tree.nodes.new("ShaderNodeMapRange")
    end_fade.inputs["From Min"].default_value = 0.0
    end_fade.inputs["From Max"].default_value = 0.055
    end_fade.inputs["To Min"].default_value = 0.0
    end_fade.inputs["To Max"].default_value = 1.0
    end_fade.clamp = True
    noise = tree.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1.0
    noise.inputs["Detail"].default_value = 4.0
    mapped = tree.nodes.new("ShaderNodeMapping")
    mapped.inputs["Scale"].default_value = (14.0, 2.2, 1.0)
    grain = tree.nodes.new("ShaderNodeMapRange")
    grain.inputs["From Min"].default_value = 0.0
    grain.inputs["From Max"].default_value = 1.0
    grain.inputs["To Min"].default_value = 0.82
    grain.inputs["To Max"].default_value = 1.08
    factor = tree.nodes.new("ShaderNodeMath")
    factor.operation = "MULTIPLY"
    strength = tree.nodes.new("ShaderNodeMath")
    strength.operation = "MULTIPLY"
    strength.inputs[1].default_value = 0.70
    dark = tree.nodes.new("ShaderNodeBsdfPrincipled")
    dark.inputs["Base Color"].default_value = (0.27, 0.24, 0.21, 1.0)
    dark.inputs["Roughness"].default_value = 0.74
    mix = tree.nodes.new("ShaderNodeMixShader")
    tree.links.new(uv.outputs["UV"], separate.inputs["Vector"])
    tree.links.new(uv.outputs["UV"], mapped.inputs["Vector"])
    tree.links.new(mapped.outputs["Vector"], noise.inputs["Vector"])
    tree.links.new(separate.outputs["Y"], radians.inputs[0])
    tree.links.new(radians.outputs["Value"], throat.inputs[0])
    tree.links.new(separate.outputs["X"], invert.inputs[1])
    tree.links.new(separate.outputs["X"], near_end.inputs[0])
    tree.links.new(invert.outputs["Value"], near_end.inputs[1])
    tree.links.new(near_end.outputs["Value"], end_fade.inputs["Value"])
    tree.links.new(throat.outputs["Value"], strength.inputs[0])
    tree.links.new(strength.outputs["Value"], factor.inputs[0])
    tree.links.new(noise.outputs["Fac"], grain.inputs["Value"])
    grain_fade = tree.nodes.new("ShaderNodeMath")
    grain_fade.operation = "MULTIPLY"
    tree.links.new(end_fade.outputs["Result"], grain_fade.inputs[0])
    tree.links.new(grain.outputs["Result"], grain_fade.inputs[1])
    tree.links.new(grain_fade.outputs["Value"], factor.inputs[1])
    tree.links.new(group.outputs[0], mix.inputs[1])
    tree.links.new(dark.outputs["BSDF"], mix.inputs[2])
    tree.links.new(factor.outputs["Value"], mix.inputs["Fac"])
    tree.links.new(mix.outputs["Shader"], output.inputs["Surface"])
    return material


def taper_of(distance_m, end_m):
    if distance_m >= end_m:
        return 1.0
    unit = (end_m - distance_m) / end_m
    return math.sqrt(max(0.0, 1.0 - unit * unit))


def profile_points(corner, shoulder_a, shoulder_b, throat, scale):
    origin = Vector(corner)
    first = origin.lerp(Vector(shoulder_a), scale)
    second = origin.lerp(Vector(shoulder_b), scale)
    middle = origin.lerp(Vector(throat), scale)
    count = 8
    points = []
    for index in range(count + 1):
        unit = index / count
        chord = first.lerp(second, unit)
        points.append(chord + (middle - first.lerp(second, 0.5)) * math.sin(unit * math.pi))
    return points


def build_strip(path, profile_at, expect, material, sibling, name, closed=False):
    """path items are (distance_0_to_1, point). profile_at(unit, point) -> points."""
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("Joint")
    rings = []
    for unit, point in path:
        verts = []
        places = profile_at(unit, point)
        for place in places:
            verts.append(bm.verts.new(place))
        rings.append((unit, verts))
    pairs = list(zip(rings, rings[1:]))
    if closed:
        pairs.append((rings[-1], (1.0, rings[0][1])))
    for (unit_a, ring_a), (unit_b, ring_b) in pairs:
        steps = len(ring_a) - 1
        for index in range(steps):
            face = bm.faces.new((
                ring_a[index], ring_a[index + 1], ring_b[index + 1], ring_b[index],
            ))
            coords = (
                (unit_a, index / steps),
                (unit_a, (index + 1) / steps),
                (unit_b, (index + 1) / steps),
                (unit_b, index / steps),
            )
            for loop, coord in zip(face.loops, coords):
                loop[uv_layer].uv = coord
    finish_normals(bm, expect)
    obj = new_object(name, bm, material, sibling, True)
    return {"object": obj.name, "faces": len(obj.data.polygons), "uv": "Joint"}


def line_path(start, end, count, end_m):
    origin = Vector(start)
    delta = Vector(end) - origin
    length = delta.length
    units = [index / count for index in range(count + 1)]
    for extra in (0.003, 0.01, 0.025, 0.05):
        units.append(extra)
        units.append(1.0 - extra)
    items = []
    for unit in sorted(set(round(value, 5) for value in units)):
        distance = min(unit, 1.0 - unit) * length
        items.append((unit, origin + delta * unit, taper_of(distance, end_m)))
    return items


def square_joints(material, sibling):
    reports = []
    corner = Vector((CORNER[0], CORNER[1], 0.0))
    into_x = 1.0
    into_y = -1.0
    vertical = line_path((CORNER[0], CORNER[1], 0.05), (CORNER[0], CORNER[1], 3.97), 42, 0.13)

    def vertical_profile(unit, point, scale):
        del unit
        left = (corner.x + SURFACE_GAP * into_x, corner.y - SHOULDER, point[2])
        back = (corner.x + SHOULDER, corner.y + SURFACE_GAP * into_y, point[2])
        bisector = Vector((into_x, into_y, 0.0)).normalized()
        throat = Vector((corner.x, corner.y, point[2])) + bisector * THROAT
        return profile_points((corner.x, corner.y, point[2]), left, back, throat, scale)

    path = [(unit, point) for unit, point, _scale in vertical]
    reports.append(build_strip(
        path,
        lambda unit, point: vertical_profile(unit, point, vertical_scale(unit)),
        Vector((into_x, into_y, 0.0)).normalized(),
        material, sibling, "Joint | left-back"))

    reports.append(ceiling_joint(
        material, sibling, "Joint | left-ceiling",
        (-3.0, -2.92, 4.0), (-3.0, 2.988, 4.0), (1.0, 0.0, 0.0)))
    reports.append(ceiling_joint(
        material, sibling, "Joint | back-ceiling",
        (-2.988, 3.0, 4.0), (2.92, 3.0, 4.0), (0.0, -1.0, 0.0)))
    return reports


def vertical_scale(unit):
    # line_path stores unit but the taper was computed there. Recompute from
    # the same line so the profile and the UV agree.
    length = 3.97 - 0.05
    distance = min(unit, 1.0 - unit) * length
    return taper_of(distance, 0.13)


def _station(point, template, edge):
    """Slide a profile point onto the current station along a straight edge."""
    delta = Vector(point) - Vector((edge[0], edge[1], edge[2]))
    return Vector(template) + delta


def ceiling_joint(material, sibling, name, start, end, room):
    stations = line_path(start, end, 36, 0.14)
    edge = start

    def profile(unit, point):
        length = (Vector(end) - Vector(start)).length
        distance = min(unit, 1.0 - unit) * length
        scale = taper_of(distance, 0.14)
        wall = Vector((edge[0], edge[1], edge[2])) + Vector((0, 0, -SHOULDER)) + Vector(room) * SURFACE_GAP
        soffit = Vector((edge[0], edge[1], edge[2])) + Vector(room) * SHOULDER + Vector((0, 0, -SURFACE_GAP))
        throat = Vector((edge[0], edge[1], edge[2])) + (Vector(room) + Vector((0, 0, -1))).normalized() * THROAT
        shift = Vector(point) - Vector(edge)
        return profile_points(point, wall + shift, soffit + shift, throat + shift, scale)

    expect = (Vector(room) + Vector((0, 0, -1))).normalized()
    return build_strip(
        [(unit, point) for unit, point, _scale in stations],
        profile, expect, material, sibling, name)


def round_joint(material, sibling):
    wall = bpy.data.objects["Round wall"]
    world = world_positions(wall)
    high = world[world[:, 2] > 3.9]
    center = np.array((2.13091626, -2.13091626))
    radius = np.hypot(high[:, 0] - center[0], high[:, 1] - center[1])
    inner = float(np.quantile(radius[radius < np.median(radius)], 0.5))
    if abs(inner - 6.7051) > 0.01:
        raise RuntimeError(f"round inner radius {inner}")
    segments = 120
    path = []
    z = 4.0
    for index in range(segments):
        angle = index * 2 * math.pi / segments
        unit = index / segments
        point = (
            center[0] + math.cos(angle) * inner,
            center[1] + math.sin(angle) * inner,
            z,
        )
        path.append((unit, point, angle))

    def profile(unit, point):
        del unit
        angle = math.atan2(point[1] - center[1], point[0] - center[0])
        inward = Vector((-math.cos(angle), -math.sin(angle), 0.0))
        edge = Vector(point)
        wall_point = edge + Vector((0, 0, -SHOULDER)) + inward * SURFACE_GAP
        soffit = edge + inward * SHOULDER + Vector((0, 0, -SURFACE_GAP))
        throat = edge + (inward + Vector((0, 0, -1))).normalized() * THROAT
        return profile_points(edge, wall_point, soffit, throat, 1.0)

    def expect(face_center):
        inward = Vector((center[0] - face_center.x, center[1] - face_center.y, 0.0))
        if inward.length < 1e-6:
            return Vector((0, 0, -1))
        return (inward.normalized() + Vector((0, 0, -1))).normalized()

    report = build_strip(
        [(unit, point) for unit, point, _angle in path],
        profile, expect, material, sibling, "Joint | round ceiling", closed=True)
    report["inner_radius_m"] = round(inner, 4)
    report["segments"] = segments
    return report


def main():
    path = Path(bpy.data.filepath)
    if path.name not in ("sample-005-square.blend", "sample-005-round.blend"):
        raise RuntimeError(f"refusing to edit {path}")
    scene = bpy.context.scene
    if scene.get("sample05"):
        raise RuntimeError("sample 005 was already built in this file")
    lucy = bpy.data.objects["Lucy | marmo statuario"]
    if lucy.parent is not None:
        raise RuntimeError("Lucy has a parent")
    kind = scheme_of()
    print("S05 scheme", kind, flush=True)
    lucy_report, crystal_base = cut_lucy(lucy)
    print("S05 lucy", json.dumps(lucy_report), flush=True)
    crystal = new_object("Torch crystal", build_crystal(), crystal_material(), lucy, False)
    crystal.location = crystal_base
    lucy_report["crystal_location"] = [round(v, 4) for v in crystal_base]
    lucy_report["crystal_verts"] = len(crystal.data.vertices)
    lucy_report["crystal_faces"] = len(crystal.data.polygons)
    disc_report = restyle_disc(lucy)
    print("S05 disc", json.dumps(disc_report), flush=True)
    material = joint_material(kind)
    if kind == "square":
        shell = recess_square()
        joints = square_joints(material, lucy)
    else:
        shell = recess_round()
        joints = [round_joint(material, lucy)]
    print("S05 shell", json.dumps(shell), flush=True)
    print("S05 joints", json.dumps(joints), flush=True)
    report = {"scheme": kind, "lucy": lucy_report, "disc": disc_report, "shell": shell, "joints": joints}
    scene["sample05"] = kind
    destination = path.with_name(f"build-report-{kind}.json")
    destination.write_text(json.dumps(report, indent=2))
    bpy.ops.wm.save_mainfile()
    print("S05 saved", path, flush=True)


if __name__ == "__main__":
    main()
