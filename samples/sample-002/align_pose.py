"""Pose, pedestal, camera, and the G lights for the finished sample 002.

Running this file writes those back into sample-002.blend, then renders
render-align.png with the caustic emission turned off. That preview is not
saved into the blend. The current picture of the scene is render-caustic.png.
Refresh it with build_caustics.py. Lucy tagged projection_align=v2 is measured
instead of scaled again.

Place Lucy from the reference photo's projection.

The camera is the pose solved from the skylight's outer frame and the wall
edges. Lucy stands on a flat disc past the opening center, and she yaws about
that axis until her face points at the camera.

Run on the unscaled sample 002 blend:

  blender --background samples/sample-002/sample-002.blend --python samples/sample-002/align_pose.py
"""

import math
import os
from pathlib import Path

import bpy
import numpy as np
from mathutils import Quaternion, Vector

OUT = Path("/workspace/samples/sample-002")

# Solved from the outer frame of the opening (z = 4) plus the ceiling-wall
# and floor-wall edges. Focal length is for a 36 mm wide sensor.
CAM_LOCATION = (3.0625, -2.7839, 1.8375)
CAM_YAW = math.radians(136.11)
CAM_PITCH = math.radians(-5.0)
CAM_ROLL = math.radians(1.40)
LENS_MM = 27.26

OPENING_DIAGONAL = math.sqrt(8.0)  # 2 m by 2 m, reported only
# Flame tip in the reference is about pixel (632, 242) on the 1448x1086 photo.
# The solved camera puts that ray on the statue plane at z = 3.10. The glass is
# at z = 4, so this leaves about 0.9 m of air above the torch.
TARGET_TOP = 3.10
# The 2 m opening is not flush with the corner. A 0.40 m ceiling margin
# separates it from x = -3 and y = 3, so the opening moves toward the room.
OPENING_PAD = 0.40
OPENING_CENTER = np.array([-2.0 + OPENING_PAD, 2.0 - OPENING_PAD])
# Another step out from the corner, past the opening center, toward the camera.
LUCY_EXTRA = 0.35
LUCY_CENTER = OPENING_CENTER + np.array([LUCY_EXTRA, -LUCY_EXTRA])
PEDESTAL_HEIGHT = 0.06
PEDESTAL_RADIUS = 1.05
# Extra yaw past the camera-facing pose. -68 deg is the left turn that keeps
# the torch on the viewer's left and the open hand out to the right.
PHOTO_YAW_DEG = -68.0


def camera_forward():
    cp, sp = math.cos(CAM_PITCH), math.sin(CAM_PITCH)
    cy, sy = math.cos(CAM_YAW), math.sin(CAM_YAW)
    return Vector((cp * cy, cp * sy, sp))


def face_yaw():
    """Yaw that turns the original -Y facing onto the camera."""
    forward = camera_forward()
    front = Vector((-forward.x, -forward.y)).normalized()
    # (sin theta, -cos theta) maps (0, -1) onto front.
    return math.atan2(front.x, -front.y)


def apply_pose():
    """Scale, center, and yaw Lucy. Returns a dict of the measured numbers."""
    lucy = bpy.data.objects["Lucy | marmo statuario"]
    if lucy.get("projection_align") == "v1":
        raise RuntimeError("Lucy is already aligned; refusing to scale again")

    mesh = lucy.data
    count = len(mesh.vertices)
    local = np.empty(count * 3, dtype=np.float64)
    mesh.vertices.foreach_get("co", local)
    local = local.reshape(-1, 3)
    world = local.copy()
    world[:, 0] += lucy.location.x
    world[:, 1] += lucy.location.y
    world[:, 2] += lucy.location.z

    angles = np.linspace(0.0, math.pi, 180, endpoint=False)
    directions = np.stack((np.cos(angles), np.sin(angles)), axis=1)
    projected = world[:, :2] @ directions.T
    caliper = float((projected.max(axis=0) - projected.min(axis=0)).max())
    scale = (TARGET_TOP - PEDESTAL_HEIGHT) / height
    centroid = world[:, :2].mean(axis=0)
    z_min = float(world[:, 2].min())
    height = float(world[:, 2].max() - z_min)

    world[:, :2] = (world[:, :2] - centroid) * scale + LUCY_CENTER
    world[:, 2] = (world[:, 2] - z_min) * scale + PEDESTAL_HEIGHT

    theta = face_yaw() + math.radians(PHOTO_YAW_DEG)
    cosine, sine = math.cos(theta), math.sin(theta)
    offset = world[:, :2] - LUCY_CENTER
    rotated = np.empty_like(offset)
    rotated[:, 0] = cosine * offset[:, 0] - sine * offset[:, 1]
    rotated[:, 1] = sine * offset[:, 0] + cosine * offset[:, 1]
    world[:, :2] = rotated + LUCY_CENTER

    # Nose: the torch is the highest point and also the most -Y, so it is excluded.
    # The head sits just below that. Minimum original Y in that band is the face.
    fraction = (world[:, 2] - PEDESTAL_HEIGHT) / (height * scale)
    head_ids = np.where((fraction > 0.82) & (fraction < 0.94))[0]
    undone = np.empty_like(offset)
    undone[:, 0] = cosine * rotated[:, 0] + sine * rotated[:, 1]
    undone[:, 1] = -sine * rotated[:, 0] + cosine * rotated[:, 1]
    nose_id = head_ids[int(np.argmin(undone[head_ids, 1]))]
    nose = world[nose_id].copy()

    lucy.location = (0.0, 0.0, 0.0)
    lucy.rotation_euler = (0.0, 0.0, 0.0)
    lucy.scale = (1.0, 1.0, 1.0)
    mesh.vertices.foreach_set("co", world.reshape(-1))
    mesh.update()
    lucy["projection_align"] = "v2"
    lucy["extra_pull"] = LUCY_EXTRA
    lucy["yaw_add"] = PHOTO_YAW_DEG

    base = world[:, 2] < (PEDESTAL_HEIGHT + 0.08 * scale)
    base_radius = float(np.percentile(np.linalg.norm(world[base, :2] - LUCY_CENTER, axis=1), 90))

    info = {
        "caliper_before": caliper,
        "caliper_after": caliper * scale,
        "scale": scale,
        "height_before": height,
        "z_min": float(world[:, 2].min()),
        "z_max": float(world[:, 2].max()),
        "yaw_deg": math.degrees(theta),
        "nose": nose,
        "centroid_before": centroid,
        "base_radius": base_radius,
        "opening_diagonal": OPENING_DIAGONAL,
    }
    return info


def apply_pedestal(base_radius):
    ring = bpy.data.objects.get("Lucy pedestal ring")
    if ring is not None:
        bpy.data.objects.remove(ring, do_unlink=True)
    old = bpy.data.objects.get("Lucy pedestal")
    if old is not None:
        bpy.data.objects.remove(old, do_unlink=True)

    radius = PEDESTAL_RADIUS
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=96,
        radius=radius,
        depth=PEDESTAL_HEIGHT,
        location=(float(LUCY_CENTER[0]), float(LUCY_CENTER[1]), PEDESTAL_HEIGHT * 0.5),
    )
    pedestal = bpy.context.active_object
    pedestal.name = "Lucy pedestal"
    material = bpy.data.materials.get("Pedestal stone")
    if material is None:
        material = bpy.data.materials.new("Pedestal stone")
        material.use_nodes = True
    bsdf = material.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.80, 0.76, 0.70, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.28
    pedestal.data.materials.append(material)
    return radius


def apply_camera_and_key(nose):
    scene = bpy.context.scene
    camera = scene.camera
    camera.location = CAM_LOCATION
    forward = camera_forward()
    aim = forward.to_track_quat("-Z", "Y")
    rolled = Quaternion(forward, CAM_ROLL) @ aim
    camera.rotation_euler = rolled.to_euler()
    camera.data.lens = LENS_MM
    camera.data.sensor_fit = "HORIZONTAL"
    camera.data.sensor_width = 36.0
    camera.data.shift_x = 0.0
    camera.data.shift_y = 0.0

    apply_form_lights()
    key = bpy.data.objects["Spot"]
    return key.location.copy(), Vector((float(LUCY_CENTER[0]), float(LUCY_CENTER[1]), 2.20))


def apply_form_lights():
    """Key from the viewer's left, the G angle on the sheet.

    Wattage stays at the accepted ratio. The key sits 1.25 m to the camera's
    left of Lucy, so the cheek turned toward the camera is the shadow side.
    """
    forward = camera_forward()
    front = Vector((-forward.x, -forward.y, 0.0)).normalized()
    right = Vector(forward).cross(Vector((0.0, 0.0, 1.0)))
    right.z = 0.0
    right.normalize()
    left = -right
    center = Vector((float(LUCY_CENTER[0]), float(LUCY_CENTER[1]), 0.0))

    key_pos = center + left * 1.25 + Vector((0.0, 0.0, 3.55))
    chest = center + Vector((0.0, 0.0, 2.15))
    key = bpy.data.objects["Spot"]
    key.location = key_pos
    key.rotation_euler = (chest - key_pos).to_track_quat("-Z", "Y").to_euler()
    key.data.energy = 140.0
    key.data.spot_size = 0.90
    key.data.spot_blend = 0.85
    key.data.color = (1.16, 0.96, 0.78)
    key.data.shadow_soft_size = 0.24
    key.hide_render = False

    arm_pos = center + left * 0.85 + front * 0.05 + Vector((0.0, 0.0, 3.62))
    arm_aim = center + left * 0.34 + Vector((0.0, 0.0, 2.55))
    arm = bpy.data.objects.get("Spot arm")
    if arm is None:
        arm_data = bpy.data.lights.new("Spot arm", "SPOT")
        arm = bpy.data.objects.new("Spot arm", arm_data)
        bpy.context.scene.collection.objects.link(arm)
    arm.location = arm_pos
    arm.rotation_euler = (arm_aim - arm_pos).to_track_quat("-Z", "Y").to_euler()
    arm.data.energy = 36.0
    arm.data.spot_size = 0.62
    arm.data.spot_blend = 0.88
    arm.data.color = (1.20, 0.94, 0.72)
    arm.data.shadow_soft_size = 0.20
    arm.hide_render = False

    sky = bpy.data.objects.get("Skylight form")
    if sky is None:
        sky_data = bpy.data.lights.new("Skylight form", "AREA")
        sky = bpy.data.objects.new("Skylight form", sky_data)
        bpy.context.scene.collection.objects.link(sky)
    sky.location = (-1.60, 1.60, 3.78)
    sky.rotation_euler = (0.0, 0.0, 0.0)
    sky.data.energy = 8.0
    sky.data.shape = "SQUARE"
    sky.data.size = 2.0
    sky.data.color = (1.14, 0.97, 0.82)
    sky.hide_render = False

    fill_pos = center + left * 1.70 + Vector((0.0, 0.0, 2.55))
    fill_aim = center + Vector((0.0, 0.0, 1.35))
    fill = bpy.data.objects.get("Form fill")
    if fill is None:
        fill_data = bpy.data.lights.new("Form fill", "AREA")
        fill = bpy.data.objects.new("Form fill", fill_data)
        bpy.context.scene.collection.objects.link(fill)
    fill.location = fill_pos
    fill.rotation_euler = (fill_aim - fill_pos).to_track_quat("-Z", "Y").to_euler()
    fill.data.energy = 8.0
    fill.data.shape = "SQUARE"
    fill.data.size = 2.2
    fill.data.color = (1.10, 0.96, 0.82)
    fill.hide_render = False

    for name in ("Level 0 | indirect ceiling wash", "Level 0 | north wall wash", "Area"):
        obj = bpy.data.objects.get(name)
        if obj is None or obj.type != "LIGHT":
            continue
        obj.data.energy = 0.0
        obj.hide_render = True
    background = bpy.context.scene.world.node_tree.nodes["Background"]
    background.inputs["Strength"].default_value = 0.012
    print(
        "FORM_KEY",
        [round(v, 3) for v in key_pos],
        "AIM",
        [round(v, 3) for v in chest],
        "ARM",
        [round(v, 3) for v in arm_pos],
        "FILL",
        [round(v, 3) for v in fill_pos],
        flush=True,
    )


def refit_height():
    """Shrink the already-yawed mesh so the torch stops at TARGET_TOP."""
    lucy = bpy.data.objects["Lucy | marmo statuario"]
    mesh = lucy.data
    count = len(mesh.vertices)
    world = np.empty(count * 3, dtype=np.float64)
    mesh.vertices.foreach_get("co", world)
    world = world.reshape(-1, 3)
    z0 = float(world[:, 2].min())
    z1 = float(world[:, 2].max())
    span = z1 - z0
    factor = (TARGET_TOP - PEDESTAL_HEIGHT) / span
    world[:, :2] = OPENING_CENTER + (world[:, :2] - OPENING_CENTER) * factor
    world[:, 2] = PEDESTAL_HEIGHT + (world[:, 2] - z0) * factor
    angles = np.linspace(0.0, math.pi, 180, endpoint=False)
    directions = np.stack((np.cos(angles), np.sin(angles)), axis=1)
    projected = world[:, :2] @ directions.T
    caliper = float((projected.max(axis=0) - projected.min(axis=0)).max())
    mesh.vertices.foreach_set("co", world.reshape(-1))
    mesh.update()
    lucy["projection_align"] = "v2"
    forward = camera_forward()
    front = np.array([-forward.x, -forward.y], dtype=np.float64)
    front /= np.linalg.norm(front)
    height = TARGET_TOP - PEDESTAL_HEIGHT
    fraction = (world[:, 2] - PEDESTAL_HEIGHT) / height
    head = np.where((fraction > 0.82) & (fraction < 0.94))[0]
    nose_id = head[int(np.argmax(world[head, :2] @ front))]
    base = world[:, 2] < (PEDESTAL_HEIGHT + 0.12)
    base_radius = float(np.percentile(np.linalg.norm(world[base, :2] - OPENING_CENTER, axis=1), 90))
    return {
        "caliper_before": caliper / factor,
        "caliper_after": caliper,
        "scale": factor,
        "height_before": span,
        "z_min": float(world[:, 2].min()),
        "z_max": float(world[:, 2].max()),
        "yaw_deg": math.degrees(face_yaw()),
        "nose": world[nose_id].copy(),
        "centroid_before": OPENING_CENTER,
        "base_radius": base_radius,
        "opening_diagonal": OPENING_DIAGONAL,
    }


def measure_aligned():
    """Read an already-aligned Lucy. The nose is the head point closest to the camera."""
    lucy = bpy.data.objects["Lucy | marmo statuario"]
    mesh = lucy.data
    count = len(mesh.vertices)
    world = np.empty(count * 3, dtype=np.float64)
    mesh.vertices.foreach_get("co", world)
    world = world.reshape(-1, 3)
    world[:, 0] += lucy.location.x
    world[:, 1] += lucy.location.y
    world[:, 2] += lucy.location.z
    forward = camera_forward()
    front = np.array([-forward.x, -forward.y], dtype=np.float64)
    front /= np.linalg.norm(front)
    span = float(world[:, 2].max() - PEDESTAL_HEIGHT)
    fraction = (world[:, 2] - PEDESTAL_HEIGHT) / span
    head = np.where((fraction > 0.82) & (fraction < 0.94))[0]
    nose_id = head[int(np.argmax(world[head, :2] @ front))]
    base = world[:, 2] < (PEDESTAL_HEIGHT + 0.15)
    base_radius = float(np.percentile(np.linalg.norm(world[base, :2] - OPENING_CENTER, axis=1), 90))
    return {
        "caliper_before": float("nan"),
        "caliper_after": float("nan"),
        "scale": float("nan"),
        "height_before": span,
        "z_min": float(world[:, 2].min()),
        "z_max": float(world[:, 2].max()),
        "yaw_deg": math.degrees(face_yaw()),
        "nose": world[nose_id].copy(),
        "centroid_before": OPENING_CENTER,
        "base_radius": base_radius,
        "opening_diagonal": OPENING_DIAGONAL,
    }


def shift_mesh(obj, dx, dy, dz=0.0):
    mesh = obj.data
    count = len(mesh.vertices)
    coords = np.empty(count * 3, dtype=np.float64)
    mesh.vertices.foreach_get("co", coords)
    coords = coords.reshape(-1, 3)
    coords[:, 0] += dx
    coords[:, 1] += dy
    coords[:, 2] += dz
    mesh.vertices.foreach_set("co", coords.reshape(-1))
    mesh.update()


def shift_mesh_xy(obj, dx, dy):
    shift_mesh(obj, dx, dy, 0.0)


def yaw_about(obj, center, degrees):
    theta = math.radians(degrees)
    cosine, sine = math.cos(theta), math.sin(theta)
    mesh = obj.data
    count = len(mesh.vertices)
    coords = np.empty(count * 3, dtype=np.float64)
    mesh.vertices.foreach_get("co", coords)
    coords = coords.reshape(-1, 3)
    x = coords[:, 0] - center[0]
    y = coords[:, 1] - center[1]
    coords[:, 0] = cosine * x - sine * y + center[0]
    coords[:, 1] = sine * x + cosine * y + center[1]
    mesh.vertices.foreach_set("co", coords.reshape(-1))
    mesh.update()


def add_ceiling_box(name, x0, x1, y0, y1, material):
    bpy.ops.mesh.primitive_cube_add(location=((x0 + x1) / 2, (y0 + y1) / 2, 4.1))
    box = bpy.context.active_object
    box.name = name
    box.scale = ((x1 - x0) / 2, (y1 - y0) / 2, 0.1)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if not box.data.materials:
        box.data.materials.append(material)
    return box


def apply_opening_inset(pad=OPENING_PAD):
    """Leave a ceiling margin between the 2 m opening and the two corner walls."""
    scene = bpy.context.scene
    if scene.get("opening_inset"):
        return
    for name in ("Water", "glass"):
        obj = bpy.data.objects.get(name)
        if obj is not None:
            shift_mesh_xy(obj, pad, -pad)
    source = bpy.data.objects.get("ceiling 2") or bpy.data.objects.get("ceiling 3")
    material = source.data.materials[0] if source and source.data.materials else None
    for name in ("ceiling 2", "ceiling 3"):
        obj = bpy.data.objects.get(name)
        if obj is not None:
            obj.hide_render = True
            obj.hide_set(True)
    x0, x1 = -3.0 + pad, -1.0 + pad
    y0, y1 = 1.0 - pad, 3.0 - pad
    add_ceiling_box("ceiling south", -3.0, 3.0, -3.0, y0, material)
    add_ceiling_box("ceiling north", -3.0, 3.0, y1, 3.0, material)
    add_ceiling_box("ceiling west", -3.0, x0, y0, y1, material)
    add_ceiling_box("ceiling east", x1, 3.0, y0, y1, material)
    scene["opening_inset"] = pad
    print(
        "OPENING_INSET pad {0:.2f} hole x[{1:.2f},{2:.2f}] y[{3:.2f},{4:.2f}]".format(
            pad, x0, x1, y0, y1
        ),
        flush=True,
    )


def pull_further():
    """Step Lucy out past the opening center and down onto the flat disc."""
    lucy = bpy.data.objects["Lucy | marmo statuario"]
    if lucy.get("extra_pull"):
        return
    # Feet were planted on the previous 0.16 m pedestal.
    shift_mesh(lucy, LUCY_EXTRA, -LUCY_EXTRA, PEDESTAL_HEIGHT - 0.16)
    lucy["extra_pull"] = LUCY_EXTRA
    print(
        "LUCY_EXTRA",
        LUCY_EXTRA,
        "center",
        [round(float(v), 3) for v in LUCY_CENTER],
        "pedestal_h",
        PEDESTAL_HEIGHT,
        flush=True,
    )


def pull_placed_lucy(pad=OPENING_PAD):
    """Move an already-centered Lucy out from the corner with the opening."""
    lucy = bpy.data.objects["Lucy | marmo statuario"]
    if lucy.get("opening_pulled"):
        return
    shift_mesh_xy(lucy, pad, -pad)
    lucy["opening_pulled"] = pad
    print("LUCY_PULLED", pad, flush=True)


def main():
    scene = bpy.context.scene
    lucy = bpy.data.objects["Lucy | marmo statuario"]
    tag = lucy.get("projection_align")
    if tag == "v2" and not scene.get("opening_inset"):
        pull_placed_lucy()
        apply_opening_inset()
    if tag == "v2":
        pull_further()
    if not lucy.get("yaw_add"):
        yaw_add = float(os.environ.get("LUCY_YAW_ADD", str(PHOTO_YAW_DEG)))
        if yaw_add:
            yaw_about(lucy, LUCY_CENTER, yaw_add)
            lucy["yaw_add"] = yaw_add
            print("YAW_ADD", yaw_add, flush=True)
    if tag == "v2":
        info = measure_aligned()
        print("ALREADY_FIT", flush=True)
    elif tag == "v1":
        info = refit_height()
        print("REFIT_HEIGHT", flush=True)
    else:
        info = apply_pose()
    radius = apply_pedestal(info["base_radius"])
    key_pos, chest = apply_camera_and_key(info["nose"])

    scene = bpy.context.scene
    scene.render.resolution_x = 960
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.cycles.use_denoising = False
    scene.frame_set(240)

    print(
        "ALIGN caliper {caliper_before:.4f} -> {caliper_after:.4f} scale {scale:.4f} "
        "height {height_before:.3f} z {z_min:.3f}..{z_max:.3f} yaw {yaw_deg:.2f} "
        "diag {opening_diagonal:.4f} base_r {base_radius:.3f}".format(**info),
        flush=True,
    )
    print(
        "NOSE",
        [round(float(v), 3) for v in info["nose"]],
        "KEY",
        [round(float(v), 3) for v in key_pos],
        "CHEST",
        [round(float(v), 3) for v in chest],
        "PEDESTAL_R",
        round(radius, 3),
        flush=True,
    )

    # Save geometry and camera before the preview changes emission or hides meshes.
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "sample-002.blend"))
    print("BLEND_SAVED", flush=True)

    # Preview raises the world so the opening and the wall edges stay readable,
    # and drops the caustic emission. Those overrides are not written back.
    background = scene.world.node_tree.nodes["Background"]
    background.inputs["Strength"].default_value = 0.10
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

    nose = info["nose"]
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.045, location=(float(nose[0]), float(nose[1]), float(nose[2])))
    marker = bpy.context.active_object
    marker.name = "nose marker"
    emit = bpy.data.materials.new("Nose marker")
    emit.use_nodes = True
    node = emit.node_tree.nodes.new("ShaderNodeEmission")
    node.inputs["Color"].default_value = (0.1, 1.0, 0.2, 1.0)
    node.inputs["Strength"].default_value = 40.0
    emit.node_tree.links.new(node.outputs["Emission"], emit.node_tree.nodes["Material Output"].inputs["Surface"])
    marker.data.materials.append(emit)

    hidden = []
    for name in ("ceiling 2", "ceiling 3", "glass", "Water"):
        obj = bpy.data.objects.get(name)
        if obj is not None and not obj.hide_render:
            obj.hide_render = True
            hidden.append(obj)

    scene.cycles.samples = 8
    scene.render.filepath = "/tmp/align-pose.png"
    bpy.ops.render.render(write_still=True)
    print("POSE_RENDER", scene.render.filepath, flush=True)

    for obj in hidden:
        obj.hide_render = False
    bpy.data.objects.remove(marker, do_unlink=True)

    scene.cycles.samples = 12
    scene.render.filepath = str(OUT / "render-align.png")
    bpy.ops.render.render(write_still=True)
    print("ALIGN_RENDER", scene.render.filepath, flush=True)
    sweep_yaws()


def sweep_yaws():
    """Render a few extra yaws without writing them back into the blend."""
    if os.environ.get("LUCY_YAW_SWEEP") != "1":
        return
    lucy = bpy.data.objects["Lucy | marmo statuario"]
    key = bpy.data.objects["Spot"]
    base_key = key.location.copy()
    base_rot = key.rotation_euler.copy()
    for name in ("glass", "Water"):
        obj = bpy.data.objects.get(name)
        if obj is not None:
            obj.hide_render = True
    scene = bpy.context.scene
    scene.cycles.samples = 6
    cx, cy = float(LUCY_CENTER[0]), float(LUCY_CENTER[1])
    for deg in (-36, -18, 18, 36):
        yaw_about(lucy, LUCY_CENTER, deg)
        theta = math.radians(deg)
        cosine, sine = math.cos(theta), math.sin(theta)
        dx, dy = base_key.x - cx, base_key.y - cy
        key.location.x = cosine * dx - sine * dy + cx
        key.location.y = sine * dx + cosine * dy + cy
        aim = Vector((cx, cy, 2.05)) - key.location
        key.rotation_euler = aim.to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = "/tmp/yaw-{0:+d}.png".format(deg)
        bpy.ops.render.render(write_still=True)
        print("YAW_RENDER", deg, flush=True)
        yaw_about(lucy, LUCY_CENTER, -deg)
    key.location = base_key
    key.rotation_euler = base_rot


if __name__ == "__main__":
    main()
