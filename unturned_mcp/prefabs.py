"""Masterbundle'dan prefab AABB'leri: GUID -> yerel min/max/size.

UnityPy opsiyonel bir bagimliliktir. Yoksa araclar pivot profiline duser.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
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


def _xyz(value) -> tuple[float, float, float]:
    if hasattr(value, "x"):
        return float(value.x), float(value.y), float(value.z)
    return float(value[0]), float(value[1]), float(value[2])


def _add_box(mat: np.ndarray, center, extents, points: list[np.ndarray]) -> None:
    cx, cy, cz = _xyz(center)
    ex, ey, ez = _xyz(extents)
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                points.append(mat @ np.array([cx + sx * ex, cy + sy * ey,
                                              cz + sz * ez, 1.0]))


def _mesh_bounds(mat: np.ndarray, mesh, points: list[np.ndarray]) -> None:
    aabb = mesh.m_LocalAABB
    _add_box(mat, (aabb.m_Center.x, aabb.m_Center.y, aabb.m_Center.z),
             (aabb.m_Extent.x, aabb.m_Extent.y, aabb.m_Extent.z), points)


def _collect(go, mat: np.ndarray, mesh_points: list[np.ndarray],
             collider_points: list[np.ndarray]) -> None:
    t = None
    for c in go.m_Component:
        comp = c.component.read()
        name = type(comp).__name__
        if name == "Transform":
            t = comp
            continue
        if name == "MeshFilter" and hasattr(comp, "m_Mesh"):
            try:
                _mesh_bounds(mat, comp.m_Mesh.read(), mesh_points)
            except Exception:
                # Bazi prefablar Unity'nin varsayilan kaynaklarina (plane, cube)
                # referans veriyor; o parca atlanir, kalan mesh yeterli.
                continue
        elif name == "MeshCollider" and hasattr(comp, "m_Mesh"):
            with contextlib.suppress(Exception):
                _mesh_bounds(mat, comp.m_Mesh.read(), collider_points)
        elif name == "BoxCollider":
            center = getattr(comp, "m_Center", None) or (0.0, 0.0, 0.0)
            size = _xyz(getattr(comp, "m_Size", None) or (0.0, 0.0, 0.0))
            _add_box(mat, center, (size[0] / 2.0, size[1] / 2.0, size[2] / 2.0),
                     collider_points)
        elif name == "SphereCollider":
            center = getattr(comp, "m_Center", None) or (0.0, 0.0, 0.0)
            r = float(getattr(comp, "m_Radius", 0.0) or 0.0)
            _add_box(mat, center, (r, r, r), collider_points)
        elif name == "CapsuleCollider":
            center = getattr(comp, "m_Center", None) or (0.0, 0.0, 0.0)
            r = float(getattr(comp, "m_Radius", 0.0) or 0.0)
            half = float(getattr(comp, "m_Height", 0.0) or 0.0) / 2.0
            direction = int(getattr(comp, "m_Direction", 1) or 1)
            extents = [r, r, r]
            extents[direction] = max(half, r)
            _add_box(mat, center, extents, collider_points)
    if t is not None:
        for cp in t.m_Children:
            ct = cp.read()
            cg = ct.m_GameObject.read()
            _collect(cg, mat @ _local_matrix(ct), mesh_points, collider_points)


def _prefab_bounds(go) -> dict | None:
    root = None
    for c in go.m_Component:
        comp = c.component.read()
        if type(comp).__name__ == "Transform":
            root = comp
            break
    if root is None:
        return None
    mesh_points: list[np.ndarray] = []
    collider_points: list[np.ndarray] = []
    _collect(go, _root_matrix(root), mesh_points, collider_points)
    points = mesh_points or collider_points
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


SEASONAL_SUFFIXES = ("_xmas", "_hw", "_halloween", "_christmas", "_winter",
                     "_easter", "_valentine", "_summer", "_newyear")


def _folder_candidates(name: str) -> list[str]:
    """Tam ad, mevsim eki atilmis hali ve son hanesi kirpilmis varyant."""
    lower = name.lower()
    out = [lower]
    for suffix in SEASONAL_SUFFIXES:
        if lower.endswith(suffix):
            out.append(lower[: -len(suffix)])
            break
    if re.search(r"_\d\d$", lower):
        out.append(lower[:-1])
    unique: list[str] = []
    for candidate in out:
        if candidate not in unique:
            unique.append(candidate)
    return unique


def _find_prefab(lower_keys, info) -> tuple[str | None, str]:
    exact = f"/{info['rel']}/{info['prefab']}"
    key = next((k for k, lk in lower_keys if lk.endswith(exact)), None)
    if key:
        return key, "exact"
    candidates = _folder_candidates(info["name"])
    for index, name in enumerate(candidates):
        folder = f"/{name}/"
        key = next((k for k, lk in lower_keys
                    if folder in lk and lk.endswith(("object.prefab", "resource.prefab"))), None)
        if key:
            return key, "seasonal" if index else "folder"
    if len(candidates) > 1 and candidates[-1] != candidates[0]:
        base = re.escape(candidates[-1])
        pattern = re.compile(rf"/{base}\d/(?:object|resource)\.prefab$")
        key = next((k for k, lk in lower_keys if pattern.search(lk)), None)
        if key:
            return key, "prefix"
    return None, "missing"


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
        key, match = _find_prefab(lower_keys, info)
        if key is None:
            missing += 1
            continue
        try:
            bounds = _prefab_bounds(env.container[key].read())
        except Exception:
            bounds = None
        if bounds:
            bounds["prefab"] = key
            bounds["match"] = match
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
