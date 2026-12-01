# Mesh preview

Extract local game prefabs with the optional UnityPy dependency:

```bash
python -c "from unturned_mcp.meshrender import build_mesh_cache; from unturned_mcp.paths import require_unturned; print(build_mesh_cache(require_unturned()))"
```

The cache is stored under `out/mesh_cache/` and is not distributed. OBJ exports
are triangulated and transformed by the prefab hierarchy, omitting root translation.
The mesh-enabled street/hill renderer uses perspective-correct UV interpolation and
a depth buffer initialized from terrain and water ray hits. Object and tree proxies
are clipped against this buffer; their depth is approximate. `mesh=False` remains
the default. Results report mesh, triangle, texture, and occluded pixel counts.

Proxy occlusion is approximate: a proxy uses its origin depth across its image and
can differ from the true mesh. OBJ
group indices map to MeshRenderer material slots; missing textures use the cached
asset average. The rendered triangle budget can force a proxy fallback.
Do not treat this preview as a game renderer.

UnityPy OBJ export flips X and face winding; both are reversed on cache creation.
Backface culling, near-plane clipping and perspective-correct UVs are applied.

Local PEI extraction produced 1,146 cached prefabs in 38.95 seconds. An 800×450
street preview measured 5.86 seconds with 26 visible mesh objects and 5,053 triangles;
measurements vary by machine.
