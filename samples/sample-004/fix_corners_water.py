"""Close the wall and ceiling corners, and make the opening water.

The grooves cut into the wall faces are removed. The left wall, the back
wall, and the ceiling panels overlap by a couple of centimetres so the
corner is not an open crack. The luminous skylight pane is deleted. Rays
that have passed through the water see a pale sky; the room's own world
stays at 0.012. Saves sample 004. Does not touch sample 003.
"""

import bmesh
import bpy
import numpy as np

COUNT = 113 * 113


def replace_box(obj, minimum, maximum):
    mesh = obj.data
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    center = tuple((minimum[i] + maximum[i]) * 0.5 for i in range(3))
    size = tuple(maximum[i] - minimum[i] for i in range(3))
    for vert in bm.verts:
        vert.co.x = center[0] + vert.co.x * size[0]
        vert.co.y = center[1] + vert.co.y * size[1]
        vert.co.z = center[2] + vert.co.z * size[2]
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def expand_outward(obj, grow):
    """grow is (x_min, x_max, y_min, y_max, z_min, z_max), positive grows out."""
    mesh = obj.data
    world = obj.matrix_world
    inverse = world.inverted()
    points = [world @ vert.co for vert in mesh.vertices]
    low = [min(point[i] for point in points) for i in range(3)]
    high = [max(point[i] for point in points) for i in range(3)]
    for vert, point in zip(mesh.vertices, points):
        moved = point.copy()
        for axis in range(3):
            if abs(point[axis] - low[axis]) < 1e-4:
                moved[axis] -= grow[axis * 2]
            elif abs(point[axis] - high[axis]) < 1e-4:
                moved[axis] += grow[axis * 2 + 1]
        vert.co = inverse @ moved
    mesh.update()


def restore_concrete():
    source = bpy.data.node_groups["ARCH | Warm Architectural Concrete"]
    for name in (
        "ARCH | Warm Architectural Concrete.001",
        "ARCH | Warm Architectural Concrete.002",
    ):
        for node in bpy.data.materials[name].node_tree.nodes:
            if node.type == "GROUP" and node.node_tree and node.node_tree.name == "ARCH | Corner wall":
                node.node_tree = source
                print("MATERIAL", name, source.name, flush=True)


def drop_bumps(material):
    tree = material.node_tree
    bsdf = next(node for node in tree.nodes if node.type == "BSDF_PRINCIPLED")
    if bsdf.inputs["Normal"].is_linked:
        tree.links.remove(bsdf.inputs["Normal"].links[0])
    for node in list(tree.nodes):
        if node.type in {"BUMP", "TEX_NOISE"}:
            tree.nodes.remove(node)


def amplify(obj, start, stop, factor, limit, mode):
    verts = list(obj.data.vertices)[start:stop]
    values = np.array([vert.co.z for vert in verts], dtype=np.float64)
    mid = float(np.median(values))
    for vert, value in zip(verts, values):
        vert.co.z = mid + (value - mid) * factor
    obj.data.update()
    now = np.array([vert.co.z for vert in verts])
    if mode == "below" and now.max() > limit:
        now_shift = limit - float(now.max())
        for vert in verts:
            vert.co.z += now_shift
    if mode == "above" and now.min() < limit:
        now_shift = limit - float(now.min())
        for vert in verts:
            vert.co.z += now_shift
    obj.data.update()
    final = [vert.co.z for vert in verts]
    print(
        "WAVE", obj.name, start, stop,
        "z", round(min(final), 4), round(max(final), 4),
        flush=True,
    )


def sky_through_water():
    world = bpy.context.scene.world
    tree = world.node_tree
    dim = tree.nodes["Background"]
    sky = tree.nodes.new("ShaderNodeBackground")
    sky.location = (80, -160)
    sky.inputs["Color"].default_value = (0.93, 0.95, 0.98, 1.0)
    sky.inputs["Strength"].default_value = 1.8
    path = tree.nodes.new("ShaderNodeLightPath")
    path.location = (-280, -160)
    passed = tree.nodes.new("ShaderNodeMath")
    passed.operation = "GREATER_THAN"
    passed.location = (-80, -160)
    passed.inputs[1].default_value = 0.5
    tree.links.new(path.outputs["Transmission Depth"], passed.inputs[0])
    mix = tree.nodes.new("ShaderNodeMixShader")
    mix.location = (280, -40)
    tree.links.new(passed.outputs["Value"], mix.inputs["Fac"])
    tree.links.new(dim.outputs["Background"], mix.inputs[1])
    tree.links.new(sky.outputs["Background"], mix.inputs[2])
    output = tree.nodes["World Output"]
    for link in list(output.inputs["Surface"].links):
        tree.links.remove(link)
    tree.links.new(mix.outputs["Shader"], output.inputs["Surface"])
    print("SKY transmission 1.8, room world", dim.inputs["Strength"].default_value, flush=True)


def main():
    if not bpy.data.filepath.endswith("sample-004.blend"):
        raise RuntimeError("open sample-004.blend")
    replace_box(bpy.data.objects["left"], (-3.2, -3.0, 0.0), (-3.0, 3.025, 4.035))
    replace_box(bpy.data.objects["back"], (-3.2, 3.0, 0.0), (3.2, 3.2, 4.035))
    print("WALLS rebuilt", len(bpy.data.objects["left"].data.vertices), len(bpy.data.objects["back"].data.vertices), flush=True)
    expand_outward(bpy.data.objects["ceiling west"], (0.03, 0.0, 0.02, 0.02, 0.0, 0.0))
    expand_outward(bpy.data.objects["ceiling east"], (0.0, 0.0, 0.02, 0.02, 0.0, 0.0))
    expand_outward(bpy.data.objects["ceiling north"], (0.03, 0.0, 0.0, 0.03, 0.0, 0.0))
    expand_outward(bpy.data.objects["ceiling south"], (0.03, 0.0, 0.0, 0.0, 0.0, 0.0))
    restore_concrete()
    core = bpy.data.objects.get("Skylight core")
    if core is not None:
        bpy.data.objects.remove(core, do_unlink=True)
        print("REMOVED skylight core", flush=True)
    for name, rough in (
        ("OPTICS | Clear Glass", 0.008),
        ("Water to glass | Scene", 0.008),
        ("OPTICS | Pale Blue Water", 0.012),
    ):
        material = bpy.data.materials[name]
        drop_bumps(material)
        bsdf = next(node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Roughness"].default_value = rough
    amplify(bpy.data.objects["glass"], 0, COUNT, 2.0, 4.024, "below")
    amplify(bpy.data.objects["Water"], 0, len(bpy.data.objects["Water"].data.vertices), 1.7, 4.032, "above")
    sky_through_water()
    bpy.ops.wm.save_mainfile()
    print("SAVED", bpy.data.filepath, flush=True)


if __name__ == "__main__":
    main()
