# Mesh preview

Extract local game prefabs with the optional UnityPy dependency:

```bash
python -c "from unturned_mcp.meshrender import build_mesh_cache; from unturned_mcp.paths import require_unturned; print(build_mesh_cache(require_unturned()))"
```

The cache is stored under `out/mesh_cache/` and is not distributed. OBJ exports
are triangulated and transformed by the prefab hierarchy, omitting root translation.
The mesh-enabled street/hill renderer uses perspective-correct UV interpolation and
a depth buffer initialized from terrain and water ray hits. Missing objects use
3D AABB boxes; missing trees use a trunk box and a pyramidal crown. They share the
same per-pixel depth buffer and triangle budget as meshes. `mesh=False` remains
the default. Results report mesh, triangle, texture, and occluded pixel counts.

The AABB approximates actual shape; transparent materials and foliage alpha are not
rendered, so an opaque proxy can conceal geometry visible in the game. OBJ
group indices map to MeshRenderer material slots; missing textures use the cached
asset average. The rendered triangle budget can force a proxy fallback.
Do not treat this preview as a game renderer.

UnityPy OBJ export flips X and face winding; both are reversed on cache creation.
Backface culling, near-plane clipping and perspective-correct UVs are applied.

Local PEI extraction produced 1,146 cached prefabs in 38.95 seconds. An 800×450
street preview measured 5.67 seconds with 26 visible mesh objects and 5,073 triangles;
measurements vary by machine.
Adding 300 temporary synthetic proxies to PEI in memory produced 5,073 mesh and
3,590 proxy triangles in 6.48 seconds at 800×450; the map was not saved.
