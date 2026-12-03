"""Look development for sample 002.

Opens the sample 001 blend, turns off the caustic emission so lighting can be
judged quickly, then places a pedestal, a front-above key, darker walls, and a
closer camera. Run:

  blender --background samples/sample-001/sample-001.blend --python samples/sample-002/look.py
"""

import bpy
from mathutils import Vector
from pathlib import Path

OUT = Path("/workspace/samples/sample-002")
OUT.mkdir(parents=True, exist_ok=True)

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

lucy = bpy.data.objects["Lucy | marmo statuario"]
# Rock footprint sits near z=0. Lift her onto the pedestal.
lucy.location = (0.0, 0.0, 0.16)

pedestal_mat = bpy.data.materials.new("Pedestal stone")
pedestal_mat.use_nodes = True
bsdf = pedestal_mat.node_tree.nodes.get("Principled BSDF")
bsdf.inputs["Base Color"].default_value = (0.80, 0.76, 0.70, 1.0)
bsdf.inputs["Roughness"].default_value = 0.28

bpy.ops.mesh.primitive_cylinder_add(
    vertices=64,
    radius=0.72,
    depth=0.16,
    location=(-1.90, 1.98, 0.08),
)
pedestal = bpy.context.active_object
pedestal.name = "Lucy pedestal"
pedestal.data.materials.append(pedestal_mat)

ring_mat = bpy.data.materials.new("Pedestal ring")
ring_mat.use_nodes = True
ring_bsdf = ring_mat.node_tree.nodes.get("Principled BSDF")
ring_bsdf.inputs["Base Color"].default_value = (1.0, 0.72, 0.42, 1.0)
ring_bsdf.inputs["Emission Color"].default_value = (1.0, 0.62, 0.32, 1.0)
ring_bsdf.inputs["Emission Strength"].default_value = 8.0
ring_bsdf.inputs["Roughness"].default_value = 0.35
bpy.ops.mesh.primitive_torus_add(
    major_radius=0.73,
    minor_radius=0.018,
    major_segments=64,
    minor_segments=12,
    location=(-1.90, 1.98, 0.018),
)
ring = bpy.context.active_object
ring.name = "Lucy pedestal ring"
ring.data.materials.append(ring_mat)

# Key: in front of her face (she faces toward -Y) and above.
# Aim at the neck so the soft edge crosses the lower arms and the chest,
# and the skirt stays out of the direct beam.
key = bpy.data.objects["Spot"]
key.location = (-1.74, 0.98, 3.92)
direction = Vector((-1.94, 1.64, 2.30)) - key.location
key.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
key.data.energy = 640.0
key.data.spot_size = 0.48
key.data.spot_blend = 0.80
key.data.color = (1.25, 0.95, 0.71)
key.data.shadow_soft_size = 0.05
key.hide_render = False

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

camera = scene.camera
camera.location = (-0.82, -2.35, 0.82)
aim = Vector((-1.95, 1.86, 1.42)) - camera.location
camera.rotation_euler = aim.to_track_quat("-Z", "Y").to_euler()
camera.data.lens = 28.0
camera.data.shift_x = 0.0
camera.data.shift_y = 0.0

scene.render.resolution_x = 960
scene.render.resolution_y = 540
scene.render.resolution_percentage = 100
scene.cycles.samples = 24
scene.cycles.use_denoising = False
scene.render.filepath = str(OUT / "render-light.png")
scene.frame_set(240)

bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "sample-002.blend"))
bpy.ops.render.render(write_still=True)
print("LOOK_DONE", scene.render.filepath)
