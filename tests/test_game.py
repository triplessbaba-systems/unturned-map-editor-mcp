"""U3DS discovery, conservative log classification, and isolated process tests."""
import subprocess
import sys
from pathlib import Path

import pytest

from unturned_mcp import game
from unturned_mcp.synthetic import build_map


def test_discovery_explicit_env(tmp_path, monkeypatch):
    monkeypatch.setenv("UNTURNED_U3DS", str(tmp_path))
    assert not game.game_check()["installed"]
    exe = tmp_path / "Unturned.exe"
    exe.touch()
    result = game.game_check()
    assert result["installed"] and result["source"] == "env"
    assert result["executable"] == str(exe.resolve())
    (tmp_path / "version.txt").write_text("3.25.1", encoding="utf-8")
    assert game.game_check()["version"] == "3.25.1"
    monkeypatch.setenv("UNTURNED_U3DS", str(exe))
    assert game.game_check()["installed"]
    (tmp_path / "steam_appid.txt").write_text("304930", encoding="utf-8")
    assert not game.game_check()["installed"]


@pytest.mark.parametrize(("text", "reason"), [
    ("Loading level: 100%\n", None),
    ("Warning: missing asset maybe\nLoading level: 100%\n", None),
    ("Failed to load asset X\n", "missing_asset"),
    ("NullReferenceException: broken\n", "load_error"),
    ("Error loading map\n", "load_error"),
])
def test_log_classification(text, reason):
    parsed = game.parse_log(text)
    assert game.classify(parsed, ready_observed=True) == reason
    if parsed["errors"]:
        assert parsed["errors"][0]["line"] == 1 and parsed["errors"][0]["text"]
    if "Warning:" in text:
        assert len(parsed["warnings"]) == 1


def test_timeout_and_early_exit_classification():
    parsed = game.parse_log("starting\n")
    assert game.classify(parsed, timed_out=True, exit_code=-1) == "timeout"
    assert game.classify(parsed, exit_code=0) == "crash"
    assert game.classify(parsed) == "unknown"
    assert game.classify(game.parse_log("Loading level: 100%"), exit_code=0) == "crash"


def test_build_command_is_argument_list(tmp_path):
    command = game.build_command(tmp_path / "server folder" / "Unturned.exe", tmp_path / "server log.txt")
    assert isinstance(command, list) and command[0].endswith("Unturned.exe")
    assert "-batchmode" in command and "+LanServer/ume_acceptance" in command
    assert command[command.index("-logFile") + 1].endswith("server log.txt")
    with pytest.raises(ValueError):
        game.build_command("x", "y", "../bad")


def test_not_installed_is_never_success(tmp_path, monkeypatch):
    monkeypatch.setenv("UNTURNED_U3DS", str(tmp_path / "missing"))
    result = game.game_load_test("PEI", timeout=0.1)
    assert not result["installed"] and not result["attempted"] and not result["success"]
    assert result["reason"] == "not_installed"
    with pytest.raises(ValueError):
        game.game_load_test("PEI\nShutdown")


def test_map_path_must_be_in_scope(tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    build_map(str(tmp_path / "outside"), tiles=1)
    monkeypatch.chdir(workspace)
    monkeypatch.setattr(game.paths, "find_unturned", lambda: None)
    with pytest.raises(ValueError):
        game._resolve_map(str(tmp_path / "outside"))


def test_refuses_sandbox_inside_installation(tmp_path, monkeypatch):
    (tmp_path / "Unturned.exe").touch()
    build_map(str(tmp_path / "SYN"), tiles=1)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("UNTURNED_U3DS", str(tmp_path))
    result = game.game_load_test(str(tmp_path / "SYN"))
    assert not result["attempted"] and result["reason"] == "unknown"
    assert not (tmp_path / "out" / "game_test").exists()


@pytest.mark.parametrize(("script", "reason"), [
    ("import time; time.sleep(10)", "timeout"),
    ("import sys; sys.exit(7)", "crash"),
])
def test_process_timeout_and_early_exit(tmp_path, monkeypatch, script, reason):
    root = tmp_path / "server"
    root.mkdir()
    (root / "Unturned.exe").touch()
    monkeypatch.setenv("UNTURNED_U3DS", str(root))
    workspace = tmp_path / "work"
    workspace.mkdir()
    monkeypatch.chdir(workspace)
    build_map(str(workspace / "SYN"), tiles=1)
    monkeypatch.setattr(game, "build_command", lambda exe, log_path: [sys.executable, "-c", script])
    result = game.game_load_test(str(workspace / "SYN"), timeout=0.4)
    assert result["attempted"] and not result["success"] and result["reason"] == reason
    assert result["seconds"] < 8 and result["exit_code"] is not None
    assert not list(Path(result["log"]).parent.glob("server_*"))
    assert not (root / "Servers").exists() and not (root / "Maps").exists()


def test_process_command_uses_no_shell(tmp_path, monkeypatch):
    root = tmp_path / "server"
    root.mkdir()
    (root / "Unturned.exe").touch()
    monkeypatch.setenv("UNTURNED_U3DS", str(root))
    workspace = tmp_path / "work"
    workspace.mkdir()
    monkeypatch.chdir(workspace)
    build_map(str(workspace / "SYN"), tiles=1)
    monkeypatch.setattr(game, "build_command", lambda exe, log_path: [sys.executable, "-c", "pass"])
    original = subprocess.Popen
    calls = []

    def spy(*args, **kwargs):
        calls.append((args, kwargs))
        return original(*args, **kwargs)

    monkeypatch.setattr(game.subprocess, "Popen", spy)
    game.game_load_test(str(workspace / "SYN"), timeout=1)
    assert calls[0][1]["shell"] is False and isinstance(calls[0][0][0], list)


@pytest.mark.parametrize("error_on_stdout", [False, True])
def test_fake_server_ready_and_stdout_errors(tmp_path, monkeypatch, error_on_stdout):
    root = tmp_path / "server"
    root.mkdir()
    (root / "Unturned.exe").touch()
    monkeypatch.setenv("UNTURNED_U3DS", str(root))
    workspace = tmp_path / "work"
    workspace.mkdir()
    monkeypatch.chdir(workspace)
    build_map(str(workspace / "SYN"), tiles=1)

    def fake_command(exe, log_path):
        script = (f"from pathlib import Path; import time; Path({str(log_path)!r}).write_text("
                  "'Loading level: 100%\\n', encoding='utf-8'); "
                  + ("print('Failed to load asset FAKE', flush=True); " if error_on_stdout else "")
                  + "time.sleep(10)")
        return [sys.executable, "-c", script]

    monkeypatch.setattr(game, "build_command", fake_command)
    result = game.game_load_test(str(workspace / "SYN"), timeout=5)
    assert result["attempted"] and result["success"] is (not error_on_stdout)
    assert result["reason"] == ("missing_asset" if error_on_stdout else None)
    assert "Loading level: 100%" in Path(result["log"]).read_text(encoding="utf-8")
    assert not list(Path(result["log"]).parent.glob("server_*"))


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Job Object process tree test")
def test_timeout_terminates_spawned_child(tmp_path, monkeypatch):
    import ctypes
    from ctypes import wintypes

    root = tmp_path / "server"
    root.mkdir()
    (root / "Unturned.exe").touch()
    monkeypatch.setenv("UNTURNED_U3DS", str(root))
    workspace = tmp_path / "work"
    workspace.mkdir()
    monkeypatch.chdir(workspace)
    build_map(str(workspace / "SYN"), tiles=1)
    script = ("import subprocess,sys,time; "
              "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(30)']); "
              "print('CHILD_PID',p.pid,flush=True); time.sleep(30)")
    monkeypatch.setattr(game, "build_command", lambda exe, log_path: [sys.executable, "-c", script])
    result = game.game_load_test(str(workspace / "SYN"), timeout=1.5)
    assert result["reason"] == "timeout"
    line = next(line for line in result["tail"] if "CHILD_PID" in line)
    child_pid = int(line.split()[-1])
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x1000, False, child_pid)
    if handle:
        try:
            code = wintypes.DWORD()
            assert kernel.GetExitCodeProcess(handle, ctypes.byref(code)) and code.value != 259
        finally:
            kernel.CloseHandle(handle)


@pytest.mark.integration
@pytest.mark.skipif(not game.game_check()["installed"], reason="U3DS not installed")
def test_real_u3ds_generated_map(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    build_map(str(tmp_path / "SYN"), tiles=1)
    result = game.game_load_test(str(tmp_path / "SYN"))
    assert result["success"] and not result["errors"], result
