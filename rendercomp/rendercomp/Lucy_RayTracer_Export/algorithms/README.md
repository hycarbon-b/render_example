# Lucy optical water study

Open lucy_natural_optical_caustics.blend from the directory above this folder. Keep the cache directory beside these scripts. Playback uses an OpenEXR image sequence indexed from 1 through 480. Starting frame 1, offset 0. This is light-field preparation, not 480 camera renders. Motion_0240_0251.mp4 uses the previously rendered 12 frames at 24 fps.

## Editing and regenerating

On Water, edit the Multiscale optical water Geometry Nodes modifier. It exposes amplitude, base frequency, octave count, lacunarity, persistence, phase speed, seed and edge width. Height is a sum of centered 4D gradient-noise samples, with frequency and amplitude multiplied by lacunarity and persistence per octave. Two noise coordinates follow a circular path of period 480 frames at speed 1. A smoothstep of distance to the rectangular boundary and an upper-surface selection keep the rim and contact interface fixed. Glass remains static.

If the water, optics, light or receiver geometry changes, regenerate the maps before judging the hybrid. From Blender's command line run:

    blender -b lucy_natural_optical_caustics.blend -P natural_optical_study/rebuild_cache.py

Optional arguments after -- select first and last frame. This command regenerates irradiance only and replaces those cache entries. If Lucy's bounding box changes, also update the voxel coordinate transform in her receiver node group. The script is specific to this installation's planar receivers and pool footprint.

## Optical path

1. Evaluate the water mesh at the scene frame. Seed 514 gives the same stratified 512 by 512 aperture samples for all frames and RGB bands.
2. Sample the stationary spotlight's incident flux, including angular taper, projected aperture area and inverse-square attenuation. Reconstruct the evaluated surface as a bilinear height field with interpolated central-difference normals. Trace through the flat water/glass boundary and the static figured glass underside. Apply Snell refraction, unpolarized Fresnel transmission and total-internal-reflection rejection. Reject rays clipped by the frame. The launch is a point-source approximation.
3. Use water IOR 1.331/1.333/1.338 and glass IOR 1.488/1.505/1.538. For artistic visibility the outgoing red and blue deviations from the green direction are multiplied by the scene's Dispersion gain (14). Use 1 for unamplified three-band refraction. Independent RGB textures and the former Voronoi light play no part.
4. Trace each outgoing ray to its first hit: analytic rectangles for the default floor and walls, evaluated-mesh BVH for Lucy. Splat flux continuously into three separate 256-square planar maps. For Lucy use a 40 by 40 by 72 world-space grid, divide by estimated triangle surface area per voxel and filter. The volume grid is an approximation: adjacent folds in the same voxel can share light. It does not change her mesh or paint her marble. Hits outside the modeled receivers are discarded.
5. Multiply cached irradiance divided by pi by the original procedural diffuse reflectance. The additive cache term is evaluated on camera and glossy paths; it does not drive recursive indirect lighting. Native Cycles supplies ordinary BSDF shading, visibility and reflections. This is a first-hit diffuse photon-density approximation, not a general spectral or multiple-bounce photon mapper.
6. Split the chosen spotlight budget (3200 W nominal) between 28% native and 72% cached. The fill lights are retained. Normalization of the custom point emitter and the Cycles spot is approximate. In the comparison A uses native only; B uses cache only for the spot; C uses the split. The camera and fill lights match.

## Files

photon_cache.py implements tracing and atlas generation; rebuild_cache.py is the batch entry point. water_setup.py and receiver_setup.py are the construction scripts for the source scene, not scripts to rerun on the finished file. The saved modifier settings supersede the initial construction defaults. Calibration and per-frame timings are in the JSON files. Close-ups and all A/B/C images are still renders. Use the existing sequence for the consecutive-frame test.
