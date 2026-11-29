"""Landscape karolari: oku, birlestir, ornekle, yaz.

Karo: 257x257 big-endian uint16, 1024 m, 2048 m dikey aralik, 4 m hucre.
x ekseni dunyada Z, y ekseni dunyada X (Landscape.getWorldPosition).
"""
from __future__ import annotations

import math
import os
import re
import struct
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

from .splat import SPLAT_RES, read_splatmap, read_tile_materials, save_splat_tiles, splat_coord

TILE_SIZE = 1024.0
TILE_HEIGHT = 2048.0
HEIGHT_RES = 257
CELLS = HEIGHT_RES - 1
CELL_M = TILE_SIZE / CELLS  # 4 m
HOLES_RES = 256
HOLES_BYTES = HOLES_RES * (HOLES_RES // 8)  # 8.192


def read_holes(raw: bytes) -> tuple[int, np.ndarray]:
    """1 = zemin var, 0 = delik. Index [hx, hy]: hx Z, hy X."""
    if len(raw) < 1 + HOLES_BYTES:
        raise ValueError(f"holes {len(raw)} bayt, {1 + HOLES_BYTES} bekleniyordu")
    version = raw[0]
    bits = np.frombuffer(raw[1:1 + HOLES_BYTES], dtype=np.uint8).reshape(HOLES_RES, HOLES_RES // 8)
    mask = np.zeros((HOLES_RES, HOLES_RES), dtype=bool)
    for bit in range(8):
        mask[:, bit::8] = ((bits >> bit) & 1).astype(bool)
    return version, mask


def write_holes(mask: np.ndarray, version: int = 1) -> bytes:
    bits = np.zeros((HOLES_RES, HOLES_RES // 8), dtype=np.uint8)
    for bit in range(8):
        bits |= (mask[:, bit::8].astype(np.uint8) << bit)
    return bytes([version or 1]) + bits.tobytes()


def read_sea_level(map_dir: str) -> tuple[float | None, float | None, float | None]:
    lighting = None
    path = os.path.join(map_dir, "Environment", "Lighting.dat")
    if os.path.exists(path):
        raw = open(path, "rb").read()
        if len(raw) >= 22 and raw[0] >= 5:
            lighting = struct.unpack_from("<f", raw, 18)[0] * 256.0

    volume_top = None
    volume_center = None
    hpath = os.path.join(map_dir, "Level.hierarchy")
    if os.path.exists(hpath):
        text = open(hpath, encoding="utf-8", errors="replace").read()
        idx = text.find('"Is_Sea_Level" "true"')
        if idx >= 0:
            pos_idx = text.rfind('"Position"', 0, idx)
            if pos_idx >= 0:
                chunk = text[pos_idx:idx]
                pm = re.search(r'"Position"\s*\{(.*?)\}', chunk, re.S)
                if pm:
                    pv = dict(re.findall(r'"([XYZ])"\s+"([-0-9.eE+]+)"', pm.group(1)))
                    if "Y" in pv:
                        volume_center = float(pv["Y"])
                sm = re.search(r'"Scale"\s*\{(.*?)\}', chunk, re.S)
                if sm and volume_center is not None:
                    sv = dict(re.findall(r'"([XYZ])"\s+"([-0-9.eE+]+)"', sm.group(1)))
                    if "Y" in sv:
                        volume_top = volume_center + float(sv["Y"]) / 2.0
    return lighting, volume_top, volume_center


@dataclass
class Terrain:
    heights: np.ndarray
    origin_x: float
    origin_z: float
    tiles: list[tuple[int, int]]
    sea_level: float | None
    sea_source: str
    raw_tiles: dict[tuple[int, int], np.ndarray] = field(default_factory=dict)
    dirty: set[tuple[int, int]] = field(default_factory=set)
    touched: set[tuple[int, int]] = field(default_factory=set)
    splat_tiles: dict[tuple[int, int], np.ndarray] = field(default_factory=dict)
    splat_dirty: set[tuple[int, int]] = field(default_factory=set)
    splat_touched: set[tuple[int, int]] = field(default_factory=set)
    materials: dict[tuple[int, int], list[str]] = field(default_factory=dict)
    holes: dict[tuple[int, int], np.ndarray] = field(default_factory=dict)
    holes_dirty: set[tuple[int, int]] = field(default_factory=set)

    # ------------------------------------------------------------------ sampling

    def sample(self, x: float, z: float) -> float | None:
        u = (x - self.origin_x) / CELL_M
        v = (z - self.origin_z) / CELL_M
        if not (0 <= u < self.heights.shape[1] - 1 and 0 <= v < self.heights.shape[0] - 1):
            return None
        x0, z0 = int(math.floor(u)), int(math.floor(v))
        fx, fz = u - x0, v - z0
        h00 = self.heights[z0, x0]
        h10 = self.heights[z0, x0 + 1]
        h01 = self.heights[z0 + 1, x0]
        h11 = self.heights[z0 + 1, x0 + 1]
        return float(
            h00 * (1 - fx) * (1 - fz)
            + h10 * fx * (1 - fz)
            + h01 * (1 - fx) * fz
            + h11 * fx * fz
        )

    def is_water(self, x: float, z: float) -> bool:
        h = self.sample(x, z)
        return h is not None and self.sea_level is not None and h <= self.sea_level

    # ------------------------------------------------------------------ cells

    @property
    def min_tx(self) -> int:
        return min(t[0] for t in self.tiles)

    @property
    def min_ty(self) -> int:
        return min(t[1] for t in self.tiles)

    def _locate(self, x: float, z: float) -> tuple[int, int, int, int] | None:
        u = (x - self.origin_x) / CELL_M
        v = (z - self.origin_z) / CELL_M
        if not (0 <= u < self.heights.shape[1] and 0 <= v < self.heights.shape[0]):
            return None
        col, row = int(math.floor(u)), int(math.floor(v))
        tx = self.min_tx + col // CELLS
        ty = self.min_ty + row // CELLS
        if (tx, ty) not in self.raw_tiles:
            return None
        hy = col - (tx - self.min_tx) * CELLS
        hx = row - (ty - self.min_ty) * CELLS
        return tx, ty, hx, hy

    def _set_cell(self, tx: int, ty: int, hx: int, hy: int, height_m: float) -> None:
        raw = self.raw_tiles[(tx, ty)]
        h = max(-TILE_HEIGHT / 2, min(TILE_HEIGHT / 2 - 1e-6, height_m))
        value = int(round((h + TILE_HEIGHT / 2) / TILE_HEIGHT * 65535.0))
        raw[hx, hy] = value
        r0 = (ty - self.min_ty) * CELLS + hx
        c0 = (tx - self.min_tx) * CELLS + hy
        self.heights[r0, c0] = -TILE_HEIGHT / 2 + value / 65535.0 * TILE_HEIGHT
        self.dirty.add((tx, ty))
        self.touched.add((tx, ty))

    def set_height(self, x: float, z: float, height_m: float) -> bool:
        loc = self._locate(x, z)
        if loc is None:
            return False
        self._set_cell(*loc, height_m)
        return True

    # ------------------------------------------------------------------ brushes

    def brush(self, mode: str, points, radius: float, strength: float,
              target: float | None = None) -> dict:
        """mode: raise | lower | smooth | flatten | set. strength metre cinsinden."""
        if mode not in ("raise", "lower", "smooth", "flatten", "set"):
            raise ValueError(f"bilinmeyen firca: {mode}")
        cells = max(1, int(round(radius / CELL_M)))
        touched = 0
        for (px, pz) in points:
            base = self._locate(px, pz)
            if base is None:
                continue
            btx, bty, bhx, bhy = base
            for dhx in range(-cells, cells + 1):
                for dhy in range(-cells, cells + 1):
                    hx, hy = bhx + dhx, bhy + dhy
                    if not (0 <= hx <= CELLS and 0 <= hy <= CELLS):
                        continue
                    d = math.hypot(dhx, dhy) * CELL_M
                    if d > radius:
                        continue
                    tx, ty = btx, bty
                    # karo kenarinda komsu karoya gec
                    ttx, tty = tx, ty
                    lhx, lhy = hx, hy
                    if lhx < 0:
                        ttx -= 1
                        lhx += CELLS
                    elif lhx > CELLS:
                        ttx += 1
                        lhx -= CELLS
                    if lhy < 0:
                        tty -= 1
                        lhy += CELLS
                    elif lhy > CELLS:
                        tty += 1
                        lhy -= CELLS
                    if (ttx, tty) not in self.raw_tiles:
                        continue
                    w = (1.0 - d / radius) ** 2
                    cur = float(self.raw_tiles[(ttx, tty)][lhx, lhy]) / 65535.0 * TILE_HEIGHT - TILE_HEIGHT / 2
                    if mode == "raise":
                        new = cur + strength * w
                    elif mode == "lower":
                        new = cur - strength * w
                    elif mode == "set":
                        new = cur + (strength - cur) * w
                    elif mode == "flatten":
                        t = cur if target is None else target
                        new = cur + (t - cur) * w
                    else:  # smooth
                        r = self.raw_tiles[(ttx, tty)]
                        hx0, hx1 = max(0, lhx - 1), min(CELLS, lhx + 1)
                        hy0, hy1 = max(0, lhy - 1), min(CELLS, lhy + 1)
                        avg = float(r[hx0:hx1 + 1, hy0:hy1 + 1].mean()) / 65535.0 * TILE_HEIGHT - TILE_HEIGHT / 2
                        new = cur + (avg - cur) * w * max(0.0, min(1.0, strength))
                    self._set_cell(ttx, tty, lhx, lhy, new)
                    touched += 1
        return {"mode": mode, "touched": touched, "dirty_tiles": len(self.dirty)}

    # ------------------------------------------------------------------ materials

    def tile_materials(self, tx: int, ty: int) -> list[str]:
        return self.materials.get((tx, ty), [])

    def materials_at(self, x: float, z: float) -> list[str]:
        tx, ty, _, _ = splat_coord(x, z)
        return self.tile_materials(tx, ty)

    def paint_material(self, material_guid: str, points, radius: float = 32.0,
                       strength: float = 1.0) -> dict:
        g = material_guid.replace("-", "").lower()
        r_tex = max(1, int(round(radius / CELL_M)))
        painted = 0
        skipped = 0
        used_layers: set[int] = set()
        for (x, z) in points:
            tx, ty, sx, sy = splat_coord(x, z)
            mats = self.materials.get((tx, ty), [])
            if g not in mats:
                skipped += 1
                continue
            layer = mats.index(g)
            arr = self.splat_tiles.get((tx, ty))
            if arr is None:
                skipped += 1
                continue
            used_layers.add(layer)
            for dsx in range(-r_tex, r_tex + 1):
                for dsy in range(-r_tex, r_tex + 1):
                    px, py = sx + dsx, sy + dsy
                    if not (0 <= px < SPLAT_RES and 0 <= py < SPLAT_RES):
                        continue
                    d = math.hypot(dsx, dsy)
                    if d > r_tex:
                        continue
                    w = ((1.0 - d / r_tex) ** 2) * max(0.0, min(1.0, strength))
                    old = arr[px, py].astype(np.float64)
                    new = old * (1.0 - w)
                    new[layer] += 255.0 * w
                    total = new.sum()
                    if total > 0:
                        new *= 255.0 / total
                    arr[px, py] = np.clip(np.rint(new), 0, 255).astype(np.uint8)
                    painted += 1
            self.splat_dirty.add((tx, ty))
            self.splat_touched.add((tx, ty))
        return {"painted_texels": painted, "skipped_points": skipped,
                "layers": sorted(used_layers), "dirty_tiles": len(self.splat_dirty)}

    def set_hole(self, points, radius: float = 16.0, hole: bool = True) -> dict:
        cells = max(1, int(round(radius / CELL_M)))
        changed = 0
        for (x, z) in points:
            tx = int(math.floor(x / TILE_SIZE))
            ty = int(math.floor(z / TILE_SIZE))
            if (tx, ty) not in self.raw_tiles:
                continue
            hy = int((x - tx * TILE_SIZE) // CELL_M)
            hx = int((z - ty * TILE_SIZE) // CELL_M)
            mask = self.holes.get((tx, ty))
            if mask is None:
                mask = np.ones((HOLES_RES, HOLES_RES), dtype=bool)
                self.holes[(tx, ty)] = mask
            for dx in range(-cells, cells + 1):
                for dz in range(-cells, cells + 1):
                    if dx * dx + dz * dz > cells * cells:
                        continue
                    px, pz = hx + dx, hy + dz
                    if 0 <= px < HOLES_RES and 0 <= pz < HOLES_RES:
                        mask[px, pz] = not hole
                        changed += 1
            self.holes_dirty.add((tx, ty))
        return {"changed_cells": changed, "hole": hole, "dirty_tiles": len(self.holes_dirty)}

    # ------------------------------------------------------------------ png

    def export_png(self, path: str) -> dict:
        arr = np.clip((self.heights + TILE_HEIGHT / 2) / TILE_HEIGHT * 65535.0, 0, 65535).astype(np.uint16)
        Image.fromarray(arr).save(path)
        return {"path": os.path.abspath(path), "width": int(arr.shape[1]), "height": int(arr.shape[0])}

    def import_png(self, path: str, rect: list[float] | None = None) -> dict:
        img = Image.open(path)
        arr = np.array(img)
        norm = arr.astype(np.float64) / (255.0 if arr.dtype == np.uint8 else 65535.0)
        if rect is None:
            rect = [self.origin_x, self.origin_z,
                    self.origin_x + (self.heights.shape[1] - 1) * CELL_M,
                    self.origin_z + (self.heights.shape[0] - 1) * CELL_M]
        x0, z0, x1, z1 = rect
        cols = max(1, int(round((x1 - x0) / CELL_M)) + 1)
        rows = max(1, int(round((z1 - z0) / CELL_M)) + 1)
        img_f = Image.fromarray(norm.astype(np.float32), mode="F")
        resized = np.array(img_f.resize((cols, rows), Image.BILINEAR))
        heights = -TILE_HEIGHT / 2 + resized.astype(np.float64) * TILE_HEIGHT

        c0 = int(round((x0 - self.origin_x) / CELL_M))
        r0 = int(round((z0 - self.origin_z) / CELL_M))
        for r in range(rows):
            for c in range(cols):
                rr, cc = r0 + r, c0 + c
                if not (0 <= rr < self.heights.shape[0] and 0 <= cc < self.heights.shape[1]):
                    continue
                loc = self._locate(self.origin_x + cc * CELL_M, self.origin_z + rr * CELL_M)
                if loc is None:
                    continue
                self._set_cell(*loc, heights[r, c])
        return {"path": os.path.abspath(path), "cells": rows * cols, "dirty_tiles": len(self.dirty)}

    # ------------------------------------------------------------------ save

    def save(self, map_dir: str) -> dict:
        if not self.dirty and not self.splat_dirty and not self.holes_dirty:
            return {"saved": False, "tiles": 0, "splats": 0, "holes": 0}
        hdir = os.path.join(map_dir, "Landscape", "Heightmaps")
        written = 0
        for (tx, ty) in sorted(self.dirty):
            raw = self.raw_tiles[(tx, ty)]
            path = os.path.join(hdir, f"Tile_{tx}_{ty}_Source.heightmap")
            tmp = path + ".tmp"
            with open(tmp, "wb") as fh:
                fh.write(raw.astype(">u2").tobytes())
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, path)
            written += 1
        self.dirty.clear()
        splats = save_splat_tiles(map_dir, self.splat_tiles, self.splat_dirty)
        self.splat_dirty.clear()
        written_holes = 0
        if self.holes_dirty:
            hd = os.path.join(map_dir, "Landscape", "Holes")
            os.makedirs(hd, exist_ok=True)
            for (tx, ty) in sorted(self.holes_dirty):
                path = os.path.join(hd, f"Tile_{tx}_{ty}.bin")
                tmp = path + ".tmp"
                with open(tmp, "wb") as fh:
                    fh.write(write_holes(self.holes[(tx, ty)]))
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(tmp, path)
                written_holes += 1
            self.holes_dirty.clear()
        return {"saved": True, "tiles": written, "splats": splats.get("tiles", 0),
                "holes": written_holes}


def load_terrain(map_dir: str) -> Terrain | None:
    hdir = os.path.join(map_dir, "Landscape", "Heightmaps")
    if not os.path.isdir(hdir):
        return None
    tiles: dict[tuple[int, int], np.ndarray] = {}
    for name in os.listdir(hdir):
        if not name.endswith(".heightmap"):
            continue
        parts = name[: -len(".heightmap")].split("_")
        try:
            tx, ty = int(parts[1]), int(parts[2])
        except (IndexError, ValueError):
            continue
        raw = np.frombuffer(open(os.path.join(hdir, name), "rb").read(), dtype=">u2")
        if raw.size != HEIGHT_RES * HEIGHT_RES:
            raise ValueError(f"{name}: {raw.size} ornek, {HEIGHT_RES ** 2} bekleniyordu")
        tiles[(tx, ty)] = raw.reshape(HEIGHT_RES, HEIGHT_RES).astype(np.uint16)

    if not tiles:
        return None

    min_x = min(t[0] for t in tiles)
    max_x = max(t[0] for t in tiles)
    min_y = min(t[1] for t in tiles)
    max_y = max(t[1] for t in tiles)
    rows = (max_y - min_y + 1) * CELLS + 1
    cols = (max_x - min_x + 1) * CELLS + 1
    mosaic = np.zeros((rows, cols), dtype=np.float64)
    for (tx, ty), tile in tiles.items():
        r0 = (ty - min_y) * CELLS
        c0 = (tx - min_x) * CELLS
        mosaic[r0:r0 + HEIGHT_RES, c0:c0 + HEIGHT_RES] = tile

    mosaic = -TILE_HEIGHT / 2 + (mosaic / 65535.0) * TILE_HEIGHT
    lighting, volume_top, _ = read_sea_level(map_dir)
    sea = lighting if lighting is not None else volume_top
    source = "Lighting.dat" if lighting is not None else ("Level.hierarchy" if volume_top else "none")

    splat_tiles: dict[tuple[int, int], np.ndarray] = {}
    sdir = os.path.join(map_dir, "Landscape", "Splatmaps")
    if os.path.isdir(sdir):
        for name in os.listdir(sdir):
            if not name.endswith(".splatmap"):
                continue
            parts = name[: -len(".splatmap")].split("_")
            try:
                stx, sty = int(parts[1]), int(parts[2])
            except (IndexError, ValueError):
                continue
            splat_tiles[(stx, sty)] = read_splatmap(open(os.path.join(sdir, name), "rb").read())

    holes: dict[tuple[int, int], np.ndarray] = {}
    hdir = os.path.join(map_dir, "Landscape", "Holes")
    if os.path.isdir(hdir):
        for name in os.listdir(hdir):
            if not name.endswith(".bin"):
                continue
            parts = name[: -len(".bin")].split("_")
            try:
                htx, hty = int(parts[1]), int(parts[2])
            except (IndexError, ValueError):
                continue
            _, hmask = read_holes(open(os.path.join(hdir, name), "rb").read())
            holes[(htx, hty)] = hmask

    return Terrain(mosaic, min_x * TILE_SIZE, min_y * TILE_SIZE,
                   sorted(tiles.keys()), sea, source, raw_tiles=tiles,
                   splat_tiles=splat_tiles, materials=read_tile_materials(map_dir),
                   holes=holes)
