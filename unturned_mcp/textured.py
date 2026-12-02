"""Deterministic splat-coloured perspective previews."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path

import numpy as np
from PIL import Image

from .view3d import _default_camera, render_view


def build_color_caches(install, out_dir="out"):
    """Index local game assets. Only averages and paths are written to the cache."""
    import UnityPy

    from .prefabs import _asset_folders, _find_prefab, find_bundle

    bundles = Path(install) / "Bundles"
    bundle = find_bundle(bundles)
    if bundle is None:
        raise FileNotFoundError("masterbundle not found")
    env = UnityPy.load(str(bundle))
    keys = [(k, k.lower().replace("\\", "/")) for k in env.container]
    by_suffix = {lower: key for key, lower in keys}
    texture_cache = {}
    landscape_textures = {}

    def average(pointer):
        texture = pointer.read()
        key = (getattr(pointer, "m_FileID", 0), pointer.path_id)
        if key not in texture_cache:
            image = texture.image.convert("RGB")
            texture_cache[key] = np.asarray(image.resize((1, 1), Image.Resampling.BOX))[0, 0].tolist()
        return texture_cache[key]

    landscape = {}
    for asset in (bundles / "Assets" / "Landscapes" / "Materials").rglob("*.asset"):
        data = asset.read_text(encoding="utf-8-sig", errors="replace")
        guid = re.search(r"\bGUID\s+([0-9a-fA-F]{32})", data)
        path = re.search(r"\bTexture\s*\{[^}]*\bPath\s+([^\r\n}]+)", data)
        if not guid or not path:
            continue
        suffix = path.group(1).strip().replace("\\", "/").lower()
        key = next((v for k, v in by_suffix.items() if k.endswith("/" + suffix)), None)
        if key:
            try:
                g = guid.group(1).lower()
                ptr = env.container[key]
                landscape[g] = {"color": average(ptr), "path": suffix}
                landscape_textures[g] = np.asarray(ptr.read().image.convert("RGB").resize((256, 256),
                                                                                         Image.Resampling.BOX))
            except Exception:
                continue

    def prefab_color(go):
        for component in go.m_Component:
            try:
                obj = component.component.read()
                if type(obj).__name__ in ("MeshRenderer", "SkinnedMeshRenderer"):
                    for mat_ptr in obj.m_Materials[:1]:
                        mat = mat_ptr.read()
                        properties = mat.m_SavedProperties.m_TexEnvs
                        for name, value in (properties.items() if isinstance(properties, dict) else properties):
                            if name == "_MainTex":
                                return average(value.m_Texture)
                if type(obj).__name__ == "Transform":
                    for child in obj.m_Children:
                        color = prefab_color(child.read().m_GameObject.read())
                        if color is not None:
                            return color
            except Exception:
                continue
        return None

    objects = {}
    for guid, info in _asset_folders(bundles).items():
        key, _ = _find_prefab(keys, info)
        if key:
            try:
                color = prefab_color(env.container[key].read())
                if color is not None:
                    objects[guid] = {"color": color, "prefab": key}
            except Exception:
                continue
    os.makedirs(out_dir, exist_ok=True)
    for name, data in (("landscape_materials.json", landscape), ("object_colors.json", objects)):
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as fh:
            json.dump({"bundle": str(bundle), "assets": data}, fh)
    np.savez_compressed(os.path.join(out_dir, "landscape_textures.npz"), **landscape_textures)
    return {"landscape": len(landscape), "objects": len(objects)}


def load_color_cache(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh).get("assets", {})
    except (OSError, ValueError):
        return {}


def fallback_color(guid: str) -> tuple[int, int, int]:
    digest = hashlib.sha256(guid.encode()).digest()
    return tuple(55 + value % 135 for value in digest[:3])


def sample_materials(terrain, x, z, material_colors=None, material_textures=None):
    colors = np.tile(np.array([0.34, 0.47, 0.27], np.float32), (len(x), 1))
    tx = np.floor(x / 1024).astype(np.int32)
    tz = np.floor(z / 1024).astype(np.int32)
    for (ix, iz), weights in terrain.splat_tiles.items():
        mask = (tx == ix) & (tz == iz)
        if not mask.any():
            continue
        sx = np.clip(((z[mask] - iz * 1024) / 4).astype(int), 0, 255)
        sy = np.clip(((x[mask] - ix * 1024) / 4).astype(int), 0, 255)
        guids = terrain.materials.get((ix, iz), [])
        palette = np.array([(material_colors or {}).get(guids[i], {}).get("color", (100, 120, 80))
                            if i < len(guids) else (100, 120, 80) for i in range(8)], np.float32) / 255
        w = weights[sx, sy].astype(np.float32)
        total = w.sum(axis=1, keepdims=True)
        if material_textures:
            blended = np.zeros((len(w), 3), np.float32)
            xx, zz = x[mask], z[mask]
            for i, guid in enumerate(guids[:8]):
                texture = material_textures.get(guid)
                if texture is None:
                    layer = palette[i]
                else:
                    h, width = texture.shape[:2]
                    u = (np.floor((xx - ix * 1024) / 1024 * width).astype(int) % width)
                    v = (np.floor((zz - iz * 1024) / 1024 * h).astype(int) % h)
                    layer = texture[v, u].astype(np.float32) / 255
                blended += w[:, i, None] * layer
        else:
            blended = w @ palette
        colors[mask] = np.where(total > 0, blended / np.maximum(total, 1), colors[mask])
    return colors


def material_coverage(terrain, x, z, material_colors=None):
    counts = {}
    tx = np.floor(x / 1024).astype(np.int32)
    tz = np.floor(z / 1024).astype(np.int32)
    for (ix, iz), weights in terrain.splat_tiles.items():
        mask = (tx == ix) & (tz == iz)
        if not mask.any():
            continue
        sx = np.clip(((z[mask] - iz * 1024) / 4).astype(int), 0, 255)
        sy = np.clip(((x[mask] - ix * 1024) / 4).astype(int), 0, 255)
        w = weights[sx, sy]
        valid = w.sum(axis=1) > 0
        dominant = np.argmax(w[valid], axis=1)
        guids = terrain.materials.get((ix, iz), [])
        for i, guid in enumerate(guids[:8]):
            n = int(np.count_nonzero(dominant == i))
            if n:
                counts[guid] = counts.get(guid, 0) + n
    # Denominator is all visible terrain hits, including missing or zero-weight tiles.
    total = len(x)
    return [{"guid": g, "pixels": n, "share": n / total if total else 0,
             "color": (material_colors or {}).get(g, {}).get("color", [100, 120, 80])}
            for g, n in sorted(counts.items(), key=lambda item: -item[1])]


def render_textured(level, out_path, camera="top", width=800, height=450, assets=None, bounds=None,
                    material_colors=None, object_colors=None, native=False, material_textures=None,
                    mesh=False, max_distance=250.0, max_triangles=500000,
                    foliage=False, foliage_distance=140.0, foliage_max=30000):
    if camera not in ("top", "street", "hill"):
        raise ValueError("camera must be top, street or hill")
    started = time.perf_counter()
    if width < 1 or height < 1:
        raise ValueError("width and height must be positive")
    if material_colors is None:
        material_colors = load_color_cache(os.path.join("out", "landscape_materials.json"))
    if object_colors is None:
        object_colors = load_color_cache(os.path.join("out", "object_colors.json"))
    if material_textures is None and camera != "top":
        try:
            with np.load(os.path.join("out", "landscape_textures.npz"), allow_pickle=False) as archive:
                material_textures = {key: archive[key] for key in archive.files}
        except (OSError, ValueError):
            material_textures = {}
    cam, target = _default_camera(level)
    if camera != "top":
        terrain = level.terrain
        if level.roads and level.roads[0].joints:
            pos = level.roads[0].joints[0].vertex
            x, z = pos[0], pos[2]
        elif level.spawns:
            x, _, z = level.spawns[0].pos
        else:
            x, z = target[0], target[2]
        y = terrain.sample(x, z) or 0.0
        cam = np.array([x, y + (1.7 if camera == "street" else 120), z], np.float32)
        target = np.array([x + 150, y + (3 if camera == "street" else 0), z + 100], np.float32)
    # Bound render cost at large output sizes.
    scale = 1.0 if native else min(1.0, 800 / width, 450 / height)
    rw, rh = max(1, int(width * scale)), max(1, int(height * scale))
    coverage = []
    def collect(t, x, z):
        coverage.extend(material_coverage(t, x, z, material_colors))
    foliage_options = None
    if foliage and camera != "top":
        from .foliage import load_foliage
        foliage_options = {"data": load_foliage(level), "max_distance": foliage_distance,
                           "max_instances": foliage_max}
    result = render_view(level, out_path, cam.tolist(), target.tolist(), rw, rh,
                         assets=assets, material_sampler=lambda t, x, z: sample_materials(
                             t, x, z, material_colors, material_textures if camera != "top" else None),
                         bounds=bounds, object_colors=object_colors, coverage_callback=collect,
                         mesh_options={"max_distance": max_distance, "max_triangles": max_triangles}
                         if mesh else None,
                         foliage_options=foliage_options,
                         step=36.0 if camera == "top" else 24.0,
                         max_dist=3000.0 if camera == "top" else 3600.0)
    if (rw, rh) != (width, height):
        with Image.open(out_path) as image:
            image.resize((width, height), Image.Resampling.LANCZOS).save(out_path)
    materials = {g for values in level.terrain.materials.values() for g in values}
    object_guids = {o.guid for o in level.objects} | {t.guid for t in level.trees}
    result.update(width=width, height=height, seconds=round(time.perf_counter() - started, 3),
                  native_width=rw, native_height=rh, upscaled=(rw, rh) != (width, height),
                  material_count=len(materials), textures_loaded=len(materials & material_colors.keys()),
                  textures_missing=len(materials - material_colors.keys()),
                  object_colors_loaded=len(object_guids & object_colors.keys()),
                  object_colors_missing=len(object_guids - object_colors.keys()),
                  meshes_loaded=result.get("cached_meshes", 0), preset=camera,
                  foliage_requested=foliage, foliage_distance=foliage_distance,
                  terrain_scale=1.0, texture_mode="average" if camera == "top" else "sample",
                  texture_fallbacks=len(materials - (material_textures or {}).keys()) if camera != "top" else 0,
                  material_coverage=coverage)
    return result


def compare_views(a_path, b_path, out_path):
    with Image.open(a_path) as a, Image.open(b_path) as b:
        a, b = a.convert("RGB"), b.convert("RGB")
        if a.size != b.size:
            raise ValueError("Images must have the same size")
        diff = float(np.abs(np.asarray(a, dtype=np.float32) - np.asarray(b, dtype=np.float32)).mean())
        result = Image.new("RGB", (a.width * 2, a.height))
        result.paste(a, (0, 0))
        result.paste(b, (a.width, 0))
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        result.save(out_path)
    return {"path": os.path.abspath(out_path), "mean_color_difference": diff}
