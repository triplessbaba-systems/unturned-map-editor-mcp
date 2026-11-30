# Roadmap

Full capability plan: [docs/MASTER_PLAN.md](docs/MASTER_PLAN.md).

Status: **v0.11.0 — usable editor core, not a finished map maker.**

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
| Validation | region, duplicate IDs, missing assets, spawns, pivot deviation |
| MCP server | 48 tools over stdio |
| Synthetic maps | generated without the game, used by CI |
| 3D preview | heightfield raycast, water, fog, object/tree proxies |
| One-command verify | build → edit → save → reopen → validate → render |

## Next

Detailed continuation notes: [docs/HANDOFF.md](docs/HANDOFF.md).

1. **Command bus** — transactions, diff, undo/redo.
2. **Road graph** — nodes, junctions, bridges, connectivity.
3. **Real render** — the software preview shows terrain and volumes; textures,
   meshes and lighting still need the Godot port or a screenshot bridge.
4. **In-game acceptance test** — launch the dedicated server headless against a
   generated map and fail on load errors.
5. **Docs site** — publish `docs/FORMAT.md` with per-version byte tables.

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
