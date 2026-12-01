# Material-colour preview

For optional prefab mesh previews, cache setup and depth-buffer limits, see [MESH.md](MESH.md).
Prefab RGBA cutout and transparent blending require rebuilding the local mesh cache.

Install the optional `bounds` extra and build local caches once from the game installation:

```bash
python -c "from unturned_mcp.textured import build_color_caches; from unturned_mcp.paths import require_unturned; print(build_color_caches(require_unturned()))"
```

The indexer matches Landscape material GUIDs and texture paths to `core.masterbundle`,
then records average RGB in `out/landscape_materials.json` and 256×256 RGB arrays
in `out/landscape_textures.npz`. It also traverses prefab
renderers and their first material's `_MainTex` for `out/object_colors.json`. These
local caches and game data are not distributed. Rebuild after game updates. Without
cache entries, terrain uses a neutral colour and objects use deterministic colours.

Splat weights blend material averages for `top` (`texture_mode=average`), while
`street` and `hill` sample texture pixels using tile-local X/Z coordinates
(`texture_mode=sample`). Missing individual textures fall back to their averages;
`texture_fallbacks` counts affected GUIDs. Terrain shading, water, sky and fog are
applied. Objects use prefab-bound-sized screen proxies; trees use trunk and crown
proxies. Presets are `top`, `street` (road origin, 1.7 m above ground), and `hill`
(120 m above ground). The default uses proxies; `mesh=True` enables cached prefab
meshes. Proxies do not reproduce full geometry or exact occlusion.
In mesh mode their AABB/tree geometry uses the same per-pixel depth buffer as meshes.

`native=True` renders at the requested dimensions; otherwise output above 800×450
is upscaled. Results report `native_width`, `native_height`, `upscaled`, and
`terrain_scale` (terrain raycast resolution relative to the drawing canvas).
`material_coverage` counts the dominant splat GUID at visible terrain ray hits,
excluding water and sky, before object proxies are drawn; shares use all terrain hits
as denominator. Zero weights or unknown GUIDs may make the shares sum to less than 1.

Local PEI top measurement: 800×450 native 2.284 s; native 1600×900 8.773 s
under cProfile, with 36 m ray steps and a 3000 m maximum distance. `_heights`
accounted for 4.992 s across 92 calls. This step size can miss narrow terrain features.
On this installation all 9 PEI landscape material GUIDs resolved; 356 of 399
object/tree GUIDs had colours. Times include cache reads and PNG writing and vary by machine.
