"""Bring the skylight panel below clipping so the ripples can show. Saves sample 004."""

from pathlib import Path

import bpy


def main():
    if not bpy.data.filepath.endswith("sample-004.blend"):
        raise RuntimeError("open sample-004.blend")
    panel = bpy.data.materials["Skylight panel"]
    emit = next(node for node in panel.node_tree.nodes if node.type == "EMISSION")
    emit.inputs["Strength"].default_value = 1.35
    for name, rough in (("OPTICS | Clear Glass", 0.02), ("Water to glass | Scene", 0.02)):
        bsdf = next(node for node in bpy.data.materials[name].node_tree.nodes if node.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Roughness"].default_value = rough
    water = next(
        node
        for node in bpy.data.materials["OPTICS | Pale Blue Water"].node_tree.nodes
        if node.type == "BSDF_PRINCIPLED"
    )
    water.inputs["Roughness"].default_value = 0.025
    bpy.ops.wm.save_mainfile()
    print("LEVEL", emit.inputs["Strength"].default_value, Path(bpy.data.filepath).stat().st_size, flush=True)


if __name__ == "__main__":
    main()
