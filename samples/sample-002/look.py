"""Look development for sample 002.

Opens the sample 001 blend, turns off the caustic emission so lighting can be
judged quickly, then places Lucy with align_pose.py: torch top at z = 3.10,
centered under the opening, facing the solved camera. Run:

  blender --background samples/sample-001/sample-001.blend --python samples/sample-002/look.py
"""

import sys

import bpy
from pathlib import Path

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
    ("Area", 18.0),
):
    obj = bpy.data.objects[name]
    obj.data.energy = energy
    obj.hide_render = energy <= 0.0

world = scene.world
background = world.node_tree.nodes["Background"]
background.inputs["Strength"].default_value = 0.030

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
