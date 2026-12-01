"""Prefab OBJ parsing and CPU depth-buffer rasterization."""
from __future__ import annotations

import json
import math
import time
from pathlib import Path

import numpy as np


def material_alpha_settings(floats, name, texture):
    """Return Unity blend mode and alpha cutoff, inferring cutout only if mode is absent."""
    props = dict(floats.items() if hasattr(floats, "items") else (floats or []))
    cutoff = float(props.get("_Cutoff", 0.5))
    if "_Mode" in props:
        return int(props["_Mode"]), cutoff
    has_alpha = texture is not None and texture.ndim == 3 and texture.shape[2] == 4 and np.any(texture[:, :, 3] < 255)
    foliage = any(term in name.lower() for term in ("foliage", "leaf", "tree", "grass"))
    return (1 if has_alpha or foliage else 0), cutoff


def build_mesh_cache(install, cache_dir="out/mesh_cache", limit=None):
    """Extract local prefab meshes to a non-distributed NPZ cache."""
    import UnityPy

    from .prefabs import _asset_folders, _find_prefab, _local_matrix, _root_matrix, find_bundle

    started = time.perf_counter()
    bundles = Path(install) / "Bundles"
    bundle = find_bundle(bundles)
    if bundle is None:
        raise FileNotFoundError("masterbundle not found")
    env = UnityPy.load(str(bundle))
    keys = [(key, key.lower().replace("\\", "/")) for key in env.container]
    cache = Path(cache_dir)
    cache.mkdir(parents=True, exist_ok=True)
    index = {}

    def collect(go, matrix, parts):
        transform = None
        mesh = None
        renderer = None
        for item in go.m_Component:
            try:
                component = item.component.read()
                typ = type(component).__name__
                if typ == "Transform":
                    transform = component
                elif typ == "MeshFilter":
                    mesh = component.m_Mesh.read()
                elif typ == "MeshRenderer":
                    renderer = component
            except Exception:
                continue
        if mesh is not None:
            try:
                obj = mesh.export()
                if isinstance(obj, bytes):
                    obj = obj.decode("utf-8")
                vertices, uv, faces, groups = parse_obj(obj, with_groups=True)
                if len(faces):
                    # UnityPy OBJ export flips X and triangle winding for OBJ handedness.
                    vertices[:, 0] *= -1
                    faces = faces[:, [0, 2, 1], :]
                    vertices = (np.c_[vertices, np.ones(len(vertices))] @ matrix.T)[:, :3].astype(np.float32)
                    textures, modes, cutoffs = [], [], []
                    for mat_ptr in renderer.m_Materials if renderer is not None else []:
                        texture = np.empty((0, 0, 4), np.uint8)
                        mode, cutoff = 0, 0.5
                        try:
                            mat = mat_ptr.read()
                            props = mat.m_SavedProperties.m_TexEnvs
                            for name, value in (props.items() if isinstance(props, dict) else props):
                                if name == "_MainTex":
                                    from PIL import Image
                                    image = value.m_Texture.read().image.convert("RGBA")
                                    texture = np.asarray(image.resize((128, 128), Image.Resampling.BOX))
                                    break
                            mode, cutoff = material_alpha_settings(getattr(mat.m_SavedProperties, "m_Floats", []),
                                                                   getattr(mat, "m_Name", ""), texture)
                        except Exception:
                            pass
                        textures.append(texture)
                        modes.append(mode)
                        cutoffs.append(cutoff)
                    parts.append((vertices, uv, faces, groups, textures, modes, cutoffs))
            except Exception:
                pass
        if transform is not None:
            for child in transform.m_Children:
                try:
                    child_transform = child.read()
                    collect(child_transform.m_GameObject.read(), matrix @ _local_matrix(child_transform), parts)
                except Exception:
                    continue

    for guid, info in _asset_folders(bundles).items():
        if limit is not None and len(index) >= limit:
            break
        key, _ = _find_prefab(keys, info)
        if key is None:
            continue
        try:
            root = env.container[key].read()
            components = [c.component.read() for c in root.m_Component]
            root_transform = next(c for c in components if type(c).__name__ == "Transform")
            parts = []
            collect(root, _root_matrix(root_transform), parts)
            if parts:
                arrays = {"count": np.array(len(parts), dtype=np.int32)}
                for i, (v, uv, faces, groups, textures, modes, cutoffs) in enumerate(parts):
                    arrays.update({f"v{i}": v, f"uv{i}": uv, f"f{i}": faces, f"groups{i}": groups})
                    for j, texture in enumerate(textures):
                        arrays[f"tex{i}_{j}"] = texture
                        arrays[f"mode{i}_{j}"] = np.array(modes[j], np.int32)
                        arrays[f"cutoff{i}_{j}"] = np.array(cutoffs[j], np.float32)
                np.savez_compressed(cache / f"{guid}.npz", **arrays)
                index[guid] = {"parts": len(parts), "prefab": key}
        except Exception:
            continue
    with (cache / "index.json").open("w", encoding="utf-8") as fh:
        json.dump({"assets": index, "seconds": time.perf_counter() - started}, fh)
    return {"cached_meshes": len(index), "seconds": round(time.perf_counter() - started, 3)}


def parse_obj(text, with_groups=False):
    """Parse OBJ, preserving separate texture coordinates and triangulating faces."""
    vertices, uvs, faces, groups = [], [], [], []
    group = 0
    for line in text.splitlines():
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "v" and len(parts) >= 4:
            vertices.append([float(x) for x in parts[1:4]])
        elif parts[0] == "vt" and len(parts) >= 3:
            uvs.append([float(x) for x in parts[1:3]])
        elif parts[0] == "g" and len(parts) > 1 and parts[1].rsplit("_", 1)[-1].isdigit():
            group = int(parts[1].rsplit("_", 1)[-1])
        elif parts[0] == "f" and len(parts) >= 4:
            corners = []
            for part in parts[1:]:
                indices = part.split("/")
                vi = int(indices[0])
                vi = vi - 1 if vi > 0 else len(vertices) + vi
                ti = int(indices[1]) if len(indices) > 1 and indices[1] else 0
                ti = ti - 1 if ti > 0 else len(uvs) + ti if ti < 0 else -1
                if not 0 <= vi < len(vertices) or ti >= len(uvs):
                    raise ValueError("Invalid OBJ index")
                corners.append((vi, ti))
            for i in range(1, len(corners) - 1):
                faces.append([corners[0], corners[i], corners[i + 1]])
                groups.append(group)
    result = (np.asarray(vertices, dtype=np.float32).reshape(-1, 3),
              np.asarray(uvs, dtype=np.float32).reshape(-1, 2),
              np.asarray(faces, dtype=np.int32).reshape(-1, 3, 2))
    return (*result, np.asarray(groups, np.int32)) if with_groups else result


def transform_vertices(vertices, position, rotation, scale):
    """Unity-style Euler transformation (Z, X, Y) and world translation."""
    x, y, z = np.radians(rotation)
    sx, cx, sy, cy, sz, cz = math.sin(x), math.cos(x), math.sin(y), math.cos(y), math.sin(z), math.cos(z)
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return (vertices * np.asarray(scale)) @ (ry @ rx @ rz).T + np.asarray(position)


def proxy_box(minimum, maximum):
    """Build an eight-vertex AABB and its twelve two-sided triangles."""
    x0, y0, z0 = minimum
    x1, y1, z1 = maximum
    vertices = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
                         [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], np.float32)
    triangles = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7],
                          [0, 1, 5], [0, 5, 4], [3, 7, 6], [3, 6, 2],
                          [0, 4, 7], [0, 7, 3], [1, 2, 6], [1, 6, 5]], np.int32)
    faces = np.stack([triangles, np.full_like(triangles, -1)], axis=2)
    return vertices, faces


def proxy_geometry(is_tree, entry=None):
    if not is_tree:
        v, f = proxy_box(entry["min"], entry["max"]) if entry else proxy_box((-2.5, 0, -2.5), (2.5, 6, 2.5))
        return [(v, f, None)]
    trunk, trunk_faces = proxy_box((-0.35, 0, -0.35), (0.35, 4.5, 0.35))
    crown = np.array([[-2, 3, -2], [2, 3, -2], [2, 3, 2], [-2, 3, 2], [0, 8, 0]], np.float32)
    indices = np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4], [0, 2, 1], [0, 3, 2]], np.int32)
    faces = np.stack([indices, np.full_like(indices, -1)], axis=2)
    return [(trunk, trunk_faces, (99, 73, 48)), (crown, faces, None)]


def render_scene(image, terrain_depth, rays, cam, forward, right, up, fov, objects,
                 max_distance=250.0, max_triangles=500000, cache_dir="out/mesh_cache", object_colors=None,
                 bounds=None, tree_ids=None):
    """Composite available nearby cached meshes into a terrain depth buffer."""
    from .view3d import SUN

    height, width = image.shape[:2]
    depth = np.asarray(terrain_depth, dtype=np.float32).copy() * (rays @ forward).reshape(height, width)
    focal = height / (2 * math.tan(math.radians(fov) / 2))
    cache = Path(cache_dir)
    loaded = {}
    drawn = set()
    drawn_guids = set()
    tri_count = 0
    proxy_triangles = proxy_pixels = proxy_objects = skipped_proxies = budget_used = 0
    pixel_count = 0
    stats = {"occluded_pixels": 0, "alpha_cutout_pixels": 0, "transparent_pixels": 0}
    mesh_textures = set()
    rgba_textures = set()
    transparent = []
    for obj in sorted(objects, key=lambda item: np.linalg.norm(np.asarray(item.pos) - cam)):
        if np.linalg.norm(np.asarray(obj.pos) - cam) > max_distance:
            continue
        path = cache / f"{obj.guid}.npz"
        if path.is_file() and obj.guid not in loaded:
            try:
                with np.load(path, allow_pickle=False) as archive:
                    loaded[obj.guid] = {key: archive[key] for key in archive.files}
            except (ValueError, OSError):
                loaded[obj.guid] = None
        data = loaded.get(obj.guid)
        face_count = sum(len(data[f"f{i}"]) for i in range(int(data["count"]))) if data else 0
        proxy = not face_count or budget_used + face_count > max_triangles
        if proxy:
            entry = (bounds or {}).get("assets", {}).get(obj.guid)
            parts = proxy_geometry(id(obj) in (tree_ids or set()), entry)
            face_count = sum(len(faces) for _, faces, _ in parts)
            if budget_used + face_count > max_triangles:
                skipped_proxies += 1
                continue
        else:
            parts = [(data[f"v{i}"], data[f"f{i}"], None) for i in range(int(data["count"]))]
        budget_used += face_count
        obj_written = 0
        for part, (part_vertices, faces, proxy_color) in enumerate(parts):
            vertices = transform_vertices(part_vertices, obj.pos, obj.rot, obj.scale)
            rel = vertices - cam
            coords = np.stack([rel @ right, rel @ up, rel @ forward], axis=1)
            uvs = np.empty((0, 2), np.float32) if proxy else data[f"uv{part}"]
            groups = np.zeros(len(faces), dtype=np.int32) if proxy else data.get(
                f"groups{part}", np.zeros(len(faces), dtype=np.int32))
            for face, group in zip(faces, groups, strict=True):
                pts = coords[face[:, 0]]
                if np.all(pts[:, 2] < 0.1):
                    continue
                projected = np.empty_like(pts)
                safe_z = np.where(np.abs(pts[:, 2]) < 1e-6, 1e-6, pts[:, 2])
                projected[:, 0] = width / 2 + focal * pts[:, 0] / safe_z
                projected[:, 1] = height / 2 - focal * pts[:, 1] / safe_z
                projected[:, 2] = pts[:, 2]
                if np.all(pts[:, 2] >= 0.1) and (
                        np.all(projected[:, 0] < 0) or np.all(projected[:, 0] >= width)
                        or np.all(projected[:, 1] < 0) or np.all(projected[:, 1] >= height)):
                    continue
                cross = np.cross(pts[1] - pts[0], pts[2] - pts[0])
                mode = 0 if proxy else int(data.get(f"mode{part}_{group}", 0))
                cutoff = 0.5 if proxy else float(data.get(f"cutoff{part}_{group}", 0.5))
                if not proxy and mode != 1 and float(np.dot(cross, pts[0])) >= 0:
                    continue
                length = np.linalg.norm(cross)
                world_normal = right * cross[0] + up * cross[1] + forward * cross[2]
                light = 0.5 if length == 0 else 0.35 + 0.65 * max(0.0, float(np.dot(world_normal / length, SUN)))
                texture = np.empty((0, 0, 3), np.uint8) if proxy else data.get(
                    f"tex{part}_{group}", data.get(f"tex{part}", np.empty((0, 0, 3), np.uint8)))
                tex = texture if texture.size else None
                if tex is not None:
                    mesh_textures.add((obj.guid, part, int(group)))
                    if tex.shape[2] == 4:
                        rgba_textures.add((obj.guid, part, int(group)))
                uv = np.zeros((3, 2), dtype=np.float32)
                valid = face[:, 1] >= 0
                if len(uvs):
                    uv[valid] = uvs[face[valid, 1]]
                fallback = proxy_color or (object_colors or {}).get(obj.guid, {}).get(
                    "color", (40, 110, 55) if id(obj) in (tree_ids or set()) else (160, 160, 160))
                if mode in (2, 3):
                    transparent.append((float(pts[:, 2].mean()), projected, uv, tex, fallback,
                                        light, cutoff, id(obj), obj.guid, mode))
                    tri_count += 1
                    continue
                written = rasterize_triangle(image, depth, projected, uv, tex, fallback=fallback,
                                              light=light, stats=stats, fog=True, mode=mode, cutoff=cutoff)
                obj_written += written
                if proxy:
                    proxy_triangles += 1
                    proxy_pixels += written
                else:
                    tri_count += 1
        if obj_written:
            drawn.add(id(obj))
            if proxy:
                proxy_objects += 1
            else:
                drawn_guids.add(obj.guid)
                pixel_count += obj_written
    sorting_started = time.perf_counter()
    transparent.sort(key=lambda item: -item[0])
    sort_seconds = time.perf_counter() - sorting_started
    for _, projected, uv, tex, fallback, light, cutoff, obj_id, guid, mode in transparent:
        written = rasterize_triangle(image, depth, projected, uv, tex, fallback=fallback, light=light,
                                     stats=stats, fog=True, mode=mode, cutoff=cutoff)
        if written:
            drawn.add(obj_id)
            drawn_guids.add(guid)
            pixel_count += written
    return drawn, depth, {"mesh_objects": len(drawn) - proxy_objects, "triangles": tri_count + proxy_triangles,
                   "mesh_triangles": tri_count, "proxy_objects": proxy_objects,
                   "proxy_triangles": proxy_triangles, "proxy_pixels": proxy_pixels,
                   "skipped_proxies": skipped_proxies,
                   "mesh_pixels": pixel_count, "cached_meshes": len(loaded),
                   "mesh_textures_loaded": len(mesh_textures), "occluded_pixels": stats["occluded_pixels"],
                   "triangle_budget": max_triangles, "mesh_guids": sorted(drawn_guids),
                   "alpha_cutout_pixels": stats["alpha_cutout_pixels"],
                   "transparent_triangles": len(transparent), "transparent_pixels": stats["transparent_pixels"],
                   "textures_rgba_loaded": len(rgba_textures), "transparent_sort_seconds": sort_seconds}


def rasterize_triangle(color, depth, vertices, uv, texture=None, fallback=(160, 160, 160), near=0.1, light=1.0,
                       stats=None, fog=False, mode=0, cutoff=0.5):
    """Draw one camera-space triangle to RGB and forward-depth buffers.

    vertices are (screen x, screen y, forward depth); clips at near plane.
    Returns the number of depth-passing pixels.
    """
    polygon = [(np.asarray(p, dtype=float), np.asarray(t, dtype=float)) for p, t in zip(vertices, uv, strict=True)]
    clipped = []
    for i, (point, tex) in enumerate(polygon):
        prev, prev_uv = polygon[i - 1]
        inside, prev_inside = point[2] >= near, prev[2] >= near
        if inside != prev_inside:
            alpha = (near - prev[2]) / (point[2] - prev[2])
            q = prev + alpha * (point - prev)
            # Screen positions are perspective projected; interpolate homogeneous coordinates.
            q[:2] = (prev[:2] * prev[2] * (1 - alpha) + point[:2] * point[2] * alpha) / near
            clipped.append((q, prev_uv + alpha * (tex - prev_uv)))
        if inside:
            clipped.append((point, tex))
    if len(clipped) < 3:
        return 0
    written = 0
    for i in range(1, len(clipped) - 1):
        tri = [clipped[0], clipped[i], clipped[i + 1]]
        pts = np.array([v[0] for v in tri])
        texcoords = np.array([v[1] for v in tri])
        x0, y0 = np.maximum(np.floor(pts[:, :2].min(axis=0)).astype(int), 0)
        x1, y1 = np.minimum(np.ceil(pts[:, :2].max(axis=0)).astype(int), [color.shape[1] - 1, color.shape[0] - 1])
        if x1 < x0 or y1 < y0:
            continue
        x, y = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        ax, ay = pts[0, :2]
        bx, by = pts[1, :2]
        cx, cy = pts[2, :2]
        area = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(area) < 1e-8:
            continue
        a = ((by - cy) * (x - cx) + (cx - bx) * (y - cy)) / area
        b = ((cy - ay) * (x - cx) + (ax - cx) * (y - cy)) / area
        c = 1 - a - b
        inv_z = a / pts[0, 2] + b / pts[1, 2] + c / pts[2, 2]
        with np.errstate(divide="ignore", invalid="ignore"):
            z = 1 / inv_z
        region = depth[y0:y1 + 1, x0:x1 + 1]
        covered = (a >= 0) & (b >= 0) & (c >= 0) & (z >= near)
        mask = covered & (z < region)
        if stats is not None:
            stats["occluded_pixels"] += int(np.count_nonzero(covered & ~mask))
        if not mask.any():
            continue
        if texture is None:
            values = np.asarray(fallback, dtype=np.uint8)
            alpha_values = None
        else:
            uv_values = ((a[..., None] * texcoords[0] / pts[0, 2]
                          + b[..., None] * texcoords[1] / pts[1, 2]
                          + c[..., None] * texcoords[2] / pts[2, 2]) * z[..., None])
            uu = np.mod(uv_values[..., 0][mask], 1.0)
            vv = np.mod(uv_values[..., 1][mask], 1.0)
            sampled = texture[((1 - vv) * (texture.shape[0] - 1)).astype(int),
                              (uu * (texture.shape[1] - 1)).astype(int)]
            values = sampled[:, :3]
            alpha_values = sampled[:, 3].astype(np.float32) / 255 if sampled.shape[1] == 4 else None
            if mode in (1, 2, 3) and alpha_values is not None:
                keep = alpha_values >= cutoff if mode == 1 else alpha_values > 0
                if stats is not None and mode == 1:
                    stats["alpha_cutout_pixels"] += int(np.count_nonzero(~keep))
                indices = np.nonzero(mask)
                mask[indices[0][~keep], indices[1][~keep]] = False
                values = values[keep]
                alpha_values = alpha_values[keep]
                if not mask.any():
                    continue
        values = np.clip(values * light, 0, 255)
        if fog:
            amount = np.minimum(0.62, 1 - np.exp(-z[mask] / 5600.0))[:, None]
            values = values * (1 - amount) + np.array([178.5, 209.1, 234.6]) * amount
        canvas = color[y0:y1 + 1, x0:x1 + 1]
        if mode in (2, 3):
            alpha = alpha_values[:, None] if alpha_values is not None else 1.0
            values = values * alpha + canvas[mask].astype(np.float32) * (1 - alpha)
            if stats is not None:
                stats["transparent_pixels"] += int(mask.sum())
        else:
            region[mask] = z[mask]
        canvas[mask] = values.astype(np.uint8)
        written += int(mask.sum())
    return written
