"""Two-level skylight: a bright core and a gray surround, so wave slopes stay visible.

Saves sample 004. Does not touch sample 003.
"""

import math
from pathlib import Path

import bpy


def emissive(name, size, z, strength, color):
    mat = bpy.data.materials.new(name + " mat")
    mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.clear()
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    emit = tree.nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = (*color, 1.0)
    emit.inputs["Strength"].default_value = strength
    tree.links.new(emit.outputs["Emission"], out.inputs["Surface"])
    bpy.ops.mesh.primitive_plane_add(size=size, location=(-1.6, 1.6, z))
    panel = bpy.context.active_object
    panel.name = name
    panel.rotation_euler = (math.pi, 0, 0)
    panel.data.materials.append(mat)
    return panel


def main():
    if not bpy.data.filepath.endswith("sample-004.blend"):
        raise RuntimeError("open sample-004.blend")
    old = bpy.data.objects.get("Skylight panel")
    if old is not None:
        bpy.data.objects.remove(old, do_unlink=True)
    emissive("Skylight surround", 4.2, 4.22, 0.55, (0.93, 0.94, 0.96))
    emissive("Skylight core", 1.15, 4.12, 4.5, (1.0, 0.98, 0.94))
    for name, rough in (("OPTICS | Clear Glass", 0.015), ("Water to glass | Scene", 0.015)):
        bsdf = next(node for node in bpy.data.materials[name].node_tree.nodes if node.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Roughness"].default_value = rough
    water = next(
        node
        for node in bpy.data.materials["OPTICS | Pale Blue Water"].node_tree.nodes
        if node.type == "BSDF_PRINCIPLED"
    )
    water.inputs["Roughness"].default_value = 0.02
    bpy.ops.wm.save_mainfile()
    print("CONTRAST", Path(bpy.data.filepath).stat().st_size, flush=True)


if __name__ == "__main__":
    main()
