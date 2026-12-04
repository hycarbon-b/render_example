"""Save sample 003 with the summed finite-lamp caustic.

Opens sample 002, packs the all-stack atlas, and writes a copy to
sample-003.blend. sample 002 is not saved.

  blender --background samples/sample-002/sample-002.blend \
      --python samples/sample-003/lock_scheme.py
"""

import json
import sys
from pathlib import Path

import bpy
import numpy as np

ROOT = Path("/workspace")
sys.path.insert(0, str(ROOT / "samples/sample-003"))
import volume_lights as vl  # noqa: E402

DEST = ROOT / "samples/sample-003/sample-003.blend"
ATLAS = ROOT / "samples/sample-003/renders/volume/all-stack/rgb.npy"


def receiver_weights():
    found = []
    for material in bpy.data.materials:
        if not material.use_nodes:
            continue
        gain = material.node_tree.nodes.get("Cached light weight")
        if gain is None:
            continue
        found.append(
            (
                material.name,
                round(float(gain.inputs[0].default_value), 4),
                bool(gain.inputs[1].is_linked),
            )
        )
    return found


def main():
    if not bpy.data.filepath.endswith("sample-002.blend"):
        raise RuntimeError("open sample-002.blend; this script saves a copy")
    before = Path(bpy.data.filepath).stat()
    rgb = np.load(ATLAS).astype(np.float32)
    weights = sorted(receiver_weights())
    expected = sorted([
        ("ARCH | Satin Polished Concrete.001", 0.72, True),
        ("ARCH | Warm Architectural Concrete.001", 0.72, True),
        ("ARCH | Warm Architectural Concrete.002", 0.72, True),
        ("LUCY | Natural Aged Marble.001", 0.72, True),
    ])
    if weights != expected:
        raise RuntimeError("caustic emission is not the sample 002 gate: %s" % weights)
    if "Caustic overhead" in bpy.data.objects:
        raise RuntimeError("sample 002 should not contain the sample 003 test spot")
    vl.pack_atlas(rgb)
    scene = bpy.context.scene
    scene["caustic_scheme"] = "all-lights"
    scene["caustic_sources"] = "three-suns,sun-sky,lantern,g-volume"
    bpy.ops.wm.save_as_mainfile(filepath=str(DEST), copy=True, compress=True)
    after = Path(bpy.data.filepath).stat()
    if after.st_size != before.st_size or after.st_mtime != before.st_mtime:
        raise RuntimeError("sample 002 changed while saving the copy")
    if bpy.data.filepath.endswith("sample-003.blend"):
        raise RuntimeError("the open file became sample 003")
    note = {
        "dest_bytes": DEST.stat().st_size,
        "floor_mean": round(float(rgb[:256, :256].mean()), 6),
        "weights": weights,
        "source_blend_bytes": before.st_size,
        "source_blend_mtime": before.st_mtime,
    }
    print("LOCK_DONE", json.dumps(note), flush=True)


if __name__ == "__main__":
    main()
