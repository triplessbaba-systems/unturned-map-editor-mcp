# Workshop packaging

`package_map` copies the open map into a self-contained folder and adds a
preview and dependency report. It does not upload to Steam.

```bash
python -m unturned_mcp.cli package PEI UME_PEI --dest out/workshop/UME_PEI
```

Output:

```text
<dest>/
  Level/ Terrain/ Environment/ Spawns/ ...
  Preview.png
  package.json
```

`package.json` records map name, object/tree/spawn/road counts and unique asset
GUIDs. When an asset index is supplied, missing object/tree GUIDs are listed and
`ready` becomes false. `Preview.png` is a 512×512 top-down textured render; its
generation time is reported separately.

The destination defaults to `out/workshop/<name>` so a test package never
writes into the game installation. Pass an explicit `dest` to target
`Bundles/Workshop/Maps/<name>` before using the in-game workshop uploader.

## Limits

- No Steam Workshop upload, VDF, dependency download or thumbnail format beyond
  the PNG.
- Asset scanning covers placed objects and trees; road/foliage assets are not
  resolved into the missing list.
- The map folder is copied as-is (`.ume` history excluded); large maps take disk
  space equivalent to the source.
- `Preview.png` is a software render, not the game screenshot the workshop page
  may prefer.
