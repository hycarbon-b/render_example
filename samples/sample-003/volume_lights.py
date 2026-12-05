"""Caustic atlas from several lights that have a size. Does not save the blend.

The finished sample 002 atlas is one point at (-1.60, 1.65, 5.85). This script
keeps that glass (X03) and adds lights with a radius or a rectangle.

  blender --background samples/sample-002/sample-002.blend \
      --python samples/sample-003/volume_lights.py -- survey

  blender --background samples/sample-002/sample-002.blend \
      --python samples/sample-003/volume_lights.py -- render 16 p0-point v08-sphere

G lights stay where align_pose.py put them during the room render. The trace
reads them, and a separate scheme lifts copies above the glass. sample 002
is never written.
"""

import json
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

ROOT = Path("/workspace")
OUT = ROOT / "samples/sample-003/renders/volume"
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT / "samples/sample-002"))
sys.path.insert(0, str(ROOT / "rendercomp/rendercomp/Lucy_RayTracer_Export/algorithms"))

import photon_cache  # noqa: E402
from photon_cache import Tracer  # noqa: E402
import caustic_trials  # noqa: E402
import caustic_survey  # noqa: E402

CENTER = np.array([-1.6, 1.6])
AIM = np.array([-1.60, 1.25, 0.25])
OPENING = np.array([-1.60, 1.60, 4.02])


def argv():
    if "--" not in sys.argv:
        return ["survey"]
    return sys.argv[sys.argv.index("--") + 1 :]


def unit(v):
    v = np.asarray(v, float)
    return v / max(float(np.linalg.norm(v)), 1e-12)


def aperture(count, seed=514):
    rng = np.random.default_rng(seed)
    y, x = np.indices((count, count))
    xy = np.stack([x, y], axis=-1).reshape(-1, 2)
    return (xy + 0.5 + (rng.random(xy.shape) - 0.5)) * 2 / count - 1


def sample_origins(spec, start, rng):
    center = np.asarray(spec["center"], float)
    n = len(start)
    kind = spec["kind"]
    if kind == "point":
        return np.repeat(center[None, :], n, axis=0)
    if kind == "sphere":
        radius = float(spec["radius"])
        if radius <= 1e-6:
            return np.repeat(center[None, :], n, axis=0)
        to = start - center
        dist = np.linalg.norm(to, axis=1, keepdims=True)
        direction = to / np.maximum(dist, 1e-8)
        tmp = np.tile(np.array([1.0, 0.0, 0.0]), (n, 1))
        tmp[np.abs(direction[:, 0]) > 0.9] = np.array([0.0, 1.0, 0.0])
        tangent = np.cross(direction, tmp)
        tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
        bitangent = np.cross(direction, tangent)
        rad = np.minimum(radius, dist[:, 0] * 0.95)
        rho = rad * np.sqrt(rng.random(n))
        ang = 2 * np.pi * rng.random(n)
        return (
            center
            + (rho * np.cos(ang))[:, None] * tangent
            + (rho * np.sin(ang))[:, None] * bitangent
        )
    sx, sy = spec["size"]
    a = (rng.random(n) - 0.5) * sx
    b = (rng.random(n) - 0.5) * sy
    return center + a[:, None] * spec["ux"] + b[:, None] * spec["uy"]


def shade(spec, start, src):
    """Power per aperture cell before refraction. Zero when the lamp faces away."""
    d = photon_cache.norm(start - src)
    dist2 = np.sum((start - src) ** 2, axis=1)
    cos_r = np.clip(-d[:, 2], 0.0, 1.0)
    axis = np.asarray(spec["axis"], float)
    align = d @ axis
    if spec.get("spot_size"):
        angle = np.arccos(np.clip(align, -1.0, 1.0))
        half = float(spec["spot_size"]) * 0.5
        blend = float(spec.get("spot_blend", 0.15))
        taper = np.clip((half - angle) / (half * blend + 1e-8), 0.0, 1.0)
        taper = taper * taper * (3.0 - 2.0 * taper)
    else:
        taper = np.clip(align, 0.0, 1.0)
    above = src[:, 2] > start[:, 2] + 0.02
    count = int(spec["count"])
    base = (
        float(spec["watts"])
        * taper
        * cos_r
        * 4.0
        / count**2
        / (4.0 * np.pi * np.maximum(dist2, 1e-4))
    )
    base = np.where(above, base, 0.0)
    return d, base


def splat_receivers(self, atlas, r, v, flux):
    P = photon_cache.P
    with np.errstate(divide="ignore", invalid="ignore"):
        ts = np.stack([-r[:, 2] / v[:, 2], (-3 - r[:, 0]) / v[:, 0], (3 - r[:, 1]) / v[:, 1]], axis=1)
    ts[ts <= 0] = np.inf
    kind = ts.argmin(1)
    dist = ts.min(1)
    pos = r + v * dist[:, None]
    with np.errstate(divide="ignore"):
        b0 = (self.lo - r) / v
        b1 = (self.hi - r) / v
    near = np.min([b0, b1], axis=0).max(1)
    far = np.max([b0, b1], axis=0).min(1)
    ids = np.flatnonzero((near < far) & (far > 0) & (near < dist))
    ori = r[ids] @ self.inv[:3, :3].T + self.inv[:3, 3]
    dire = v[ids] @ self.inv[:3, :3].T
    for j, ind in enumerate(ids):
        loc, _, _, _ = self.tree.ray_cast(ori[j], dire[j])
        if loc is not None:
            wp = self.mat[:3, :3] @ loc + self.mat[:3, 3]
            if np.linalg.norm(wp - r[ind]) < dist[ind]:
                kind[ind] = 3
                pos[ind] = wp
    for k in range(4):
        mask = kind == k
        pts = pos[mask]
        power = flux[mask]
        if power.size == 0:
            continue
        if k == 3:
            density = photon_cache.filt(
                photon_cache.scatter(self.voxel(pts), power, (photon_cache.VZ, photon_cache.VX, photon_cache.VX))
            )
            density = density / np.maximum(self.area, 0.0005) / np.pi
            for iz in range(photon_cache.VZ):
                yy = P + iz // 8 * photon_cache.VX
                xx = iz % 8 * photon_cache.VX
                atlas[yy : yy + photon_cache.VX, xx : xx + photon_cache.VX] += density[iz]
        else:
            if k == 0:
                uv = (pts[:, [0, 1]] + 3) / 6
                span = 36
            elif k == 1:
                uv = (pts[:, [1, 2]] + [3, 0]) / [6, 4]
                span = 24
            else:
                uv = (pts[:, [0, 2]] + [3, 0]) / [6, 4]
                span = 24
            valid = np.all((uv >= 0) & (uv <= 1), axis=1)
            den = photon_cache.filt(photon_cache.scatter(uv[valid, ::-1] * P - 0.5, power[valid], (P, P)))
            den = den * P**2 / (span * np.pi)
            atlas[:P, k * P : (k + 1) * P] += den


def trace_source(self, spec, xy, z, n, h, glass_top, rng):
    """Add one finite light to a new RGB atlas. h is the water height field."""
    start = np.column_stack([xy + CENTER, z])
    src = sample_origins(spec, start, rng)
    d, base = shade(spec, start, src)
    color = np.asarray(spec.get("color", (1.0, 1.0, 1.0)), float)
    tint = color / max(float(color.max()), 1e-8)
    rgb = np.zeros((photon_cache.AH, photon_cache.AW, 3), np.float32)
    landed = 0.0
    green = None
    for band, nw, ng, warm in ((1, 1.333, 1.505, 0.94), (0, 1.331, 1.488, 1.0), (2, 1.338, 1.538, 0.85)):
        v, tr = self.bend(d, n, 1.0, nw)
        if glass_top is None:
            q = start + v * ((4.028 - z) / v[:, 2])[:, None]
            normal = np.array([[0.0, 0.0, 1.0]])
        else:
            surf = np.full(len(start), 4.028)
            q = start
            normal = np.array([[0.0, 0.0, 1.0]])
            for _ in range(3):
                q = start + v * ((surf - z) / np.where(np.abs(v[:, 2]) < 1e-8, -1e-8, v[:, 2]))[:, None]
                surf, normal = self.surface(glass_top, q[:, :2] - CENTER)
        v, f = self.bend(v, normal, nw, ng)
        tr = tr * f
        surf = np.full(len(q), 4.004)
        for _ in range(3):
            hit = q + v * ((surf - q[:, 2]) / np.where(np.abs(v[:, 2]) < 1e-8, -1e-8, v[:, 2]))[:, None]
            surf, gn = self.surface(self.glass, hit[:, :2] - CENTER)
        v, f = self.bend(v, gn, ng, 1.0)
        tr = tr * f
        if band == 1:
            green = v.copy()
        else:
            v = photon_cache.norm(green + float(bpy.context.scene.get("Dispersion gain", 1.0)) * (v - green))
        rim = hit + v * ((4.000 - hit[:, 2]) / np.minimum(v[:, 2], -1e-8))[:, None]
        ok = (tr > 0) & (base > 0) & (v[:, 2] < 0) & (np.max(np.abs(rim[:, :2] - CENTER), axis=1) < 0.972)
        flux = (base * tr * warm * tint[band])[ok]
        landed += float(flux.sum())
        splat_receivers(self, rgb[:, :, band], hit[ok], v[ok], flux)
    return rgb, landed


def trace_scheme(self, sources, xy, z, n, h, glass_top):
    rgb = np.zeros((photon_cache.AH, photon_cache.AW, 3), np.float32)
    parts = []
    for index, spec in enumerate(sources):
        rng = np.random.default_rng(514 + 17 * (index + 1) + int(spec["watts"] * 10))
        started = time.perf_counter()
        part, landed = trace_source(self, spec, xy, z, n, h, glass_top, rng)
        rgb += part
        parts.append(
            {
                "name": spec["name"],
                "kind": spec["kind"],
                "watts": spec["watts"],
                "radius": spec.get("radius", 0.0),
                "size": list(spec.get("size", ())),
                "center": [round(float(v), 3) for v in spec["center"]],
                "landed": round(landed, 4),
                "seconds": round(time.perf_counter() - started, 2),
            }
        )
        print("SOURCE", spec["name"], parts[-1]["seconds"], "landed", parts[-1]["landed"], flush=True)
    return rgb, parts


def prepare_x03():
    """Use the X03 glass already stored in sample 002. Do not stack the waves again."""
    scene = bpy.context.scene
    photon_cache.filt = caustic_trials.kernel(10.0)
    scene["Dispersion gain"] = 7.0
    tracer = Tracer()
    bottom_ptp = float(tracer.glass.max() - tracer.glass.min())
    if bottom_ptp < 0.008:
        bottom = caustic_survey.relief_for(
            {"kind": "cross", "wavelength": 0.38, "wavelength2": 0.62, "amp": 0.005, "angle": 24, "angle2": 70},
            tracer.glass,
        )
        caustic_trials.write_glass_bottom(bottom)
        tracer.glass = bottom.astype(float)
        bottom_ptp = float(tracer.glass.max() - tracer.glass.min())
    glass_top = caustic_survey.glass_top_for({"wavelength": 0.38, "amp": 0.004, "angle": 24})
    scene.frame_set(240)
    dg = bpy.context.evaluated_depsgraph_get()
    h = photon_cache.coords(scene.objects["Water"].evaluated_get(dg).data)[-113**2 :, 2].reshape(113, 113)
    water_ptp = float(h.max() - h.min())
    if water_ptp < 0.012:
        shaped = caustic_survey.water_for({"kind": "band", "cycles": 9.0, "gain": 1.2})
        caustic_trials.write_water(shaped)
        dg = bpy.context.evaluated_depsgraph_get()
        h = photon_cache.coords(scene.objects["Water"].evaluated_get(dg).data)[-113**2 :, 2].reshape(113, 113)
        water_ptp = float(h.max() - h.min())
    print(
        "X03",
        "water_ptp",
        round(water_ptp, 4),
        "bottom_ptp",
        round(bottom_ptp, 5),
        "top_ptp",
        round(float(glass_top.max() - glass_top.min()), 5),
        flush=True,
    )
    if not (0.012 <= water_ptp <= 0.04 and 0.012 <= bottom_ptp <= 0.04):
        raise RuntimeError("sample 002 glass is not the X03 slab")
    return tracer, h, glass_top


def overhead_axis():
    center = np.array([-1.60, 1.65, 5.85])
    return center, unit(AIM - center)


def lamp(name, kind, center, axis, watts, color, count, radius=0.0, size=None, spot_size=None, spot_blend=0.15, ux=None, uy=None):
    spec = {
        "name": name,
        "kind": kind,
        "center": np.asarray(center, float),
        "axis": unit(axis),
        "watts": float(watts),
        "color": tuple(color),
        "count": int(count),
        "radius": float(radius),
    }
    if spot_size:
        spec["spot_size"] = float(spot_size)
        spec["spot_blend"] = float(spot_blend)
    if size is not None:
        spec["size"] = (float(size[0]), float(size[1]))
        spec["ux"] = unit(ux if ux is not None else (1.0, 0.0, 0.0))
        spec["uy"] = unit(uy if uy is not None else (0.0, 1.0, 0.0))
    return spec


def area_size(obj):
    """Square lamps use `size` for both sides. `size_y` stays at the rectangle default."""
    sx = float(getattr(obj.data, "size", 0.0) or 0.0)
    if getattr(obj.data, "shape", "SQUARE") == "RECTANGLE":
        sy = float(getattr(obj.data, "size_y", sx) or sx)
    else:
        sy = sx
    return (sx, sy)


def read_g_lights():
    found = []
    for name, kind in (
        ("Spot", "spot"),
        ("Spot arm", "spot"),
        ("Skylight form", "area"),
        ("Form fill", "area"),
    ):
        obj = bpy.data.objects[name]
        quat = obj.matrix_world.to_quaternion()
        found.append(
            {
                "name": name,
                "kind": kind,
                "center": np.array(obj.matrix_world.translation, float),
                "axis": unit(quat @ Vector((0.0, 0.0, -1.0))),
                "ux": unit(quat @ Vector((1.0, 0.0, 0.0))),
                "uy": unit(quat @ Vector((0.0, 1.0, 0.0))),
                "energy": float(obj.data.energy),
                "color": tuple(float(c) for c in obj.data.color[:3]),
                "radius": float(getattr(obj.data, "shadow_soft_size", 0.0) or 0.0),
                "spot_size": float(getattr(obj.data, "spot_size", 0.0) or 0.0),
                "spot_blend": float(getattr(obj.data, "spot_blend", 0.0) or 0.0),
                "size": area_size(obj),
                "shape": str(getattr(obj.data, "shape", "")),
            }
        )
    return found


def g_arrival(lights, xy, z):
    """How much of each real G light reaches the water from above."""
    start = np.column_stack([xy + CENTER, z])
    rows = []
    for light in lights:
        if light["kind"] == "spot":
            spec = lamp(
                light["name"],
                "sphere",
                light["center"],
                light["axis"],
                light["energy"],
                light["color"],
                int(np.sqrt(len(xy))),
                radius=light["radius"],
                spot_size=light["spot_size"],
                spot_blend=light["spot_blend"],
            )
        else:
            spec = lamp(
                light["name"],
                "rect",
                light["center"],
                light["axis"],
                light["energy"],
                light["color"],
                int(np.sqrt(len(xy))),
                size=light["size"],
                ux=light["ux"],
                uy=light["uy"],
            )
        rng = np.random.default_rng(20)
        src = sample_origins(spec, start, rng)
        _d, base = shade(spec, start, src)
        rows.append(
            {
                "name": light["name"],
                "z": round(float(light["center"][2]), 3),
                "axis_z": round(float(light["axis"][2]), 3),
                "radius": light["radius"],
                "size": [round(v, 3) for v in light["size"]],
                "energy": light["energy"],
                "fraction": round(float((base > 0).mean()), 4),
                "mean_base": round(float(base.mean()), 8),
            }
        )
        print("G_ARRIVAL", json.dumps(rows[-1]), flush=True)
    return rows


def schemes(count, g_lights):
    center, axis = overhead_axis()
    color = (1.0, 0.96, 0.88)
    built = {
        "p0-point": [
            lamp("overhead point", "point", center, axis, 1000.0, color, count, spot_size=1.40, spot_blend=0.45)
        ],
        "v08-sphere": [
            lamp("overhead sphere 0.08", "sphere", center, axis, 1000.0, color, count, radius=0.08, spot_size=1.40, spot_blend=0.45)
        ],
        "v25-sphere": [
            lamp("overhead sphere 0.25", "sphere", center, axis, 1000.0, color, count, radius=0.25, spot_size=1.40, spot_blend=0.45)
        ],
    }
    sun_center = np.array([-1.05, 2.85, 7.40])
    built["sun-sky"] = [
        lamp(
            "sun disk",
            "sphere",
            sun_center,
            OPENING - sun_center,
            840.0,
            (1.00, 0.97, 0.90),
            count,
            radius=0.06,
            spot_size=1.15,
            spot_blend=0.35,
        ),
        lamp(
            "sky panel",
            "rect",
            (-1.60, 1.60, 5.30),
            (0.0, 0.0, -1.0),
            160.0,
            (0.86, 0.93, 1.00),
            count,
            size=(1.50, 1.50),
            ux=(1.0, 0.0, 0.0),
            uy=(0.0, 1.0, 0.0),
        ),
    ]
    offsets = ((0.30, 0.16), (-0.24, 0.32), (0.18, -0.28), (-0.32, -0.12))
    colors = ((1.00, 0.96, 0.88), (1.08, 0.90, 0.70), (0.90, 0.96, 1.00), (1.04, 0.94, 0.80))
    lantern = []
    for index, (ox, oy) in enumerate(offsets):
        pos = np.array([-1.45 + ox, 2.15 + oy, 6.15])
        lantern.append(
            lamp(
                "lantern {0}".format(index + 1),
                "sphere",
                pos,
                np.array([-1.60, 1.35, 0.40]) - pos,
                250.0,
                colors[index],
                count,
                radius=0.07,
                spot_size=1.80,
                spot_blend=0.40,
            )
        )
    built["v02-sphere"] = [
        lamp("overhead sphere 0.02", "sphere", center, axis, 1000.0, color, count, radius=0.02, spot_size=1.40, spot_blend=0.45)
    ]
    built["v04-sphere"] = [
        lamp("overhead sphere 0.04", "sphere", center, axis, 1000.0, color, count, radius=0.04, spot_size=1.40, spot_blend=0.45)
    ]
    suns = []
    sun_positions = ((-1.05, 2.85, 7.40), (-2.35, 2.35, 6.90), (-0.75, 2.05, 6.70))
    sun_colors = ((1.00, 0.97, 0.90), (1.06, 0.92, 0.74), (0.92, 0.96, 1.00))
    for index, pos in enumerate(sun_positions):
        pos = np.array(pos, float)
        suns.append(
            lamp(
                "sun {0}".format(index + 1),
                "sphere",
                pos,
                OPENING - pos,
                340.0,
                sun_colors[index],
                count,
                radius=0.045,
                spot_size=1.20,
                spot_blend=0.40,
            )
        )
    built["three-suns"] = suns
    built["lantern"] = lantern
    total = sum(light["energy"] for light in g_lights) or 1.0
    lifted = []
    for light in g_lights:
        center_l = light["center"].copy()
        extra = light["radius"] + 0.08 if light["kind"] == "spot" else 0.05
        center_l[2] = max(float(center_l[2]), 4.20 + extra) + 1.55
        watts = 1000.0 * light["energy"] / total
        if light["kind"] == "spot":
            lifted.append(
                lamp(
                    "lifted " + light["name"],
                    "sphere",
                    center_l,
                    light["axis"],
                    watts,
                    light["color"],
                    count,
                    radius=max(light["radius"], 0.02),
                    spot_size=light["spot_size"],
                    spot_blend=light["spot_blend"],
                )
            )
        else:
            lifted.append(
                lamp(
                    "lifted " + light["name"],
                    "rect",
                    center_l,
                    light["axis"],
                    watts,
                    light["color"],
                    count,
                    size=light["size"],
                    ux=light["ux"],
                    uy=light["uy"],
                )
            )
    built["g-volume"] = lifted
    return built


def shoulder(tile):
    luma = tile.max(axis=2)
    nz = luma[luma > 1e-4]
    if nz.size == 0:
        return 0.0, 0.0
    p99 = float(np.percentile(nz, 99))
    core = float((luma > 0.50 * p99).mean())
    soft = float(((luma > 0.08 * p99) & (luma <= 0.50 * p99)).mean())
    return round(core, 4), round(soft, 4)


def measure(rgb):
    stats = caustic_survey.measure(rgb[:, :, :3] if rgb.shape[2] == 4 else rgb)
    core, soft = shoulder(rgb[:256, :256])
    stats["floor_core"] = core
    stats["floor_soft"] = soft
    stats["floor_mean"] = round(float(rgb[:256, :256].mean()), 6)
    return stats


def save_rgb(rgb, path):
    caustic_survey.save_receivers(rgb[:, :, :3].astype(np.float32), path)


def pack_atlas(rgb):
    scene = bpy.context.scene
    arr = np.ones((rgb.shape[0], rgb.shape[1], 4), dtype=np.float32)
    arr[:, :, :3] = rgb[:, :, :3]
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
            if node.type == "TEX_IMAGE" and node.image is not None and node.image.name.startswith("Optical irradiance"):
                node.image = atlas
    return atlas


def render_room(name, samples):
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
    scene.render.filepath = str(OUT / "room-{0}.png".format(name))
    print("RENDER_START", name, samples, flush=True)
    started = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    print("RENDER_DONE", name, round(time.perf_counter() - started, 2), scene.render.filepath, flush=True)


def load_rgb(name):
    path = OUT / name / "rgb.npy"
    return np.load(path).astype(np.float32)


def scaled_to(rgb, target_mean):
    current = float(rgb[:256, :256].mean())
    if current <= 1e-8:
        return rgb, 0.0
    factor = target_mean / current
    return rgb * factor, factor


def survey(count, only=()):
    tracer, h, glass_top = prepare_x03()
    xy = aperture(count)
    z, n = tracer.surface(h, xy)
    lights = read_g_lights()
    arrival = g_arrival(lights, xy, z)
    (OUT / "g-arrival.json").write_text(json.dumps(arrival, indent=2))
    rows = []
    strips = []
    chosen = schemes(count, lights)
    if only:
        chosen = {name: chosen[name] for name in only}
    for name, sources in chosen.items():
        print("SCHEME", name, flush=True)
        started = time.perf_counter()
        rgb, parts = trace_scheme(tracer, sources, xy, z, n, h, glass_top)
        stats = measure(rgb)
        stats["id"] = name
        stats["seconds"] = round(time.perf_counter() - started, 2)
        stats["sources"] = parts
        folder = OUT / name
        folder.mkdir(parents=True, exist_ok=True)
        save_rgb(rgb, folder / "receivers.png")
        np.save(folder / "rgb.npy", rgb.astype(np.float16))
        (folder / "stats.json").write_text(json.dumps(stats, indent=2))
        rows.append(stats)
        strips.append(np.concatenate([rgb[:256, :256], rgb[:256, 256:512], rgb[:256, 512:768]], axis=1))
        print("SCHEME_DONE", json.dumps({k: stats[k] for k in stats if k != "sources"}), flush=True)
    previous = []
    stats_path = OUT / "stats.json"
    if only and stats_path.exists():
        previous = [row for row in json.loads(stats_path.read_text()) if row["id"] not in only]
    stats_path.write_text(json.dumps(previous + rows, indent=2))
    print("SURVEY_DONE", len(rows), flush=True)
    if only:
        return
    shown = []
    for strip in strips:
        peak = float(np.percentile(strip, 99.5))
        shown.append(np.clip(strip / max(peak, 1e-8), 0.0, 1.0))
    sheet = np.concatenate(shown, axis=0).astype(np.float32)
    preview = np.ones((sheet.shape[0], sheet.shape[1], 4), dtype=np.float32)
    preview[:, :, :3] = sheet
    image = bpy.data.images.new("volume sheet", sheet.shape[1], sheet.shape[0], alpha=True, float_buffer=True)
    image.colorspace_settings.name = "Non-Color"
    image.pixels.foreach_set(preview.ravel())
    image.filepath_raw = str(OUT / "sheet.png")
    bpy.context.scene.render.image_settings.file_format = "PNG"
    bpy.context.scene.render.image_settings.color_mode = "RGBA"
    image.save_render(str(OUT / "sheet.png"), scene=bpy.context.scene)
    bpy.data.images.remove(image)


def do_render(samples, names):
    target = float(load_rgb("p0-point")[:256, :256].mean())
    factors = {}
    for name in names:
        rgb, factor = scaled_to(load_rgb(name), target)
        factors[name] = round(factor, 4)
        print("SCALE", name, factors[name], "floor_mean", round(float(rgb[:256, :256].mean()), 6), flush=True)
        pack_atlas(rgb)
        render_room(name, samples)
    (OUT / "render-scales.json").write_text(json.dumps(factors, indent=2))


def main():
    args = argv()
    mode = args[0]
    if bpy.data.filepath.endswith("sample-002.blend") is False and mode != "pack":
        raise RuntimeError("survey and render open sample-002.blend and do not save it")
    if mode == "survey":
        count = 768
        only = []
        for token in args[1:]:
            if token.isdigit():
                count = int(token)
            else:
                only.append(token)
        survey(count, only)
        return
    if mode == "render":
        samples = int(args[1])
        names = args[2:]
        do_render(samples, names)
        return
    raise RuntimeError("unknown mode " + mode)


if __name__ == "__main__":
    main()
