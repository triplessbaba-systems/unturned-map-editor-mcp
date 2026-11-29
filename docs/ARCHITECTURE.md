# Architecture

## The idea

An LLM should not write level bytes. It writes intent, and deterministic code
compiles that intent into the files the game already reads. Every layer has one
job:

```
design intent        (human + model)
      ↓
level model          LevelMap: objects, trees, spawns, terrain, splats
      ↓
writers              binary.py + version-gated serialisers
      ↓
game files           Objects.dat, Trees.dat, Players.dat, heightmaps, splatmaps
      ↑
validators + render  regions, GUIDs, assets, pivot profile, PNG
```

The MCP server exposes the middle layer. No tool accepts or returns raw bytes.

## Modules

| Module | Responsibility |
|---|---|
| `paths.py` | Steam library discovery, `UNTURNED_PATH`, map lookup |
| `binary.py` | `Reader`/`Writer` matching Unturned's `River` |
| `guids.py` | canonical GUID ↔ .NET mixed-endian bytes |
| `level.py` | `LevelMap`: open, edit, validate, save, fork, snapshot |
| `terrain.py` | heightmap mosaic, sampling, brushes, PNG, splat painting |
| `splat.py` | 256×256×8 weights, tile materials from `Level.hierarchy` |
| `trees.py` | `Trees.dat` v5–v8 reader, v8 writer |
| `spawns.py` | `Players.dat` v4 reader/writer |
| `assets.py` | GUID → name/type index over `Bundles/**/*.dat` |
| `pivot.py` | per-GUID median height above terrain, from stock maps |
| `render.py` | top-down hillshade + object/tree markers |
| `synthetic.py` | procedural map generator for tests and demos |
| `server.py` | MCP tools (stdio) |
| `cli.py` | same operations for humans and CI |

## Invariants

These are the rules that keep generated maps loadable.

1. **Region equals position.** Every object is stored in the 128 m region its
   X/Z falls into. Moving an object without re-bucketing makes it disappear
   during streaming.
2. **`available_instance_id` only grows.** It is a counter; reusing IDs makes
   new objects collide with old ones.
3. **GUIDs are converted.** Disk bytes are mixed-endian. The model holds the
   canonical string, and writers convert back.
4. **Version gates are explicit.** v9 has names, v11 adds palettes, v12 adds the
   culling bool. A writer emits only fields the file's version defines.
5. **Writes are atomic.** Temp file, fsync, `os.replace`. No partial saves.
6. **Snapshots track touched files.** Heightmap and splatmap tiles join the
   snapshot only after they are modified, not on every save.
7. **Unknown fields survive.** Legacy names, palettes, origins and culling flags
   are read and written back unchanged.

## Editing cycle

```
open/fork
  → edit (place/move/delete/tree/spawn/sculpt/paint)
  → validate   (regions, duplicates, assets, spawns, pivot)
  → render     (PNG preview)
  → save       (snapshot first, then atomic writes)
```

`fork` copies the whole map, so the installed original is never touched.
Snapshots live in `<map>/.ume/snapshots/<utc>_<label>/` with a manifest of the
files they contain.

## Validation

- **Structural:** region mismatch, duplicate instance IDs, outside world,
  outside terrain.
- **Asset:** every object/tree GUID resolves against the local asset index.
- **Spawn:** inside terrain, above water, not far below the surface.
- **Pivot:** per-GUID median delta from stock maps; deviation beyond a
  spread-aware threshold is reported. This is a heuristic, explicitly labelled
  as such: without prefab bounds it can flag a window on a wall or a bridge.

## Testing strategy

| Layer | How |
|---|---|
| Binary formats | byte-identical round-trip, stock maps (integration) |
| Synthetic map | build → edit → save → reopen → validate (no game needed) |
| MCP | real stdio client: `fork → place → tree → spawn → sculpt → validate → save` |
| Robustness | `doctor` scans every installed map and round-trips objects |

CI runs the synthetic suite and skips `integration` tests when no install is
present. The game itself is never required to merge a change.

## Adding a file format

1. Write the reader and record every version gate.
2. Write the writer and assert byte equality on a stock file.
3. Add it to `LevelMap` with its own dirty flag.
4. Add it to snapshots if it can be edited.
5. Add a synthetic fixture so CI can test it without the game.
6. Document the layout in `docs/FORMAT.md`.
