"""Historical bootstrap that builds sample 002 from sample 001.

It turns caustic emission off and then saves over sample-002.blend. The
finished scene is already in that blend. Do not run this on it. The current
picture is render-caustic.png, refreshed by build_caustics.py. To rebuild
from sample 001 anyway:

  SAMPLE002_REBUILD=1 blender --background samples/sample-001/sample-001.blend --python samples/sample-002/look.py
"""

import os
import sys

import bpy
from pathlib import Path

if os.environ.get("SAMPLE002_REBUILD") != "1":
    sys.exit(
        "look.py 会从 sample 001 重搭场景，并在关掉焦散后覆盖 sample-002.blend。"
        "成品已经在这个工程里。要重搭时设置 SAMPLE002_REBUILD=1。"
    )

OUT = Path("/workspace/samples/sample-002")
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(OUT))
import align_pose  # noqa: E402

scene = bpy.context.scene

for material in bpy.data.materials:
    if not material.use_nodes:
        continue
    tree = material.node_tree
    for node in tree.nodes:
        if node.type != "EMISSION":
            continue
        strength = node.inputs.get("Strength")
        if strength is None:
            continue
        for link in list(strength.links):
            tree.links.remove(link)
        strength.default_value = 0.0

# Scale, center, yaw, pedestal and key all come from the projection fit.
info = align_pose.apply_pose()
align_pose.apply_pedestal(info["base_radius"])
align_pose.apply_camera_and_key(info["nose"])
align_pose.apply_opening_inset()

for name, energy in (
    ("Level 0 | indirect ceiling wash", 0.0),
    ("Level 0 | north wall wash", 0.0),
    ("Area", 0.0),
):
    obj = bpy.data.objects[name]
    obj.data.energy = energy
    obj.hide_render = energy <= 0.0

world = scene.world
background = world.node_tree.nodes["Background"]
background.inputs["Strength"].default_value = 0.012

scene.render.resolution_x = 960
scene.render.resolution_y = 720
scene.render.resolution_percentage = 100
scene.cycles.samples = 24
scene.cycles.use_denoising = False
scene.render.filepath = str(OUT / "render-light.png")
scene.frame_set(240)

bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "sample-002.blend"))
bpy.ops.render.render(write_still=True)
print("LOOK_DONE", scene.render.filepath)
