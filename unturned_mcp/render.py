"""Top-down onizleme: heightmap hillshade + obje noktalari."""
from __future__ import annotations

import os

import numpy as np
from PIL import Image, ImageDraw

from .roads import bezier_points
from .terrain import CELL_M, TILE_HEIGHT


def _hillshade(heights: np.ndarray, cell: float) -> np.ndarray:
    gy, gx = np.gradient(heights, cell)
    nx, ny, nz = -gx, -gy, np.ones_like(heights)
    norm = np.sqrt(nx * nx + ny * ny + nz * nz)
    nx, ny, nz = nx / norm, ny / norm, nz / norm
    lx, ly, lz = -0.6, -0.6, 0.53
    return np.clip(nx * lx + ny * ly + nz * lz, 0, 1)


def render_map(level, out_path: str, highlight: set[int] | None = None,
               scale: int = 2, pad_m: float = 160.0) -> dict:
    terrain = level.terrain
    if terrain is None:
        raise ValueError("Bu haritada Landscape heightmap yok; render edilemiyor.")

    h = terrain.heights
    shade = _hillshade(h, CELL_M)
    hn = np.clip((h + TILE_HEIGHT / 2) / TILE_HEIGHT, 0, 1)

    r = 60 + 120 * hn
    g = 90 + 100 * hn
    b = 60 + 90 * hn
    lit = 0.35 + 0.95 * shade
    rgb = np.stack([r * lit, g * lit, b * lit], axis=-1)
    if terrain.sea_level is not None:
        water = h <= terrain.sea_level
        if water.any():
            rgb[water] = rgb[water] * 0.35 + np.array([38, 86, 140]) * 0.65
    rgb = np.clip(rgb, 0, 255).astype(np.uint8)
    img = Image.fromarray(rgb, "RGB").convert("RGBA")

    def px(x: float, z: float) -> tuple[float, float]:
        return ((x - terrain.origin_x) / CELL_M, (z - terrain.origin_z) / CELL_M)

    objs = level.objects
    trees = level.trees
    if objs or trees:
        xs = [o.pos[0] for o in objs] + [t.pos[0] for t in trees]
        zs = [o.pos[2] for o in objs] + [t.pos[2] for t in trees]
        c0 = max(0, int(px(min(xs) - pad_m, 0)[0]))
        c1 = min(img.width, int(px(max(xs) + pad_m, 0)[0]))
        r0 = max(0, int(px(0, min(zs) - pad_m)[1]))
        r1 = min(img.height, int(px(0, max(zs) + pad_m)[1]))
        img = img.crop((c0, r0, c1, r1))
        offset = (c0, r0)
    else:
        offset = (0, 0)

    img = img.resize((img.width * scale, img.height * scale), Image.LANCZOS)
    draw = ImageDraw.Draw(img, "RGBA")
    mark = highlight or set()

    for b in level.nav_bounds:
        x0 = b.center[0] - b.size[0] / 2.0
        x1 = b.center[0] + b.size[0] / 2.0
        z0 = b.center[2] - b.size[2] / 2.0
        z1 = b.center[2] + b.size[2] / 2.0
        sx0, sy0 = px(x0, z0)
        sx1, sy1 = px(x1, z1)
        draw.rectangle(
            [(sx0 - offset[0]) * scale, (sy0 - offset[1]) * scale,
             (sx1 - offset[0]) * scale, (sy1 - offset[1]) * scale],
            outline=(70, 210, 255, 150), width=max(1, scale),
        )

    for (tx, ty), mask in level.terrain.holes.items():
        for hx, hy in np.argwhere(~mask):
            x0 = tx * 1024.0 + float(hy) * 4.0
            z0 = ty * 1024.0 + float(hx) * 4.0
            sx0, sy0 = px(x0, z0)
            draw.rectangle(
                [(sx0 - offset[0]) * scale, (sy0 - offset[1]) * scale,
                 (sx0 - offset[0] + 4.0) * scale, (sy0 - offset[1] + 4.0) * scale],
                fill=(18, 16, 14, 230),
            )

    for road in level.roads:
        pts = bezier_points(road, steps=8)
        xy = []
        for vx, _vy, vz in pts:
            sx, sy = px(vx, vz)
            xy.append(((sx - offset[0]) * scale, (sy - offset[1]) * scale))
        if len(xy) >= 2:
            draw.line(xy, fill=(78, 64, 48, 230), width=max(1, scale))

    for t in trees:
        sx, sy = px(t.pos[0], t.pos[2])
        x = (sx - offset[0]) * scale
        y = (sy - offset[1]) * scale
        if 0 <= x < img.width and 0 <= y < img.height:
            draw.ellipse([x - 1.3, y - 1.3, x + 1.3, y + 1.3], fill=(24, 78, 36, 150))

    for o in objs:
        sx, sy = px(o.pos[0], o.pos[2])
        x = (sx - offset[0]) * scale
        y = (sy - offset[1]) * scale
        if not (0 <= x < img.width and 0 <= y < img.height):
            continue
        if o.instance_id in mark:
            draw.rectangle([x - 2.2, y - 2.2, x + 2.2, y + 2.2], fill=(40, 240, 255, 240))
        else:
            draw.rectangle([x - 0.9, y - 0.9, x + 0.9, y + 0.9], fill=(226, 78, 32, 180))

    bar = int(1024 / CELL_M) * scale
    draw.rectangle([20, 20, 20 + bar, 28], fill=(255, 255, 255, 220))
    draw.text((20, 32), "1 km", fill=(255, 255, 255, 235))
    draw.text((20, 50), f"obje: {len(objs)}  agac: {len(trees)}", fill=(255, 255, 255, 220))
    if mark:
        draw.rectangle([20, img.height - 30, 34, img.height - 16], fill=(40, 240, 255, 240))
        draw.text((40, img.height - 32), f"yeni/degisen: {len(mark)}", fill=(255, 255, 255, 235))

    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    img.convert("RGB").save(out_path, quality=92)
    return {"path": os.path.abspath(out_path), "width": img.width, "height": img.height,
            "objects": len(objs), "trees": len(trees), "highlighted": len(mark)}
