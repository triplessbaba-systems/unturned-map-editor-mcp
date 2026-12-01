# Terrain synthesis

`terrain_generate` replaces the heightmap mosaic and paints a four-layer biome
splatmap. It works on any opened map with a Landscape heightmap; it does not move
objects, roads, trees or spawns.

## Modes

| Mode | Character |
|---|---|
| `island` | radial coast mask + fractal detail + ridged hills; map edges go underwater |
| `hills` | fractal rolling terrain without a coast mask |
| `mountains` | ridged multifractal peaks |
| `flat` | sea level + 8 m plateau |

Parameters: `seed` (deterministic), `amplitude` (1–400 m), `biome` (bool).
The same seed and amplitude produce the same heights.

## Pipeline

- Five-octave value noise with bilinear interpolation; ridged noise for islands
  and mountains.
- Island mask uses a smoothstep coast and subtracts height near the map edge.
- Heights are quantized into each 257×257 raw heightmap tile, so save/reopen is
  exact.
- Biome splatmap uses 256×256 texels per 1024 m tile:
  - layer 0 grass: default
  - layer 1 dirt: moderate slope
  - layer 2 rock: steep slope or high elevation
  - layer 3 sand: near sea level
  - layers 4–7: zero
- All four used layers are normalized to 255 per texel.

## PEI test

`island`, seed 123, amplitude 100 on a PEI copy:

```text
tiles=16, splat_tiles=16, min=-10.39 m, max=112.74 m, sea=25.60 m
```

The saved map loaded in real U3DS with `success=true`, 0 errors, 95.8 s
(including the 1.7 GB server copy and shutdown). This validates heightmap and
splatmap serialization, not terrain aesthetics.

## Limits

- No hydraulic erosion, rivers, lakes or biome material selection by asset name;
  layer indices assume the template's material list.
- Existing objects/roads are not re-grounded or removed; a generated island can
  leave structures over water.
- The splat palette uses the first four layers, which may not match every custom
  landscape material set.
