"""Retrace the four finite-light groups onto the closer round room.

The lights are the same composite as sample 003: three-suns, sun-sky,
lantern, and the lifted G group. Rays leave the circular opening of
radius 0.98 m. The floor is the disk. The wall is the 220 degree arc.
Lucy keeps the voxel receiver. Packs the atlas into sample-4exp and
saves that file only.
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
import volume_lights as vl  # noqa: E402

OUT = ROOT / "samples/sample-4exp/renders/caustic"
COUNT = 768
AXIS = np.array([-1.425, 1.425])
RADIUS = 6.7051 / 4.0
FLOOR_RADIUS = RADIUS + 0.20
FAR = 2.3882197819958386
HALF = math.radians(110.0)
APERTURE = 0.98
WALL_SPAN = (2.0 * HALF * RADIUS) * 4.0


def wrap(angle):
    return np.arctan2(np.sin(angle), np.cos(angle))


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
        delta = wrap(np.arctan2(point[:, 1] - AXIS[1], point[:, 0] - AXIS[0]) - FAR)
        good = valid & (candidate > 1e-4) & (point[:, 2] >= 0.0) & (point[:, 2] <= 4.04) & (np.abs(delta) <= HALF + 1e-4)
        t = np.where(good & (candidate < t), candidate, t)
    return t


def splat_round(self, atlas, origin, direction, flux):
    """Nearest of the round floor, the arc wall, and Lucy."""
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
            uv = (pts[:, [0, 1]] + 3.0) / 6.0
            span = 36.0
        else:
            delta = wrap(np.arctan2(pts[:, 1] - AXIS[1], pts[:, 0] - AXIS[0]) - FAR)
            along = (delta / HALF + 1.0) * 0.5
            height = np.clip(pts[:, 2] / 4.0, 0.0, 1.0)
            uv = np.column_stack([along, height])
            span = WALL_SPAN
        valid = np.all((uv >= 0.0) & (uv <= 1.0), axis=1)
        den = photon_cache.filt(photon_cache.scatter(uv[valid, ::-1] * P - 0.5, power[valid], (P, P)))
        den = den * P**2 / (span * np.pi)
        if receiver == 1:
            den = photon_cache.filt(photon_cache.filt(den))
        atlas[:P, receiver * P : (receiver + 1) * P] += den


def trace_source(self, spec, xy, z, n, h, rng):
    start = np.column_stack([xy + vl.CENTER, z])
    src = vl.sample_origins(spec, start, rng)
    d, base = vl.shade(spec, start, src)
    inside = np.hypot(xy[:, 0], xy[:, 1]) < APERTURE
    base = np.where(inside, base, 0.0)
    color = np.asarray(spec.get("color", (1.0, 1.0, 1.0)), float)
    tint = color / max(float(color.max()), 1e-8)
    rgb = np.zeros((photon_cache.AH, photon_cache.AW, 3), np.float32)
    landed = 0.0
    green = None
    for band, nw, ng, warm in ((1, 1.333, 1.505, 0.94), (0, 1.331, 1.488, 1.0), (2, 1.338, 1.538, 0.85)):
        v, tr = self.bend(d, n, 1.0, nw)
        q = start + v * ((4.028 - z) / np.where(np.abs(v[:, 2]) < 1e-8, -1e-8, v[:, 2]))[:, None]
        normal = np.array([[0.0, 0.0, 1.0]])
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
        ok = (tr > 0) & (base > 0) & (v[:, 2] < 0) & (np.hypot(rim[:, 0] - vl.CENTER[0], rim[:, 1] - vl.CENTER[1]) < APERTURE)
        flux = (base * tr * warm * tint[band])[ok]
        landed += float(flux.sum())
        splat_round(self, rgb[:, :, band], hit[ok], v[ok], flux)
    return rgb, landed


def main():
    if not bpy.data.filepath.endswith("sample-4exp.blend"):
        raise RuntimeError(bpy.data.filepath)
    pedestal = bpy.data.objects.get("Lucy pedestal")
    if pedestal is not None:
        pedestal.name = "Pedestal disc"
    scene = bpy.context.scene
    scene["Dispersion gain"] = 7.0
    photon_cache.filt = caustic_trials.kernel(10.0)
    tracer = photon_cache.Tracer()
    print("LUCY", tracer.lucy.name, "glass", round(float(tracer.glass.min()), 4), round(float(tracer.glass.max()), 4), flush=True)
    dg = bpy.context.evaluated_depsgraph_get()
    water = photon_cache.coords(scene.objects["Water"].evaluated_get(dg).data)[-113**2 :, 2].reshape(113, 113)
    h = water.astype(float)
    print("WATER", round(float(h.min()), 4), round(float(h.max()), 4), flush=True)
    xy = vl.aperture(COUNT)
    z, n = tracer.surface(h, xy)
    lights = vl.read_g_lights()
    chosen = vl.schemes(COUNT, lights)
    total = np.zeros((photon_cache.AH, photon_cache.AW, 3), np.float32)
    report = []
    for name in ("three-suns", "sun-sky", "lantern", "g-volume"):
        print("SCHEME", name, flush=True)
        started = time.perf_counter()
        rgb = np.zeros_like(total)
        parts = []
        for index, spec in enumerate(chosen[name]):
            rng = np.random.default_rng(514 + 17 * (index + 1) + int(spec["watts"] * 10))
            part, landed = trace_source(tracer, spec, xy, z, n, h, rng)
            rgb += part
            parts.append({"name": spec["name"], "watts": spec["watts"], "landed": round(landed, 4)})
            print("SOURCE", spec["name"], "landed", round(landed, 4), flush=True)
        total += rgb
        report.append({
            "id": name,
            "seconds": round(time.perf_counter() - started, 2),
            "floor_mean": round(float(rgb[:256, :256].mean()), 6),
            "wall_mean": round(float(rgb[:256, 256:512].mean()), 6),
            "sources": parts,
        })
        print("SCHEME_DONE", name, report[-1]["seconds"], "floor", report[-1]["floor_mean"], "wall", report[-1]["wall_mean"], flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    np.save(OUT / "rgb.npy", total.astype(np.float16))
    vl.save_rgb(total, OUT / "receivers.png")
    stats = {
        "count": COUNT,
        "radius": RADIUS,
        "axis": list(AXIS),
        "floor_mean": round(float(total[:256, :256].mean()), 6),
        "wall_mean": round(float(total[:256, 256:512].mean()), 6),
        "schemes": report,
    }
    (OUT / "stats.json").write_text(json.dumps(stats, indent=2))
    vl.pack_atlas(total.astype(np.float32))
    scene["caustic_scheme"] = "all-lights-round"
    scene["caustic_sources"] = "three-suns,sun-sky,lantern,g-volume"
    if pedestal is not None:
        pedestal.name = "Lucy pedestal"
    bpy.ops.wm.save_mainfile()
    print("CAUSTIC_SAVED", stats["floor_mean"], stats["wall_mean"], flush=True)


if __name__ == "__main__":
    main()
