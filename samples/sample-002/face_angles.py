"""Render the eight key angles that were used to choose G.

The chosen light already lives in align_pose.apply_form_lights. This script
disconnects caustic emission and then saves the blend, so it is not part of
refreshing the finished scene. Set SAMPLE002_REBUILD=1 to render the sheet
again. Output goes to /tmp/face-angle-A.png through H.
"""

import math
import os
import sys

import bpy

if os.environ.get("SAMPLE002_REBUILD") != "1":
    sys.exit(
        "face_angles.py 会在焦散断开后覆盖 sample-002.blend。"
        "选定的灯已经在 align_pose.apply_form_lights 里。要重渲八个角度时设置 SAMPLE002_REBUILD=1。"
    )

sys.path.insert(0, "/workspace/samples/sample-002")
import align_pose

# Degrees from the camera-front axis. Positive is the viewer's right.
VARIANTS = (
    ("A", "正面", 0),
    ("B", "右前", 45),
    ("C", "右侧", 90),
    ("D", "右后", 135),
    ("E", "背后", 180),
    ("F", "左后", -135),
    ("G", "左侧", -90),
    ("H", "左前", -45),
)


def basis():
    from mathutils import Vector

    forward = align_pose.camera_forward()
    front = Vector((-forward.x, -forward.y, 0.0)).normalized()
    right = Vector(forward).cross(Vector((0.0, 0.0, 1.0)))
    right.z = 0.0
    right.normalize()
    center = Vector((float(align_pose.LUCY_CENTER[0]), float(align_pose.LUCY_CENTER[1]), 0.0))
    return front, right, center


def place(deg, front, right, center):
    from mathutils import Vector

    theta = math.radians(deg)
    direction = front * math.cos(theta) + right * math.sin(theta)
    key_pos = center + direction * 1.25 + Vector((0.0, 0.0, 3.55))
    aim = center + Vector((0.0, 0.0, 2.15))
    key = bpy.data.objects["Spot"]
    key.location = key_pos
    key.rotation_euler = (aim - key_pos).to_track_quat("-Z", "Y").to_euler()
    key.data.energy = 140.0
    key.data.spot_size = 0.90
    key.data.spot_blend = 0.85
    key.data.color = (1.16, 0.96, 0.78)
    key.data.shadow_soft_size = 0.24
    key.hide_render = False

    left = -right
    arm_pos = center + left * 0.85 + front * 0.05 + Vector((0.0, 0.0, 3.62))
    arm_aim = center + left * 0.34 + Vector((0.0, 0.0, 2.55))
    arm = bpy.data.objects["Spot arm"]
    arm.location = arm_pos
    arm.rotation_euler = (arm_aim - arm_pos).to_track_quat("-Z", "Y").to_euler()
    arm.data.energy = 36.0
    arm.data.spot_size = 0.62
    arm.data.spot_blend = 0.88
    arm.data.color = (1.20, 0.94, 0.72)
    arm.data.shadow_soft_size = 0.20
    arm.hide_render = False

    sky = bpy.data.objects["Skylight form"]
    sky.location = (-1.60, 1.60, 3.78)
    sky.rotation_euler = (0.0, 0.0, 0.0)
    sky.data.energy = 8.0
    sky.data.size = 2.0
    sky.hide_render = False

    fill_pos = center + direction * 1.70 + Vector((0.0, 0.0, 2.55))
    fill_aim = center + Vector((0.0, 0.0, 1.35))
    fill = bpy.data.objects["Form fill"]
    fill.location = fill_pos
    fill.rotation_euler = (fill_aim - fill_pos).to_track_quat("-Z", "Y").to_euler()
    fill.data.energy = 8.0
    fill.data.size = 2.2
    fill.hide_render = False

    background = bpy.context.scene.world.node_tree.nodes["Background"]
    background.inputs["Strength"].default_value = 0.012
    print(
        "ANGLE",
        deg,
        "KEY",
        [round(v, 3) for v in key_pos],
        flush=True,
    )


def silence_emission():
    for material in bpy.data.materials:
        if not material.use_nodes:
            continue
        for node in material.node_tree.nodes:
            if node.type != "EMISSION":
                continue
            strength = node.inputs.get("Strength")
            if strength is None:
                continue
            for link in list(strength.links):
                material.node_tree.links.remove(link)
            strength.default_value = 0.0


def main():
    align_pose.apply_form_lights()
    silence_emission()
    scene = bpy.context.scene
    scene.render.resolution_x = 960
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.cycles.samples = 8
    scene.cycles.use_denoising = False
    scene.frame_set(240)
    front, right, center = basis()
    for letter, _label, deg in VARIANTS:
        place(deg, front, right, center)
        scene.render.filepath = f"/tmp/face-angle-{letter}.png"
        bpy.ops.render.render(write_still=True)
        print("ANGLE_DONE", letter, flush=True)
    align_pose.apply_form_lights()
    bpy.ops.wm.save_as_mainfile(filepath="/workspace/samples/sample-002/sample-002.blend")
    print("SAVED_CHOSEN", flush=True)


if __name__ == "__main__":
    main()
