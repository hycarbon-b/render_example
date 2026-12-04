"""Turn sample 004's square walls and square opening into a round room.

The statue, the camera, and every lamp stay where they are. The round wall
is centered on Lucy and is large enough that the camera is inside it. The
round opening stays centered on the existing skylight, radius 1 m, so the
water that was already there still covers the hole. Square architecture is
hidden, not deleted. Saves samples/sample-4exp/sample-4exp.blend only.
"""

import math

import bmesh
import bpy
from mathutils import Vector
from mathutils.kdtree import KDTree

ROOM = (-1.25, 1.25)
OPENING = (-1.60, 1.60)
OPENING_RADIUS = 1.0
HOLE_RADIUS = 0.98
WALL_THICKNESS = 0.20
CEILING_Z = (4.0, 4.2)
WALL_Z = (0.0, 4.04)
FLOOR_Z = (-0.2, 0.0)
GLASS_TOP = 4.028
WATER_GAP = 0.003
SEGMENTS = 160
RINGS = 28
DISK_SEGMENTS = 80


def link_mesh(name, bm, materials):
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    for face in bm.faces:
        face.smooth = True
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    for material in materials:
        obj.data.materials.append(material)
    return obj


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


def bridge(bm, a, b):
    count = len(a)
    for index in range(count):
        nxt = (index + 1) % count
        bm.faces.new((a[index], a[nxt], b[nxt], b[index]))


def build_wall(radius, material):
    bm = bmesh.new()
    inner_bottom = ring(bm, ROOM, radius, WALL_Z[0], SEGMENTS)
    outer_bottom = ring(bm, ROOM, radius + WALL_THICKNESS, WALL_Z[0], SEGMENTS)
    inner_top = ring(bm, ROOM, radius, WALL_Z[1], SEGMENTS)
    outer_top = ring(bm, ROOM, radius + WALL_THICKNESS, WALL_Z[1], SEGMENTS)
    bridge(bm, inner_bottom, outer_bottom)
    bridge(bm, outer_top, inner_top)
    bridge(bm, inner_top, inner_bottom)
    bridge(bm, outer_bottom, outer_top)
    return link_mesh("Round wall", bm, [material])


def build_ceiling(radius, material):
    bm = bmesh.new()
    inner_bottom = ring(bm, OPENING, HOLE_RADIUS, CEILING_Z[0], DISK_SEGMENTS)
    outer_bottom = ring(bm, ROOM, radius + 0.06, CEILING_Z[0], DISK_SEGMENTS)
    inner_top = ring(bm, OPENING, HOLE_RADIUS, CEILING_Z[1], DISK_SEGMENTS)
    outer_top = ring(bm, ROOM, radius + 0.06, CEILING_Z[1], DISK_SEGMENTS)
    bridge(bm, outer_bottom, inner_bottom)
    bridge(bm, inner_top, outer_top)
    bridge(bm, inner_bottom, inner_top)
    bridge(bm, outer_top, outer_bottom)
    return link_mesh("Round ceiling", bm, [material])


def build_floor(radius, material):
    bm = bmesh.new()
    center_bottom = bm.verts.new((ROOM[0], ROOM[1], FLOOR_Z[0]))
    center_top = bm.verts.new((ROOM[0], ROOM[1], FLOOR_Z[1]))
    bottom = ring(bm, ROOM, radius + WALL_THICKNESS, FLOOR_Z[0], SEGMENTS)
    top = ring(bm, ROOM, radius + WALL_THICKNESS, FLOOR_Z[1], SEGMENTS)
    for index in range(SEGMENTS):
        nxt = (index + 1) % SEGMENTS
        bm.faces.new((center_bottom, bottom[nxt], bottom[index]))
        bm.faces.new((center_top, top[index], top[nxt]))
    bridge(bm, bottom, top)
    obj = link_mesh("Round floor", bm, [material])
    # The rim is vertical. Smoothing it into the top face bends the floor
    # normals into a ring of crescent highlights.
    for face in obj.data.polygons:
        face.use_smooth = False
    return obj


def build_reveal(material):
    bm = bmesh.new()
    inner_bottom = ring(bm, OPENING, HOLE_RADIUS, 3.988, DISK_SEGMENTS)
    outer_bottom = ring(bm, OPENING, OPENING_RADIUS + 0.03, 3.988, DISK_SEGMENTS)
    inner_top = ring(bm, OPENING, HOLE_RADIUS, 4.002, DISK_SEGMENTS)
    outer_top = ring(bm, OPENING, OPENING_RADIUS + 0.03, 4.002, DISK_SEGMENTS)
    bridge(bm, outer_bottom, inner_bottom)
    bridge(bm, inner_top, outer_top)
    bridge(bm, inner_bottom, inner_top)
    bridge(bm, outer_top, outer_bottom)
    return link_mesh("Round reveal", bm, [material])


def tree_from(points):
    tree = KDTree(len(points))
    for index, point in enumerate(points):
        tree.insert((point[0], point[1], 0.0), index)
    tree.balance()
    return tree


def height_lookup(points):
    tree = tree_from(points)

    def height(x, y):
        _co, index, _dist = tree.find((x, y, 0.0))
        return points[index][2]

    return height


def glass_points(obj):
    points = []
    for vert in obj.data.vertices:
        if vert.co.z < GLASS_TOP - 0.002:
            points.append((vert.co.x, vert.co.y, vert.co.z))
    return points


def water_points(obj):
    # The shell is only 3 mm thick, so the nearest vertex in the plan is
    # either the top or the underside of the same wave.
    return [(vert.co.x, vert.co.y, vert.co.z) for vert in obj.data.vertices]


def polar_layers(bm, center, radius, segments, rings, z_at, z_shift):
    layers = []
    center_vert = bm.verts.new((center[0], center[1], z_at(center[0], center[1]) + z_shift))
    layers.append([center_vert])
    for ring_index in range(1, rings + 1):
        layer = []
        radius_here = radius * ring_index / rings
        for index in range(segments):
            angle = 2.0 * math.pi * index / segments
            x = center[0] + radius_here * math.cos(angle)
            y = center[1] + radius_here * math.sin(angle)
            layer.append(bm.verts.new((x, y, z_at(x, y) + z_shift)))
        layers.append(layer)
    return layers


def fill_disk(bm, layers):
    center = layers[0][0]
    first = layers[1]
    count = len(first)
    for index in range(count):
        bm.faces.new((center, first[index], first[(index + 1) % count]))
    for inner, outer in zip(layers[1:], layers[2:]):
        bridge(bm, inner, outer)


def build_glass(z_at, material):
    bm = bmesh.new()
    bottom = polar_layers(bm, OPENING, OPENING_RADIUS, DISK_SEGMENTS, RINGS, z_at, 0.0)
    top = polar_layers(bm, OPENING, OPENING_RADIUS, DISK_SEGMENTS, RINGS, lambda x, y: GLASS_TOP, 0.0)
    fill_disk(bm, bottom)
    # top winding reversed so its normal points up
    top_faces_before = len(bm.faces)
    fill_disk(bm, top)
    for face in list(bm.faces)[top_faces_before:]:
        face.normal_flip()
    bridge(bm, bottom[-1], top[-1])
    return link_mesh("Round glass", bm, [material])


def build_water(z_at, material):
    def lifted(x, y):
        return max(z_at(x, y), 4.032)

    bm = bmesh.new()
    bottom = polar_layers(bm, OPENING, OPENING_RADIUS, DISK_SEGMENTS, RINGS, lifted, -WATER_GAP)
    top = polar_layers(bm, OPENING, OPENING_RADIUS, DISK_SEGMENTS, RINGS, lifted, 0.0)
    fill_disk(bm, bottom)
    top_faces_before = len(bm.faces)
    fill_disk(bm, top)
    for face in list(bm.faces)[top_faces_before:]:
        face.normal_flip()
    bridge(bm, bottom[-1], top[-1])
    return link_mesh("Round water", bm, [material])


def hide_square():
    keep = {"Lucy | marmo statuario", "Lucy pedestal"}
    hidden = 0
    for obj in bpy.data.objects:
        if obj.type == "MESH" and obj.name not in keep and not obj.name.startswith("Round "):
            obj.hide_render = True
            hidden += 1
    print("HIDDEN", hidden, flush=True)


def main():
    if not bpy.data.filepath.endswith("sample-4exp.blend"):
        raise RuntimeError(bpy.data.filepath)
    camera = bpy.data.objects["03 Close"]
    place = camera.matrix_world.translation
    distance = math.hypot(place.x - ROOM[0], place.y - ROOM[1])
    radius = distance + 0.80
    print(
        "CAMERA", tuple(round(c, 4) for c in place),
        "dist", round(distance, 4),
        "radius", round(radius, 4),
        flush=True,
    )
    glass_source = glass_points(bpy.data.objects["glass"])
    water_source = water_points(bpy.data.objects["Water"])
    print("WAVE samples", len(glass_source), len(water_source), flush=True)
    if len(glass_source) < 100 or len(water_source) < 100:
        raise RuntimeError("wave samples missing")
    glass_z = height_lookup(glass_source)
    water_z = height_lookup(water_source)
    wall = build_wall(radius, bpy.data.materials["ARCH | Warm Architectural Concrete.001"])
    ceiling = build_ceiling(radius, bpy.data.materials["ARCH | Warm Concrete Ceiling"])
    floor = build_floor(radius, bpy.data.materials["ARCH | Satin Polished Concrete.001"])
    reveal = build_reveal(bpy.data.materials["Anodized grey aluminium"])
    glass = build_glass(glass_z, bpy.data.materials["OPTICS | Clear Glass"])
    water = build_water(water_z, bpy.data.materials["OPTICS | Pale Blue Water"])
    hide_square()
    for obj in (wall, ceiling, floor, reveal, glass, water):
        zs = [vert.co.z for vert in obj.data.vertices]
        print(
            "BUILT", obj.name,
            "v", len(obj.data.vertices),
            "p", len(obj.data.polygons),
            "z", round(min(zs), 4), round(max(zs), 4),
            flush=True,
        )
    # The lamp and the statue are not moved. Record that.
    lucy = bpy.data.objects["Lucy | marmo statuario"]
    spot = bpy.data.objects["Spot"]
    print(
        "KEPT lucy", tuple(round(c, 4) for c in lucy.location),
        "spot", tuple(round(c, 4) for c in spot.location),
        "spot_e", spot.data.energy,
        flush=True,
    )
    bpy.ops.wm.save_mainfile()
    print("SAVED", bpy.data.filepath, flush=True)


if __name__ == "__main__":
    main()
