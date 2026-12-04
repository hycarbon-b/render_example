"""Render sample 4exp. Does not save the blend.

  blender --background samples/sample-4exp/sample-4exp.blend \
      --python samples/sample-4exp/render_exp.py -- 16 preview.png
"""

import sys
from pathlib import Path

import bpy

OUT = Path("/workspace/samples/sample-4exp/renders")


def main():
    if not bpy.data.filepath.endswith("sample-4exp.blend"):
        raise RuntimeError("open sample-4exp.blend")
    argv = sys.argv[sys.argv.index("--") + 1 :]
    samples = int(argv[0])
    filename = argv[1]
    OUT.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.cycles.caustics_refractive = False
    scene.cycles.caustics_reflective = False
    scene.render.resolution_x = 960
    scene.render.resolution_y = 720
    scene.render.resolution_percentage = 100
    scene.frame_set(240)
    scene.render.filepath = str(OUT / filename)
    before = Path(bpy.data.filepath).stat()
    print("RENDER_START", filename, samples, flush=True)
    bpy.ops.render.render(write_still=True)
    after = Path(bpy.data.filepath).stat()
    if after.st_size != before.st_size or after.st_mtime != before.st_mtime:
        raise RuntimeError("sample 4exp was saved by the render")
    print("RENDER_DONE", filename, flush=True)


if __name__ == "__main__":
    main()
