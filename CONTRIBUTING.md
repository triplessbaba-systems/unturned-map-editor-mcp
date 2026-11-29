# Contributing

## Setup

```powershell
git clone https://github.com/triplessbaba-systems/unturned-map-editor-mcp.git
cd unturned-map-editor-mcp
python -m venv .venv
.venv\Scripts\activate
python -m pip install -e ".[dev]"
```

Unturned is optional for development. The synthetic tests build their own map
and run anywhere. Tests marked `integration` need a real install and skip when
`Unturned/Maps` is missing.

## Tests

```powershell
python -m pytest -q                     # everything that can run here
python -m pytest -m "not integration"   # CI path, no game needed
python -m pytest -m integration         # only game-backed tests
python tests\mcp_smoke.py               # real MCP stdio round-trip (game needed)
python -m unturned_mcp.cli doctor       # scan every installed map
```

## Rules

1. **No game content.** Never commit `.heightmap`, `.splatmap`, `.dat`,
   `.unity3d`, masterbundles, extracted textures or screenshots of SDG maps.
   `out/` is generated and ignored.
2. **Round-trip first.** Every format change needs a byte-identical round-trip
   test, synthetic or integration. A writer that "looks right" is not enough.
3. **Do not break older versions.** `Objects.dat` v9, v11 and v12 are supported.
   A new field must be gated by its savedata version.
4. **Keep the MCP surface semantic.** Tools take GUIDs, coordinates and names.
   Raw bytes stay inside `unturned_mcp/`.
5. **Integration tests stay opt-in.** Mark them `@pytest.mark.integration` and
   skip when the install is absent.
6. **No absolute paths in code.** Use `paths.py` and `UNTURNED_PATH`.

## Pull request checklist

- [ ] `python -m pytest -m "not integration"` passes
- [ ] `ruff check .` passes
- [ ] New behaviour has a test
- [ ] `MCP.md` and `docs/FORMAT.md` updated if the surface or a format changed
- [ ] No `out/`, no game assets, no credentials

## Commit style

Short imperative subject, then a body explaining the format or behaviour that
changed. Example:

```
objects: preserve legacy name for v9 round-trip

v9 records carry a name string between the legacy id and the GUID. The reader
dropped it, so writing a v9 map lost 6 bytes per object and desynced the file.
```

## Reporting format bugs

Include the map name, game version, the file, its size, and the output of
`python -m unturned_mcp.cli doctor`. Do not attach the map file itself.
