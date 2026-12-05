"""Room render of survey recipe G09. Does not save either blend.

G09 is 14 by 14 facets, amplitude 5 mm, seed 11, on the flat glass the
survey used. Water is the band shape at gain 1.8. Dispersion is 5.5.
The trace uses the survey's overhead point. The room render puts the G
lights back.

  blender --background samples/sample-002/sample-002.blend \
      --python samples/sample-003/render_g09.py
"""

import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

ROOT = Path("/workspace")
OUT = ROOT / "samples/sample-003/renders/g09"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / "samples/sample-003"))
sys.path.insert(0, str(ROOT / "samples/sample-002"))
sys.path.insert(0, str(ROOT / "rendercomp/rendercomp/Lucy_RayTracer_Export/algorithms"))

import caustic_survey  # noqa: E402
import caustic_trials  # noqa: E402
import photon_cache  # noqa: E402
import volume_lights as vl  # noqa: E402


def x03_field():
    field = caustic_survey.directional(0.38, 0.005, 24)
    field = field + caustic_survey.directional(0.62, 0.005, 70, 0.6)
    return field


def remember_key():
    key = bpy.data.objects["Spot"]
    return {
        "location": tuple(key.location),
        "rotation": tuple(key.rotation_euler),
        "energy": float(key.data.energy),
        "spot_size": float(key.data.spot_size),
        "spot_blend": float(key.data.spot_blend),
        "shadow_soft_size": float(key.data.shadow_soft_size),
        "color": tuple(key.data.color),
    }


def restore_key(saved):
    key = bpy.data.objects["Spot"]
    key.location = saved["location"]
    key.rotation_euler = saved["rotation"]
    key.data.energy = saved["energy"]
    key.data.spot_size = saved["spot_size"]
    key.data.spot_blend = saved["spot_blend"]
    key.data.shadow_soft_size = saved["shadow_soft_size"]
    key.data.color = saved["color"]


def main():
    if not bpy.data.filepath.endswith("sample-002.blend"):
        raise RuntimeError("open sample-002.blend and do not save it")
    before = Path(bpy.data.filepath).stat()
    saved_key = remember_key()
    scene = bpy.context.scene
    photon_cache.filt = caustic_trials.kernel(10.0)
    scene["Dispersion gain"] = 5.5
    scene["Optical spot watts"] = 1000.0
    tracer = photon_cache.Tracer()
    current = tracer.glass.copy()
    base = current - x03_field()
    base_ptp = float(base.max() - base.min())
    g09 = (base + caustic_survey.facets(14, 0.005, 11)).astype(float)
    g09_ptp = float(g09.max() - g09.min())
    print("GLASS", "current_ptp", round(float(current.max() - current.min()), 5), "base_ptp", round(base_ptp, 5), "g09_ptp", round(g09_ptp, 5), flush=True)
    if not (0.0002 <= base_ptp <= 0.0015):
        raise RuntimeError("removing the X03 waves did not recover the flat glass")
    tracer.glass = g09
    water = caustic_survey.water_for({"kind": "band"})
    caustic_trials.write_water(water.astype(np.float32))
    print("WATER_PTP", round(float(water.max() - water.min()), 5), flush=True)
    caustic_survey.place_overhead()
    atlas, _kept = caustic_trials.trace(tracer, 240, 448, 0, glass_top=None)
    rgb = atlas[:, :, :3].astype(np.float32)
    restore_key(saved_key)
    key = bpy.data.objects["Spot"]
    if tuple(round(v, 4) for v in key.location) != tuple(round(v, 4) for v in saved_key["location"]):
        raise RuntimeError("the key light was not restored")
    np.save(OUT / "rgb.npy", rgb.astype(np.float16))
    caustic_survey.save_receivers(rgb, OUT / "receivers.png")
    stats = caustic_survey.measure(rgb)
    stats["floor_mean"] = round(float(rgb[:256, :256].mean()), 6)
    stats["base_ptp"] = round(base_ptp, 5)
    stats["g09_ptp"] = round(g09_ptp, 5)
    stats["water_ptp"] = round(float(water.max() - water.min()), 5)
    vl.pack_atlas(rgb)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 32
    scene.cycles.use_denoising = False
    scene.cycles.caustics_refractive = False
    scene.cycles.caustics_reflective = False
    scene.render.resolution_x = 960
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.frame_set(240)
    scene.render.filepath = str(OUT / "room.png")
    print("RENDER_START", json.dumps(stats), flush=True)
    import time
    started = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    stats["seconds"] = round(time.perf_counter() - started, 2)
    after = Path(bpy.data.filepath).stat()
    if after.st_size != before.st_size or after.st_mtime != before.st_mtime:
        raise RuntimeError("sample 002 was saved")
    (OUT / "stats.json").write_text(json.dumps(stats, indent=2))
    print("G09_DONE", json.dumps(stats), flush=True)


if __name__ == "__main__":
    main()
