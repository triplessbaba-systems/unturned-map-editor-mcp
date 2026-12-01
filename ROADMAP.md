# Roadmap

Full capability plan: [docs/MASTER_PLAN.md](docs/MASTER_PLAN.md).

Status: **v0.17.1 — usable editor core, real U3DS load verified.**

## Done

| Area | State |
|---|---|
| `Objects.dat` read/write | v9, v11, v12; byte-identical round-trip on 10 stock maps |
| `Trees.dat` read/write | v8 byte-identical; v5/v6 read (v6 upgrades to v8 on write) |
| `Spawns/Players.dat` read/write | v4 byte-identical |
| Landscape heightmaps | sculpt, PNG import/export, byte-identical PNG round-trip |
| Splatmaps | 8-layer paint by material GUID, untouched tiles byte-identical |
| Level.hierarchy | water level, per-tile material lists |
| Asset index | 1.233 object/tree assets, name search |
| Pivot profile | 575 assets from 7 maps; flags misplaced objects; snap tool |
| Map creation | template → blank map, spawn, terrain, trees, objects |
| Roads | `Paths.dat` v6 + material table; add/delete; rendered top-down |
| Zombie bounds | `Bounds.dat` + `Flags_Data.dat`; add/delete; spawn coverage |
| Terrain holes | 1-bit hole cells; open/fill cave entrances |
| Navmesh coverage | `Navigation_*.dat` parsed; spawn points checked against baked triangles |
| Road-aware placement | objects follow a spline: tangent yaw, offset, scale jitter |
| Town planner | JSON plan with roads, lots, buildings, lamps, trees, spawn, bound |
| Design interview | `map_questions` → brief → multi-town plan → `map_build` |
| Prefab bounds | masterbundle AABB; base snapping and bounds validation |
| Edit history | transaction, diff, undo/redo over objects, roads, nav and terrain |
| Road graph | A* connectors, junctions, components, dead ends, near misses |
| Textured render | material textures, splat coverage, native output |
| Mesh render | prefab OBJ cache, shared depth buffer, cutout/transparency |
| Headless U3DS | generated map loaded with 0 errors in 52.8 s |
| Validation | region, duplicate IDs, missing assets, spawns, pivot deviation |
| MCP server | 61 tools over stdio |
| Synthetic maps | generated without the game, used by CI |
| 3D preview | heightfield raycast, water, fog, object/tree proxies |
| One-command verify | build → edit → save → reopen → validate → render |

## Next

Detailed continuation notes: [docs/HANDOFF.md](docs/HANDOFF.md).

1. **Bot path test** — U3DS bot walk from spawn to town; stuck rate.
2. **Foliage.blob** — ground vegetation read/write and density.
3. **Road junction art** — intersection meshes or decals where splines cross.
4. **Docs site** — publish `docs/FORMAT.md` with per-version byte tables.

## Later

- Object batching / culling repairs.
- Foliage occupancy editing.
- Multi-map diff and merge.
- A small DSL for settlements and road networks. → basic planner shipped in 0.9.0

## Non-goals

- Generating or redistributing SDG assets.
- Replacing the in-game editor's navmesh baker.
- Shipping a “one click AAA map” button. The tool builds and checks; a human
  still decides what looks good.
