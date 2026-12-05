"""Light field leaving the opening, then Blender shades the room.

The rays use the same water and glass refraction as the X03 point caustic.
Nothing is read back out of the irradiance atlas. sample 002 is not saved.

  blender --background samples/sample-002/sample-002.blend \
      --python samples/sample-003/aperture_field.py -- 32 384 8
"""

import json
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

ROOT = Path("/workspace")
OUT = ROOT / "samples/sample-003/renders/aperture-field"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / "samples/sample-003"))
sys.path.insert(0, str(ROOT / "samples/sample-002"))
sys.path.insert(0, str(ROOT / "rendercomp/rendercomp/Lucy_RayTracer_Export/algorithms"))

import volume_lights as vl  # noqa: E402
import caustic_survey  # noqa: E402
import photon_cache  # noqa: E402

CENTER = vl.CENTER
APERTURE_MIN = CENTER - 1.0
SPAN = 2.0
BANDS = (
    (1, 1.333, 1.505, 0.94, "G"),
    (0, 1.331, 1.488, 1.0, "R"),
    (2, 1.338, 1.538, 0.85, "B"),
)
BAND_COLOR = {
    "R": (1.0, 0.0, 0.0),
    "G": (0.0, 1.0, 0.0),
    "B": (0.0, 0.0, 1.0),
}


def argv():
    if "--" not in sys.argv:
        return ["32", "384", "8"]
    return sys.argv[sys.argv.index("--") + 1 :]


def collect_exit(tracer, spec, xy, z, normal, glass_top, rng):
    """Exit position, direction and power at the opening plane. No receiver splat."""
    start = np.column_stack([xy + CENTER, z])
    src = vl.sample_origins(spec, start, rng)
    direction, base = vl.shade(spec, start, src)
    color = np.asarray(spec.get("color", (1.0, 1.0, 1.0)), float)
    tint = color / max(float(color.max()), 1e-8)
    records = {}
    green = None
    for band, nw, ng, warm, name in BANDS:
        vector, transmit = tracer.bend(direction, normal, 1.0, nw)
        if glass_top is None:
            point = start + vector * ((4.028 - z) / vector[:, 2])[:, None]
            top_normal = np.array([[0.0, 0.0, 1.0]])
        else:
            surf = np.full(len(start), 4.028)
            point = start
            top_normal = np.array([[0.0, 0.0, 1.0]])
            for _ in range(3):
                point = start + vector * ((surf - z) / np.where(np.abs(vector[:, 2]) < 1e-8, -1e-8, vector[:, 2]))[:, None]
                surf, top_normal = tracer.surface(glass_top, point[:, :2] - CENTER)
        vector, passed = tracer.bend(vector, top_normal, nw, ng)
        transmit = transmit * passed
        surf = np.full(len(point), 4.004)
        for _ in range(3):
            hit = point + vector * ((surf - point[:, 2]) / np.where(np.abs(vector[:, 2]) < 1e-8, -1e-8, vector[:, 2]))[:, None]
            surf, glass_normal = tracer.surface(tracer.glass, hit[:, :2] - CENTER)
        vector, passed = tracer.bend(vector, glass_normal, ng, 1.0)
        transmit = transmit * passed
        if band == 1:
            green = vector.copy()
        else:
            vector = photon_cache.norm(green + float(bpy.context.scene.get("Dispersion gain", 1.0)) * (vector - green))
        rim = hit + vector * ((4.000 - hit[:, 2]) / np.minimum(vector[:, 2], -1e-8))[:, None]
        ok = (transmit > 0) & (base > 0) & (vector[:, 2] < 0) & (np.max(np.abs(rim[:, :2] - CENTER), axis=1) < 0.972)
        flux = (base * transmit * warm * tint[band])[ok]
        records[name] = {"hit": hit[ok], "rim": rim[ok], "v": vector[ok], "flux": flux}
        print("EXIT", name, "rays", int(ok.sum()), "watts", round(float(flux.sum()), 3), flush=True)
    return records


def cell_index(xy, grid):
    cell = np.floor((xy - APERTURE_MIN) / SPAN * grid).astype(np.int32)
    return np.clip(cell, 0, grid - 1)


def reduce_band(record, grid):
    cell = cell_index(record["rim"][:, :2], grid)
    index = cell[:, 1] * grid + cell[:, 0]
    size = grid * grid
    flux = record["flux"]
    power = np.bincount(index, weights=flux, minlength=size).astype(np.float64)
    moment = np.zeros((size, 3), np.float64)
    position = np.zeros((size, 2), np.float64)
    for axis in range(3):
        moment[:, axis] = np.bincount(index, weights=flux * record["v"][:, axis], minlength=size)
    for axis in range(2):
        position[:, axis] = np.bincount(index, weights=flux * record["rim"][:, axis], minlength=size)
    alive = power > 1e-8
    mean = np.zeros_like(moment)
    mean[alive] = moment[alive] / power[alive, None]
    length = np.linalg.norm(mean, axis=1, keepdims=True)
    mean = mean / np.maximum(length, 1e-12)
    where = np.zeros((size, 2), np.float64)
    where[alive] = position[alive] / power[alive, None]
    gathered = mean[index]
    cosine = np.clip(np.sum(record["v"] * gathered, axis=1), -1.0, 1.0)
    angle = np.arccos(cosine)
    second = np.bincount(index, weights=flux * angle * angle, minlength=size)
    spread = np.zeros(size, np.float64)
    spread[alive] = np.sqrt(second[alive] / power[alive])
    return {"power": power, "direction": mean, "where": where, "spread": spread, "alive": alive}


def splat_field(tracer, reduced, grid):
    rgb = np.zeros((photon_cache.AH, photon_cache.AW, 3), np.float32)
    order = {"R": 0, "G": 1, "B": 2}
    for name, band in reduced.items():
        alive = np.flatnonzero(band["alive"])
        if alive.size == 0:
            continue
        direction = band["direction"][alive]
        origin = np.column_stack([band["where"][alive], np.full(alive.size, 4.0)])
        origin = origin + direction * 0.05
        vl.splat_receivers(tracer, rgb[:, :, order[name]], origin, direction, band["power"][alive].astype(np.float64))
    return rgb


def splat_raw(tracer, records):
    rgb = np.zeros((photon_cache.AH, photon_cache.AW, 3), np.float32)
    order = {"R": 0, "G": 1, "B": 2}
    for name, record in records.items():
        vl.splat_receivers(tracer, rgb[:, :, order[name]], record["hit"], record["v"], record["flux"])
    return rgb


def save_png(rgb, path):
    arr = np.asarray(rgb, np.float32)
    if arr.ndim == 2:
        arr = np.repeat(arr[:, :, None], 3, axis=2)
    image = np.ones((arr.shape[0], arr.shape[1], 4), np.float32)
    image[:, :, :3] = np.clip(arr, 0.0, 1.0)
    block = bpy.data.images.new("field", arr.shape[1], arr.shape[0], alpha=True, float_buffer=True)
    block.colorspace_settings.name = "Non-Color"
    block.pixels.foreach_set(np.ascontiguousarray(image).ravel())
    block.filepath_raw = str(path)
    bpy.context.scene.render.image_settings.file_format = "PNG"
    bpy.context.scene.render.image_settings.color_mode = "RGBA"
    block.save_render(str(path), scene=bpy.context.scene)
    bpy.data.images.remove(block)


def opening_picture(reduced, grid):
    power = np.stack([reduced[name]["power"].reshape(grid, grid) for name in ("R", "G", "B")], axis=2)
    peak = float(np.percentile(power[power > 0], 99.5)) if np.any(power > 0) else 1.0
    shown = np.clip(power / max(peak, 1e-8), 0.0, 1.0)
    green = reduced["G"]["direction"].reshape(grid, grid, 3)
    alive = reduced["G"]["alive"].reshape(grid, grid)
    tilt = np.clip(np.stack([0.5 + green[:, :, 0] * 4.0, 0.5 + green[:, :, 1] * 4.0, 0.2 - green[:, :, 2]], axis=2), 0.0, 1.0)
    tilt[~alive] = 0.0
    red = reduced["R"]["direction"].reshape(grid, grid, 3)
    blue = reduced["B"]["direction"].reshape(grid, grid, 3)
    split = np.degrees(np.arccos(np.clip(np.sum(red * blue, axis=2), -1.0, 1.0)))
    split = np.where(alive, split, 0.0)
    split_shown = np.clip(split / 2.0, 0.0, 1.0)
    split_rgb = np.repeat(split_shown[:, :, None], 3, axis=2)
    return np.concatenate([shown, tilt, split_rgb], axis=1), split


def floor_corr(reference, approx):
    left = reference[:256, :256].mean(axis=2).ravel()
    right = approx[:256, :256].mean(axis=2).ravel()
    if float(left.std()) < 1e-8 or float(right.std()) < 1e-8:
        return 0.0
    return float(np.corrcoef(left, right)[0, 1])


def silence_atlas():
    changed = []
    for material in bpy.data.materials:
        if not material.use_nodes:
            continue
        gain = material.node_tree.nodes.get("Cached light weight")
        if gain is None:
            continue
        previous = float(gain.inputs[0].default_value)
        gain.inputs[0].default_value = 0.0
        changed.append((material.name, previous))
    print("ATLAS_OFF", changed, flush=True)
    if len(changed) != 4:
        raise RuntimeError("expected 4 caustic materials")
    return changed


def build_spots(reduced, grid, merged):
    old = bpy.data.collections.get("Aperture exit field")
    if old is not None:
        for obj in list(old.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.collections.remove(old)
    collection = bpy.data.collections.new("Aperture exit field")
    bpy.context.scene.collection.children.link(collection)
    made = 0
    watts = 0.0
    if merged:
        total = reduced["R"]["power"] + reduced["G"]["power"] + reduced["B"]["power"]
        moment = (
            reduced["R"]["direction"] * reduced["R"]["power"][:, None]
            + reduced["G"]["direction"] * reduced["G"]["power"][:, None]
            + reduced["B"]["direction"] * reduced["B"]["power"][:, None]
        )
        where = (
            reduced["R"]["where"] * reduced["R"]["power"][:, None]
            + reduced["G"]["where"] * reduced["G"]["power"][:, None]
            + reduced["B"]["where"] * reduced["B"]["power"][:, None]
        )
        spread = np.maximum(reduced["R"]["spread"], np.maximum(reduced["G"]["spread"], reduced["B"]["spread"]))
        alive = np.flatnonzero(total > 1e-4)
        for index in alive:
            power = float(total[index])
            color = np.array([reduced[name]["power"][index] for name in ("R", "G", "B")], float)
            peak = float(color.max())
            direction = moment[index] / power
            direction = direction / max(float(np.linalg.norm(direction)), 1e-12)
            if direction[2] >= -0.05:
                continue
            light = bpy.data.lights.new("Exit cell {0}".format(index), "SPOT")
            light.energy = peak
            light.color = tuple(color / peak)
            light.spot_size = float(np.clip(max(4.0 * float(spread[index]), 0.04), 0.04, 0.35))
            light.spot_blend = 0.4
            light.shadow_soft_size = 0.5 * SPAN / grid
            obj = bpy.data.objects.new(light.name, light)
            place = where[index] / power
            obj.location = Vector((place[0], place[1], 4.0)) + Vector(direction) * 0.05
            obj.rotation_mode = "QUATERNION"
            obj.rotation_quaternion = Vector((0.0, 0.0, -1.0)).rotation_difference(Vector(direction))
            collection.objects.link(obj)
            made += 1
            watts += power
    else:
        for name, band in reduced.items():
            alive = np.flatnonzero(band["alive"] & (band["power"] > 1e-4))
            for index in alive:
                direction = band["direction"][index]
                if direction[2] >= -0.05:
                    continue
                power = float(band["power"][index])
                spread = float(band["spread"][index])
                light = bpy.data.lights.new("Exit {0} {1}".format(name, index), "SPOT")
                light.energy = power
                light.color = BAND_COLOR[name]
                light.spot_size = float(np.clip(max(4.0 * spread, 0.03), 0.03, 0.22))
                light.spot_blend = 0.35
                light.shadow_soft_size = 0.5 * SPAN / grid
                obj = bpy.data.objects.new(light.name, light)
                obj.location = Vector((band["where"][index, 0], band["where"][index, 1], 4.0)) + Vector(direction) * 0.05
                obj.rotation_mode = "QUATERNION"
                obj.rotation_quaternion = Vector((0.0, 0.0, -1.0)).rotation_difference(Vector(direction))
                collection.objects.link(obj)
                made += 1
                watts += power
    print("SPOTS", made, "watts", round(watts, 3), "merged", merged, flush=True)
    return made, watts


def render_room(samples, spots_only):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(samples)
    scene.cycles.use_denoising = False
    scene.cycles.use_light_tree = True
    scene.cycles.light_sampling_threshold = 0.0
    scene.cycles.caustics_refractive = False
    scene.cycles.caustics_reflective = False
    scene.render.resolution_x = 960
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.frame_set(240)
    if spots_only:
        for name in ("Spot", "Spot arm", "Skylight form", "Form fill"):
            bpy.data.objects[name].hide_render = True
        scene.render.filepath = str(OUT / ("room-merged.png" if "merged" in argv() else "room-spots-only.png"))
    else:
        scene.render.filepath = str(OUT / "room.png")
    print("RENDER_START", samples, "spots_only", spots_only, flush=True)
    started = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    print("RENDER_DONE", round(time.perf_counter() - started, 2), flush=True)


def render_packed(rgb, samples, filename):
    vl.pack_atlas(rgb.astype(np.float32))
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = int(samples)
    scene.cycles.use_denoising = False
    scene.cycles.caustics_refractive = False
    scene.cycles.caustics_reflective = False
    scene.render.resolution_x = 960
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.frame_set(240)
    scene.render.filepath = str(OUT / filename)
    print("RENDER_START", filename, samples, "floor_mean", round(float(rgb[:256, :256].mean()), 6), flush=True)
    started_render = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    seconds = round(time.perf_counter() - started_render, 2)
    blend = Path(bpy.data.filepath)
    print("RENDER_PACKED", filename, seconds, blend.stat().st_size, blend.stat().st_mtime, flush=True)
    return seconds


def main():
    if not bpy.data.filepath.endswith("sample-002.blend"):
        raise RuntimeError("open sample-002.blend and do not save it")
    if "room-stack" in argv():
        samples = int(next(token for token in argv() if token.isdigit()))
        rgb = np.load(ROOT / "samples/sample-003/renders/volume/all-stack/rgb.npy").astype(np.float32)
        seconds = render_packed(rgb, samples, "room-all-lights.png")
        (OUT / "room-all-lights.json").write_text(json.dumps({
            "samples": samples,
            "seconds": seconds,
            "floor_mean": round(float(rgb[:256, :256].mean()), 6),
            "sources": ["three-suns", "sun-sky", "lantern", "g-volume"],
        }, indent=2))
        return
    grid = int(argv()[0])
    count = int(argv()[1])
    samples = int(argv()[2])
    spots_only = "spots-only" in argv()
    merged = "merged" in argv()
    started = time.perf_counter()
    tracer, water, glass_top = vl.prepare_x03()
    xy = vl.aperture(count)
    height, normal = tracer.surface(water, xy)
    center, axis = vl.overhead_axis()
    spec = vl.lamp(
        "overhead point",
        "point",
        center,
        axis,
        1000.0,
        (1.0, 0.96, 0.88),
        count,
        spot_size=1.40,
        spot_blend=0.45,
    )
    rng = np.random.default_rng(514 + 17 + int(spec["watts"] * 10))
    records = collect_exit(tracer, spec, xy, height, normal, glass_top, rng)
    print("TRACE_SECONDS", round(time.perf_counter() - started, 2), flush=True)
    reduced = {name: reduce_band(records[name], grid) for name in ("R", "G", "B")}
    picture, split = opening_picture(reduced, grid)
    save_png(picture, OUT / "opening.png")
    alive = reduced["G"]["alive"]
    split_alive = split.reshape(-1)[alive]
    stats = {
        "grid": grid,
        "count": count,
        "samples": samples,
        "dispersion_gain": float(bpy.context.scene.get("Dispersion gain", 1.0)),
        "source": [round(float(v), 3) for v in center],
        "watts": {name: round(float(reduced[name]["power"].sum()), 3) for name in ("R", "G", "B")},
        "cells": {name: int(reduced[name]["alive"].sum()) for name in ("R", "G", "B")},
        "spread_deg_median": {name: round(float(np.degrees(np.median(reduced[name]["spread"][reduced[name]["alive"]]))), 3) for name in ("R", "G", "B")},
        "spread_deg_p90": {name: round(float(np.degrees(np.percentile(reduced[name]["spread"][reduced[name]["alive"]], 90))), 3) for name in ("R", "G", "B")},
        "split_deg_median": round(float(np.median(split_alive)), 3),
        "split_deg_p90": round(float(np.percentile(split_alive, 90)), 3),
    }
    print("FIELD", json.dumps(stats), flush=True)
    reference = splat_raw(tracer, records)
    approx = splat_field(tracer, reduced, grid)
    caustic_survey.save_receivers(reference, OUT / "receivers-raw.png")
    caustic_survey.save_receivers(approx, OUT / "receivers-binned.png")
    stats["raw_floor_mean"] = round(float(reference[:256, :256].mean()), 6)
    stats["binned_floor_mean"] = round(float(approx[:256, :256].mean()), 6)
    stats["floor_corr"] = round(floor_corr(reference, approx), 3)
    raw_measure = caustic_survey.measure(reference)
    bin_measure = caustic_survey.measure(approx)
    stats["raw_floor_coherence"] = raw_measure["floor_coherence"]
    stats["binned_floor_coherence"] = bin_measure["floor_coherence"]
    stats["raw_wall_coherence"] = raw_measure["wall_coherence"]
    stats["binned_wall_coherence"] = bin_measure["wall_coherence"]
    stats["raw_floor_chroma"] = raw_measure["floor_chroma"]
    stats["binned_floor_chroma"] = bin_measure["floor_chroma"]
    print("COMPARE", json.dumps({k: stats[k] for k in stats if "floor" in k or "wall" in k or k == "floor_corr"}), flush=True)
    if "room-field" in argv():
        vl.pack_atlas(reference)
        scene = bpy.context.scene
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = int(samples)
        scene.cycles.use_denoising = False
        scene.cycles.caustics_refractive = False
        scene.cycles.caustics_reflective = False
        scene.render.resolution_x = 960
        scene.render.resolution_y = 720
        scene.render.resolution_percentage = 100
        scene.frame_set(240)
        scene.render.filepath = str(OUT / "room-field.png")
        print("RENDER_START room-field", samples, flush=True)
        started_render = time.perf_counter()
        bpy.ops.render.render(write_still=True)
        stats["room_field_seconds"] = round(time.perf_counter() - started_render, 2)
        blend = Path(bpy.data.filepath)
        stats["blend_bytes"] = blend.stat().st_size
        stats["blend_mtime"] = blend.stat().st_mtime
        (OUT / "stats.json").write_text(json.dumps(stats, indent=2))
        print("ROOM_FIELD_DONE", stats["room_field_seconds"], flush=True)
        return
    if "field-only" in argv():
        stats["blend_bytes"] = Path(bpy.data.filepath).stat().st_size
        stats["blend_mtime"] = Path(bpy.data.filepath).stat().st_mtime
        (OUT / "stats.json").write_text(json.dumps(stats, indent=2))
        print("FIELD_ONLY", json.dumps(stats), flush=True)
        return
    silence_atlas()
    made, watts = build_spots(reduced, grid, merged)
    stats["spots"] = made
    stats["spot_watts"] = round(watts, 3)
    stats["spots_only"] = spots_only
    render_room(samples, spots_only)
    blend = Path(bpy.data.filepath)
    stats["blend_bytes"] = blend.stat().st_size
    stats["blend_mtime"] = blend.stat().st_mtime
    (OUT / "stats.json").write_text(json.dumps(stats, indent=2))
    print("FIELD_DONE", json.dumps(stats), flush=True)


if __name__ == "__main__":
    main()
