# Headless U3DS map-load test

The dedicated server is separate from the Unturned client. Install U3DS from Steam
or SteamCMD (`app_update 1110390`), or set `UNTURNED_U3DS` to its directory or
executable. See the [official setup](https://docs.smartlydressedgames.com/en/stable/servers/steamcmd.html).
On the development machine U3DS was installed with:

```powershell
C:\steamcmd\steamcmd.exe +force_install_dir C:\steamcmd\u3ds +login anonymous `
  +app_update 1110390 validate +quit
$env:UNTURNED_U3DS = "C:\steamcmd\u3ds"
```

```bash
python -m unturned_mcp.cli game-check
python -m unturned_mcp.cli game-load PEI --timeout 120
```

`game_check` looks in the override or Steam library `U3DS` and `Unturned Dedicated
Server` directories. The installed client alone is not considered U3DS. A missing
server produces `installed=false`, `attempted=false`, and `reason=not_installed`:
**U3DS yoksa game acceptance yapılmadı.** A real run on 2026-12-01 loaded a
generated map with 0 errors; see below.

Each run creates `out/game_test/<map>_<timestamp>_<id>/`, copies the dedicated
installation into a disposable subdirectory, and copies the selected map to
`Maps/UME_Acceptance`. The server copy is staged in the short system temp directory
rather than under the run folder; pytest/deep U3DS bundle paths otherwise exceed
Windows `MAX_PATH`. It writes `Servers/ume_acceptance/Server/Commands.dat` with
the selected map and one player. Installed files are not edited. The disposable
server copy and map are removed afterward; logs remain in the run directory.
Setup copy time is included in `seconds`; the timeout begins after process start.

The command is an argument list, not a shell command:

```text
<sandbox>/Unturned.exe -batchmode -nographics -OfflineOnly -logFile <run>/unity.log +LanServer/ume_acceptance
```

The installed client's `ServerHelper.bat`/`ExampleServer.bat` corroborate the
headless flags and LAN server syntax. The dedicated installation was inspected and
the same command ran successfully. `Loading level: 100%` is the U3DS completion
marker. The process must remain running for two seconds after the marker; logs are
checked for errors during that window. The returned `server.log` combines Unity and
process output with line numbers in the parsed findings.
`stopped_after_ready=true` indicates the reported exit code follows an intentional
test shutdown rather than a natural exit.
A successful result means no matching error was observed in this bounded window,
not that later errors cannot occur. `timeout`, `crash`, `load_error`, `missing_asset`,
`not_installed`, and `unknown` are reported separately; warnings are not errors.

## First real run

On 2026-12-01, U3DS 1110390 (1.74 GB) was installed to `C:\steamcmd\u3ds`. A
generated `UME_AI` map (32 roads) was loaded in the disposable copy:

```json
{"installed": true, "attempted": true, "success": true, "reason": null,
 "exit_code": 1, "seconds": 52.781, "errors": 0, "warnings": 108,
 "stopped_after_ready": true}
```

The first attempt failed at `Loading level: 21%` with
`ArgumentException: Source buffer is too small!` in `River.readGUID`. Generated
roads with no `RoadAsset` were written with an empty GUID payload; the game expects
a 16-byte GUID. `write_paths` now writes `b"\x00" * 16` for those roads, and the
regression test `test_road_without_asset_writes_zero_guid` covers it. The rerun
reached `Loading level: 100%` with 0 parsed errors. The nonzero exit code follows
the intentional test shutdown (`stopped_after_ready=true`).

On Windows the process is placed in a kill-on-close Job Object and terminated as a
tree; on POSIX a new process group is killed. Hermetic fake-process tests cover
timeouts, early exit, ready/error logs and cleanup. Bot traversal is not included.
