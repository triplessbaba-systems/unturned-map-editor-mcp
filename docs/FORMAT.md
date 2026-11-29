# Level file format

Everything here was reconstructed from files shipped with Unturned and checked
by re-serialising them byte for byte. Numbers in the verification table come
from a clean install of the retail client.

This is not an official specification. All multi-byte integers are
little-endian unless stated otherwise. Strings are `uint8` length + UTF-8.
GUIDs are described below.

## Coordinates

- World is 8192 × 8192 m, from −4096 to +4096 on X and Z.
- Y is metres, −1024 to +1024.
- Regions are a 64 × 64 grid of 128 m cells:

```
rx = floor((x + 4096) / 128)
ry = floor((z + 4096) / 128)
```

Checked against 24,882 placed objects on PEI, Washington and Russia: every one
matches.

## Directory

```
<map>/
  Level.dat
  Config.json
  Level/Objects.dat
  Level/Buildables.dat
  Terrain/Trees.dat
  Spawns/Players.dat
  Environment/Lighting.dat
  Environment/Nodes.dat
  Environment/Roads.dat
  Environment/Paths.dat
  Environment/Navigation_0..N.dat
  Level.hierarchy
  Landscape/Heightmaps/Tile_<x>_<y>_Source.heightmap
  Landscape/Splatmaps/Tile_<x>_<y>_Source.splatmap
  Landscape/Holes/Tile_<x>_<y>.bin
  Foliage.blob
```

## Level.dat

| Field | Type | Notes |
|---|---|---|
| version | u8 | 1 or 2 seen |
| steam_id | u64 | author's SteamID64 |
| size | u8 | 0 Tiny … 4 Insane |
| level_type | u8 | only when version ≥ 2 |

PEI is 10 bytes (v1, no level type); Washington is 11 (v2). No name, GUID, fog
or difficulty lives here, despite what some community pages say.

## Objects.dat

Header:

| Field | Type | Condition |
|---|---|---|
| version | u8 | 12 on current maps |
| steam_id | u64 | 2 < version < 3 only |
| available_instance_id | u32 | version > 8 |

Then 64 × 64 regions, each `uint16` count followed by that many records:

| Field | Type | Condition |
|---|---|---|
| position | 3 × f32 | always |
| rotation | 3 × f32 | Euler degrees, always |
| scale | 3 × f32 | version > 3 |
| legacy_id | u16 | always |
| name | string | 6 ≤ version ≤ 9 |
| guid | GUID | version > 7 |
| placement_origin | u8 | version > 6 |
| instance_id | u32 | version > 8 |
| material_palette | GUID | version ≥ 11 |
| material_index | i32 | version ≥ 11 (−1 = none) |
| culling_allowed | bool | version ≥ 12 |

GUID on disk is `uint16 length` + that many bytes, normally 16. The 16 bytes are
a .NET `Guid` in mixed-endian order: the first 4, 2 and 2 byte groups are
reversed. Converting to the canonical string is mandatory before comparing with
asset `.dat` files; forgetting it makes every asset look missing.

`available_instance_id` is a monotonic counter, not an object count. PEI carries
4,777 while holding 4,329 objects.

v12 records are 84 bytes. PEI: `5 + 4096×2 + 4329×84 = 371,833`, the exact file
size.

Moving an object requires recomputing its region; the loader streams by region.

## Trees.dat

Version 7+ is a flat list:

| Field | Type | Condition |
|---|---|---|
| version | u8 | 8 on current maps |
| count | i32 | |
| guid | GUID | |
| position | 3 × f32 | |
| rotation | 3 × f32 | version ≥ 8 |
| scale | 3 × f32 | version ≥ 8 |
| is_generated | bool | |

PEI: `1 + 4 + 1694×55 = 93,175` bytes.

Versions 5 and 6 use the old region-bucketed encoding: 64 × 64 cells of
`uint16` counts, each tree = legacy id, optional GUID (v6+), position, generated
flag. v5 has no GUIDs, so writing those maps is refused instead of silently
dropping trees.

## Spawns/Players.dat

| Field | Type |
|---|---|
| version | u8 (4) |
| count | u8 |
| per spawn | 3 × f32 position, u8 yaw in half-degrees, u8 alternate |

PEI: `2 + 22×14 = 310` bytes.

## Landscape heightmaps

Each file is `257 × 257` big-endian `uint16`, no header, covering a 1024 m tile
at 2048 m of vertical range.

```
worldX = tileX × 1024 + hy / 256 × 1024
worldZ = tileY × 1024 + hx / 256 × 1024
worldY = −1024 + value / 65535 × 2048
```

Heightmap index `hx` maps to Z and `hy` maps to X: the axes are transposed
against world coordinates. Adjacent tiles share their edge samples.

Sculpting writes the `uint16` back and updates only touched tiles, so untouched
tiles stay byte-identical.

## Splatmaps

`256 × 256 × 8` bytes per tile, 4 m per texel. Index:

```
texel = (sx × 256 + sy) × 8 + layer
sx = floor((worldZ − tileY×1024) / 1024 × 256)
sy = floor((worldX − tileX×1024) / 1024 × 256)
```

The same transposition as heightmaps. Weights are bytes; the renderer normalises
by their sum. The eight layer GUIDs per tile live in `Level.hierarchy` under
`Coord` → `Materials`. Painting by GUID resolves the layer per tile, so the API
does not expose tile-local indices.

## Terrain holes

`Landscape/Holes/Tile_x_y.bin`: `u8` version (1), then 256 rows × 32 bytes
(8,192 bytes total). Bits are LSB-first, eight cells per byte. A **set** bit is
ground; a clear bit removes that 4 m quad from the drawn mesh and collider.

Index `[x, y]` matches the splatmap transposition: `x` from world Z, `y` from
world X. Missing files mean the whole tile is solid, so old maps never need one.

## Water level

Two independent sources agree on stock maps:

- `Environment/Lighting.dat`: `sea_level` float at offset 18 (version ≥ 5),
  multiplied by 256.
- `Level.hierarchy`: the `Is_Sea_Level` volume's `Position.Y + Scale.Y/2`.

PEI: 25.600 and 25.601. The volume's centre (10.309) is not the surface; using
it floods or drains the coast.

## Level.hierarchy

Formatted key-value text (quoted strings, `{}` objects, `[]` arrays). Holds the
water volume, spawn/volume nodes, and the per-tile material lists. The parser
only needs `Coord`+`Materials` and the sea-level volume, but the file is the
authority for both.

## Zombie / nav bounds

`Environment/Bounds.dat`:

| Field | Type |
|---|---|
| version | u8 (1) |
| count | u8 |
| per bound | center 3 × f32, size 3 × f32 |

`Environment/Flags_Data.dat` holds the per-bound gameplay flags:

| Field | Type | Condition |
|---|---|---|
| version | u8 (5 on PEI) | |
| count | u8 | may exceed the bound count |
| difficulty | string | |
| max_zombies | u8 | version > 1 |
| spawn_zombies | bool | version > 2 |
| hyper_agro | bool | version ≥ 4 |
| max_boss_zombies | i32 | version ≥ 5 |

PEI ships 19 bounds and **20** flag entries: one orphan flag has no bound.
The loader keeps it and writes it back, otherwise the file is not
byte-identical. Bounds are XZ rectangles; Y is irrelevant to containment.

## Roads

`Environment/Roads.dat` is the material table:

| Field | Type |
|---|---|
| version | u8 (2) |
| count | u8 |
| per material | f32 width, f32 height, f32 depth, f32 offset, bool concrete |

`Environment/Paths.dat` holds the Bezier splines:

| Field | Type |
|---|---|
| version | u8 (6) |
| count | u16 |
| per road | u16 joints, u8 material, bool loop, GUID |
| per joint | f32×3 vertex, f32×3 tangent0, f32×3 tangent1, u8 mode, f32 offset, bool ignore_terrain |

PEI: `Roads.dat` 172 bytes (10 materials), `Paths.dat` 4,625 bytes (23 roads).
Both round-trip byte-identically.

## Navmesh

`Environment/Navigation_<N>.dat` is the baked RecastGraph:

| Field | Type |
|---|---|
| version | u8 |
| forced bounds center | 3 × f32 |
| forced bounds size | 3 × f32 |
| tileXCount, tileZCount | u8, u8 |
| per tile | u16 index count + u16 indices, u16 vertex count + 3 × i32 (millimetres) |

Tiles are z-major. Vertices are Int3 millimetres, so divide by 1000 for metres.
PEI: 19 flags, 42,642 triangles. The reader builds an XZ coverage raster at 4 m
cells; spawn validation checks against it.

## Opaque for now

`Foliage.blob`, `Level/Buildables.dat` and `Level/Visibility.dat` are read only
as counts/bytes or not at all. Foliage is tens of megabytes of per-chunk
instances. They are on the roadmap.

## Verification

| Check | Result |
|---|---|
| PEI / Washington / Russia objects | 0 trailing bytes |
| All 10 stock maps, `Objects.dat` write | byte-identical (v9, v11, v12) |
| PEI trees write | byte-identical |
| PEI spawns write | byte-identical |
| PEI heightmap PNG round-trip | 16/16 tiles identical |
| PEI splatmap paint | untouched 15/15 identical |
| Region formula | 24,882 objects, all match |

## Unknowns

- `Level/Buildables.dat` and `Level/Visibility.dat` are not documented here.
- `Environment/Nodes.dat` radius fields are normalised sliders, not metres.
- Object `placement_origin` values other than 0 have not been observed.
