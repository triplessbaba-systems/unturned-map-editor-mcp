# Foliage

`Foliage.blob` stores instanced ground vegetation: grass, flowers and pebbles.
PEI has 667,254 instances in 4,096 tiles and seven foliage assets.

## Format

Little-endian V2:

| Field | Type |
|---|---|
| version | i32 (1 or 2; writes use 2) |
| tile_count | i32 |
| per tile | i32 x, i32 y, i64 body offset |
| asset_count | i32 |
| per asset | 16-byte .NET GUID |
| per tile body | i32 group_count |
| per group | i32 asset_index, i32 matrix_count |
| per instance | 16 × f32 column-major matrix, u8 clear_when_baked |

Tiles are 32 m; PEI coordinates span about -1024..1024, so tile indices run -32..31.
V1 stored a 16-byte GUID per group instead of an asset index; reads support it,
writes convert to V2. Matrices are Unity column-major; translation is at
indices 12, 13, 14.

## Tools

```
foliage_info()
foliage_scatter(asset_guid, rect=[x0,z0,x1,z1], density=4, seed=1,
                scale_min=0.75, scale_max=1.25, max_instances=20000)
foliage_clear(rect=[x0,z0,x1,z1], asset_guid="")
```

`density` is instances per 100 m². Scatter rejects water and steep terrain using
the same `terrain_ok` test as the town planner. The result reports added count,
target, touched tiles and total instances. `save_map` writes `Foliage.blob` when
dirty.

`foliage_info` maps used GUIDs to names from
`Bundles/Assets/Landscapes/Foliage/**/*.asset`.

## Round-trip evidence

PEI parse/write/parse preserves 4,096 tiles, 667,254 instances and per-asset
counts; re-serialized size is 43,521,858 bytes. The write path is not
byte-identical because tiles are emitted in coordinate order.

A real U3DS run loaded a copy of PEI with 30 scattered `PEI_Grass_00_Foliage`
instances in 23 tiles: `success=true`, 0 errors, 165.6 s including the 1.7 GB
server copy and shutdown.

## Preview overlay

`render_textured(..., foliage=True, foliage_distance=140, foliage_max=30000)`
draws nearby foliage as small billboard tufts after terrain and before meshes.
Instances are culled by tile center and distance; terrain depth skips tufts
behind hills. This is a preview aid, not a full instanced-mesh renderer.

## Limits

- Foliage edits are not part of the in-memory command bus or file snapshots.
- The preview renderer does not draw ground foliage yet; tree and mesh foliage
  materials use the alpha path.
- Scatter is random with a seed; it does not match the game's density/weight
  rules or avoid buildings/roads by default.
- `max_instances` protects memory; a 43 MB PEI blob is read fully on first use.
