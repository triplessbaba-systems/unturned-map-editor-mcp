"""Isolated, conservative U3DS map-load acceptance checks."""
from __future__ import annotations

import contextlib
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from . import paths

EXECUTABLES = ("Unturned.exe", "Unturned_Headless.x86_64")
READY = re.compile(r"loading\s+level\s*:\s*100\s*%", re.I)
ERROR = re.compile(r"exception|failed to load|could not find|\binvalid\b|missing asset|error loading|map load fail", re.I)
MISSING = re.compile(r"missing asset|could not find.*asset|failed to (?:find|load).*asset", re.I)
WARNING = re.compile(r"\bwarn(?:ing)?\b", re.I)
NAME = re.compile(r"^[A-Za-z0-9 _-]{1,80}$")


def game_check():
    """Discover a separately installed dedicated server, not the normal client."""
    override = os.environ.get("UNTURNED_U3DS")
    candidates = [(Path(override), "env")] if override else []
    if not override:
        for root in paths._steam_roots():
            for name in ("U3DS", "Unturned Dedicated Server"):
                candidates.append((root / "steamapps" / "common" / name, "common path"))
    for candidate, source in candidates:
        executable = candidate if candidate.is_file() else next(
            (candidate / name for name in EXECUTABLES if (candidate / name).is_file()), None)
        if executable is None or executable.name.casefold() not in {name.casefold() for name in EXECUTABLES}:
            continue
        root = executable.parent.resolve()
        appid = root / "steam_appid.txt"
        if appid.is_file() and appid.read_text(encoding="utf-8", errors="replace").strip() == "304930":
            continue
        version = None
        for name in ("version.txt", "Version.txt"):
            version_file = root / name
            if version_file.is_file():
                with contextlib.suppress(OSError, UnicodeError):
                    version = version_file.read_text(encoding="utf-8").strip()[:128] or None
                break
        return {"installed": True, "executable": str(executable.resolve()), "version": version,
                "maps_dir": str(root / "Maps"), "logs_dir": str(root / "Logs"), "source": source}
    return {"installed": False, "executable": None, "version": None, "maps_dir": None,
            "logs_dir": None, "source": "env" if override else None,
            "note": "U3DS bulunamadi; SteamCMD app 1110390 kurun veya UNTURNED_U3DS ayarlayin."}


def parse_log(text):
    errors, warnings = [], []
    ready = False
    lines = text.splitlines()
    for number, line in enumerate(lines, 1):
        if READY.search(line):
            ready = True
        row = {"line": number, "text": line}
        if WARNING.search(line) and not re.search(r"\b(error|exception|failed)\b", line, re.I):
            warnings.append(row)
        elif ERROR.search(line):
            errors.append(row)
    return {"ready": ready, "errors": errors, "warnings": warnings, "tail": lines[-40:]}


def classify(parsed, *, timed_out=False, exit_code=None, ready_observed=False):
    if any(MISSING.search(row["text"]) for row in parsed["errors"]):
        return "missing_asset"
    if parsed["errors"]:
        return "load_error"
    if timed_out:
        return "timeout"
    if ready_observed and parsed["ready"]:
        return None
    if exit_code is not None:
        return "crash"
    return "unknown"


def build_command(executable, log_path, instance="ume_acceptance"):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", instance):
        raise ValueError("Gecersiz sunucu instance adi")
    return [str(executable), "-batchmode", "-nographics", "-OfflineOnly", "-logFile", str(log_path),
            f"+LanServer/{instance}"]


def _resolve_map(value, server_maps=None):
    candidate = Path(value)
    allowed = [Path.cwd().resolve()]
    if server_maps is not None:
        allowed.append(Path(server_maps).resolve())
    install = paths.find_unturned()
    if install is not None:
        allowed.extend([paths.maps_dir(install).resolve(), (paths.bundles_dir(install) / "Workshop" / "Maps").resolve()])
    if not candidate.is_absolute() and len(candidate.parts) == 1:
        if not NAME.fullmatch(value):
            raise ValueError("Gecersiz harita adi")
        candidates = [root / value for root in allowed]
    else:
        candidates = [candidate]
    for item in candidates:
        resolved = item.resolve()
        if not any(resolved.is_relative_to(root) for root in allowed):
            continue
        if (resolved / "Level" / "Objects.dat").is_file() and (resolved / "Level.dat").is_file():
            return resolved
    raise ValueError("Gecerli ve izin verilen harita klasoru bulunamadi")


def _stop_tree(proc):
    if os.name == "nt":
        if proc.poll() is None:
            try:
                subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                proc.kill()
            if proc.poll() is None:
                proc.kill()
    else:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
    proc.wait(timeout=10)


def _windows_job(proc):
    """Bind the launched tree to a kill-on-close Job Object on Windows."""
    import ctypes
    from ctypes import wintypes

    class BasicLimits(ctypes.Structure):
        _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64),
                    ("flags", wintypes.DWORD), ("min_working_set", ctypes.c_size_t),
                    ("max_working_set", ctypes.c_size_t), ("active_processes", wintypes.DWORD),
                    ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD),
                    ("scheduling", wintypes.DWORD)]

    class IoCounters(ctypes.Structure):
        _fields_ = [(name, ctypes.c_uint64) for name in
                    ("reads", "writes", "other", "read_bytes", "write_bytes", "other_bytes")]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [("basic", BasicLimits), ("io", IoCounters), ("process_memory", ctypes.c_size_t),
                    ("job_memory", ctypes.c_size_t), ("peak_process_memory", ctypes.c_size_t),
                    ("peak_job_memory", ctypes.c_size_t)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        raise ctypes.WinError(ctypes.get_last_error())
    limits = ExtendedLimits()
    limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
        error = ctypes.get_last_error()
        kernel.CloseHandle(job)
        raise ctypes.WinError(error)
    if not kernel.AssignProcessToJobObject(job, int(proc._handle)):
        error = ctypes.get_last_error()
        kernel.CloseHandle(job)
        raise ctypes.WinError(error)
    return kernel, job


def game_load_test(map_name, timeout=120.0):
    """Copy installation into a disposable sandbox; never write to installed Maps/Servers."""
    if not 0 < timeout <= 3600:
        raise ValueError("timeout 0 ile 3600 saniye arasinda olmali")
    if not isinstance(map_name, str) or not map_name or "\x00" in map_name:
        raise ValueError("Gecersiz harita")
    if not Path(map_name).is_absolute() and len(Path(map_name).parts) == 1 and not NAME.fullmatch(map_name):
        raise ValueError("Gecersiz harita adi")
    info = game_check()
    result = {"installed": info["installed"], "attempted": False, "success": False, "map": map_name,
              "seconds": 0.0, "exit_code": None, "errors": [], "warnings": [], "reason": "not_installed",
              "log": None, "command": [], "tail": [], "stopped_after_ready": False}
    if not info["installed"]:
        return result
    source = _resolve_map(map_name, info["maps_dir"])
    base = Path.cwd() / "out" / "game_test"
    install_root = Path(info["executable"]).parent.resolve()
    if base.resolve().is_relative_to(install_root) or base.resolve().is_relative_to(source):
        result.update(reason="unknown", errors=[{"line": 0,
                      "text": "Sandbox, sunucu veya harita klasorunun icinde olamaz."}])
        return result
    base.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    label = re.sub(r"[^A-Za-z0-9_-]", "_", source.name)[:48] or "map"
    run = base / f"{label}_{stamp}_{uuid4().hex[:8]}"
    run.mkdir()
    log_path = (run / "unity.log").resolve()
    stdout_path = (run / "stdout.log").resolve()
    combined_path = (run / "server.log").resolve()
    result["log"] = str(combined_path)

    def combined_logs():
        sections = []
        for path in (log_path, stdout_path):
            if path.is_file():
                content = path.read_text(encoding="utf-8", errors="replace")
                if content:
                    sections.append(f"--- {path.name} ---\n{content}")
        return "\n".join(sections)

    started = time.monotonic()
    # Keep the server copy in the short system temp path; pytest temp folders plus
    # U3DS's deep Bundles tree exceed Windows MAX_PATH on some machines.
    with tempfile.TemporaryDirectory(prefix="ume_", dir=tempfile.gettempdir()) as stage:
        stage_path = Path(stage)
        install = Path(info["executable"]).parent
        sandbox = stage_path / "u3ds"
        def ignore_root(directory, names):
            return {name for name in names if Path(directory) == install and name in {"Maps", "Servers", "Logs"}}
        shutil.copytree(install, sandbox, ignore=ignore_root)
        target_map = sandbox / "Maps" / "UME_Acceptance"
        target_map.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(source, target_map, ignore=shutil.ignore_patterns(".ume"))
        commands = sandbox / "Servers" / "ume_acceptance" / "Server" / "Commands.dat"
        commands.parent.mkdir(parents=True, exist_ok=True)
        commands.write_text("Map UME_Acceptance\nMaxPlayers 1\n", encoding="utf-8")
        command = build_command(sandbox / Path(info["executable"]).name, log_path)
        result["command"] = command
        try:
            with stdout_path.open("wb") as stdout:
                proc = subprocess.Popen(command, cwd=sandbox, stdin=subprocess.DEVNULL, stdout=stdout,
                                        stderr=subprocess.STDOUT, shell=False, start_new_session=os.name != "nt",
                                        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                result["attempted"] = True
                job = None
                try:
                    if os.name == "nt":
                        job = _windows_job(proc)
                except OSError:
                    _stop_tree(proc)
                    raise
                ready = False
                ready_at = None
                timed_out = False
                deadline = time.monotonic() + timeout
                try:
                    while proc.poll() is None:
                        raw = combined_logs()
                        parsed = parse_log(raw)
                        if parsed["errors"]:
                            break
                        if parsed["ready"] and ready_at is None:
                            ready_at = time.monotonic()
                        if ready_at is not None and time.monotonic() - ready_at >= 2.0:
                            ready = True
                            break
                        if time.monotonic() >= deadline:
                            timed_out = True
                            break
                        time.sleep(0.2)
                finally:
                    try:
                        if proc.poll() is not None:
                            ready = False
                        _stop_tree(proc)
                    finally:
                        if job is not None:
                            job[0].CloseHandle(job[1])
                result["exit_code"] = proc.returncode
            raw = combined_logs()
            combined_path.write_text(raw, encoding="utf-8")
            parsed = parse_log(raw)
            reason = classify(parsed, timed_out=timed_out, exit_code=result["exit_code"], ready_observed=ready)
            result.update(errors=parsed["errors"], warnings=parsed["warnings"], tail=parsed["tail"], reason=reason,
                          success=reason is None, stopped_after_ready=ready)
        except OSError as exc:
            result.update(reason="unknown", errors=[{"line": 0, "text": str(exc)}])
    result["seconds"] = round(time.monotonic() - started, 3)
    return result
