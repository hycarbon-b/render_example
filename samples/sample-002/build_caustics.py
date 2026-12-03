"""Sharper caustics for the sample 002 look.

Run with:
  blender --background samples/sample-002/sample-002.blend --python samples/sample-002/build_caustics.py

The direct key stays under the glass and lights the upper body. The photon
cache is traced from a separate overhead pose, then the key is put back.
Water height keeps waves longer than about half a metre and amplifies them,
so the folds are sharp streaks instead of the dense web from the 30 cm ripples.
Dispersion gain is 2.6, not 14, so each streak keeps a single core and a fringe.
Cache watts are 1000 so that core stays bright and the shoulder can still fade.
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
sys.path.insert(0, str(EXPORT / "algorithms"))

import photon_cache  # noqa: E402
from photon_cache import Tracer  # noqa: E402

_surface = Tracer.surface


def surface(self, height, xy):
    # The baked OBJ is already world Z. photon_cache adds 4.016 for a local mesh.
    return _surface(self, height - 4.016, xy)


Tracer.surface = surface


def filt(a):
    # One light pass. The tracer calls this more than once; 1-6-1 stays sharp.
    for axis in range(a.ndim):
        pad = [(0, 0)] * a.ndim
        pad[axis] = (1, 1)
        padded = np.pad(a, pad, mode="edge")
        left = np.take(padded, range(a.shape[axis]), axis=axis)
        right = np.take(padded, range(2, a.shape[axis] + 2), axis=axis)
        a = (left + 6 * a + right) / 8
    return a


photon_cache.filt = filt


def longer_waves(height, max_cycles=3.2, gain=10.0):
    field = np.fft.rfft2(height - height.mean())
    ky = np.fft.fftfreq(height.shape[0]) * height.shape[0]
    kx = np.fft.rfftfreq(height.shape[1]) * height.shape[1]
    cycles_y, cycles_x = np.meshgrid(ky, kx, indexing="ij")
    field = np.where(np.hypot(cycles_y, cycles_x) <= max_cycles, field, 0)
    shaped = height.mean() + np.fft.irfft2(field, s=height.shape) * gain
    return shaped.astype(np.float32)


def original_water_top():
    # Read the baked OBJ, not the mesh already stored in the blend. A second
    # run must not low-pass an already amplified surface.
    count = 113 * 113
    heights = []
    obj_path = ROOT / "rendercomp/rendercomp/code/geometry/optics/Water.obj"
    with obj_path.open() as handle:
        for line in handle:
            if line.startswith("v "):
                heights.append(float(line.split()[3]))
    return np.array(heights[-count:], dtype=np.float64).reshape(113, 113)


def reshape_water():
    water = bpy.data.objects["Water"]
    mesh = water.data
    count = 113 * 113
    coords = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", coords)
    coords = coords.reshape(-1, 3)
    top = original_water_top()
    shaped = longer_waves(top, max_cycles=4.4, gain=5.5)
    print(
        "WATER_PTP",
        round(float(top.max() - top.min()), 4),
        "->",
        round(float(shaped.max() - shaped.min()), 4),
        flush=True,
    )
    coords[-count:, 2] = shaped.reshape(-1).astype(np.float32)
    mesh.vertices.foreach_set("co", coords.reshape(-1))
    mesh.update()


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
reshape_water()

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

# Overhead pose for the cache only. The pool is the 2 m opening above the corner.
key.location = (-2.00, 2.05, 5.85)
overhead_aim = Vector((-2.00, 1.70, 0.20)) - key.location
key.rotation_euler = overhead_aim.to_track_quat("-Z", "Y").to_euler()
key.data.energy = 896.0
key.data.spot_size = 1.25
key.data.spot_blend = 0.62
key.data.shadow_soft_size = 0.02

scene["Optical spot watts"] = 1000.0
scene["Dispersion gain"] = 2.6
print("TRACE_START watts 1000 dispersion 2.6 cycles 4.4 gain 5.5", flush=True)
started = time.perf_counter()
tracer = Tracer()
timing = tracer.frame(240, count=768)
print("TRACE_TIMING", timing, "seconds", round(time.perf_counter() - started, 2), flush=True)

source = EXPORT / "algorithms" / "cache" / "irradiance_0240.exr"
target = CACHE / "irradiance_0240.exr"
shutil.copyfile(source, target)
shutil.rmtree(EXPORT / "algorithms" / "cache", ignore_errors=True)

loaded = bpy.data.images.load(str(target))
arr = np.empty(loaded.size[0] * loaded.size[1] * 4, dtype=np.float32)
loaded.pixels.foreach_get(arr)
rgb = arr.reshape(loaded.size[1], loaded.size[0], 4)[:, :, :3]
print(
    "ATLAS",
    loaded.size[0],
    loaded.size[1],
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
if atlas is None or tuple(atlas.size) != tuple(loaded.size):
    if atlas is not None:
        bpy.data.images.remove(atlas)
    atlas = bpy.data.images.new(
        "Optical irradiance | animated atlas",
        loaded.size[0],
        loaded.size[1],
        alpha=False,
        float_buffer=True,
    )
atlas.colorspace_settings.name = "Non-Color"
atlas.pixels.foreach_set(arr)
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

# Form light: in front of the resized face, under the glass.
key.location = (-0.543, -0.073, 3.123)
direction = Vector((-1.250, 1.250, 2.050)) - key.location
key.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
key.data.energy = 720.0
key.data.spot_size = 0.55
key.data.spot_blend = 0.72
key.data.shadow_soft_size = 0.06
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
