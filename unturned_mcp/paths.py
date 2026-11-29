"""Unturned kurulumunu ve harita klasorlerini bulur."""
from __future__ import annotations

import os
import re
from pathlib import Path

APP_ID = "304930"


def _steam_roots() -> list[Path]:
    roots: list[Path] = []
    env = os.environ.get("UNTURNED_PATH")
    if env:
        p = Path(env)
        roots.append(p.parent.parent.parent if p.name.lower() == "unturned" else p)
    for base in (
        Path(r"C:\Program Files (x86)\Steam"),
        Path(r"C:\Program Files\Steam"),
        Path(os.path.expanduser("~/.steam/steam")),
        Path(os.path.expanduser("~/Library/Application Support/Steam")),
    ):
        if base.exists():
            roots.append(base)

    for root in list(roots):
        vdf = root / "steamapps" / "libraryfolders.vdf"
        if not vdf.exists():
            continue
        try:
            text = vdf.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in re.finditer(r'"path"\s+"([^"]+)"', text):
            p = Path(m.group(1).replace("\\\\", "\\"))
            if p.exists():
                roots.append(p)

    seen: set[str] = set()
    uniq: list[Path] = []
    for r in roots:
        key = str(r).lower()
        if key not in seen:
            seen.add(key)
            uniq.append(r)
    return uniq


def find_unturned() -> Path | None:
    env = os.environ.get("UNTURNED_PATH")
    if env:
        p = Path(env)
        if (p / "Maps").is_dir():
            return p
        cand = p / "Unturned"
        if (cand / "Maps").is_dir():
            return cand
    for root in _steam_roots():
        cand = root / "steamapps" / "common" / "Unturned"
        if (cand / "Maps").is_dir():
            return cand
    return None


def require_unturned() -> Path:
    p = find_unturned()
    if p is None:
        raise RuntimeError(
            "Unturned kurulumu bulunamadi. UNTURNED_PATH ortam degiskenini kurulum klasorune ayarla."
        )
    return p


def maps_dir(install: Path | None = None) -> Path:
    return (install or require_unturned()) / "Maps"


def bundles_dir(install: Path | None = None) -> Path:
    return (install or require_unturned()) / "Bundles"


def workshop_dirs(install: Path | None = None) -> list[Path]:
    found: list[Path] = []
    for root in _steam_roots():
        d = root / "steamapps" / "workshop" / "content" / APP_ID
        if d.is_dir():
            found.append(d)
    return found


def list_maps(install: Path | None = None) -> list[Path]:
    base = maps_dir(install)
    if not base.is_dir():
        return []
    return sorted(p for p in base.iterdir() if p.is_dir() and (p / "Level" / "Objects.dat").exists())


def resolve_map(name_or_path: str) -> Path:
    """Harita adi veya tam yol; Level/Objects.dat iceren klasoru dondurur."""
    p = Path(name_or_path)
    if (p / "Level" / "Objects.dat").is_file():
        return p.resolve()
    for base in (maps_dir(), bundles_dir() / "Workshop" / "Maps"):
        cand = base / name_or_path
        if (cand / "Level" / "Objects.dat").is_file():
            return cand.resolve()
    raise FileNotFoundError(f"Harita bulunamadi: {name_or_path}")
