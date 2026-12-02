# Asset thumbnails

`asset_thumbnail(guid, size=128)` returns an MCP image for an object/tree asset.
The first call loads `core.masterbundle` with UnityPy and caches the bundle for
the process; later GUIDs reuse it. Results are cached under
`out/thumbnails/<guid>_<size>.png`.

The extractor walks the prefab hierarchy, finds the first MeshRenderer material
`_MainTex`, fits the texture to a square and writes PNG. If the mesh, material
or texture is unreadable, it draws a deterministic colored tile with the asset's
first two letters.

```bash
python -m unturned_mcp.cli thumbnail <guid> --size 128
```

PEI fence GUID `40921a1a3cd742f69cc25cc25b856572` produced a 96 px material
thumbnail on the development machine; the first extraction took ~23 s because
the 112 MB masterbundle was loaded and indexed. Cached calls are immediate.

## Limits

- Only the first material is used; multi-material assets get a representative
  texture, not a composed icon.
- UnityPy and a local Unturned installation are required for real textures;
  otherwise the fallback tile is returned.
- The bundle cache holds UnityPy objects for the process lifetime.
- Thumbnails are not included in the workshop package.
