"""Report whether the baked caustic uses the round room or the old square.

Does not save the blend.
"""

import math
import sys
from pathlib import Path

import bpy
import numpy as np

ROOT = Path("/workspace")
sys.path.insert(0, str(ROOT / "samples/sample-4exp"))
sys.path.insert(0, str(ROOT / "samples/sample-003"))
sys.path.insert(0, str(ROOT / "samples/sample-002"))
sys.path.insert(0, str(ROOT / "rendercomp/rendercomp/Lucy_RayTracer_Export/algorithms"))

import photon_cache  # noqa: E402
import caustic_trials  # noqa: E402
import volume_lights as vl  # noqa: E402
import retrace_caustics as rc  # noqa: E402


def shader_lines(group):
    print("GROUP", group.name, flush=True)
    image = next(node for node in group.nodes if node.type == "TEX_IMAGE")
    seen = set()

    def walk(node, depth):
        if node in seen or depth > 8:
            return
        seen.add(node)
        defaults = []
        for socket in node.inputs:
            if socket.is_linked:
                continue
            if hasattr(socket, "default_value") and not isinstance(socket.default_value, str):
                value = socket.default_value
                if hasattr(value, "__len__") and not isinstance(value, str):
                    value = tuple(round(float(v), 4) for v in value)
                else:
                    try:
                        value = round(float(value), 4)
                    except TypeError:
                        continue
                defaults.append(value)
        print("  " * depth + node.type, getattr(node, "operation", ""), defaults, flush=True)
        for socket in node.inputs:
            for link in socket.links:
                walk(link.from_node, depth + 1)

    walk(image, 0)


def main():
    floor = bpy.data.objects["Round floor"].data.materials[0]
    wall = bpy.data.objects["Round wall"].data.materials[0]
    print("FLOOR_MAT", floor.name, flush=True)
    print("WALL_MAT", wall.name, flush=True)
    for material in (floor, wall):
        for node in material.node_tree.nodes:
            if node.type == "GROUP" and node.node_tree and "Photon" in node.node_tree.name:
                shader_lines(node.node_tree)
    pedestal = bpy.data.objects.get("Lucy pedestal")
    if pedestal is not None:
        pedestal.name = "Pedestal disc"
    scene = bpy.context.scene
    scene["Dispersion gain"] = 7.0
    photon_cache.filt = caustic_trials.kernel(10.0)
    tracer = photon_cache.Tracer()
    water = photon_cache.coords(scene.objects["Water"].evaluated_get(bpy.context.evaluated_depsgraph_get()).data)
    h = water[-113**2 :, 2].reshape(113, 113).astype(float)
    count = 192
    xy = vl.aperture(count)
    z, n = tracer.surface(h, xy)
    chosen = vl.schemes(count, vl.read_g_lights())
    floor_hits = []
    wall_hits = []
    outside = 0
    inside = 0

    def collect(self, atlas, origin, direction, flux):
        nonlocal outside, inside
        with np.errstate(divide="ignore", invalid="ignore"):
            t_floor = np.where(direction[:, 2] < -1e-8, -origin[:, 2] / direction[:, 2], np.inf)
        point = origin + direction * t_floor[:, None]
        on = np.hypot(point[:, 0] - rc.AXIS[0], point[:, 1] - rc.AXIS[1]) <= rc.FLOOR_RADIUS
        ok = (t_floor > 1e-4) & on & np.isfinite(t_floor)
        if np.any(ok):
            floor_hits.append(point[ok][:, :2])
            uv = (point[ok][:, :2] + 3.0) / 6.0
            outside += int(np.any((uv < 0) | (uv > 1), axis=1).sum())
            inside += int(np.all((uv >= 0) & (uv <= 1), axis=1).sum())
        t_wall = rc.cylinder_hit(origin, direction)
        won = np.isfinite(t_wall) & (t_wall < t_floor)
        if np.any(won):
            wall_hits.append((origin + direction * t_wall[:, None])[won])

    rc.splat_round = collect
    for name in ("three-suns", "sun-sky", "lantern", "g-volume"):
        for index, spec in enumerate(chosen[name]):
            rng = np.random.default_rng(514 + 17 * (index + 1) + int(spec["watts"] * 10))
            rc.trace_source(tracer, spec, xy, z, n, h, rng)
            print("BOUNDS_SOURCE", spec["name"], flush=True)
    floor_pts = np.concatenate(floor_hits)
    wall_pts = np.concatenate(wall_hits) if wall_hits else np.zeros((0, 3))
    print(
        "FLOOR_HITS", len(floor_pts),
        "x", round(float(floor_pts[:, 0].min()), 3), round(float(floor_pts[:, 0].max()), 3),
        "y", round(float(floor_pts[:, 1].min()), 3), round(float(floor_pts[:, 1].max()), 3),
        "inside_old_square", inside, "outside_old_square", outside,
        flush=True,
    )
    if len(wall_pts):
        ang = np.degrees(np.arctan2(wall_pts[:, 1] - rc.AXIS[1], wall_pts[:, 0] - rc.AXIS[0]))
        print(
            "WALL_HITS", len(wall_pts),
            "z", round(float(wall_pts[:, 2].min()), 3), round(float(wall_pts[:, 2].max()), 3),
            "angle", round(float(np.percentile(ang, 1)), 2), round(float(np.percentile(ang, 99)), 2),
            flush=True,
        )
    if pedestal is not None:
        pedestal.name = "Lucy pedestal"


if __name__ == "__main__":
    main()
