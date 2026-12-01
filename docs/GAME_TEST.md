# Headless U3DS map-load test

The dedicated server is separate from the Unturned client. Install U3DS from Steam
or SteamCMD (`app_update 1110390`), or set `UNTURNED_U3DS` to its directory or
executable. See the [official setup](https://docs.smartlydressedgames.com/en/stable/servers/steamcmd.html).

```bash
python -m unturned_mcp.cli game-check
python -m unturned_mcp.cli game-load PEI --timeout 120
```

`game_check` looks in the override or Steam library `U3DS` and `Unturned Dedicated
Server` directories. The installed client alone is not considered U3DS. A missing
server produces `installed=false`, `attempted=false`, and `reason=not_installed`:
**U3DS yoksa game acceptance yapılmadı.** The real U3DS load path and runtime have
not yet been verified on the development machine.

Each run creates `out/game_test/<map>_<timestamp>_<id>/`, copies the dedicated
installation into a disposable subdirectory, and copies the selected map to
`Maps/UME_Acceptance`. It writes `Servers/ume_acceptance/Server/Commands.dat` with
that map and one player. Installed files are not edited. The disposable server copy
and map are removed afterward; logs remain in the run directory. Setup copy time
is included in `seconds`; the timeout begins after process start.

The command is an argument list, not a shell command:

```text
<sandbox>/Unturned.exe -batchmode -nographics -OfflineOnly -logFile <run>/unity.log +LanServer/ume_acceptance
```

The installed client's `ServerHelper.bat`/`ExampleServer.bat` corroborate the
headless flags and LAN server syntax; the dedicated installation itself and its
log lines could not be inspected here. `Loading level: 100%` is the documented
U3DS completion marker. The process must remain running for two seconds after the
marker; logs are checked for errors during that window. The returned `server.log`
combines Unity and process output with line numbers in the parsed findings.
`stopped_after_ready=true` indicates the reported exit code follows an
intentional test shutdown rather than a natural exit.
A successful result means no matching error was observed in this bounded window,
not that later errors cannot occur. `timeout`, `crash`, `load_error`, `missing_asset`,
`not_installed`, and `unknown` are reported separately; warnings are not errors.

On Windows the process is placed in a kill-on-close Job Object and terminated as a
tree; on POSIX a new process group is killed. Hermetic fake-process tests cover
timeouts, early exit, ready/error logs and cleanup. Real game load and its startup
timing remain unmeasured until U3DS is installed. Bot traversal is not included.
