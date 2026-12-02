# Roadmap

Full capability plan: [docs/MASTER_PLAN.md](docs/MASTER_PLAN.md).

Status: **v0.24.0 — usable editor core, U3DS verified, terrain/foliage/zoning/workshop/thumbnails.**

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
| Foliage | V1/V2 read/write, scatter/clear, PEI 667k instances |
| Foliage preview | depth-culled billboard tufts in street/hill renders |
| Terrain synthesis | island/hills/mountains/flat + biome splat, U3DS loaded |
| Zoning | commercial core, residential ring, industrial/military outer |
| Workshop package | copy, Preview.png, package.json, asset dependencies |
| Asset thumbnail | first material texture via UnityPy, cached, fallback tile |
| Validation | region, duplicate IDs, missing assets, spawns, pivot deviation |
| MCP server | 66 tools over stdio |
| Synthetic maps | generated without the game, used by CI |
| 3D preview | heightfield raycast, water, fog, object/tree proxies |
| One-command verify | build → edit → save → reopen → validate → render |

## Next

Detailed continuation notes: [docs/HANDOFF.md](docs/HANDOFF.md).

1. **Volumes/lighting/weather** — safezone, arena, water, fog, day cycle.
2. **Real bot path test** — U3DS plugin/client walk.
3. **Map size conversion** — Small/Medium/Large.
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
