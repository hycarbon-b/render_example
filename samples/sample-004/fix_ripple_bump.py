"""Add a shared ripple bump so the skylight core edge follows the waves.

The geometric relief is only a few millimeters, and from this camera that
moves the core edge by less than a pixel. The bump is shading only.
Saves sample 004.
"""

from pathlib import Path

import bpy


def add_bump(material, scale, distance):
    tree = material.node_tree
    bsdf = next(node for node in tree.nodes if node.type == "BSDF_PRINCIPLED")
    if bsdf.inputs["Normal"].is_linked:
        print("SKIP", material.name, flush=True)
        return
    noise = tree.nodes.new("ShaderNodeTexNoise")
    noise.location = (-420, -180)
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 4.0
    noise.inputs["Roughness"].default_value = 0.55
    bump = tree.nodes.new("ShaderNodeBump")
    bump.location = (-180, -180)
    bump.inputs["Strength"].default_value = 0.85
    bump.inputs["Distance"].default_value = distance
    tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    tree.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    print("BUMP", material.name, scale, distance, flush=True)


def main():
    if not bpy.data.filepath.endswith("sample-004.blend"):
        raise RuntimeError("open sample-004.blend")
    add_bump(bpy.data.materials["OPTICS | Clear Glass"], 9.0, 0.045)
    add_bump(bpy.data.materials["Water to glass | Scene"], 9.0, 0.02)
    add_bump(bpy.data.materials["OPTICS | Pale Blue Water"], 6.5, 0.035)
    bpy.ops.wm.save_mainfile()
    print("BUMP_SAVED", Path(bpy.data.filepath).stat().st_size, flush=True)


if __name__ == "__main__":
    main()
