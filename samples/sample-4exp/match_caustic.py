"""Retrace sample 4exp with the locked sample 004 caustic field.

sample 004 still shows the all-lights atlas baked from the X03 slab:
glass bottom peak-to-peak 0.0203 m, water 0.0237 m, a wavy glass top,
and a square exit of half-width 0.972 m. The previous round-room trace
used the amplified slab (glass 0.0407 m, water 0.0403 m), a flat glass
top, and a circular exit of radius 0.98 m. It also spread the floor
across 13.8102 m with only 256 pixels, so the lines blurred.

This trace uses the saved X03 heights and the square exit. The floor
image is 590 pixels across the same 13.8102 m square, which is the same
2.34 cm per pixel as sample 004. Walls stay on the cylinder tile.
Saves sample-4exp.blend only.
"""

import json
import math
import sys
import time
from pathlib import Path

import bpy
import numpy as np

ROOT = Path("/workspace")
sys.path.insert(0, str(ROOT / "samples/sample-003"))
sys.path.insert(0, str(ROOT / "samples/sample-002"))
sys.path.insert(0, str(ROOT / "rendercomp/rendercomp/Lucy_RayTracer_Export/algorithms"))

import photon_cache  # noqa: E402
import caustic_trials  # noqa: E402
import caustic_survey  # noqa: E402
import volume_lights as vl  # noqa: E402

OUT = ROOT / "samples/sample-4exp/renders/caustic"
WAVES = ROOT / "samples/sample-4exp/x03-waves.npz"
COUNT = 768
AXIS = np.array([2.13091626, -2.13091626])
RADIUS = 6.7051
FLOOR_RADIUS = RADIUS + 0.20
FLOOR_SIDE = FLOOR_RADIUS * 2.0
FLOOR_ORIGIN = AXIS - FLOOR_RADIUS
FLOOR_N = 590
HALF = 0.972
WALL_SPAN = (2.0 * math.pi * RADIUS) * 4.0


def cylinder_hit(origin, direction):
    dx = origin[:, 0] - AXIS[0]
    dy = origin[:, 1] - AXIS[1]
    a = direction[:, 0] ** 2 + direction[:, 1] ** 2
    b = 2.0 * (dx * direction[:, 0] + dy * direction[:, 1])
    c = dx ** 2 + dy ** 2 - RADIUS ** 2
    disc = b ** 2 - 4.0 * a * c
    valid = (disc >= 0) & (a > 1e-10)
    sqrt_disc = np.sqrt(np.maximum(disc, 0.0))
    denom = np.where(np.abs(a) < 1e-10, 1.0, 2.0 * a)
    t1 = (-b - sqrt_disc) / denom
    t2 = (-b + sqrt_disc) / denom
    t = np.full(len(origin), np.inf)
    for candidate in (t1, t2):
        point = origin + direction * candidate[:, None]
        good = valid & (candidate > 1e-4) & (point[:, 2] >= 0.0) & (point[:, 2] <= 4.04)
        t = np.where(good & (candidate < t), candidate, t)
    return t


def splat_round(self, atlas, floor, origin, direction, flux):
    P = photon_cache.P
    with np.errstate(divide="ignore", invalid="ignore"):
        t_floor = np.where(direction[:, 2] < -1e-8, -origin[:, 2] / direction[:, 2], np.inf)
    floor_point = origin + direction * t_floor[:, None]
    on_floor = np.hypot(floor_point[:, 0] - AXIS[0], floor_point[:, 1] - AXIS[1]) <= FLOOR_RADIUS + 1e-4
    t_floor = np.where((t_floor > 1e-4) & on_floor, t_floor, np.inf)
    t_wall = cylinder_hit(origin, direction)
    distance = np.minimum(t_floor, t_wall)
    kind = np.where(t_wall < t_floor, 1, 0).astype(np.int32)
    kind = np.where(np.isfinite(distance), kind, -1)
    with np.errstate(divide="ignore"):
        b0 = (self.lo - origin) / direction
        b1 = (self.hi - origin) / direction
    near = np.min([b0, b1], axis=0).max(1)
    far = np.max([b0, b1], axis=0).min(1)
    ids = np.flatnonzero((near < far) & (far > 0) & (near < distance))
    local_origin = origin[ids] @ self.inv[:3, :3].T + self.inv[:3, 3]
    local_direction = direction[ids] @ self.inv[:3, :3].T
    for row, index in enumerate(ids):
        loc, _, _, _ = self.tree.ray_cast(local_origin[row], local_direction[row])
        if loc is None:
            continue
        world = self.mat[:3, :3] @ loc + self.mat[:3, 3]
        gap = float(np.linalg.norm(world - origin[index]))
        if gap < distance[index]:
            kind[index] = 3
            distance[index] = gap
    point = origin + direction * distance[:, None]
    for receiver in (0, 1, 3):
        mask = kind == receiver
        pts = point[mask]
        power = flux[mask]
        if power.size == 0:
            continue
        if receiver == 3:
            density = photon_cache.filt(
                photon_cache.scatter(self.voxel(pts), power, (photon_cache.VZ, photon_cache.VX, photon_cache.VX))
            )
            density = density / np.maximum(self.area, 0.0005) / np.pi
            for iz in range(photon_cache.VZ):
                yy = P + iz // 8 * photon_cache.VX
                xx = iz % 8 * photon_cache.VX
                atlas[yy : yy + photon_cache.VX, xx : xx + photon_cache.VX] += density[iz]
            continue
        if receiver == 0:
            uv = (pts[:, [0, 1]] - FLOOR_ORIGIN) / FLOOR_SIDE
            span = FLOOR_SIDE * FLOOR_SIDE
            size = FLOOR_N
            target = floor
        else:
            along = (np.arctan2(pts[:, 1] - AXIS[1], pts[:, 0] - AXIS[0]) + math.pi) / (2.0 * math.pi)
            height = np.clip(pts[:, 2] / 4.0, 0.0, 1.0)
            uv = np.column_stack([along, height])
            span = WALL_SPAN
            size = P
            target = atlas[:P, P : 2 * P]
        valid = np.all((uv >= 0.0) & (uv <= 1.0), axis=1)
        den = photon_cache.filt(photon_cache.scatter(uv[valid, ::-1] * size - 0.5, power[valid], (size, size)))
        den = den * size ** 2 / (span * np.pi)
        if receiver == 1:
            den = photon_cache.filt(photon_cache.filt(den))
        target += den


def trace_source(self, spec, xy, z, n, h, glass_top, rng, floor):
    start = np.column_stack([xy + vl.CENTER, z])
    src = vl.sample_origins(spec, start, rng)
    d, base = vl.shade(spec, start, src)
    color = np.asarray(spec.get("color", (1.0, 1.0, 1.0)), float)
    tint = color / max(float(color.max()), 1e-8)
    rgb = np.zeros((photon_cache.AH, photon_cache.AW, 3), np.float32)
    landed = 0.0
    green = None
    for band, nw, ng, warm in ((1, 1.333, 1.505, 0.94), (0, 1.331, 1.488, 1.0), (2, 1.338, 1.538, 0.85)):
        v, tr = self.bend(d, n, 1.0, nw)
        surf = np.full(len(start), 4.028)
        q = start
        normal = np.array([[0.0, 0.0, 1.0]])
        for _ in range(3):
            q = start + v * ((surf - z) / np.where(np.abs(v[:, 2]) < 1e-8, -1e-8, v[:, 2]))[:, None]
            surf, normal = self.surface(glass_top, q[:, :2] - vl.CENTER)
        v, f = self.bend(v, normal, nw, ng)
        tr = tr * f
        surf = np.full(len(q), 4.004)
        for _ in range(3):
            hit = q + v * ((surf - q[:, 2]) / np.where(np.abs(v[:, 2]) < 1e-8, -1e-8, v[:, 2]))[:, None]
            surf, gn = self.surface(self.glass, hit[:, :2] - vl.CENTER)
        v, f = self.bend(v, gn, ng, 1.0)
        tr = tr * f
        if band == 1:
            green = v.copy()
        else:
            gain = float(bpy.context.scene.get("Dispersion gain", 1.0))
            v = photon_cache.norm(green + gain * (v - green))
        rim = hit + v * ((4.000 - hit[:, 2]) / np.minimum(v[:, 2], -1e-8))[:, None]
        ok = (tr > 0) & (base > 0) & (v[:, 2] < 0) & (np.max(np.abs(rim[:, :2] - vl.CENTER), axis=1) < HALF)
        flux = (base * tr * warm * tint[band])[ok]
        landed += float(flux.sum())
        splat_round(self, rgb[:, :, band], floor[:, :, band], hit[ok], v[ok], flux)
    return rgb, landed


def wire_floor(image):
    group = bpy.data.node_groups["Photon receiver | round floor"]
    texture = next(node for node in group.nodes if node.type == "TEX_IMAGE")
    texture.image = image
    texture.interpolation = "Linear"
    texture.extension = "CLIP"
    for link in list(texture.inputs["Vector"].links):
        group.links.remove(link)
    geometry = group.nodes.new("ShaderNodeNewGeometry")
    separate = group.nodes.new("ShaderNodeSeparateXYZ")
    group.links.new(geometry.outputs["Position"], separate.inputs["Vector"])

    def axis(component, origin):
        shifted = group.nodes.new("ShaderNodeMath")
        shifted.operation = "SUBTRACT"
        shifted.inputs[1].default_value = float(origin)
        group.links.new(separate.outputs[component], shifted.inputs[0])
        unit = group.nodes.new("ShaderNodeMath")
        unit.operation = "DIVIDE"
        unit.inputs[1].default_value = float(FLOOR_SIDE)
        group.links.new(shifted.outputs["Value"], unit.inputs[0])
        return unit

    combine = group.nodes.new("ShaderNodeCombineXYZ")
    group.links.new(axis("X", FLOOR_ORIGIN[0]).outputs["Value"], combine.inputs["X"])
    group.links.new(axis("Y", FLOOR_ORIGIN[1]).outputs["Value"], combine.inputs["Y"])
    group.links.new(combine.outputs["Vector"], texture.inputs["Vector"])


def pack_floor(floor):
    image = bpy.data.images.get("Optical irradiance | round floor")
    if image is None or tuple(image.size) != (FLOOR_N, FLOOR_N):
        if image is not None:
            bpy.data.images.remove(image)
        image = bpy.data.images.new(
            "Optical irradiance | round floor",
            FLOOR_N,
            FLOOR_N,
            alpha=False,
            float_buffer=True,
        )
    image.colorspace_settings.name = "Non-Color"
    packed = np.ones((FLOOR_N, FLOOR_N, 4), dtype=np.float32)
    packed[:, :, :3] = floor
    image.pixels.foreach_set(np.ascontiguousarray(packed, dtype=np.float32).ravel())
    image.pack()
    wire_floor(image)
    return image


def main():
    if not bpy.data.filepath.endswith("sample-4exp.blend"):
        raise RuntimeError(bpy.data.filepath)
    waves = np.load(WAVES)
    glass = waves["glass"].astype(np.float64)
    water = waves["water"].astype(np.float64)
    if glass.shape != (113, 113) or water.shape != (113, 113):
        raise RuntimeError("unexpected wave grid")
    pedestal = bpy.data.objects.get("Lucy pedestal")
    if pedestal is not None:
        pedestal.name = "Pedestal disc"
    scene = bpy.context.scene
    scene["Dispersion gain"] = 7.0
    photon_cache.filt = caustic_trials.kernel(10.0)
    tracer = photon_cache.Tracer()
    tracer.glass = glass
    glass_top = caustic_survey.glass_top_for({"wavelength": 0.38, "amp": 0.004, "angle": 24})
    print(
        "X03",
        "glass", round(float(glass.min()), 4), round(float(glass.max()), 4),
        "water", round(float(water.min()), 4), round(float(water.max()), 4),
        "top", round(float(glass_top.min()), 4), round(float(glass_top.max()), 4),
        "lucy", tracer.lucy.name,
        flush=True,
    )
    xy = vl.aperture(COUNT)
    z, n = tracer.surface(water, xy)
    lights = vl.read_g_lights()
    chosen = vl.schemes(COUNT, lights)
    total = np.zeros((photon_cache.AH, photon_cache.AW, 3), np.float32)
    floor = np.zeros((FLOOR_N, FLOOR_N, 3), np.float32)
    report = []
    for name in ("three-suns", "sun-sky", "lantern", "g-volume"):
        print("SCHEME", name, flush=True)
        started = time.perf_counter()
        rgb = np.zeros_like(total)
        part_floor = np.zeros_like(floor)
        parts = []
        for index, spec in enumerate(chosen[name]):
            rng = np.random.default_rng(514 + 17 * (index + 1) + int(spec["watts"] * 10))
            part, landed = trace_source(tracer, spec, xy, z, n, water, glass_top, rng, part_floor)
            rgb += part
            parts.append({"name": spec["name"], "watts": spec["watts"], "landed": round(landed, 4)})
            print("SOURCE", spec["name"], "landed", round(landed, 4), flush=True)
        total += rgb
        floor += part_floor
        report.append({
            "id": name,
            "seconds": round(time.perf_counter() - started, 2),
            "wall_mean": round(float(rgb[:256, 256:512].mean()), 6),
            "floor_mean": round(float(part_floor.mean()), 6),
            "sources": parts,
        })
        print("SCHEME_DONE", name, report[-1], flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    np.save(OUT / "floor-matched.npy", floor.astype(np.float16))
    np.save(OUT / "rgb-matched.npy", total.astype(np.float16))
    stats = {
        "count": COUNT,
        "floor_n": FLOOR_N,
        "floor_side": FLOOR_SIDE,
        "half": HALF,
        "floor_mean": round(float(floor.mean()), 6),
        "floor_max": round(float(floor.max()), 4),
        "wall_mean": round(float(total[:256, 256:512].mean()), 6),
        "schemes": report,
    }
    (OUT / "matched-stats.json").write_text(json.dumps(stats, indent=2))
    vl.pack_atlas(total.astype(np.float32))
    pack_floor(floor.astype(np.float32))
    weight = bpy.data.materials["ARCH | Round floor"].node_tree.nodes["Cached light weight"]
    print("WEIGHT", weight.inputs[0].default_value, flush=True)
    scene["caustic_scheme"] = "all-lights"
    scene["caustic_sources"] = "three-suns,sun-sky,lantern,g-volume"
    scene["caustic_floor"] = "x03-square-590"
    if pedestal is not None:
        pedestal.name = "Lucy pedestal"
    bpy.ops.wm.save_mainfile()
    print("MATCH_SAVED", stats["floor_mean"], stats["wall_mean"], flush=True)


if __name__ == "__main__":
    main()
