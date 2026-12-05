"""Replace the clipped skylight lamp with a full panel behind the ripples.

Opens sample-004 and saves it. Does not touch sample 003.
"""

import math
from pathlib import Path

import bpy

DEST = Path("/workspace/samples/sample-004/sample-004.blend")


def emission_panel():
    old = bpy.data.objects.get("Skylight backdrop")
    if old is not None:
        bpy.data.objects.remove(old, do_unlink=True)
    mat = bpy.data.materials.new("Skylight panel")
    mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.clear()
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    emit = tree.nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = (1.0, 0.97, 0.92, 1.0)
    emit.inputs["Strength"].default_value = 6.0
    tree.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    bpy.ops.mesh.primitive_plane_add(size=4.0, location=(-1.6, 1.6, 4.14))
    panel = bpy.context.active_object
    panel.name = "Skylight panel"
    panel.rotation_euler = (math.pi, 0, 0)
    panel.data.materials.append(mat)
    print("PANEL", tuple(round(v, 3) for v in panel.location), flush=True)


def soften_optics():
    for name, rough in (("OPTICS | Clear Glass", 0.045), ("Water to glass | Scene", 0.045)):
        bsdf = next(node for node in bpy.data.materials[name].node_tree.nodes if node.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Roughness"].default_value = rough
    water = bpy.data.materials["OPTICS | Pale Blue Water"]
    bsdf = next(node for node in water.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Roughness"].default_value = 0.06
    print("OPTICS glass", 0.045, "water", 0.06, flush=True)


def separate_water():
    glass = bpy.data.objects["glass"]
    water = bpy.data.objects["Water"]
    glass_top = max(v.co.z for v in glass.data.vertices)
    water_bottom = min(v.co.z for v in water.data.vertices)
    overlap = glass_top - water_bottom
    print("OVERLAP", round(overlap, 5), "glass_top", round(glass_top, 5), "water_bottom", round(water_bottom, 5), flush=True)
    if overlap > -0.002:
        lift = overlap + 0.004
        for vertex in water.data.vertices:
            vertex.co.z += lift
        water.data.update()
        print("LIFTED", round(lift, 5), flush=True)


def soften_joint_ink():
    group = bpy.data.node_groups["ARCH | Corner wall"]
    for node in group.nodes:
        if node.type == "MATH" and node.operation == "MULTIPLY" and abs(node.inputs[1].default_value - 0.18) < 1e-4:
            node.inputs[1].default_value = 0.08
            print("JOINT ink", 0.08, flush=True)
            return
    print("JOINT ink not found", flush=True)


def main():
    if not bpy.data.filepath.endswith("sample-004.blend"):
        raise RuntimeError("open sample-004.blend")
    emission_panel()
    soften_optics()
    separate_water()
    soften_joint_ink()
    bpy.ops.wm.save_mainfile()
    print("SAVED", DEST.stat().st_size, flush=True)


if __name__ == "__main__":
    main()
