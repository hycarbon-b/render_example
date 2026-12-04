"""Refresh the finished sample 002 caustic and render it.

This is the script that updates the blend's atlas, the EXR, and
render-caustic.png. Pose and the G lights stay as align_pose.py left them.
The other scripts in this folder either refuse to run or do not save.

Caustics through a rippled glass slab, with a little of the water left in.

Run with:
  blender --background samples/sample-002/sample-002.blend --python samples/sample-002/build_caustics.py

The aperture is (-1.6, 1.6). The glass bottom carries two crossing waves,
0.38 m at 24 degrees and 0.62 m at 70 degrees, each 5 mm peak. The water-glass
top carries the 0.38 m wave at 4 mm. Water keeps cycles up to 9 at gain 1.2.
Dispersion is 7. The blur kernel center weight is 10. The form lights,
including the G key, are restored after the trace.
"""

import math
import shutil
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Quaternion, Vector

ROOT = Path("/workspace")
EXPORT = ROOT / "rendercomp/rendercomp/Lucy_RayTracer_Export"
OUT = ROOT / "samples/sample-002"
CACHE = OUT / "cache"
CACHE.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(OUT))
sys.path.insert(0, str(EXPORT / "algorithms"))

import photon_cache  # noqa: E402
from photon_cache import Tracer  # noqa: E402
import caustic_trials  # noqa: E402
import caustic_survey  # noqa: E402


def reconnect_caustics():
    linked = 0
    for material in bpy.data.materials:
        if not material.use_nodes:
            continue
        tree = material.node_tree
        weight = tree.nodes.get("Cached light weight")
        if weight is None:
            continue
        for node in tree.nodes:
            if node.type != "EMISSION":
                continue
            strength = node.inputs.get("Strength")
            if strength is None:
                continue
            if not strength.is_linked:
                tree.links.new(weight.outputs["Value"], strength)
            linked += 1
    print("EMISSION_RELINKED", linked, flush=True)
    if linked < 1:
        raise RuntimeError("no caustic emission was reconnected")


scene = bpy.context.scene
shaped = caustic_survey.water_for({"kind": "band", "cycles": 9.0, "gain": 1.2})
caustic_trials.write_water(shaped)
print(
    "WATER_PTP",
    round(float(caustic_trials.WATER.max() - caustic_trials.WATER.min()), 4),
    "->",
    round(float(shaped.max() - shaped.min()), 4),
    flush=True,
)

key = bpy.data.objects["Spot"]
direct = {
    "location": Vector(key.location),
    "rotation": key.rotation_euler.copy(),
    "energy": key.data.energy,
    "spot_size": key.data.spot_size,
    "spot_blend": key.data.spot_blend,
    "shadow_soft_size": key.data.shadow_soft_size,
    "color": tuple(key.data.color),
}

# Overhead pose for the cache only. The pool is the inset opening.
key.location = (-1.60, 1.65, 5.85)
overhead_aim = Vector((-1.60, 1.25, 0.25)) - key.location
key.rotation_euler = overhead_aim.to_track_quat("-Z", "Y").to_euler()
key.data.energy = 896.0
key.data.spot_size = 1.40
key.data.spot_blend = 0.45
key.data.shadow_soft_size = 0.02

photon_cache.filt = caustic_trials.kernel(10.0)
scene["Optical spot watts"] = 1000.0
scene["Dispersion gain"] = 7.0
print("TRACE_START watts 1000 dispersion 7 cycles 9 gain 1.2 cross glass center -1.6 1.6", flush=True)
started = time.perf_counter()
tracer = Tracer()
bottom = caustic_survey.relief_for(
    {"kind": "cross", "wavelength": 0.38, "wavelength2": 0.62, "amp": 0.005, "angle": 24, "angle2": 70},
    tracer.glass,
)
caustic_trials.write_glass_bottom(bottom)
tracer.glass = bottom.astype(float)
glass_top = caustic_survey.glass_top_for({"wavelength": 0.38, "amp": 0.004, "angle": 24})
print(
    "GLASS_BOTTOM_PTP",
    round(float(bottom.max() - bottom.min()), 5),
    "TOP_PTP",
    round(float(glass_top.max() - glass_top.min()), 5),
    flush=True,
)
rgb, _kept = caustic_trials.trace(tracer, 240, 768, 0, glass_top=glass_top)
rgb = rgb[:, :, :3].astype(np.float32)
print("TRACE_SECONDS", round(time.perf_counter() - started, 2), flush=True)
arr = np.ones((rgb.shape[0], rgb.shape[1], 4), dtype=np.float32)
arr[:, :, :3] = rgb
target = CACHE / "irradiance_0240.exr"
exr = bpy.data.images.new("caustic exr", rgb.shape[1], rgb.shape[0], alpha=False, float_buffer=True)
exr.colorspace_settings.name = "Non-Color"
exr.pixels.foreach_set(arr.ravel())
exr.filepath_raw = str(target)
_old = (
    scene.render.image_settings.file_format,
    scene.render.image_settings.color_depth,
    scene.render.image_settings.color_mode,
)
scene.render.image_settings.file_format = "OPEN_EXR"
scene.render.image_settings.color_depth = "16"
scene.render.image_settings.color_mode = "RGB"
exr.save_render(str(target), scene=scene)
scene.render.image_settings.file_format = _old[0]
scene.render.image_settings.color_depth = _old[1]
scene.render.image_settings.color_mode = _old[2]
bpy.data.images.remove(exr)
shutil.rmtree(EXPORT / "algorithms" / "cache", ignore_errors=True)
print(
    "ATLAS",
    rgb.shape[1],
    rgb.shape[0],
    "max",
    [round(float(v), 6) for v in rgb.reshape(-1, 3).max(axis=0)],
    "mean",
    [round(float(v), 6) for v in rgb.reshape(-1, 3).mean(axis=0)],
    "nonzero",
    int((rgb.max(axis=2) > 0).sum()),
    flush=True,
)
if float(rgb.max()) <= 0:
    raise RuntimeError("caustic atlas is empty")

atlas = bpy.data.images.get("Optical irradiance | animated atlas")
if atlas is None or tuple(atlas.size) != (rgb.shape[1], rgb.shape[0]):
    if atlas is not None:
        bpy.data.images.remove(atlas)
    atlas = bpy.data.images.new(
        "Optical irradiance | animated atlas",
        rgb.shape[1],
        rgb.shape[0],
        alpha=False,
        float_buffer=True,
    )
atlas.colorspace_settings.name = "Non-Color"
atlas.pixels.foreach_set(np.ascontiguousarray(arr, dtype=np.float32).ravel())
atlas.pack()
for image in list(bpy.data.images):
    if image != atlas and image.name.startswith("Optical irradiance"):
        image.user_remap(atlas)
        bpy.data.images.remove(image)
for material in bpy.data.materials:
    if not material.use_nodes:
        continue
    for node in material.node_tree.nodes:
        if node.type == "TEX_IMAGE" and node.image is not None:
            if node.image.name.startswith("Optical irradiance"):
                node.image = atlas
print("ATLAS_USERS", atlas.users, flush=True)

peak = float(np.percentile(rgb, 99.5))
shown = np.clip(rgb / max(peak, 1e-8), 0, 1)
preview = np.ones((shown.shape[0], shown.shape[1], 4), dtype=np.float32)
preview[:, :, :3] = shown
preview_image = bpy.data.images.new(
    "caustic preview", shown.shape[1], shown.shape[0], alpha=True, float_buffer=True
)
preview_image.colorspace_settings.name = "Non-Color"
preview_image.pixels.foreach_set(preview.ravel())
preview_path = str(OUT / "caustic-atlas-preview.png")
preview_image.filepath_raw = preview_path
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
preview_image.save_render(preview_path, scene=scene)
print("PREVIEW", preview_path, "peak99.5", round(peak, 6), flush=True)

# Put the form key back. The arm spot and the skylight area stay where they are.
key.location = direct["location"]
key.rotation_euler = direct["rotation"]
key.data.energy = direct["energy"]
key.data.spot_size = direct["spot_size"]
key.data.spot_blend = direct["spot_blend"]
key.data.shadow_soft_size = direct["shadow_soft_size"]
key.data.color = direct["color"]
key.hide_render = False

# Keep the projection-solved camera from align_pose.py. 4:3, 27.26 mm.
camera = scene.camera
camera.location = (3.0625, -2.7839, 1.8375)
_yaw, _pitch, _roll = math.radians(136.11), math.radians(-5.0), math.radians(1.40)
_cp, _sp = math.cos(_pitch), math.sin(_pitch)
_cy, _sy = math.cos(_yaw), math.sin(_yaw)
_forward = Vector((_cp * _cy, _cp * _sy, _sp))
camera.rotation_euler = (Quaternion(_forward, _roll) @ _forward.to_track_quat("-Z", "Y")).to_euler()
camera.data.lens = 27.26
camera.data.sensor_fit = "HORIZONTAL"
camera.data.sensor_width = 36.0
camera.data.shift_x = 0.0
camera.data.shift_y = 0.0

stone = bpy.data.materials.get("Pedestal stone")
if stone is not None and stone.use_nodes:
    bsdf = stone.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.80, 0.76, 0.70, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.28

reconnect_caustics()

scene.render.resolution_x = 960
scene.render.resolution_y = 720
scene.render.resolution_percentage = 100
scene.cycles.samples = 32
scene.cycles.use_denoising = False
scene.render.filepath = str(OUT / "render-caustic.png")
scene.frame_set(240)
bpy.ops.wm.save_mainfile()
print("BLEND_SAVED", flush=True)
bpy.ops.render.render(write_still=True)
print("CAUSTIC_DONE", scene.render.filepath, flush=True)
