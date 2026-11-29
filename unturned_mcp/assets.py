"""Bundle'lardaki .dat dosyalarindan GUID -> isim/tip indeksi."""
from __future__ import annotations

import contextlib
import json
import os
import time
from pathlib import Path

from . import paths


class AssetIndex:
    def __init__(self, install: Path | None = None, cache_path: str | None = None):
        self.install = install or paths.require_unturned()
        self.cache_path = cache_path or os.path.join(os.getcwd(), "out", "assetdb.json")
        self.assets: dict[str, dict] = {}

    # ------------------------------------------------------------------ build

    def build(self, force: bool = False) -> dict:
        if not force and self._load_cache():
            return {"cached": True, "count": len(self.assets), "path": self.cache_path}

        started = time.time()
        found: dict[str, dict] = {}
        for category in ("Objects", "Trees"):
            base = self.install / "Bundles" / category
            if not base.is_dir():
                continue
            for dat in base.rglob("*.dat"):
                if dat.name.lower() == "english.dat":
                    continue
                info = _read_asset(dat)
                if not info or not info["guid"]:
                    continue
                info["category"] = category
                found[info["guid"]] = info

        self.assets = found
        os.makedirs(os.path.dirname(self.cache_path), exist_ok=True)
        payload = {
            "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "install": str(self.install),
            "count": len(found),
            "assets": found,
        }
        with open(self.cache_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))
        return {
            "cached": False,
            "count": len(found),
            "seconds": round(time.time() - started, 2),
            "path": self.cache_path,
        }

    def _load_cache(self) -> bool:
        if not os.path.exists(self.cache_path):
            return False
        try:
            payload = json.load(open(self.cache_path, encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False
        if payload.get("install") != str(self.install):
            return False
        self.assets = payload.get("assets", {})
        return bool(self.assets)

    # ------------------------------------------------------------------ query

    def get(self, guid: str) -> dict | None:
        return self.assets.get(guid.replace("-", "").lower())

    def search(self, query: str, limit: int = 10, category: str | None = None) -> list[dict]:
        q = query.strip().lower()
        if not q:
            return []
        g = q.replace("-", "")
        if len(g) == 32 and all(c in "0123456789abcdef" for c in g):
            hit = self.assets.get(g)
            return [hit] if hit else []

        scored: list[tuple[float, dict]] = []
        for info in self.assets.values():
            if category and info.get("category", "").lower() != category.lower():
                continue
            name = (info.get("name") or "").lower()
            if not name:
                continue
            score = 0.0
            if name == q:
                score = 100
            elif name.startswith(q):
                score = 75
            elif q in name.split():
                score = 60
            elif f" {q}" in name:
                score = 55
            elif q in name:
                score = 35
            if score == 0:
                continue
            score -= len(name) / 200.0
            scored.append((score, info))
        scored.sort(key=lambda t: -t[0])
        return [info for _, info in scored[:limit]]


def _read_asset(path: Path) -> dict | None:
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return None
    guid = type_ = None
    legacy_id = None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("GUID "):
            guid = line[5:].strip().lower()
        elif line.startswith("Type "):
            type_ = line[5:].strip()
        elif line.startswith("ID "):
            with contextlib.suppress(ValueError):
                legacy_id = int(line[3:].strip())
        if guid and type_ is not None:
            break
    if not guid:
        return None

    english = path.with_name("English.dat")
    name = None
    if english.exists():
        for line in english.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            if line.startswith("Name "):
                name = line[5:].strip()
                break
    return {
        "guid": guid,
        "name": name or path.parent.name,
        "type": type_,
        "id": legacy_id,
        "path": str(path),
    }
