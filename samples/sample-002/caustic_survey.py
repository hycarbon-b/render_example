"""Trace the 44 glass and water shapes. Does not save the blend.

The shape kept in the finished scene is X03 in the cross route.
build_caustics.py writes that one. Output of a survey stays under the
directory passed with --out.

  blender --background samples/sample-002/sample-002.blend --python samples/sample-002/caustic_survey.py -- --route glass --out /tmp/caustic-survey/glass
"""

import json
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

ROOT = Path("/workspace")
sys.path.insert(0, str(ROOT / "samples/sample-002"))
sys.path.insert(0, str(ROOT / "rendercomp/rendercomp/Lucy_RayTracer_Export/algorithms"))

import photon_cache  # noqa: E402
from photon_cache import Tracer  # noqa: E402
import caustic_trials  # noqa: E402

N = 113
_YS, _XS = np.mgrid[0:N, 0:N]
U = (_XS / (N - 1)) * 2 - 1
V = (_YS / (N - 1)) * 2 - 1


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    route = "glass"
    out = "/tmp/caustic-survey/glass"
    limit = None
    for i, item in enumerate(argv):
        if item == "--route":
            route = argv[i + 1]
        if item == "--out":
            out = argv[i + 1]
        if item == "--limit":
            limit = int(argv[i + 1])
    return route, Path(out), limit


def directional(wavelength, amp, angle_deg, phase=0.0):
    theta = np.radians(angle_deg)
    projected = U * np.cos(theta) + V * np.sin(theta)
    return amp * np.sin(2 * np.pi * projected / wavelength + phase)


def stretch(height, factor, angle_deg):
    theta = np.radians(angle_deg)
    cos, sin = np.cos(theta), np.sin(theta)
    xr = (U * cos + V * sin) / factor
    yr = -U * sin + V * cos
    x2 = xr * cos - yr * sin
    y2 = xr * sin + yr * cos
    px = np.clip((x2 + 1) * 0.5 * (N - 1), 0, N - 1.001)
    py = np.clip((y2 + 1) * 0.5 * (N - 1), 0, N - 1.001)
    x0 = px.astype(int)
    y0 = py.astype(int)
    ax = px - x0
    ay = py - y0
    return (
        (1 - ay) * ((1 - ax) * height[y0, x0] + ax * height[y0, x0 + 1])
        + ay * ((1 - ax) * height[y0 + 1, x0] + ax * height[y0 + 1, x0 + 1])
    )


def facets(cells, amp, seed):
    rng = np.random.default_rng(seed)
    slopes = rng.normal(size=(cells, cells, 2))
    slopes /= np.maximum(np.linalg.norm(slopes, axis=2, keepdims=True), 1e-6)
    iu = np.clip(((U + 1) * 0.5 * cells).astype(int), 0, cells - 1)
    iv = np.clip(((V + 1) * 0.5 * cells).astype(int), 0, cells - 1)
    local_u = (U + 1) * 0.5 * cells - iu - 0.5
    local_v = (V + 1) * 0.5 * cells - iv - 0.5
    return amp * (slopes[iv, iu, 0] * local_u + slopes[iv, iu, 1] * local_v)


def relief_for(spec, base_glass):
    kind = spec.get("kind", "flat")
    if kind == "flat":
        return base_glass
    if kind == "scale":
        mean = float(base_glass.mean())
        return mean + (base_glass - mean) * spec["scale"]
    if kind == "cathedral":
        field = directional(spec["wavelength"], spec["amp"], spec.get("angle", 18))
        field += directional(spec.get("wavelength2", spec["wavelength"] * 1.7), spec["amp"] * 0.55, spec.get("angle", 18) + 70, 1.2)
        return base_glass + field
    if kind == "ashtray":
        radius = np.hypot(U, V)
        return base_glass + spec["amp"] * np.sin(2 * np.pi * radius / spec["wavelength"])
    if kind == "facets":
        return base_glass + facets(spec["cells"], spec["amp"], spec.get("seed", 7))
    if kind == "opposite":
        field = directional(spec["wavelength"], spec["amp"], spec.get("angle", 25))
        return base_glass - field
    if kind == "cross":
        field = directional(spec["wavelength"], spec["amp"], spec["angle"])
        field += directional(spec["wavelength2"], spec.get("amp2", spec["amp"]), spec["angle2"], 0.6)
        return base_glass + field
    raise ValueError(kind)


def water_for(spec):
    kind = spec.get("kind", "band")
    band = caustic_trials.longer_waves(caustic_trials.WATER, spec.get("cycles", 9.0), spec.get("gain", 1.8))
    if kind == "band":
        return band
    if kind == "stretch":
        return stretch(band, spec["factor"], spec.get("angle", 25))
    if kind == "directional":
        field = directional(spec["wavelength"], spec["amp"], spec["angle"])
        if "wavelength2" in spec:
            field += directional(spec["wavelength2"], spec["amp"] * 0.65, spec.get("angle2", spec["angle"] + 55), 0.8)
        return band.mean() + (band - band.mean()) * spec.get("mix", 0.35) + field
    if kind == "flat":
        return np.full_like(band, float(band.mean()))
    raise ValueError(kind)


def glass_top_for(spec, base_top=4.028):
    if spec is None:
        return None
    field = directional(spec["wavelength"], spec["amp"], spec.get("angle", 15), spec.get("phase", 0.4))
    if spec.get("opposite"):
        field = -field
    return np.full((N, N), base_top) + field


ROUTES = {
    "glass": [
        {"id": "G01-scale8", "water": {"kind": "band"}, "bottom": {"kind": "scale", "scale": 8}, "dispersion": 5.5},
        {"id": "G02-scale20", "water": {"kind": "band"}, "bottom": {"kind": "scale", "scale": 20}, "dispersion": 5.5},
        {"id": "G03-cath-4mm", "water": {"kind": "band"}, "bottom": {"kind": "cathedral", "wavelength": 0.45, "amp": 0.004, "angle": 18}, "dispersion": 5.5},
        {"id": "G04-cath-6mm", "water": {"kind": "band"}, "bottom": {"kind": "cathedral", "wavelength": 0.28, "amp": 0.006, "angle": 25}, "dispersion": 5.5},
        {"id": "G05-cath-fine", "water": {"kind": "band"}, "bottom": {"kind": "cathedral", "wavelength": 0.16, "amp": 0.003, "angle": 10}, "dispersion": 5.5},
        {"id": "G06-ash-4mm", "water": {"kind": "band"}, "bottom": {"kind": "ashtray", "wavelength": 0.14, "amp": 0.004}, "dispersion": 5.5},
        {"id": "G07-ash-8mm", "water": {"kind": "band"}, "bottom": {"kind": "ashtray", "wavelength": 0.24, "amp": 0.008}, "dispersion": 5.5},
        {"id": "G08-facet6", "water": {"kind": "band"}, "bottom": {"kind": "facets", "cells": 8, "amp": 0.006, "seed": 3}, "dispersion": 5.5},
        {"id": "G09-facet14", "water": {"kind": "band"}, "bottom": {"kind": "facets", "cells": 14, "amp": 0.005, "seed": 11}, "dispersion": 5.5},
        {"id": "G10-cath-stretch", "water": {"kind": "stretch", "factor": 2.5, "angle": 30}, "bottom": {"kind": "cathedral", "wavelength": 0.40, "amp": 0.005, "angle": 30}, "dispersion": 8},
        {"id": "G11-scale20-disp12", "water": {"kind": "band"}, "bottom": {"kind": "scale", "scale": 20}, "dispersion": 12},
        {"id": "G12-cath-disp12", "water": {"kind": "band"}, "bottom": {"kind": "cathedral", "wavelength": 0.36, "amp": 0.006, "angle": 22}, "dispersion": 12},
        {"id": "G13-ash-disp10", "water": {"kind": "band"}, "bottom": {"kind": "ashtray", "wavelength": 0.20, "amp": 0.007}, "dispersion": 10},
        {"id": "G14-facet-disp10", "water": {"kind": "band"}, "bottom": {"kind": "facets", "cells": 10, "amp": 0.008, "seed": 5}, "dispersion": 10},
    ],
    "water": [
        {"id": "W01-stretch3", "water": {"kind": "stretch", "factor": 3, "angle": 20}, "bottom": {"kind": "flat"}, "dispersion": 5.5},
        {"id": "W02-stretch4", "water": {"kind": "stretch", "factor": 4, "angle": 35}, "bottom": {"kind": "flat"}, "dispersion": 5.5},
        {"id": "W03-stretch25", "water": {"kind": "stretch", "factor": 2.5, "angle": 70}, "bottom": {"kind": "flat"}, "dispersion": 5.5},
        {"id": "W04-dir-short", "water": {"kind": "directional", "wavelength": 0.22, "amp": 0.004, "angle": 25, "mix": 0.3}, "bottom": {"kind": "flat"}, "dispersion": 5.5},
        {"id": "W05-dir-cross", "water": {"kind": "directional", "wavelength": 0.30, "wavelength2": 0.46, "amp": 0.005, "angle": 20, "angle2": 80, "mix": 0.25}, "bottom": {"kind": "flat"}, "dispersion": 5.5},
        {"id": "W06-dir-long", "water": {"kind": "directional", "wavelength": 0.55, "amp": 0.010, "angle": 28, "mix": 0.2}, "bottom": {"kind": "flat"}, "dispersion": 5.5},
        {"id": "W07-stretch-disp12", "water": {"kind": "stretch", "factor": 3, "angle": 25}, "bottom": {"kind": "flat"}, "dispersion": 12},
        {"id": "W08-stretch-disp18", "water": {"kind": "stretch", "factor": 3, "angle": 25}, "bottom": {"kind": "flat"}, "dispersion": 18},
        {"id": "W09-long-disp14", "water": {"kind": "directional", "wavelength": 0.50, "amp": 0.008, "angle": 32, "mix": 0.25}, "bottom": {"kind": "flat"}, "dispersion": 14},
        {"id": "W10-gain32", "water": {"kind": "band", "gain": 3.2, "cycles": 9}, "bottom": {"kind": "flat"}, "dispersion": 5.5},
        {"id": "W11-gain45", "water": {"kind": "band", "gain": 4.5, "cycles": 7}, "bottom": {"kind": "flat"}, "dispersion": 6},
        {"id": "W12-dir-steep", "water": {"kind": "directional", "wavelength": 0.18, "amp": 0.007, "angle": 40, "mix": 0.15}, "bottom": {"kind": "flat"}, "dispersion": 8},
    ],
    "interface": [
        {"id": "T01-top2", "water": {"kind": "band"}, "bottom": {"kind": "flat"}, "top": {"wavelength": 0.30, "amp": 0.002, "angle": 15}, "dispersion": 5.5},
        {"id": "T02-top5", "water": {"kind": "band"}, "bottom": {"kind": "flat"}, "top": {"wavelength": 0.25, "amp": 0.005, "angle": 20}, "dispersion": 5.5},
        {"id": "T03-both", "water": {"kind": "band"}, "bottom": {"kind": "cathedral", "wavelength": 0.36, "amp": 0.005, "angle": 24}, "top": {"wavelength": 0.36, "amp": 0.003, "angle": 24, "phase": 1.4}, "dispersion": 8},
        {"id": "T04-lens", "water": {"kind": "band"}, "bottom": {"kind": "opposite", "wavelength": 0.40, "amp": 0.005, "angle": 25}, "top": {"wavelength": 0.40, "amp": 0.005, "angle": 25}, "dispersion": 8},
        {"id": "T05-ash-top", "water": {"kind": "band"}, "bottom": {"kind": "ashtray", "wavelength": 0.18, "amp": 0.006}, "top": {"wavelength": 0.28, "amp": 0.003, "angle": 10}, "dispersion": 8},
        {"id": "T06-facet-top", "water": {"kind": "band"}, "bottom": {"kind": "facets", "cells": 9, "amp": 0.006, "seed": 4}, "top": {"wavelength": 0.32, "amp": 0.003, "angle": 40}, "dispersion": 8},
        {"id": "T07-slab8", "water": {"kind": "band", "gain": 0.6}, "bottom": {"kind": "cathedral", "wavelength": 0.42, "amp": 0.008, "angle": 20}, "top": {"wavelength": 0.42, "amp": 0.008, "angle": 20}, "dispersion": 8},
        {"id": "T08-slab12", "water": {"kind": "band", "gain": 0.4}, "bottom": {"kind": "cathedral", "wavelength": 0.38, "amp": 0.012, "angle": 28}, "top": {"wavelength": 0.38, "amp": 0.012, "angle": 28}, "dispersion": 10},
        {"id": "T09-slab-finewater", "water": {"kind": "band", "cycles": 12, "gain": 1.2}, "bottom": {"kind": "cathedral", "wavelength": 0.50, "amp": 0.007, "angle": 18}, "top": {"wavelength": 0.50, "amp": 0.007, "angle": 18}, "dispersion": 10},
        {"id": "T10-slab-stretch", "water": {"kind": "stretch", "factor": 3, "angle": 30, "gain": 0.8}, "bottom": {"kind": "cathedral", "wavelength": 0.55, "amp": 0.009, "angle": 30}, "top": {"wavelength": 0.55, "amp": 0.009, "angle": 30}, "dispersion": 12},
        {"id": "T11-glass-only-cath", "water": {"kind": "band", "gain": 0.25}, "bottom": {"kind": "cathedral", "wavelength": 0.34, "amp": 0.007, "angle": 22}, "dispersion": 10},
        {"id": "T12-glass-only-ash", "water": {"kind": "band", "gain": 0.25}, "bottom": {"kind": "ashtray", "wavelength": 0.16, "amp": 0.006}, "dispersion": 10},
        {"id": "T13-glass-only-facet", "water": {"kind": "band", "gain": 0.25}, "bottom": {"kind": "facets", "cells": 12, "amp": 0.007, "seed": 9}, "dispersion": 10},
        {"id": "T14-mixed", "water": {"kind": "stretch", "factor": 3, "angle": 28}, "bottom": {"kind": "cathedral", "wavelength": 0.40, "amp": 0.005, "angle": 28}, "top": {"wavelength": 0.40, "amp": 0.002, "angle": 28, "phase": 0.7}, "dispersion": 12},
    ],
    "cross": [
        {"id": "X01-cross-d6", "water": {"kind": "band", "gain": 0.3}, "bottom": {"kind": "cross", "wavelength": 0.42, "wavelength2": 0.58, "amp": 0.006, "angle": 18, "angle2": 78}, "top": {"wavelength": 0.42, "amp": 0.006, "angle": 18}, "dispersion": 6},
        {"id": "X02-cross-d9", "water": {"kind": "band", "gain": 0.3}, "bottom": {"kind": "cross", "wavelength": 0.42, "wavelength2": 0.58, "amp": 0.006, "angle": 18, "angle2": 78}, "top": {"wavelength": 0.42, "amp": 0.006, "angle": 18}, "dispersion": 9},
        {"id": "X03-cross-water", "water": {"kind": "band", "gain": 1.2}, "bottom": {"kind": "cross", "wavelength": 0.38, "wavelength2": 0.62, "amp": 0.005, "angle": 24, "angle2": 70}, "top": {"wavelength": 0.38, "amp": 0.004, "angle": 24}, "dispersion": 7},
        {"id": "X04-cross-fine", "water": {"kind": "band", "gain": 0.35}, "bottom": {"kind": "cross", "wavelength": 0.22, "wavelength2": 0.34, "amp": 0.004, "angle": 12, "angle2": 80}, "top": {"wavelength": 0.22, "amp": 0.004, "angle": 12}, "dispersion": 7},
    ],
}


def coherence(tile):
    luma = tile.max(axis=2)
    gy, gx = np.gradient(luma)
    jxx = float((gx * gx).mean())
    jyy = float((gy * gy).mean())
    jxy = float((gx * gy).mean())
    diff = np.hypot(jxx - jyy, 2 * jxy)
    trace = jxx + jyy
    if trace <= 1e-8:
        return 0.0
    return float(diff / trace)


def measure(rgb):
    floor = rgb[:256, :256]
    wall = rgb[:256, 256:512]
    luma = floor.max(axis=2)
    nz = luma[luma > 1e-4]
    if nz.size == 0:
        return {"empty": True}
    p99 = float(np.percentile(nz, 99))
    bright = luma > 0.25 * p99
    mask = luma > np.percentile(luma, 90)
    chroma = float((floor.max(axis=2) - floor.min(axis=2))[mask].mean())
    return {
        "floor_p99": round(p99, 3),
        "floor_bright": round(float(bright.mean()), 3),
        "floor_chroma": round(chroma, 3),
        "wall_coherence": round(coherence(wall), 3),
        "floor_coherence": round(coherence(floor), 3),
        "nonzero": int((rgb.max(axis=2) > 0).sum()),
    }


def save_receivers(rgb, path):
    shown_src = np.concatenate([rgb[:256, :256], rgb[:256, 256:512], rgb[:256, 512:768]], axis=1)
    peak = float(np.percentile(shown_src, 99.5))
    shown = np.clip(shown_src / max(peak, 1e-8), 0, 1)
    preview = np.ones((shown.shape[0], shown.shape[1], 4), dtype=np.float32)
    preview[:, :, :3] = shown
    image = bpy.data.images.new("survey", shown.shape[1], shown.shape[0], alpha=True, float_buffer=True)
    image.colorspace_settings.name = "Non-Color"
    image.pixels.foreach_set(preview.ravel())
    image.filepath_raw = str(path)
    bpy.context.scene.render.image_settings.file_format = "PNG"
    bpy.context.scene.render.image_settings.color_mode = "RGBA"
    image.save_render(str(path), scene=bpy.context.scene)
    bpy.data.images.remove(image)


def place_overhead():
    key = bpy.data.objects["Spot"]
    key.location = (-1.60, 1.65, 5.85)
    aim = Vector((-1.60, 1.25, 0.25)) - Vector(key.location)
    key.rotation_euler = aim.to_track_quat("-Z", "Y").to_euler()
    key.data.energy = 896.0
    key.data.spot_size = 1.40
    key.data.spot_blend = 0.45
    key.data.shadow_soft_size = 0.02


def main():
    route, out, limit = parse_args()
    out.mkdir(parents=True, exist_ok=True)
    place_overhead()
    photon_cache.filt = caustic_trials.kernel(10.0)
    scene = bpy.context.scene
    scene["Optical spot watts"] = 1000.0
    tracer = Tracer()
    base_glass = tracer.glass.copy()
    print("GLASS_PTP", round(float(base_glass.max() - base_glass.min()), 5), flush=True)
    rows = []
    specs = ROUTES[route][:limit] if limit else ROUTES[route]
    for spec in specs:
        scene["Dispersion gain"] = spec["dispersion"]
        water = water_for(spec["water"])
        caustic_trials.write_water(water.astype(np.float32))
        tracer.glass = relief_for(spec["bottom"], base_glass).astype(float)
        glass_top = glass_top_for(spec.get("top"))
        started = time.perf_counter()
        atlas, _kept = caustic_trials.trace(tracer, 240, 448, 0, glass_top=glass_top)
        rgb = atlas[:, :, :3].astype(np.float32)
        stats = measure(rgb)
        stats["id"] = spec["id"]
        stats["seconds"] = round(time.perf_counter() - started, 2)
        stats["dispersion"] = spec["dispersion"]
        folder = out / spec["id"]
        folder.mkdir(parents=True, exist_ok=True)
        save_receivers(rgb, folder / "receivers.png")
        np.save(folder / "rgb.npy", rgb.astype(np.float16))
        (folder / "spec.json").write_text(json.dumps(spec))
        rows.append(stats)
        print("SURVEY", json.dumps(stats), flush=True)
    (out / "stats.json").write_text(json.dumps(rows, indent=2))
    print("SURVEY_DONE", route, len(rows), flush=True)


if __name__ == "__main__":
    main()
