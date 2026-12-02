"""Foliage.blob: 32 m / 64 m tiles, instanced mesh transforms.

Format (V2): little-endian header `i32 version, i32 tileCount`, per tile
`i32 x, i32 y, i64 bodyOffset`, then `i32 assetCount` + 16-byte .NET GUIDs.
Body: per tile `i32 groupCount`; per group `i32 assetIndex, i32 matrixCount`;
then matrixCount * (16 f32 column-major transform + u8 clearWhenBaked).

Older V1 stores a GUID per group instead of an asset index. Writes always use V2.
"""
from __future__ import annotations

import math
import os
import struct
from dataclasses import dataclass, field

import numpy as np

from .guids import guid_from_raw, guid_to_raw

TILE_M = 32.0
VERSION = 2
HEADER = struct.Struct("<ii")
TILE_HEADER = struct.Struct("<iiq")


@dataclass
class FoliageGroup:
    guid: str
    matrices: np.ndarray = field(default_factory=lambda: np.empty((0, 16), np.float32))
    flags: np.ndarray = field(default_factory=lambda: np.empty((0,), np.uint8))

    @property
    def count(self) -> int:
        return int(len(self.matrices))

    def positions(self) -> np.ndarray:
        return self.matrices[:, 12:15]


@dataclass
class FoliageTile:
    x: int
    y: int
    groups: list[FoliageGroup] = field(default_factory=list)

    @property
    def count(self) -> int:
        return sum(g.count for g in self.groups)


@dataclass
class FoliageMap:
    version: int = VERSION
    asset_guids: list[str] = field(default_factory=list)
    tiles: dict[tuple[int, int], FoliageTile] = field(default_factory=dict)

    @property
    def instances(self) -> int:
        return sum(t.count for t in self.tiles.values())

    def tile(self, x: int, y: int) -> FoliageTile:
        key = (int(x), int(y))
        if key not in self.tiles:
            self.tiles[key] = FoliageTile(*key)
        return self.tiles[key]

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for tile in self.tiles.values():
            for group in tile.groups:
                out[group.guid] = out.get(group.guid, 0) + group.count
        return out


def _read_i32(raw: bytes, pos: int) -> tuple[int, int]:
    return struct.unpack_from("<i", raw, pos)[0], pos + 4


def _check_count(value: int, remaining: int, unit: int, what: str) -> None:
    if value < 0 or value * unit > remaining:
        raise ValueError(f"Foliage.blob: gecersiz {what} sayisi {value}")


def read_foliage(raw: bytes) -> FoliageMap:
    if len(raw) < HEADER.size:
        raise ValueError("Foliage.blob basligi eksik")
    version, tile_count = HEADER.unpack_from(raw, 0)
    if version not in (1, VERSION):
        raise ValueError(f"desteklenmeyen Foliage.blob surumu {version}")
    pos = HEADER.size
    _check_count(tile_count, len(raw) - pos, TILE_HEADER.size, "tile")
    coords: list[tuple[int, int, int]] = []
    for _ in range(tile_count):
        x, y, offset = TILE_HEADER.unpack_from(raw, pos)
        pos += TILE_HEADER.size
        coords.append((x, y, offset))

    assets: list[str] = []
    if version >= 2:
        asset_count, pos = _read_i32(raw, pos)
        _check_count(asset_count, len(raw) - pos, 16, "asset")
        for _ in range(asset_count):
            assets.append(guid_from_raw(raw[pos:pos + 16]))
            pos += 16
    body = pos
    result = FoliageMap(version=version, asset_guids=list(assets))
    for x, y, offset in coords:
        p = body + offset
        if p < body or p + 4 > len(raw):
            raise ValueError(f"Foliage.blob: tile {x},{y} offset aralik disi")
        group_count, p = _read_i32(raw, p)
        _check_count(group_count, len(raw) - p, 8, "group")
        groups: list[FoliageGroup] = []
        for _ in range(group_count):
            if version >= 2:
                index, p = _read_i32(raw, p)
                guid = assets[index] if 0 <= index < len(assets) else ""
            else:
                if p + 16 > len(raw):
                    raise ValueError("Foliage.blob: V1 GUID eksik")
                guid = guid_from_raw(raw[p:p + 16])
                p += 16
            matrix_count, p = _read_i32(raw, p)
            _check_count(matrix_count, len(raw) - p, 65, "matrix")
            if matrix_count:
                block = np.frombuffer(raw, dtype=np.uint8, count=matrix_count * 65,
                                      offset=p).reshape(matrix_count, 65)
                matrices = block[:, :64].copy().view("<f4").reshape(matrix_count, 16)
                flags = block[:, 64].copy()
                p += matrix_count * 65
            else:
                matrices = np.empty((0, 16), np.float32)
                flags = np.empty((0,), np.uint8)
            groups.append(FoliageGroup(guid, matrices, flags))
        result.tiles[(int(x), int(y))] = FoliageTile(int(x), int(y), groups)
    return result


def write_foliage(data: FoliageMap) -> bytes:
    """Serialize as V2, rebuilding the asset table and tile offsets."""
    assets = list(dict.fromkeys(data.asset_guids))
    for tile in data.tiles.values():
        for group in tile.groups:
            if group.guid and group.guid not in assets:
                assets.append(group.guid)
    index = {guid: i for i, guid in enumerate(assets)}
    tiles = sorted(data.tiles.values(), key=lambda t: (t.x, t.y))
    body = bytearray()
    offsets: list[int] = []
    for tile in tiles:
        offsets.append(len(body))
        body += struct.pack("<i", len(tile.groups))
        for group in tile.groups:
            body += struct.pack("<ii", index.get(group.guid, 0), group.count)
            if group.count:
                block = np.empty((group.count, 65), np.uint8)
                block[:, :64] = np.asarray(group.matrices, dtype="<f4").view(np.uint8).reshape(
                    group.count, 64)
                block[:, 64] = np.asarray(group.flags, dtype=np.uint8).reshape(group.count)
                body += block.tobytes()
    out = bytearray()
    out += struct.pack("<ii", VERSION, len(tiles))
    for tile, offset in zip(tiles, offsets, strict=True):
        out += TILE_HEADER.pack(tile.x, tile.y, offset)
    out += struct.pack("<i", len(assets))
    for guid in assets:
        try:
            out += guid_to_raw(guid)
        except ValueError:
            out += b"\x00" * 16
    out += body
    return bytes(out)


def load_foliage(level, force: bool = False) -> FoliageMap:
    if not force and getattr(level, "_foliage", None) is not None:
        return level._foliage
    path = os.path.join(level.path, "Foliage.blob")
    data = read_foliage(open(path, "rb").read()) if os.path.exists(path) else FoliageMap()
    level._foliage = data
    level._foliage_dirty = False
    return data


def save_foliage(level) -> dict:
    data = getattr(level, "_foliage", None)
    if data is None or not getattr(level, "_foliage_dirty", False):
        return {}
    raw = write_foliage(data)
    path = os.path.join(level.path, "Foliage.blob")
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(raw)
    os.replace(tmp, path)
    level._foliage_dirty = False
    return {"bytes": len(raw), "path": path, "tiles": len(data.tiles),
            "instances": data.instances}


def _matrix(x: float, y: float, z: float, scale: float, yaw: float) -> np.ndarray:
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    m = np.zeros(16, np.float32)
    m[0] = c * scale
    m[1] = 0.0
    m[2] = -s * scale
    m[5] = scale
    m[8] = s * scale
    m[10] = c * scale
    m[12], m[13], m[14] = x, y, z
    m[15] = 1.0
    return m


def scatter(level, asset_guid: str, rect=None, density: float = 4.0,
            seed: int = 1, scale=(0.75, 1.25), max_instances: int = 20000,
            max_attempts: int = 4) -> dict:
    """Rect icinde (x,z) noktalari secip foliage transformlari ekler.

    density: 100 m2 basina instance. rect: [x0,z0,x1,z1]; varsayilan harita.
    """
    import random

    from .town import terrain_ok

    guid = asset_guid.replace("-", "").lower()
    if len(guid) != 32:
        raise ValueError("asset_guid 32 karakter hex olmali")
    if density < 0 or max_instances < 0:
        raise ValueError("density ve max_instances negatif olamaz")
    terrain = level.terrain
    if terrain is None:
        raise ValueError("Bu haritada heightmap yok")
    h, w = terrain.heights.shape
    bounds = [terrain.origin_x, terrain.origin_z,
              terrain.origin_x + (w - 1) * 4.0, terrain.origin_z + (h - 1) * 4.0]
    if rect is None:
        rect = bounds
    x0, z0, x1, z1 = (float(v) for v in rect)
    if x1 < x0:
        x0, x1 = x1, x0
    if z1 < z0:
        z0, z1 = z1, z0
    area = max(0.0, x1 - x0) * max(0.0, z1 - z0)
    target = min(int(max_instances), int(area / 100.0 * density))
    if target <= 0:
        return {"added": 0, "target": 0, "tiles": 0, "instances": 0}

    data = load_foliage(level)
    rng = random.Random(seed)
    added = 0
    touched: set[tuple[int, int]] = set()
    before = data.instances
    for _ in range(target * max(1, max_attempts)):
        if added >= target:
            break
        x = rng.uniform(x0, x1)
        z = rng.uniform(z0, z1)
        if not terrain_ok(level, x, z):
            continue
        y = terrain.sample(x, z)
        if y is None:
            continue
        tx, ty = int(math.floor(x / TILE_M)), int(math.floor(z / TILE_M))
        tile = data.tile(tx, ty)
        group = next((g for g in tile.groups if g.guid == guid), None)
        if group is None:
            group = FoliageGroup(guid)
            tile.groups.append(group)
        group.matrices = np.vstack([group.matrices, _matrix(
            x, y, z, rng.uniform(*scale), rng.uniform(0.0, 360.0))])
        group.flags = np.append(group.flags, 0)
        touched.add((tx, ty))
        added += 1
    if added:
        level._foliage_dirty = True
    return {"added": added, "target": target, "tiles": len(touched),
            "instances": before + added, "seed": seed}


def clear(level, rect=None, asset_guid: str | None = None) -> dict:
    data = load_foliage(level)
    guid = asset_guid.replace("-", "").lower() if asset_guid else None
    if guid and len(guid) != 32:
        raise ValueError("asset_guid 32 karakter hex olmali")
    before = data.instances
    if rect is None and guid is None:
        data.tiles.clear()
    else:
        x0 = z0 = x1 = z1 = None
        if rect is not None:
            x0, z0, x1, z1 = (float(v) for v in rect)
            if x1 < x0:
                x0, x1 = x1, x0
            if z1 < z0:
                z0, z1 = z1, z0
        for key in list(data.tiles):
            tile = data.tiles[key]
            groups = []
            for group in tile.groups:
                if guid and group.guid != guid:
                    groups.append(group)
                    continue
                if x0 is None:
                    continue
                pos = group.positions()
                keep = ~((pos[:, 0] >= x0) & (pos[:, 0] <= x1)
                         & (pos[:, 2] >= z0) & (pos[:, 2] <= z1))
                if not keep.any():
                    continue
                group.matrices = group.matrices[keep]
                group.flags = group.flags[keep]
                groups.append(group)
            tile.groups = groups
            if not groups:
                del data.tiles[key]
    removed = before - data.instances
    if removed:
        level._foliage_dirty = True
    return {"removed": removed, "instances": data.instances}


def _asset_names(install) -> dict[str, str]:
    from pathlib import Path

    base = Path(install) / "Bundles" / "Assets" / "Landscapes" / "Foliage"
    out: dict[str, str] = {}
    if not base.is_dir():
        return out
    for path in base.rglob("*.asset"):
        try:
            text = path.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue
        guid = None
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("GUID "):
                guid = line[5:].strip().lower()
                break
        if guid:
            out[guid] = path.stem
    return out


def info(level, install=None) -> dict:
    data = load_foliage(level)
    counts = data.counts()
    names = _asset_names(install) if install is not None else {}
    assets = [{"guid": g, "count": c, "name": names.get(g)}
              for g, c in sorted(counts.items(), key=lambda kv: -kv[1])]
    return {"version": data.version, "tiles": len(data.tiles),
            "instances": data.instances, "assets": assets,
            "instances_per_tile": round(data.instances / max(1, len(data.tiles)), 1)}
