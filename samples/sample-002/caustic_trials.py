"""Compare three flat-glass recipes. Does not save the blend.

C-mid-waves was an intermediate. The finished atlas is the crossing glass
slab X03, written by build_caustics.py. This file only reports numbers under
/tmp/caustic-trials.

  blender --background samples/sample-002/sample-002.blend --python samples/sample-002/caustic_trials.py

The aperture in photon_cache.py is still the old corner (-2, 2). Water and
glass now sit on (-1.6, 1.6). Every trial below aims through that hole.
"""

import shutil
import sys
import time
from pathlib import Path

import bpy
import numpy as np

ROOT = Path("/workspace")
EXPORT = ROOT / "rendercomp/rendercomp/Lucy_RayTracer_Export"
OUT = Path("/tmp/caustic-trials")
OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(EXPORT / "algorithms"))

import photon_cache  # noqa: E402
from photon_cache import Tracer  # noqa: E402

CENTER = np.array([-1.6, 1.6])
_surface = Tracer.surface


def surface(self, height, xy):
    return _surface(self, height - 4.016, xy)


Tracer.surface = surface


def kernel(center_weight):
    def filt(a):
        for axis in range(a.ndim):
            pad = [(0, 0)] * a.ndim
            pad[axis] = (1, 1)
            padded = np.pad(a, pad, mode="edge")
            left = np.take(padded, range(a.shape[axis]), axis=axis)
            right = np.take(padded, range(2, a.shape[axis] + 2), axis=axis)
            a = (left + center_weight * a + right) / (center_weight + 2)
        return a

    return filt


def longer_waves(height, max_cycles, gain):
    field = np.fft.rfft2(height - height.mean())
    ky = np.fft.fftfreq(height.shape[0]) * height.shape[0]
    kx = np.fft.rfftfreq(height.shape[1]) * height.shape[1]
    cycles_y, cycles_x = np.meshgrid(ky, kx, indexing="ij")
    field = np.where(np.hypot(cycles_y, cycles_x) <= max_cycles, field, 0)
    shaped = height.mean() + np.fft.irfft2(field, s=height.shape) * gain
    return shaped.astype(np.float32)


def original_water_top():
    count = 113 * 113
    heights = []
    obj_path = ROOT / "rendercomp/rendercomp/code/geometry/optics/Water.obj"
    with obj_path.open() as handle:
        for line in handle:
            if line.startswith("v "):
                heights.append(float(line.split()[3]))
    return np.array(heights[-count:], dtype=np.float64).reshape(113, 113)


WATER = original_water_top()


def write_water(height):
    water = bpy.data.objects["Water"]
    mesh = water.data
    count = 113 * 113
    coords = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", coords)
    coords = coords.reshape(-1, 3)
    coords[-count:, 2] = height.reshape(-1).astype(np.float32)
    mesh.vertices.foreach_set("co", coords.reshape(-1))
    mesh.update()


def write_glass_bottom(height):
    glass = bpy.data.objects["glass"]
    mesh = glass.data
    count = 113 * 113
    coords = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", coords)
    coords = coords.reshape(-1, 3)
    coords[:count, 2] = height.reshape(-1).astype(np.float32)
    mesh.vertices.foreach_set("co", coords.reshape(-1))
    mesh.update()


def trace(self, fr, count, extra_wall, glass_top=None):
    """photon_cache.Tracer.frame, with the aperture on the moved opening.

    glass_top is an optional 113×113 world-Z field for the water–glass
    interface. None keeps that interface flat at z = 4.028.
    """
    import math

    from mathutils import Vector

    s = self.s
    s.frame_set(fr)
    dg = bpy.context.evaluated_depsgraph_get()
    h = photon_cache.coords(s.objects["Water"].evaluated_get(dg).data)[-113**2 :, 2].reshape(113, 113)
    sp = s.objects["Spot"]
    src = np.array(sp.matrix_world.translation)
    rng = np.random.default_rng(514)
    y, x = np.indices((count, count))
    xy = np.stack([x, y], axis=-1).reshape(-1, 2)
    xy = (xy + 0.5 + (rng.random(xy.shape) - 0.5)) * 2 / count - 1
    z, n = self.surface(h, xy)
    start = np.column_stack([xy + CENTER, z])
    d = photon_cache.norm(start - src)
    axis = np.array(sp.matrix_world.to_quaternion() @ Vector((0, 0, -1)))
    angle = np.arccos(np.clip(d @ axis, -1, 1))
    half = sp.data.spot_size * 0.5
    taper = np.clip((half - angle) / (half * sp.data.spot_blend + 1e-8), 0, 1)
    taper = taper * taper * (3 - 2 * taper)
    base = (
        float(s.get("Optical spot watts", 650))
        * taper
        * (-d[:, 2])
        * 4
        / count**2
        / (4 * np.pi * np.sum((start - src) ** 2, axis=1))
    )
    atlas = np.zeros((photon_cache.AH, photon_cache.AW, 4), np.float32)
    atlas[:, :, 3] = 1
    P = photon_cache.P
    for band, nw, ng, warm in [(1, 1.333, 1.505, 0.94), (0, 1.331, 1.488, 1.0), (2, 1.338, 1.538, 0.85)]:
        v, tr = self.bend(d, n, 1, nw)
        if glass_top is None:
            q = start + v * ((4.028 - z) / v[:, 2])[:, None]
            normal = np.array([[0.0, 0.0, 1.0]])
        else:
            surf = np.full(len(start), 4.028)
            q = start
            normal = np.array([[0.0, 0.0, 1.0]])
            for _ in range(3):
                q = start + v * ((surf - z) / v[:, 2])[:, None]
                surf, normal = self.surface(glass_top, q[:, :2] - CENTER)
        v, f = self.bend(v, normal, nw, ng)
        tr *= f
        surf = np.full(len(q), 4.004)
        for _ in range(3):
            hit = q + v * ((surf - q[:, 2]) / v[:, 2])[:, None]
            surf, gn = self.surface(self.glass, hit[:, :2] - CENTER)
        v, f = self.bend(v, gn, ng, 1)
        tr *= f
        if band == 1:
            green = v.copy()
        else:
            v = photon_cache.norm(green + float(s.get("Dispersion gain", 1.0)) * (v - green))
        rim = hit + v * ((4.000 - hit[:, 2]) / np.minimum(v[:, 2], -1e-8))[:, None]
        ok = (tr > 0) & (taper > 0) & (v[:, 2] < 0) & (np.max(np.abs(rim[:, :2] - CENTER), axis=1) < 0.972)
        r = hit[ok]
        v = v[ok]
        flux = (base * tr * warm)[ok]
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
            if k == 3:
                density = photon_cache.filt(
                    photon_cache.scatter(self.voxel(pts), power, (photon_cache.VZ, photon_cache.VX, photon_cache.VX))
                )
                density = density / np.maximum(self.area, 0.0005) / np.pi
                for iz in range(photon_cache.VZ):
                    yy = P + iz // 8 * photon_cache.VX
                    xx = iz % 8 * photon_cache.VX
                    atlas[yy : yy + photon_cache.VX, xx : xx + photon_cache.VX, band] = density[iz]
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
                den = photon_cache.filt(
                    photon_cache.scatter(uv[valid, ::-1] * P - 0.5, power[valid], (P, P))
                )
                den = den * P**2 / (span * np.pi)
                if k > 0:
                    for _ in range(extra_wall):
                        den = photon_cache.filt(den)
                atlas[:P, k * P : (k + 1) * P, band] = den
    kept = int(ok.sum()) if "ok" in dir() else 0
    return atlas, kept


TRIALS = (
    {
        "name": "A-old-recipe",
        "cycles": 4.4,
        "gain": 5.5,
        "dispersion": 2.6,
        "watts": 1000.0,
        "center_weight": 6.0,
        "extra_wall": 2,
        "count": 640,
    },
    {
        "name": "B-real-waves",
        "cycles": 12.0,
        "gain": 1.0,
        "dispersion": 4.0,
        "watts": 1000.0,
        "center_weight": 6.0,
        "extra_wall": 0,
        "count": 640,
    },
    {
        "name": "C-mid-waves",
        "cycles": 9.0,
        "gain": 1.8,
        "dispersion": 5.5,
        "watts": 1000.0,
        "center_weight": 6.0,
        "extra_wall": 0,
        "count": 640,
    },
)


def stats(rgb, name):
    floor = rgb[:256, :256]
    wall = rgb[:256, 256:512]
    def pack(tile):
        luma = tile.max(axis=2)
        nz = luma[luma > 1e-4]
        if nz.size == 0:
            return "empty"
        p99 = float(np.percentile(nz, 99))
        bright = luma > 0.25 * p99
        return "p99 {0:.3f} mean {1:.4f} bright {2:.3f}".format(
            p99, float(nz.mean()), float(bright.mean())
        )
    print("STAT", name, "floor", pack(floor), "wall", pack(wall), flush=True)


def save_preview(rgb, path):
    peak = float(np.percentile(rgb, 99.5))
    shown = np.clip(rgb / max(peak, 1e-8), 0, 1)
    preview = np.ones((shown.shape[0], shown.shape[1], 4), dtype=np.float32)
    preview[:, :, :3] = shown
    image = bpy.data.images.new("trial preview", shown.shape[1], shown.shape[0], alpha=True, float_buffer=True)
    image.colorspace_settings.name = "Non-Color"
    image.pixels.foreach_set(preview.ravel())
    image.filepath_raw = str(path)
    bpy.context.scene.render.image_settings.file_format = "PNG"
    bpy.context.scene.render.image_settings.color_mode = "RGBA"
    image.save_render(str(path), scene=bpy.context.scene)
    bpy.data.images.remove(image)
    print("PREVIEW", path, "peak99.5", round(peak, 4), flush=True)


def main():
    scene = bpy.context.scene
    tracer = Tracer()
    for trial in TRIALS:
        shaped = longer_waves(WATER, trial["cycles"], trial["gain"])
        write_water(shaped)
        photon_cache.filt = kernel(trial["center_weight"])
        scene["Optical spot watts"] = trial["watts"]
        scene["Dispersion gain"] = trial["dispersion"]
        key = bpy.data.objects["Spot"]
        key.location = (-1.60, 1.65, 5.85)
        aim = np.array([-1.60, 1.25, 0.25]) - np.array(key.location)
        from mathutils import Vector

        key.rotation_euler = Vector(aim).to_track_quat("-Z", "Y").to_euler()
        key.data.energy = 896.0
        key.data.spot_size = 1.40
        key.data.spot_blend = 0.45
        print(
            "TRIAL",
            trial["name"],
            "ptp",
            round(float(shaped.max() - shaped.min()), 4),
            "disp",
            trial["dispersion"],
            "extra_wall",
            trial["extra_wall"],
            flush=True,
        )
        started = time.perf_counter()
        atlas, kept = trace(tracer, 240, trial["count"], trial["extra_wall"])
        rgb = atlas[:, :, :3]
        print(
            "TRACE",
            trial["name"],
            "seconds",
            round(time.perf_counter() - started, 2),
            "max",
            round(float(rgb.max()), 4),
            "nonzero",
            int((rgb.max(axis=2) > 0).sum()),
            flush=True,
        )
        stats(rgb, trial["name"])
        folder = OUT / trial["name"]
        folder.mkdir(parents=True, exist_ok=True)
        np.save(folder / "rgb.npy", rgb.astype(np.float16))
        save_preview(rgb, folder / "atlas.png")
        # Floor and the two walls, the part a person actually sees.
        save_preview(np.concatenate([rgb[:256, :256], rgb[:256, 256:512], rgb[:256, 512:768]], axis=1), folder / "receivers.png")
    print("TRIALS_DONE", flush=True)


if __name__ == "__main__":
    main()
