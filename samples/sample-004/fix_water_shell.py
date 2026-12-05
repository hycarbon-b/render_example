"""Give the water a downward face so the camera under it is not looking at a backface.

Saves sample-004. Does not touch sample 003.
"""

import math
from pathlib import Path

import bpy

import sys
sys.path.insert(0, "/workspace/samples/sample-004")
from build_sample004 import shade_smooth_field


def main():
    if not bpy.data.filepath.endswith("sample-004.blend"):
        raise RuntimeError("open sample-004.blend")
    water = bpy.data.objects["Water"]
    modifier = water.modifiers.new("shell", "SOLIDIFY")
    modifier.thickness = 0.003
    modifier.offset = -1.0
    modifier.use_rim = True
    bpy.ops.object.select_all(action="DESELECT")
    water.select_set(True)
    bpy.context.view_layer.objects.active = water
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    shade_smooth_field(water, math.radians(40))
    zs = [v.co.z for v in water.data.vertices]
    print("WATER", len(water.data.polygons), "z", round(min(zs), 4), round(max(zs), 4), flush=True)
    panel = bpy.data.materials["Skylight panel"]
    emit = next(node for node in panel.node_tree.nodes if node.type == "EMISSION")
    emit.inputs["Strength"].default_value = 3.2
    bpy.ops.wm.save_mainfile()
    print("SAVED", Path(bpy.data.filepath).stat().st_size, flush=True)


if __name__ == "__main__":
    main()
