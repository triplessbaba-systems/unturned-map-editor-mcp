"""Masterbundle'dan prefab AABB'leri: GUID -> yerel min/max/size.

UnityPy opsiyonel bir bagimliliktir. Yoksa araclar pivot profiline duser.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import numpy as np

CACHE_DEFAULT = os.path.join(os.getcwd(), "out", "prefab_bounds.json")


def _quat_matrix(q) -> np.ndarray:
    x, y, z, w = q.x, q.y, q.z, q.w
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ], dtype=np.float64)


def _local_matrix(t) -> np.ndarray:
    m = np.eye(4)
    m[:3, :3] = _quat_matrix(t.m_LocalRotation) @ np.diag(
        [t.m_LocalScale.x, t.m_LocalScale.y, t.m_LocalScale.z])
    m[:3, 3] = [t.m_LocalPosition.x, t.m_LocalPosition.y, t.m_LocalPosition.z]
    return m


def _root_matrix(t) -> np.ndarray:
    """Kok konumunu yok say: prefab sahne koordinatinda yazilmis olabilir."""
    m = np.eye(4)
    m[:3, :3] = _quat_matrix(t.m_LocalRotation) @ np.diag(
        [t.m_LocalScale.x, t.m_LocalScale.y, t.m_LocalScale.z])
    return m


def _collect(go, mat: np.ndarray, points: list[np.ndarray]) -> None:
    t = None
    for c in go.m_Component:
        comp = c.component.read()
        name = type(comp).__name__
        if name == "Transform":
            t = comp
        if hasattr(comp, "m_Mesh"):
            mesh = comp.m_Mesh.read()
            aabb = mesh.m_LocalAABB
            cx, cy, cz = aabb.m_Center.x, aabb.m_Center.y, aabb.m_Center.z
            ex, ey, ez = aabb.m_Extent.x, aabb.m_Extent.y, aabb.m_Extent.z
            for sx in (-1, 1):
                for sy in (-1, 1):
                    for sz in (-1, 1):
                        points.append(mat @ np.array([cx + sx * ex, cy + sy * ey, cz + sz * ez, 1.0]))
    if t is not None:
        for cp in t.m_Children:
            ct = cp.read()
            cg = ct.m_GameObject.read()
            _collect(cg, mat @ _local_matrix(ct), points)


def _prefab_bounds(go) -> dict | None:
    root = None
    for c in go.m_Component:
        comp = c.component.read()
        if type(comp).__name__ == "Transform":
            root = comp
            break
    if root is None:
        return None
    points: list[np.ndarray] = []
    _collect(go, _root_matrix(root), points)
    if not points:
        return None
    arr = np.array([p[:3] for p in points])
    mn, mx = arr.min(axis=0), arr.max(axis=0)
    return {
        "min": [round(float(v), 3) for v in mn],
        "max": [round(float(v), 3) for v in mx],
        "size": [round(float(v), 3) for v in (mx - mn)],
    }


def _asset_folders(bundles: Path):
    out = {}
    for category, prefab in (("Objects", "object.prefab"), ("Trees", "resource.prefab")):
        base = bundles / category
        if not base.is_dir():
            continue
        for dat in base.rglob("*.dat"):
            if dat.name.lower() == "english.dat":
                continue
            try:
                text = dat.read_text(encoding="utf-8-sig", errors="replace")
            except OSError:
                continue
            guid = None
            for line in text.splitlines():
                if line.startswith("GUID "):
                    guid = line[5:].strip().lower()
                    break
            if not guid:
                continue
            rel = dat.parent.relative_to(bundles).as_posix().lower()
            out.setdefault(guid, {"rel": rel, "prefab": prefab, "name": dat.parent.name})
    return out


def find_bundle(bundles: Path) -> Path | None:
    direct = bundles / "core.masterbundle"
    if direct.exists():
        return direct
    candidates = sorted(bundles.rglob("*.masterbundle"), key=lambda p: -p.stat().st_size)
    return candidates[0] if candidates else None


def build_bounds(install, cache_path: str | None = None, limit: int | None = None) -> dict:
    try:
        import UnityPy
    except ImportError as exc:
        raise RuntimeError("UnityPy gerekli: python -m pip install UnityPy") from exc

    install = Path(install)
    bundles = install / "Bundles"
    bundle = find_bundle(bundles)
    if bundle is None:
        raise FileNotFoundError("masterbundle bulunamadi")
    assets = _asset_folders(bundles)
    if limit:
        assets = dict(list(assets.items())[:limit])

    started = time.time()
    env = UnityPy.load(str(bundle))
    keys = list(env.container.keys())
    lower_keys = [(k, k.lower()) for k in keys]

    result: dict[str, dict] = {}
    missing = 0
    for guid, info in assets.items():
        rel = info["rel"]
        exact = f"/{rel}/{info['prefab']}"
        key = next((k for k, lk in lower_keys if lk.endswith(exact)), None)
        if key is None:
            folder = f"/{info['name'].lower()}/"
            key = next((k for k, lk in lower_keys
                        if folder in lk and lk.endswith(".prefab")
                        and lk.endswith(("object.prefab", "resource.prefab"))), None)
        if key is None:
            missing += 1
            continue
        try:
            bounds = _prefab_bounds(env.container[key].read())
        except Exception:
            bounds = None
        if bounds:
            bounds["prefab"] = key
            result[guid] = bounds

    payload = {
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "bundle": str(bundle),
        "requested": len(assets),
        "count": len(result),
        "missing": missing,
        "seconds": round(time.time() - started, 1),
        "assets": result,
    }
    path = cache_path or CACHE_DEFAULT
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"))
    return {k: v for k, v in payload.items() if k != "assets"}


def load_bounds(cache_path: str | None = None) -> dict:
    path = cache_path or CACHE_DEFAULT
    if not os.path.exists(path):
        return {"assets": {}, "count": 0}
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"assets": {}, "count": 0}


def bounds_for(bounds: dict | None, guid: str) -> dict | None:
    if not bounds:
        return None
    return bounds.get("assets", {}).get(guid)


def place_height(bounds_entry: dict | None, terrain_y: float, scale_y: float) -> float | None:
    """Prefab tabanini zemine oturtacak Y."""
    if not bounds_entry:
        return None
    return terrain_y - bounds_entry["min"][1] * scale_y
