"""Denoise a linear EXR and save a PNG with the open scene's view transform.

  blender --background samples/sample-004/sample-004.blend \
      --python samples/denoise_final.py -- \
      samples/sample-004/renders/final-1920x1440.exr \
      samples/sample-004/renders/final-1920x1440.png

Does not save the blend. OpenImageDenoise reads a little-endian PFM.
"""

import subprocess
import sys
from pathlib import Path

import bpy
import numpy as np

OIDN = Path("/tmp/oidn/oidn-2.5.1.x86_64.linux/bin/oidnDenoise")
ROOT = Path("/workspace")


def write_pfm(path, rgb):
    height, width, _ = rgb.shape
    with open(path, "wb") as handle:
        handle.write(f"PF\n{width} {height}\n-1.0\n".encode())
        np.ascontiguousarray(rgb).tofile(handle)


def read_pfm(path):
    with open(path, "rb") as handle:
        kind = handle.readline().decode().strip()
        if kind != "PF":
            raise RuntimeError(kind)
        width, height = (int(v) for v in handle.readline().split())
        scale = float(handle.readline())
        dtype = "<f4" if scale < 0 else ">f4"
        data = np.fromfile(handle, dtype=dtype, count=width * height * 3)
    return data.reshape(height, width, 3)


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :]
    source = Path(argv[0])
    dest = Path(argv[1])
    if not dest.is_absolute():
        dest = ROOT / dest
    before = Path(bpy.data.filepath).stat()
    image = bpy.data.images.load(str(source if source.is_absolute() else ROOT / source), check_existing=False)
    width, height = image.size
    flat = np.empty(width * height * 4, dtype=np.float32)
    image.pixels.foreach_get(flat)
    rgb = flat.reshape(height, width, 4)[:, :, :3].copy()
    raw = Path("/tmp/oidn") / (source.stem + ".pfm")
    clean = Path("/tmp/oidn") / (source.stem + "-dn.pfm")
    write_pfm(raw, rgb)
    subprocess.run(
        [str(OIDN), "--hdr", str(raw), "-o", str(clean), "-q", "high", "--threads", "4", "-v", "1"],
        check=True,
    )
    denoised = read_pfm(clean)
    out = bpy.data.images.new(dest.stem, width, height, alpha=False, float_buffer=True)
    packed = np.ones((height, width, 4), dtype=np.float32)
    packed[:, :, :3] = denoised
    out.pixels.foreach_set(np.ascontiguousarray(packed).ravel())
    scene = bpy.context.scene
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 15
    out.filepath_raw = str(dest)
    out.save_render(str(dest), scene=scene)
    after = Path(bpy.data.filepath).stat()
    if after.st_size != before.st_size or after.st_mtime != before.st_mtime:
        raise RuntimeError("the blend was saved while denoising")
    print("DENOISED", dest, dest.stat().st_size, flush=True)


if __name__ == "__main__":
    main()
