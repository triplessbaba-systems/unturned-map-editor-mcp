# Changelog

## 0.24.0

- `asset_thumbnail(guid, size=128)` extracts the first prefab material texture
  through UnityPy, caches it under `out/thumbnails/`, and falls back to a
  deterministic tile when the asset is unavailable.
- MCP image-content tool and CLI `thumbnail`.
- 112 tests passing, 1 skipped without U3DS (113 with the server).

## 0.23.0

- `package_map` copies a map into a workshop-ready folder, writes
  `Preview.png` and `package.json`, and reports object/tree asset dependencies.
- MCP `package_map` and CLI `package`; destination defaults to
  `out/workshop/<name>`, explicit destination allowed.
- 111 tests passing, 1 skipped without U3DS (112 with the server).

## 0.22.0

- Town zoning: commercial core, residential ring, industrial or military outer
  ring. Buildings carry `zone`; plans report `stats.zones`.
- `town_plan(..., zoning=True)` opts in; `map_design` enables it by default.
- Theme terms add industry/military asset searches with distinct fallback GUIDs.
- 109 tests passing, 1 skipped without U3DS (110 with the server).

## 0.21.0

- Foliage preview overlay: `render_textured(..., foliage=True)` draws nearby
  instances as depth-culled billboard tufts before meshes.
- Correct Foliage format edge cases: 32 m tiles and 65-byte interleaved
  matrix+flag records. PEI round-trip and a modified 30-instance map load in
  real U3DS with 0 errors.
- 108 tests passing, 1 skipped without U3DS (109 with the server).

## 0.20.1

- Persist command-bus summaries to `<map>/.ume/history.jsonl`: commit,
  rollback, undo and redo records with label, time, summary and counts.
  New sessions load the last 50 records; undo state remains in memory.
- 107 tests passing, 1 skipped without U3DS (108 with the server).

## 0.20.0

- Seed-based terrain synthesis: `terrain_generate` with `island`, `hills`,
  `mountains` and `flat` modes; deterministic fractal/ridged heightmaps.
- Four-layer biome splatmap (grass, dirt, rock, sand), normalized per texel.
- Heights quantized into raw 257×257 tiles; PEI island seed 123 amplitude 100
  saved and loaded in real U3DS with 0 errors (95.8 s).
- 106 tests passing, 1 skipped without U3DS (107 with the server).

## 0.19.0

- Read, write and edit `Foliage.blob` V1/V2: 64 m tiles, asset table, 16-float
  transforms and clear-when-baked flags.
- `foliage_info`, `foliage_scatter`, `foliage_clear`; scatter uses terrain
  validity, deterministic seed, scale/yaw and instance cap.
- PEI round-trip: 4,096 tiles, 667,254 instances, seven assets; re-serialized
  size 43,521,858 bytes. A modified PEI with 30 scattered grass instances loaded
  in real U3DS with 0 errors.
- 103 tests passing, 1 skipped without U3DS (104 with the server).

## 0.18.0

- Add simulated triangle-graph A* path checks over baked navmesh, with coverage and gap metrics.
- Expose `game_path_test` and the `path-test` command; no in-game bot is launched.

## 0.17.1

- Real U3DS acceptance passed: a generated map (`UME_AI`) loaded with 0 errors in
  a disposable dedicated-server copy; 52.8 s including copy and shutdown.
- Fix `Paths.dat` writing for roads without a road asset: write a 16-byte zero
  GUID instead of an empty GUID. The game rejected the empty payload in
  `River.readGUID` (`Source buffer is too small!`).
- Regression test for empty road-asset GUID round-trip.
- 95 tests passing locally with U3DS; CI runs 94 and skips the real-server case.

## 0.17.0

- Add isolated U3DS discovery and headless map-load test with structured logs.
- Report missing dedicated server honestly; real-game acceptance remains environment-dependent.

## 0.16.0

- Preserve RGBA prefab textures and material alpha mode/cutoff in mesh caches.
- Add depth-safe cutout and sorted transparent mesh blending.

## 0.15.1

- Render mesh and fallback object/tree geometry in the same per-pixel depth buffer.
- Apply the distance and triangle budgets to proxies and report skipped proxies.

## 0.15.0

- Add opt-in prefab mesh previews with UV sampling and a terrain-aware depth buffer.
- Cache local UnityPy OBJ exports and preserve submesh material slots.

## 0.14.0

- Add splat-weighted material-colour previews, camera presets and MCP image comparison.
- Index local landscape texture and prefab material averages with optional UnityPy.
- Report fallback counts and native resolution when output is upscaled.
- Sample local landscape textures in street/hill views and report dominant-material coverage.
- Support native-resolution rendering with an optimized top-camera ray step.

## 0.13.1

- Prefab bounds coverage 1,111 → 1,154 of 1,233 assets; PEI objects with a real
  AABB 4,015 → 4,319 of 4,329.
- Skip unreadable Unity default-resource meshes instead of discarding the whole
  prefab; fall back to Box/Sphere/Capsule/MeshCollider bounds when no mesh is
  readable.
- Match seasonal (`_XMAS`, `_HW`) and numeric variants to the base prefab when
  the exact folder is absent; cache records `match` (`exact`, `folder`,
  `seasonal`, `prefix`).
- 47 tests.

## 0.13.0

- Road graph from Bezier splines: endpoints, intersections, snapped endpoints,
  connected components, junctions, dead ends and near misses.
- `road_graph(points=...)` reports component/junction stats and whether given
  town centres sit on a road. `validate` now reports `road_components`,
  `road_junctions`, `road_dead_ends`, `road_near_misses`, `road_isolated` and
  adds disconnected/near-miss warnings.
- `road_connect(centers, apply=...)` plans connectors with terrain-aware A*:
  water and steep slopes cost more, routes simplify to 3–14 control points.
  `apply=true` adds them inside one transaction.
- Multi-town `map_design` uses the same connector planner instead of a straight
  chain, so generated towns form one road component.
- MCP surface 56 tools; 46 tests.

## 0.12.0

- Command bus: `edit_begin`, `edit_commit`, `edit_rollback`, `edit_undo`,
  `edit_redo`, `edit_history`. Every mutating MCP tool auto-commits when no
  transaction is open, so each edit is undoable by default.
- Diff covers objects (added/removed/moved), trees, spawns, roads, nav bounds,
  terrain height cells, splat tiles and holes; commit returns a compact summary
  such as `obje +22, agac +33, yol +2`.
- Undo/redo restores in-memory state and marks only changed collections dirty.
- `object_snap_ground` now uses prefab bounds (with pivot profile fallback);
  `town_apply` passes bounds as well.
- MCP surface 54 tools; 43 tests.

## 0.11.0

- Prefab bounds from `core.masterbundle` via UnityPy (MIT). 1,111 of 1,233
  object/tree assets resolved; PEI: 4,015 placed objects have real AABB.
- `prefab_bounds_build`, `prefab_bounds(guid)`; CLI `bounds`, `bounds-info`.
- `object_place`/`place_along_road`/town/design snap the prefab's `min.y` to
  the terrain instead of a median pivot when bounds are available.
- `validate` reports real bounds-vs-terrain counts.
- MCP surface grew to 48 tools; 39 tests.

## 0.10.0

- Design interview: `map_questions` returns the questions the agent should ask
  (survival/roleplay/arena, theme, size, players, towns, density, trees, coast,
  template, notes); MCP prompt `design_map` wires the flow.
- `map_design` turns a brief into a multi-town plan with connector roads;
  `map_build` clears the map and applies it.
- Theme-aware building search (civilian/military/industrial/rural/mixed).
- MCP surface grew to 46 tools; 37 tests.

## 0.9.0

- Town planner: `town_plan` builds a road network, building lots, streetlights,
  perimeter trees, a spawn and a zombie bound without touching the map.
- `town_apply` applies a plan; plans are plain JSON and can be edited by hand or
  by the model before applying. `newmap`'s road/fence loop stays separate.
- Deterministic layout from a seed; buildings face their road (0/90/180/270).
- MCP surface grew to 43 tools; 35 tests.

## 0.8.0

- Road-aware placement: `object_place_along_road` samples a road's Bezier
  spline by arc length and places objects on one or both sides, rotated to the
  tangent, offset from the centreline, with deterministic scale jitter.
- `newmap` now fences the generated road on both sides instead of a straight
  line.
- MCP surface grew to 41 tools; 34 tests.

## 0.7.0

- Navmesh reader for `Environment/Navigation_*.dat` (A* Pathfinding RecastGraph
  tiles, Int3 millimetres). PEI: 19 flags, 42,642 triangles.
- XZ coverage raster (4 m cells) and `navmesh_info` / `navmesh_coverage` tools.
- Validation warns when a player spawn sits off the baked navmesh.
- MCP surface grew to 40 tools; 33 tests.

## 0.6.0

- Terrain holes: `Landscape/Holes/*.bin` read/write (1 bit per 4 m cell,
  set = ground). `terrain_hole` opens or fills holes; untouched tiles stay
  byte-identical; holes render as dark cells in the top-down preview.
- MCP surface grew to 38 tools; 31 tests.

## 0.5.0

- Zombie/nav bounds: `Environment/Bounds.dat` and `Flags_Data.dat` read/write,
  byte-identical on PEI (19 bounds + 1 orphan flag entry).
- `nav_bounds`, `nav_add`, `nav_delete`; bounds render in the top-down preview.
- Validation warns when player spawns fall outside every bound.
- MCP surface grew to 37 tools; 29 tests.

## 0.4.0

- Road support: `Paths.dat` v6 reader/writer (byte-identical on PEI's 23 roads)
  and `Roads.dat` material table. `road_add`, `road_delete`, `road_list`,
  `road_materials`; roads render in the top-down preview.
- New maps clear roads along with objects, trees and spawns.
- MCP surface grew to 34 tools; 27 tests.

## 0.3.1

- Renamed the project to **Unturned Map Editor MCP**.
  Repository: `triplessbaba-systems/unturned-map-editor-mcp`.
  MCP server name: `unturned-map-editor`.
- Package distribution renamed to `unturned-map-editor-mcp`; Python import
  package stays `unturned_mcp`.

## 0.3.0

- Perspective 3D preview: software heightfield raycaster with terrain shading,
  water, fog, object/tree proxies and spawn markers (`render_view`).
- `look_at_map` returns the render as MCP image content, so the model receives
  pixels instead of a path.
- `verify` command: builds a synthetic map, edits it, saves, reopens,
  validates and renders both views in one run.
- MCP surface grew to 30 tools.

## 0.2.0

- Terrain writer: `raise/lower/smooth/flatten/set` brushes, 16-bit PNG
  import/export, atomic dirty-tile saves.
- Splatmap painting by material GUID, 8 layers, normalised weights.
- `Trees.dat` reader/writer (v8; v5/v6 read) and tree placement.
- `Spawns/Players.dat` reader/writer and `spawn_set`.
- `LevelMap.create`: blank map from a template.
- Pivot profile built from stock maps; `object_snap_ground`; pivot-aware
  `object_place`.
- `Objects.dat` v9 and v11 write support, legacy names preserved.
- `doctor` command: reads and round-trips every installed map.
- Synthetic map generator and hermetic tests; CI runs without the game.
- MCP surface grew from 16 to 28 tools.

## 0.1.0

- `Objects.dat` v12 reader/writer with byte-identical round-trip.
- Asset index, region grid, top-down renderer.
- MCP server with fork/place/move/delete/validate/save.
- Initial analysis in `ANALIZ.md`.
