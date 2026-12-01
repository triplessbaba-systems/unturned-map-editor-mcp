"""Perspektif onizleme: heightmap raycast + obje/agac/spawn proksileri.

Oyunun kendi render'i degil; ama ajanin haritayi uc boyutlu gormesini saglar:
tepe, vadi, kiyi, su, obje kutleleri ve agaclar. Saf numpy + Pillow.
"""
from __future__ import annotations

import math
import os

import numpy as np
from PIL import Image, ImageDraw

from .terrain import CELL_M

SUN = np.array([-0.45, 0.78, -0.42], dtype=np.float32)
SUN /= np.linalg.norm(SUN)

TYPE_SIZE = {
    "Large": (11.0, 13.0),
    "Medium": (6.0, 7.0),
    "Small": (2.5, 3.0),
    "Resource": (4.0, 8.0),
}
TYPE_COLOR = {
    "Large": (214, 108, 64, 235),
    "Medium": (226, 160, 70, 230),
    "Small": (170, 170, 160, 210),
    "Resource": (40, 120, 60, 215),
}
TREE_COLOR = (34, 104, 52, 225)
SPAWN_COLOR = (60, 230, 255, 240)


def _norm(v: np.ndarray) -> np.ndarray:
    return v / max(1e-9, float(np.linalg.norm(v)))


def _basis(cam: np.ndarray, target: np.ndarray):
    f = _norm(target - cam)
    up = np.array([0.0, 1.0, 0.0], dtype=np.float32)
    if abs(float(np.dot(f, up))) > 0.999:
        up = np.array([0.0, 0.0, 1.0], dtype=np.float32)
    r = _norm(np.cross(f, up))
    u = np.cross(r, f)
    return f.astype(np.float32), r.astype(np.float32), u.astype(np.float32)


def _heights(terrain, x: np.ndarray, z: np.ndarray):
    h = terrain.heights
    rows, cols = h.shape
    u = (x - terrain.origin_x) / CELL_M
    v = (z - terrain.origin_z) / CELL_M
    inside = (u >= 0) & (u < cols - 1) & (v >= 0) & (v < rows - 1)
    uc = np.clip(u, 0, cols - 2)
    vc = np.clip(v, 0, rows - 2)
    x0 = np.floor(uc).astype(np.int32)
    z0 = np.floor(vc).astype(np.int32)
    fx = (uc - x0).astype(np.float32)
    fz = (vc - z0).astype(np.float32)
    h00 = h[z0, x0]
    h10 = h[z0, x0 + 1]
    h01 = h[z0 + 1, x0]
    h11 = h[z0 + 1, x0 + 1]
    out = (h00 * (1 - fx) * (1 - fz) + h10 * fx * (1 - fz)
           + h01 * (1 - fx) * fz + h11 * fx * fz)
    return out.astype(np.float32), inside


def _default_camera(level) -> tuple[np.ndarray, np.ndarray]:
    xs = [o.pos[0] for o in level.objects] + [t.pos[0] for t in level.trees]
    zs = [o.pos[2] for o in level.objects] + [t.pos[2] for t in level.trees]
    if not xs and level.terrain is not None:
        th, tw = level.terrain.heights.shape
        xs = [level.terrain.origin_x, level.terrain.origin_x + (tw - 1) * CELL_M]
        zs = [level.terrain.origin_z, level.terrain.origin_z + (th - 1) * CELL_M]
    if not xs:
        return np.array([600.0, 600.0, 600.0], np.float32), np.array([0.0, 0.0, 0.0], np.float32)
    cx = (min(xs) + max(xs)) / 2.0
    cz = (min(zs) + max(zs)) / 2.0
    obj_span = max(max(xs) - min(xs), max(zs) - min(zs))
    terrain_span = 0.0
    if level.terrain is not None:
        th, tw = level.terrain.heights.shape
        terrain_span = max((tw - 1) * CELL_M, (th - 1) * CELL_M)
    if terrain_span and obj_span < terrain_span * 0.2:
        span = max(terrain_span * 0.6, 700.0)
    else:
        span = max(obj_span, 700.0)
    sea = level.terrain.sea_level if level.terrain and level.terrain.sea_level is not None else 20.0
    center_h = level.terrain.sample(cx, cz) if level.terrain is not None else None
    target_y = max(center_h if center_h is not None else sea, sea) + span * 0.02
    hmax = float(np.max(level.terrain.heights)) if level.terrain is not None else target_y
    target = np.array([cx, target_y, cz], np.float32)
    cam = np.array([cx + span * 0.34, max(target_y + span * 0.25, hmax + 60.0),
                    cz + span * 0.46], np.float32)
    return cam, target


def render_view(level, out_path: str, camera=None, target=None,
                width: int = 640, height: int = 360, fov: float = 65.0,
                assets=None, step: float = 24.0, max_dist: float = 3600.0,
                material_sampler=None, bounds=None, object_colors=None, coverage_callback=None,
                mesh_options=None) -> dict:
    terrain = level.terrain
    if terrain is None:
        raise ValueError("Bu haritada Landscape heightmap yok; 3D view uretilemiyor.")

    cam = np.array(camera, dtype=np.float32) if camera else None
    tgt = np.array(target, dtype=np.float32) if target else None
    if cam is None or tgt is None:
        dc, dt = _default_camera(level)
        cam = dc if cam is None else cam
        tgt = dt if tgt is None else tgt

    f, r, u = _basis(cam, tgt)
    tanf = math.tan(math.radians(fov) / 2.0)
    aspect = width / height

    xs = np.linspace(-1.0, 1.0, width, dtype=np.float32)
    ys = np.linspace(1.0, -1.0, height, dtype=np.float32)
    dirs = (f[None, None, :]
            + r[None, None, :] * (xs * tanf * aspect)[None, :, None]
            + u[None, None, :] * (ys * tanf)[:, None, None])
    dirs /= np.linalg.norm(dirs, axis=2, keepdims=True)
    dflat = dirs.reshape(-1, 3)
    n_pix = dflat.shape[0]

    dist = np.full(n_pix, np.inf, dtype=np.float32)
    active = np.ones(n_pix, dtype=bool)
    t = np.full(n_pix, 8.0, dtype=np.float32)

    max_h = float(np.nanmax(terrain.heights))
    if cam[1] > max_h + 50.0:
        active[dflat[:, 1] >= 0.0] = False

    for _ in range(int(max_dist / step) + 1):
        idx = np.flatnonzero(active)
        if idx.size == 0:
            break
        p = cam[None, :] + dflat[idx] * t[idx, None]
        h, inside = _heights(terrain, p[:, 0], p[:, 2])
        hit = inside & (p[:, 1] <= h)
        if hit.any():
            dist[idx[hit]] = t[idx[hit]]
            active[idx[hit]] = False
        t[idx] += step
        active[idx[t[idx] > max_dist]] = False

    # isabet eden isinlari incelt
    for _ in range(5):
        idx = np.flatnonzero(np.isfinite(dist))
        if idx.size == 0:
            break
        tt = dist[idx] - step * 0.5
        p = cam[None, :] + dflat[idx] * tt[:, None]
        h, inside = _heights(terrain, p[:, 0], p[:, 2])
        closer = inside & (p[:, 1] <= h)
        dist[idx[closer]] = np.maximum(1.0, tt[closer])
        step *= 0.5

    dist_img = dist.reshape(height, width)

    # taban renkleri
    p = cam[None, :] + dflat * np.where(np.isfinite(dist), dist, 0.0)[:, None]
    h_hit, _ = _heights(terrain, p[:, 0], p[:, 2])
    gx = (_heights(terrain, p[:, 0] + CELL_M, p[:, 2])[0] - h_hit) / CELL_M
    gz = (_heights(terrain, p[:, 0], p[:, 2] + CELL_M)[0] - h_hit) / CELL_M
    n = np.stack([-gx, np.ones_like(gx), -gz], axis=1)
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    ndl = np.clip(n @ SUN, 0.0, 1.0)

    sea = terrain.sea_level if terrain.sea_level is not None else -1e9
    slope = np.sqrt(gx * gx + gz * gz)
    grass = np.array([0.34, 0.47, 0.27], np.float32)
    high = np.array([0.47, 0.45, 0.38], np.float32)
    sand = np.array([0.72, 0.65, 0.46], np.float32)
    rock = np.array([0.46, 0.45, 0.43], np.float32)

    hnorm = np.clip((h_hit - sea) / 180.0, 0, 1)[:, None]
    color = grass[None, :] * (1 - hnorm) + high[None, :] * hnorm
    color = np.where((slope > 0.55)[:, None], rock[None, :], color)
    color = np.where((h_hit < sea + 2.0)[:, None], sand[None, :], color)
    if material_sampler is not None:
        color = material_sampler(terrain, p[:, 0], p[:, 2])
    shade = (0.30 + 0.95 * ndl)[:, None]
    rgb = np.clip(color * shade, 0, 1)

    # su duzlemi
    with np.errstate(divide="ignore", invalid="ignore"):
        tw = (sea - cam[1]) / dflat[:, 1]
    water = (dflat[:, 1] < -1e-4) & (tw > 0) & (tw < dist)
    if coverage_callback is not None:
        visible_terrain = np.isfinite(dist) & ~water
        coverage_callback(terrain, p[visible_terrain, 0], p[visible_terrain, 2])
    if water.any():
        grazing = np.clip(-dflat[water, 1], 0.0, 1.0)
        base = np.array([0.14, 0.34, 0.48], np.float32)
        sky_ref = np.array([0.70, 0.82, 0.92], np.float32)
        fresnel = (1.0 - grazing) ** 2
        mix = (0.20 + 0.80 * fresnel)[:, None]
        wcol = base[None, :] * (1 - mix) + sky_ref[None, :] * mix
        rgb[water] = wcol
        dist[water] = tw[water]

    # gokyuzu
    sky = ~np.isfinite(dist)
    if sky.any():
        dy = np.clip(dflat[sky, 1], 0, 1)
        horizon = np.array([0.70, 0.82, 0.92], np.float32)
        zenith = np.array([0.30, 0.50, 0.80], np.float32)
        sky_col = horizon[None, :] * (1 - dy[:, None]) + zenith[None, :] * dy[:, None]
        sun_dot = np.clip(dflat[sky] @ SUN, 0, 1)
        glow = np.clip((sun_dot - 0.985) / 0.015, 0, 1)[:, None]
        sky_col = sky_col * (1 - glow * 0.85) + glow * 0.85
        rgb[sky] = sky_col

    # sis
    fog = 1.0 - np.exp(-np.where(np.isfinite(dist), dist, max_dist) / 5600.0)
    fog = np.clip(fog, 0, 0.62)[:, None]
    horizon_col = np.array([0.70, 0.82, 0.92], np.float32)[None, :]
    rgb = rgb * (1 - fog) + horizon_col * fog

    canvas = (np.clip(rgb, 0, 1).reshape(height, width, 3) * 255).astype(np.uint8)
    mesh_ids = set()
    mesh_stats = {}
    mesh_depth = None
    if mesh_options is not None:
        from .meshrender import render_scene
        mesh_ids, mesh_depth, mesh_stats = render_scene(canvas, dist_img, dflat, cam, f, r, u, fov,
                                                         level.objects + level.trees, object_colors=object_colors,
                                                         **mesh_options)
    img = Image.fromarray(canvas, "RGB")
    draw = ImageDraw.Draw(img, "RGBA")
    focal = (height / 2.0) / tanf

    def project(pt):
        rel = np.asarray(pt, dtype=np.float32) - cam
        depth = float(rel @ f)
        if depth <= 1.0:
            return None
        sx = float(rel @ r) / depth / (tanf * aspect)
        sy = float(rel @ u) / depth / tanf
        return ((sx + 1) * 0.5 * width, (1 - sy) * 0.5 * height, depth)

    items = []
    for o in level.objects:
        if id(o) in mesh_ids:
            continue
        info = assets.get(o.guid) if assets is not None else None
        typ = info.get("type") if info else None
        w_world, h_world = TYPE_SIZE.get(typ or "", (5.0, 6.0))
        entry = (bounds or {}).get("assets", {}).get(o.guid)
        if entry:
            size = entry["size"]
            w_world = max(abs(size[0] * o.scale[0]), abs(size[2] * o.scale[2]))
            h_world = abs(size[1] * o.scale[1])
        color_obj = TYPE_COLOR.get(typ or "", (190, 190, 180, 210))
        if material_sampler is not None:
            from .textured import fallback_color
            color_obj = (*(object_colors or {}).get(o.guid, {}).get("color", fallback_color(o.guid)), 235)
        items.append((o.pos[1], o.pos, w_world, h_world, color_obj, None))
    for t_ in level.trees:
        if id(t_) in mesh_ids:
            continue
        tree_color = (*(object_colors or {}).get(t_.guid, {}).get("color", (34, 104, 52)), 225)
        items.append((t_.pos[1], t_.pos, 4.0 * max(abs(t_.scale[0]), abs(t_.scale[2])),
                      8.0 * abs(t_.scale[1]), tree_color, t_.rot))
    items.sort(key=lambda it: -float(
        (it[1][0] - cam[0]) ** 2 + (it[1][1] - cam[1]) ** 2 + (it[1][2] - cam[2]) ** 2))

    visible = 0
    for _, pos, w_world, h_world, color, tree_rot in items:
        pr = project(pos)
        if pr is None:
            continue
        sx, sy, depth = pr
        if not (-50 <= sx <= width + 50 and -50 <= sy <= height + 50):
            continue
        px = int(np.clip(sx, 0, width - 1))
        py = int(np.clip(sy, 0, height - 1))
        if np.isfinite(dist_img[py, px]) and depth > dist_img[py, px] + 6.0:
            continue
        half = max(1.0, (w_world / depth) * focal * 0.5)
        top = max(1.0, (h_world / depth) * focal)
        # Restore pixels hidden by terrain or a nearer mesh after drawing the proxy.
        before_proxy = img.copy() if mesh_depth is not None else None
        if tree_rot is not None and material_sampler is not None:
            rx, ry, rz = (math.radians(v) for v in tree_rot)
            axis = np.array([math.sin(ry) * math.sin(rx) - math.cos(ry) * math.sin(rz) * math.cos(rx),
                             math.cos(rz) * math.cos(rx),
                             math.cos(ry) * math.sin(rx) + math.sin(ry) * math.sin(rz) * math.cos(rx)])
            projected = project(np.asarray(pos) + axis * h_world)
            tx, ty = (projected[0], projected[1]) if projected else (sx, sy - top)
            bx, by = sx + (tx - sx) * 0.3, sy + (ty - sy) * 0.3
            draw.line([(sx, sy), (tx, ty)], fill=(99, 73, 48, 255), width=max(1, int(half * 0.3)))
            draw.polygon([(tx, ty), (bx - half, by), (bx + half, by)], fill=color)
        else:
            draw.rectangle([sx - half, sy - top, sx + half, sy], fill=color)
        if mesh_depth is not None:
            after = np.asarray(img).copy()
            before = np.asarray(before_proxy)
            changed = np.any(after != before, axis=2)
            hidden = changed & (mesh_depth <= depth)
            after[hidden] = before[hidden]
            mesh_depth[changed & ~hidden] = depth
            img = Image.fromarray(after, "RGB")
            draw = ImageDraw.Draw(img, "RGBA")
        visible += 1

    for s in level.spawns:
        pr = project(s.pos)
        if pr is None:
            continue
        sx, sy, depth = pr
        if 0 <= sx < width and 0 <= sy < height:
            rad = float(np.clip(2600.0 / depth, 1.5, 6.0))
            draw.polygon([(sx, sy - rad * 2), (sx + rad, sy), (sx, sy + rad * 2), (sx - rad, sy)],
                         fill=SPAWN_COLOR)

    draw.text((12, 10), f"cam ({cam[0]:.0f}, {cam[1]:.0f}, {cam[2]:.0f})  objects {len(level.objects)}  trees {len(level.trees)}",
              fill=(255, 255, 255, 230))
    draw.text((12, 26), "software preview: heightmap + proxies, not the game renderer",
              fill=(255, 255, 255, 180))
    if width >= 480:
        draw.text((12, height - 22), "orange: objects   green: trees   cyan: spawn",
                  fill=(255, 255, 255, 210))

    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    img.save(out_path, quality=92)
    if mesh_options is not None:
        mesh_stats["proxy_objects"] = visible
    return {"path": os.path.abspath(out_path), "width": width, "height": height,
            "camera": [round(float(v), 1) for v in cam], "target": [round(float(v), 1) for v in tgt],
            "visible_objects": visible, "objects": len(level.objects), "trees": len(level.trees), **mesh_stats}
