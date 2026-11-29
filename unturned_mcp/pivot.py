"""GUID basina pivot profili: obje Y'si ile zemin Y'si arasindaki farkin medyani.

Prefab pivotu her zaman taban degil. Bu profil, resmi haritalardaki binlerce
yerlesimden ampirik olarak "bu asset zemine gore normalde kac metre yukarida
durur" sorusunu cevaplar. Boylece masterbundle okumadan "havada mi" kontrolu
anlamli hale gelir.
"""
from __future__ import annotations

import json
import os
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

from . import paths


def build_profile(map_paths: list[Path], cache_path: str | None = None,
                  exclude: str | None = None, min_samples: int = 3) -> dict:
    from .level import LevelMap

    deltas: dict[str, list[float]] = defaultdict(list)
    used: list[str] = []
    for p in map_paths:
        if exclude and os.path.abspath(str(p)).lower() == os.path.abspath(exclude).lower():
            continue
        m = LevelMap.open(p)
        if m.terrain is None:
            continue
        used.append(m.name)
        for o in m.objects:
            h = m.terrain.sample(o.pos[0], o.pos[2])
            if h is None:
                continue
            deltas[o.guid].append(o.pos[1] - h)

    assets: dict[str, dict] = {}
    for guid, values in deltas.items():
        if len(values) < min_samples:
            continue
        arr = np.array(values)
        assets[guid] = {
            "n": int(arr.size),
            "median": round(float(np.median(arr)), 3),
            "p5": round(float(np.percentile(arr, 5)), 3),
            "p95": round(float(np.percentile(arr, 95)), 3),
        }

    payload = {
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "maps": used,
        "count": len(assets),
        "assets": assets,
    }
    if cache_path:
        os.makedirs(os.path.dirname(os.path.abspath(cache_path)), exist_ok=True)
        with open(cache_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))
    return payload


def load_profile(cache_path: str | None = None) -> dict:
    p = cache_path or os.path.join(os.getcwd(), "out", "pivot_stats.json")
    if not os.path.exists(p):
        return {"assets": {}, "count": 0}
    try:
        return json.load(open(p, encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"assets": {}, "count": 0}


def default_cache() -> str:
    return os.path.join(os.getcwd(), "out", "pivot_stats.json")


def build_from_installed(exclude: str | None = None) -> dict:
    return build_profile(paths.list_maps(), default_cache(), exclude=exclude)
