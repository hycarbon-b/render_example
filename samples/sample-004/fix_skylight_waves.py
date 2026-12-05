"""One rippled luminous pane across the whole opening. Saves sample 004."""

import math
from pathlib import Path

import bpy


def set_bump(material, scale, distance):
    tree = material.node_tree
    noise = next(node for node in tree.nodes if node.type == "TEX_NOISE")
    bump = next(node for node in tree.nodes if node.type == "BUMP")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 2.0
    noise.inputs["Roughness"].default_value = 0.45
    bump.inputs["Strength"].default_value = 0.7
    bump.inputs["Distance"].default_value = distance


def main():
    if not bpy.data.filepath.endswith("sample-004.blend"):
        raise RuntimeError("open sample-004.blend")
    surround = bpy.data.objects.get("Skylight surround")
    if surround is not None:
        bpy.data.objects.remove(surround, do_unlink=True)
    core = bpy.data.objects["Skylight core"]
    core.scale = (2.05 / 1.15, 2.05 / 1.15, 1.0)
    bpy.ops.object.select_all(action="DESELECT")
    core.select_set(True)
    bpy.context.view_layer.objects.active = core
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    mat = core.data.materials[0]
    tree = mat.node_tree
    emit = next(node for node in tree.nodes if node.type == "EMISSION")
    noise = tree.nodes.new("ShaderNodeTexNoise")
    noise.location = (-520, 40)
    noise.inputs["Scale"].default_value = 3.4
    noise.inputs["Detail"].default_value = 3.0
    noise.inputs["Roughness"].default_value = 0.5
    span = tree.nodes.new("ShaderNodeMapRange")
    span.location = (-260, 40)
    span.inputs["From Min"].default_value = 0.25
    span.inputs["From Max"].default_value = 0.75
    span.inputs["To Min"].default_value = 0.7
    span.inputs["To Max"].default_value = 3.4
    tree.links.new(noise.outputs["Fac"], span.inputs["Value"])
    tree.links.new(span.outputs["Result"], emit.inputs["Strength"])
    emit.inputs["Color"].default_value = (1.0, 0.98, 0.93, 1.0)
    set_bump(bpy.data.materials["OPTICS | Clear Glass"], 3.2, 0.05)
    set_bump(bpy.data.materials["Water to glass | Scene"], 3.2, 0.015)
    set_bump(bpy.data.materials["OPTICS | Pale Blue Water"], 2.6, 0.04)
    bpy.ops.wm.save_mainfile()
    print("WAVES", tuple(round(v, 3) for v in core.dimensions), Path(bpy.data.filepath).stat().st_size, flush=True)


if __name__ == "__main__":
    main()
