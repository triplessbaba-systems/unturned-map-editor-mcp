"""Foliage overlay for the software preview.

This is a proximity billboard pass: instances are culled by tile/distance and
drawn as small tufts after terrain, before meshes/proxies. It uses terrain depth
so grass behind a hill is skipped. It is not a full instanced-mesh renderer.
"""
from __future__ import annotations

import hashlib
import math

import numpy as np
from PIL import Image, ImageDraw

from .foliage import TILE_M


def fallback_color(guid: str) -> tuple[int, int, int]:
    digest = hashlib.sha256(guid.encode()).digest()
    # Muted greens/earth tones rather than arbitrary RGB.
    r = 55 + digest[0] % 60
    g = 95 + digest[1] % 70
    b = 40 + digest[2] % 45
    return r, g, b


def draw_foliage(canvas, dist_img, rays, cam, forward, right, up, fov, level,
                 data, colors=None, max_distance: float = 140.0,
                 max_instances: int = 30000, height_m: float = 1.3) -> dict:
    if data is None or not data.tiles:
        return {"foliage_instances": 0, "foliage_tiles": 0, "foliage_pixels": 0}
    height, width = canvas.shape[:2]
    image = Image.fromarray(canvas, "RGB")
    draw = ImageDraw.Draw(image, "RGBA")
    tanf = math.tan(math.radians(fov) / 2.0)
    aspect = width / height
    focal = (height / 2.0) / tanf
    terrain_depth = (dist_img * (rays @ forward).reshape(height, width)).astype(np.float32)
    cam = np.asarray(cam, np.float32)
    colors = colors or {}
    candidates = []
    tiles = 0
    max_tile_d = max_distance + TILE_M * 1.5
    for (tx, ty), tile in data.tiles.items():
        cx, cz = (tx + 0.5) * TILE_M, (ty + 0.5) * TILE_M
        if math.hypot(cx - cam[0], cz - cam[2]) > max_tile_d:
            continue
        tiles += 1
        for group in tile.groups:
            if not group.count:
                continue
            pos = group.matrices[:, 12:15].astype(np.float32)
            ok = np.isfinite(pos).all(axis=1)
            ok &= np.abs(pos).max(axis=1) < 10000.0
            if not ok.any():
                continue
            rel = pos[ok] - cam
            depth = rel @ forward
            sx = (rel @ right) / np.maximum(depth, 1e-6) / (tanf * aspect)
            sy = (rel @ up) / np.maximum(depth, 1e-6) / tanf
            sx = (sx + 1.0) * 0.5 * width
            sy = (1.0 - sy) * 0.5 * height
            keep = (depth > 1.0) & (depth < max_distance)
            keep &= (sx >= -8) & (sx < width + 8) & (sy >= -8) & (sy < height + 8)
            if not keep.any():
                continue
            idx = np.flatnonzero(keep)
            for i in idx:
                px = int(np.clip(sx[i], 0, width - 1))
                py = int(np.clip(sy[i], 0, height - 1))
                if terrain_depth[py, px] + 30.0 < depth[i]:
                    continue
                color = colors.get(group.guid) or fallback_color(group.guid)
                candidates.append((float(depth[i]), float(sx[i]), float(sy[i]), color))
                if len(candidates) >= max_instances:
                    break
            if len(candidates) >= max_instances:
                break
        if len(candidates) >= max_instances:
            break
    candidates.sort(reverse=True, key=lambda row: row[0])
    for depth, sx, sy, color in candidates:
        tuft = max(1.0, height_m * focal / max(1.0, depth))
        wide = max(1.0, tuft * 0.20)
        draw.line([(sx, sy), (sx - wide * 0.5, sy - tuft)],
                  fill=(*color, 185), width=max(1, int(round(wide))))
        draw.line([(sx, sy), (sx + wide * 0.5, sy - tuft * 0.9)],
                  fill=(*color, 165), width=max(1, int(round(wide))))
    canvas[:] = np.asarray(image)
    return {"foliage_instances": len(candidates), "foliage_tiles": tiles,
            "foliage_pixels": len(candidates) * 2}
