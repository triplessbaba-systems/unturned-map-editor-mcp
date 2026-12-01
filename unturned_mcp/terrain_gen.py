"""Seed'li arazi sentezi: ada, tepe, dağ ve düz arazi + biyom splatmap'i.

Heightmap 4 m hucre; sonuç mevcut Landscape karolarina yazilir. Harita
sinirlari disinda kalan eski heightmap verisi korunmaz; tüm karo yenilenir.
"""
from __future__ import annotations

import numpy as np

from .splat import SPLAT_RES
from .terrain import CELL_M, CELLS, HEIGHT_RES, TILE_HEIGHT, TILE_SIZE

MODES = ("island", "hills", "mountains", "flat")


def _smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / max(1e-9, edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _value_noise(shape: tuple[int, int], freq: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    grid = rng.random((freq + 1, freq + 1), dtype=np.float32)
    h, w = shape
    ys = np.linspace(0.0, freq, h, dtype=np.float32)
    xs = np.linspace(0.0, freq, w, dtype=np.float32)
    y0 = np.floor(ys).astype(np.int32)
    x0 = np.floor(xs).astype(np.int32)
    y1 = np.minimum(y0 + 1, freq)
    x1 = np.minimum(x0 + 1, freq)
    fy = (ys - y0)[:, None]
    fx = (xs - x0)[None, :]
    a = grid[y0][:, x0]
    b = grid[y0][:, x1]
    c = grid[y1][:, x0]
    d = grid[y1][:, x1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def _fractal(shape: tuple[int, int], seed: int, octaves: int = 5,
             base_freq: int = 2) -> np.ndarray:
    out = np.zeros(shape, np.float32)
    amp = 0.5
    total = 0.0
    for octave in range(octaves):
        out += amp * _value_noise(shape, base_freq * (2 ** octave), seed + octave * 101)
        total += amp
        amp *= 0.5
    return out / max(1e-9, total)


def _ridge(shape: tuple[int, int], seed: int) -> np.ndarray:
    n = _fractal(shape, seed, octaves=6, base_freq=2)
    return (1.0 - np.abs(2.0 * n - 1.0)).astype(np.float32)


def _sample_heights(terrain, x: np.ndarray, z: np.ndarray) -> np.ndarray:
    h = terrain.heights
    rows, cols = h.shape
    u = (x - terrain.origin_x) / CELL_M
    v = (z - terrain.origin_z) / CELL_M
    u = np.clip(u, 0, cols - 1.001)
    v = np.clip(v, 0, rows - 1.001)
    x0 = np.floor(u).astype(np.int32)
    z0 = np.floor(v).astype(np.int32)
    fx = (u - x0).astype(np.float32)
    fz = (v - z0).astype(np.float32)
    h00 = h[z0, x0]
    h10 = h[z0, x0 + 1]
    h01 = h[z0 + 1, x0]
    h11 = h[z0 + 1, x0 + 1]
    return (h00 * (1 - fx) * (1 - fz) + h10 * fx * (1 - fz)
            + h01 * (1 - fx) * fz + h11 * fx * fz).astype(np.float32)


def _height_field(terrain, mode: str, seed: int, amplitude: float) -> np.ndarray:
    rows, cols = terrain.heights.shape
    shape = (rows, cols)
    sea = terrain.sea_level if terrain.sea_level is not None else 25.6
    base = _fractal(shape, seed)
    if mode == "flat":
        return np.full(shape, sea + 8.0, np.float32)

    if mode == "hills":
        return (sea + 10.0 + amplitude * (base - 0.35)).astype(np.float32)

    if mode == "mountains":
        ridge = _ridge(shape, seed + 17)
        return (sea + 6.0 + amplitude * (0.20 * base + 0.80 * ridge)).astype(np.float32)

    # island
    xs = np.linspace(-1.0, 1.0, cols, dtype=np.float32)
    zs = np.linspace(-1.0, 1.0, rows, dtype=np.float32)
    xx, zz = np.meshgrid(xs, zs)
    r = np.sqrt(xx * xx + zz * zz)
    coast = _smoothstep(0.62, 1.02, r)
    detail = 0.55 * base + 0.45 * _ridge(shape, seed + 29)
    land = (1.0 - coast) ** 1.25
    h = sea - 14.0 + land * (18.0 + amplitude * (0.30 + 0.70 * detail))
    h -= coast * 22.0
    return h.astype(np.float32)


def _store_heights(terrain) -> None:
    """Quantize the mosaic into each raw 257x257 tile so save/reopen is exact."""
    min_tx, min_ty = terrain.min_tx, terrain.min_ty
    for (tx, ty) in list(terrain.raw_tiles):
        r0 = (ty - min_ty) * CELLS
        c0 = (tx - min_tx) * CELLS
        h = terrain.heights[r0:r0 + HEIGHT_RES, c0:c0 + HEIGHT_RES]
        values = np.rint((np.clip(h, -TILE_HEIGHT / 2, TILE_HEIGHT / 2 - 1e-6)
                          + TILE_HEIGHT / 2) / TILE_HEIGHT * 65535.0)
        raw = values.astype(np.uint16)
        terrain.raw_tiles[(tx, ty)] = raw
        terrain.heights[r0:r0 + HEIGHT_RES, c0:c0 + HEIGHT_RES] = (
            -TILE_HEIGHT / 2 + raw.astype(np.float64) / 65535.0 * TILE_HEIGHT)
        terrain.dirty.add((tx, ty))
        terrain.touched.add((tx, ty))


def _paint_biomes(terrain, seed: int) -> int:
    sea = terrain.sea_level if terrain.sea_level is not None else 25.6
    tiles = sorted(terrain.splat_tiles)
    if not tiles:
        return 0
    for tx, ty in tiles:
        # Splat maps are 256 x 256 texels over a 1024 m tile.
        u = (np.arange(SPLAT_RES, dtype=np.float32) + 0.5) / SPLAT_RES
        zz, xx = np.meshgrid(u, u, indexing="ij")
        x = tx * TILE_SIZE + xx * TILE_SIZE
        z = ty * TILE_SIZE + zz * TILE_SIZE
        h = _sample_heights(terrain, x, z)
        gy, gx = np.gradient(h, TILE_SIZE / SPLAT_RES)
        slope = np.sqrt(gx * gx + gy * gy)
        sand = np.clip((sea + 3.0 - h) / 5.0, 0.0, 1.0)
        rock = np.clip((slope - 0.45) / 0.40, 0.0, 1.0)
        rock += np.clip((h - (sea + 150.0)) / 80.0, 0.0, 0.6)
        rock = np.clip(rock, 0.0, 1.0)
        dirt = np.clip((slope - 0.16) / 0.32, 0.0, 1.0) * (1.0 - rock)
        grass = np.clip(1.0 - sand - rock - dirt, 0.0, 1.0)
        weights = np.zeros((SPLAT_RES, SPLAT_RES, 8), np.uint8)
        weights[:, :, 0] = np.rint(grass * 255).astype(np.uint8)
        weights[:, :, 1] = np.rint(dirt * 255).astype(np.uint8)
        weights[:, :, 2] = np.rint(rock * 255).astype(np.uint8)
        weights[:, :, 3] = np.rint(sand * 255).astype(np.uint8)
        # Guarantee at least one layer; normalize only the used four.
        used = weights[:, :, :4].astype(np.uint16)
        total = used.sum(axis=2, keepdims=True)
        weights[:, :, :4] = np.rint(used / np.maximum(total, 1) * 255).astype(np.uint8)
        terrain.splat_tiles[(tx, ty)] = weights
        terrain.splat_dirty.add((tx, ty))
    return len(tiles)


def generate(level, mode: str = "island", seed: int = 1, amplitude: float = 80.0,
             biome: bool = True) -> dict:
    if mode not in MODES:
        raise ValueError(f"mode: {', '.join(MODES)}")
    if not 1.0 <= amplitude <= 400.0:
        raise ValueError("amplitude 1..400 arasinda olmali")
    terrain = level.terrain
    if terrain is None:
        raise ValueError("Bu haritada heightmap yok")
    started = seed & 0x7FFFFFFF
    heights = _height_field(terrain, mode, started, float(amplitude))
    terrain.heights = heights
    _store_heights(terrain)
    painted = _paint_biomes(terrain, started) if biome else 0
    return {
        "mode": mode,
        "seed": seed,
        "amplitude": amplitude,
        "tiles": len(terrain.tiles),
        "splat_tiles": painted,
        "min_m": round(float(heights.min()), 2),
        "max_m": round(float(heights.max()), 2),
        "sea_level_m": round(float(terrain.sea_level), 2) if terrain.sea_level is not None else None,
    }
