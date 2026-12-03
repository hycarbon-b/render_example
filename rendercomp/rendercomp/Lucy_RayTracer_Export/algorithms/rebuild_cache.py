"""Run via blender -b lucy_natural_optical_caustics.blend -P natural_optical_study/rebuild_cache.py
Optional frame range after --, e.g. -- 235 246. Generates EXRs only; no animation render.
"""
from pathlib import Path
import sys,time,json,bpy
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
from photon_cache import Tracer
scene=bpy.context.scene;current=scene.frame_current
first,last=map(int,sys.argv[sys.argv.index('--')+1:]) if '--' in sys.argv else (1,480)
start=time.perf_counter();e=Tracer()
log={'initialise_seconds':time.perf_counter()-start,'columns':['geometry','trace','splat','exr'],'frames':{}}
try:
    for f in range(first,last+1):
        log['frames'][str(f)]=e.frame(f)
finally:
    scene.frame_set(current)
    (root/('timings_%04d_%04d.json'%(first,last))).write_text(json.dumps(log,indent=2))
