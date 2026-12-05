"""Trace frame 240 water caustics into the sample 001 atlas.

Run with:
  blender --background samples/sample-001/sample-001.blend --python samples/sample-001/build_caustics.py

The tracer is the exported photon_cache.py. It reads the baked Water and glass
grids, the current Spot, and Lucy. optics.json records 3200 W for the cache and
dispersion gain 14. The material then multiplies that cache by 0.72 on camera
and glossy rays, beside the live 896 W spot.
"""

import shutil
import sys
import time
from pathlib import Path

import bpy
import numpy as np

ROOT = Path("/workspace")
EXPORT = ROOT / "rendercomp/rendercomp/Lucy_RayTracer_Export"
OUT = ROOT / "samples/sample-001"
CACHE = OUT / "cache"
CACHE.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(EXPORT / "algorithms"))

from photon_cache import Tracer  # noqa: E402

# photon_cache.surface adds 4.016 because the original mesh stored local Z.
# The exported OBJ already has world Z, about 4.016 above that local height.
_surface = Tracer.surface


def surface(self, height, xy):
    return _surface(self, height - 4.016, xy)


Tracer.surface = surface

scene = bpy.context.scene
scene["Optical spot watts"] = 3200.0
scene["Dispersion gain"] = 14.0
print("TRACE_START watts 3200 dispersion 14", flush=True)
started = time.perf_counter()
tracer = Tracer()
timing = tracer.frame(240, count=512)
print("TRACE_TIMING", timing, "seconds", round(time.perf_counter() - started, 2), flush=True)

source = EXPORT / "algorithms" / "cache" / "irradiance_0240.exr"
target = CACHE / "irradiance_0240.exr"
shutil.copyfile(source, target)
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
bpy.ops.wm.save_mainfile()
print("BLEND_SAVED", flush=True)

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
print("CAUSTIC_DONE", flush=True)
