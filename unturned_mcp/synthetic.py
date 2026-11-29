"""Oyun kurulumu olmadan test/demo icin sentetik harita uretir.

Gercek Unturned dosya formatlarini yazar; icerik tamamen prosedurel.
CI ve ekran goruntusu icin kullanilir, oyun asset'i icermez.
"""
from __future__ import annotations

import json
import os
import struct

import numpy as np

from .binary import Writer
from .nav import NavBound, write_bounds, write_flags
from .roads import RoadMaterial, write_materials, write_paths
from .splat import LAYERS, SPLAT_RES, write_splatmap
from .terrain import CELL_M, CELLS, TILE_HEIGHT, TILE_SIZE


def _height_field(n_tiles: int, sea_level: float = 25.6, seed: int = 7) -> np.ndarray:
    total = n_tiles * int(TILE_SIZE)
    res = n_tiles * CELLS + 1
    xs = np.linspace(0, total, res)
    zs = np.linspace(0, total, res)
    X, Z = np.meshgrid(xs, zs)
    cx = cy = total / 2
    r = np.sqrt((X - cx) ** 2 + (Z - cy) ** 2) / (total * 0.52)
    island = np.clip(1.0 - r, 0.0, 1.0) ** 1.6

    rng = np.random.default_rng(seed)
    noise = np.zeros_like(X)
    for fx, fz, amp in ((1.1, 0.8, 42.0), (2.4, 2.0, 20.0), (4.3, 3.4, 9.0), (0.6, 1.5, 24.0)):
        phase = rng.uniform(0, 2 * np.pi)
        noise += amp * np.sin(X * fx / 260.0 + phase) * np.cos(Z * fz / 300.0 - phase * 1.3)

    h = 210.0 * island + noise * island
    bay = np.exp(-(((X - total * 0.40) / (total * 0.13)) ** 2
                   + ((Z - total * 0.60) / (total * 0.10)) ** 2))
    h -= 130.0 * bay
    h[h < sea_level] = sea_level - 4.0
    return h


def build_map(dest: str, tiles: int = 2, seed: int = 7) -> dict:
    if os.path.exists(dest) and os.listdir(dest):
        raise FileExistsError(f"hedef dolu: {dest}")
    for sub in ("Level", "Terrain", "Spawns", "Environment",
                "Landscape/Heightmaps", "Landscape/Splatmaps"):
        os.makedirs(os.path.join(dest, *sub.split("/")), exist_ok=True)

    # Level.dat: v2 + SteamID + size + type
    with open(os.path.join(dest, "Level.dat"), "wb") as fh:
        fh.write(bytes([2]))
        fh.write(struct.pack("<Q", 0))
        fh.write(bytes([1, 0]))  # Small, normal

    config = {
        "Use_Legacy_Ground": False,
        "Use_Legacy_Water": False,
        "Category": "Synthetic",
        "Version": "0.1.0",
    }
    with open(os.path.join(dest, "Config.json"), "w", encoding="utf-8") as fh:
        json.dump(config, fh, indent=2)

    # Objects.dat v12, bos
    w = Writer()
    w.u8(12)
    w.u32(1)
    for _ in range(64 * 64):
        w.u16(0)
    with open(os.path.join(dest, "Level", "Objects.dat"), "wb") as fh:
        fh.write(w.bytes())

    # Trees.dat v8, bos
    tw = Writer()
    tw.u8(8)
    tw.i32(0)
    with open(os.path.join(dest, "Terrain", "Trees.dat"), "wb") as fh:
        fh.write(tw.bytes())

    # Arazi
    field = _height_field(tiles)
    for ty in range(tiles):
        for tx in range(tiles):
            block = field[ty * CELLS:(ty + 1) * CELLS + 1, tx * CELLS:(tx + 1) * CELLS + 1]
            normalized = np.clip((block + TILE_HEIGHT / 2) / TILE_HEIGHT * 65535.0, 0, 65535).astype(np.uint16)
            path = os.path.join(dest, "Landscape", "Heightmaps", f"Tile_{tx}_{ty}_Source.heightmap")
            with open(path, "wb") as fh:
                fh.write(normalized.astype(">u2").tobytes())

            weights = np.zeros((SPLAT_RES, SPLAT_RES, LAYERS), dtype=np.uint8)
            weights[:, :, 2] = 255  # grass
            with open(os.path.join(dest, "Landscape", "Splatmaps", f"Tile_{tx}_{ty}_Source.splatmap"), "wb") as fh:
                fh.write(write_splatmap(weights))

    # Spawn: en yuksek nokta (dunya X = kolon*4, Z = satir*4)
    row, col = np.unravel_index(int(np.argmax(field)), field.shape)
    cx = float(col * CELL_M)
    cy = float(row * CELL_M)
    spawn_y = float(field[row, col])
    with open(os.path.join(dest, "Spawns", "Players.dat"), "wb") as fh:
        fh.write(bytes([4, 1]))
        fh.write(struct.pack("<3f", cx, spawn_y, cy))
        fh.write(bytes([0, 0]))

    # Lighting.dat: v5, seaLevel = 0.1 -> 25.6 m
    with open(os.path.join(dest, "Environment", "Lighting.dat"), "wb") as fh:
        fh.write(bytes([5]))
        fh.write(struct.pack("<4f", 0.0, 0.5, 1.0, 0.3))
        fh.write(bytes([2]))
        fh.write(struct.pack("<2f", 0.1, 0.0))

    # Yol dosyalari: 3 materyal, bos spline listesi
    road_mats = [
        RoadMaterial(8.0, 4.0, 0.2, 0.05, True),
        RoadMaterial(6.0, 3.0, 0.2, 0.05, False),
        RoadMaterial(4.0, 2.0, 0.1, 0.0, False),
    ]
    with open(os.path.join(dest, "Environment", "Roads.dat"), "wb") as fh:
        fh.write(write_materials(2, road_mats))
    with open(os.path.join(dest, "Environment", "Paths.dat"), "wb") as fh:
        fh.write(write_paths(6, []))

    # Zombi/nav siniri: tum adayi kapsar
    total = tiles * int(TILE_SIZE)
    bound = NavBound((total / 2, 150.0, total / 2), (total, 400.0, total), "", 64, True, False, -1)
    with open(os.path.join(dest, "Environment", "Bounds.dat"), "wb") as fh:
        fh.write(write_bounds(1, [bound]))
    with open(os.path.join(dest, "Environment", "Flags_Data.dat"), "wb") as fh:
        fh.write(write_flags(5, [bound]))

    # Level.hierarchy: deniz hacmi + karo materyalleri
    material_guids = [f"{i:032x}" for i in range(1, LAYERS + 1)]
    lines = [
        '"Water"',
        "{",
        '  "Position" { "X" "0" "Y" "10.30869" "Z" "0" }',
        '  "Scale" { "X" "4096" "Y" "30.58416" "Z" "4096" }',
        '  "Is_Sea_Level" "true"',
        "}",
        '"Tiles"',
        "[",
    ]
    for ty in range(tiles):
        for tx in range(tiles):
            lines.append("  {")
            lines.append(f'    "Coord" {{ "X" "{tx}" "Y" "{ty}" }}')
            lines.append('    "Materials" [')
            for g in material_guids:
                lines.append(f'      {{ "GUID" "{g}" }}')
            lines.append("    ]")
            lines.append("  }")
    lines.append("]")
    with open(os.path.join(dest, "Level.hierarchy"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))

    return {
        "path": os.path.abspath(dest),
        "tiles": tiles,
        "spawn": [round(cx, 1), round(spawn_y, 1), round(cy, 1)],
        "materials": material_guids,
    }


if __name__ == "__main__":
    import sys
    print(json.dumps(build_map(sys.argv[1] if len(sys.argv) > 1 else "out/synthetic"), indent=2))
