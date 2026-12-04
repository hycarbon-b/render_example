"""Render sample 4exp. Does not save the blend.

  blender --background samples/sample-4exp/sample-4exp.blend \
      --python samples/sample-4exp/render_exp.py -- 16 preview.png
  blender --background samples/sample-4exp/sample-4exp.blend \
      --python samples/sample-4exp/render_exp.py -- 256 final.exr 1920 1440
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
    scene.render.resolution_x = int(argv[2]) if len(argv) >= 4 else 960
    scene.render.resolution_y = int(argv[3]) if len(argv) >= 4 else 720
    scene.render.resolution_percentage = 100
    if filename.lower().endswith(".exr"):
        scene.render.image_settings.file_format = "OPEN_EXR"
        scene.render.image_settings.color_mode = "RGB"
        scene.render.image_settings.color_depth = "16"
        scene.render.image_settings.exr_codec = "ZIP"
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
