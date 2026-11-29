"""Landscape splatmap: 256x256x8 agirlik + Level.hierarchy'deki karo materyalleri.

Indeks: (sx * 256 + sy) * 8 + layer. sx dunyada Z'den, sy dunyada X'ten gelir
(SplatmapCoord, heightmap ile ayni transpozisyon).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

import numpy as np

SPLAT_RES = 256
LAYERS = 8
SPLAT_BYTES = SPLAT_RES * SPLAT_RES * LAYERS  # 524.288
TILE_SIZE = 1024.0


@dataclass
class SplatTile:
    coord: tuple[int, int]
    weights: np.ndarray  # (256, 256, 8) uint8


def read_splatmap(raw: bytes) -> np.ndarray:
    if len(raw) < SPLAT_BYTES:
        raise ValueError(f"splatmap {len(raw)} bayt, {SPLAT_BYTES} bekleniyordu")
    return np.frombuffer(raw[:SPLAT_BYTES], dtype=np.uint8).reshape(SPLAT_RES, SPLAT_RES, LAYERS).copy()


def write_splatmap(weights: np.ndarray) -> bytes:
    if weights.shape != (SPLAT_RES, SPLAT_RES, LAYERS):
        raise ValueError(f"splatmap sekli {weights.shape}")
    return np.ascontiguousarray(weights, dtype=np.uint8).tobytes()


def tile_of(x: float, z: float) -> tuple[int, int]:
    return (int(np.floor(x / TILE_SIZE)), int(np.floor(z / TILE_SIZE)))


def splat_coord(x: float, z: float) -> tuple[int, int, int, int]:
    tx, ty = tile_of(x, z)
    sx = int(np.clip(np.floor((z - ty * TILE_SIZE) / TILE_SIZE * SPLAT_RES), 0, SPLAT_RES - 1))
    sy = int(np.clip(np.floor((x - tx * TILE_SIZE) / TILE_SIZE * SPLAT_RES), 0, SPLAT_RES - 1))
    return tx, ty, sx, sy


def read_tile_materials(map_dir: str) -> dict[tuple[int, int], list[str]]:
    path = os.path.join(map_dir, "Level.hierarchy")
    if not os.path.exists(path):
        return {}
    text = open(path, encoding="utf-8", errors="replace").read()
    out: dict[tuple[int, int], list[str]] = {}
    for m in re.finditer(
        r'"Coord"\s*\{\s*"X"\s*"(-?\d+)"\s*"Y"\s*"(-?\d+)"\s*\}\s*'
        r'"Materials"\s*\[(.*?)\]',
        text,
        re.S,
    ):
        tx, ty = int(m.group(1)), int(m.group(2))
        guids = re.findall(r'"GUID"\s*"([0-9a-fA-F]{32})"', m.group(3))
        if guids:
            out[(tx, ty)] = [g.lower() for g in guids]
    return out


def save_splat_tiles(map_dir: str, tiles: dict[tuple[int, int], np.ndarray],
                     dirty: set[tuple[int, int]]) -> dict:
    if not dirty:
        return {"saved": False, "tiles": 0}
    d = os.path.join(map_dir, "Landscape", "Splatmaps")
    written = 0
    for (tx, ty) in sorted(dirty):
        path = os.path.join(d, f"Tile_{tx}_{ty}_Source.splatmap")
        tmp = path + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(write_splatmap(tiles[(tx, ty)]))
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
        written += 1
    return {"saved": True, "tiles": written}


def normalise_texel(vec: np.ndarray) -> None:
    total = int(vec.sum())
    if total == 0:
        return
    if total == 255:
        return
    scaled = vec.astype(np.float64) * (255.0 / total)
    vec[:] = np.clip(np.round(scaled), 0, 255).astype(np.uint8)
