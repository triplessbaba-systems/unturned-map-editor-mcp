#!/usr/bin/env python3
"""
Unturned level probe.

Amac: oyunun yazdigi harita dosyalarini disaridan okuyup anlamlandirmak.
Su an: Level.dat (boyut), Level/Objects.dat (SAVEDATA_VERSION 12), Terrain/Trees.dat (>=7),
Landscape/Heightmaps/*.heightmap (257x257 big-endian uint16, 1024 m karo, 2048 m dikey aralik).

Cikti: terminale ozet + iki PNG (kabartma haritasi ve obje yogunlugu).

Kullanim:
    python tools/levelprobe.py "C:\\...\\Unturned\\Maps\\PEI"
"""
from __future__ import annotations

import json
import math
import os
import re
import struct
import sys
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageDraw

TILE_SIZE = 1024.0
TILE_HEIGHT = 2048.0
HEIGHT_RES = 257
CELLS = HEIGHT_RES - 1  # 256 hucce
CELL_M = TILE_SIZE / CELLS  # 4 m
WORLD_SIZE = 64  # Regions.WORLD_SIZE


# ----------------------------------------------------------------------------- binary reader

class Reader:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0

    def take(self, n: int) -> bytes:
        if self.pos + n > len(self.data):
            raise EOFError(f"{n} bayt istendi, {len(self.data) - self.pos} kaldi (pos={self.pos})")
        chunk = self.data[self.pos:self.pos + n]
        self.pos += n
        return chunk

    def u8(self) -> int:
        return self.take(1)[0]

    def u16(self) -> int:
        return struct.unpack("<H", self.take(2))[0]

    def i32(self) -> int:
        return struct.unpack("<i", self.take(4))[0]

    def u32(self) -> int:
        return struct.unpack("<I", self.take(4))[0]

    def u64(self) -> int:
        return struct.unpack("<Q", self.take(8))[0]

    def f32(self) -> float:
        return struct.unpack("<f", self.take(4))[0]

    def vec3(self) -> tuple[float, float, float]:
        return (self.f32(), self.f32(), self.f32())

    def guid(self) -> str:
        # Unturned River.ReadGuid: uint16 uzunluk oneki + 16 bayt .NET Guid (mixed-endian)
        length = self.u16()
        return self.take(length).hex()

    def string(self) -> str:
        # Unturned River.ReadString: 1 bayt uzunluk + UTF-8
        length = self.u8()
        return self.take(length).decode("utf-8", errors="replace")

    def eof(self) -> bool:
        return self.pos >= len(self.data)


# ----------------------------------------------------------------------------- level files

LEVEL_SIZES = ["Tiny", "Small", "Medium", "Large", "Insane"]


@dataclass
class LevelHeader:
    version: int
    steam_id: int
    size: str
    level_type: int | None


def read_level_dat(map_dir: str) -> LevelHeader:
    path = os.path.join(map_dir, "Level.dat")
    raw = open(path, "rb").read()
    r = Reader(raw)
    version = r.u8()
    steam_id = r.u64()
    size_idx = r.u8() if not r.eof() else 2
    level_type = r.u8() if not r.eof() else None
    return LevelHeader(
        version=version,
        steam_id=steam_id,
        size=LEVEL_SIZES[size_idx] if 0 <= size_idx < 5 else f"?({size_idx})",
        level_type=level_type,
    )


@dataclass
class Placed:
    pos: tuple[float, float, float]
    rot: tuple[float, float, float]
    scale: tuple[float, float, float]
    legacy_id: int
    guid: str
    guid_raw: bytes
    region: tuple[int, int]
    origin: int
    instance_id: int
    palette_guid: str
    palette_raw: bytes
    palette_index: int
    culling_allowed: bool


@dataclass
class ObjectsParse:
    version: int
    available_instance_id: int
    placed: list[Placed] = field(default_factory=list)
    bytes_total: int = 0
    bytes_consumed: int = 0
    trailing: int = 0
    region_hits: int = 0


def read_objects_dat(map_dir: str) -> ObjectsParse:
    path = os.path.join(map_dir, "Level", "Objects.dat")
    raw = open(path, "rb").read()
    r = Reader(raw)
    version = r.u8()
    if 2 < version < 3:
        r.u64()
    available = r.u32() if version > 8 else 0

    out = ObjectsParse(version=version, available_instance_id=available,
                       bytes_total=len(raw))

    for rx in range(WORLD_SIZE):
        for ry in range(WORLD_SIZE):
            count = r.u16()
            if count:
                out.region_hits += 1
            for _ in range(count):
                pos = r.vec3()
                rot = r.vec3()
                scale = r.vec3() if version > 3 else (1.0, 1.0, 1.0)
                legacy_id = r.u16()
                if 6 <= version <= 9:
                    r.string()
                guid_raw = r.take(r.u16()) if version > 7 else b""
                guid = guid_raw.hex()
                origin = r.u8() if version > 6 else 0
                instance_id = r.u32() if version > 8 else 0
                palette_guid, palette_raw, palette_index = "", b"", 0
                if version >= 11:
                    palette_raw = r.take(r.u16())
                    palette_guid = palette_raw.hex()
                    palette_index = r.i32()
                culling = bool(r.u8()) if version >= 12 else False
                out.placed.append(Placed(pos, rot, scale, legacy_id, guid, guid_raw,
                                         (rx, ry), origin, instance_id, palette_guid,
                                         palette_raw, palette_index, culling))

    out.bytes_consumed = r.pos
    out.trailing = len(raw) - r.pos
    return out


@dataclass
class PlacedTree:
    pos: tuple[float, float, float]
    rot: tuple[float, float, float]
    scale: tuple[float, float, float]
    guid: str


def write_objects_dat(parse: ObjectsParse, path: str) -> int:
    """Okunan modeli v12 formatinda geri yazar. Round-trip testinin kalbi."""
    if parse.version != 12:
        raise ValueError(f"yazici yalnizca v12 destekliyor, dosya v{parse.version}")
    buf = bytearray()
    buf.append(12)
    buf += struct.pack("<I", parse.available_instance_id)
    by_region: dict[tuple[int, int], list[Placed]] = {}
    for p in parse.placed:
        by_region.setdefault(p.region, []).append(p)
    for rx in range(WORLD_SIZE):
        for ry in range(WORLD_SIZE):
            recs = by_region.get((rx, ry), [])
            buf += struct.pack("<H", len(recs))
            for p in recs:
                buf += struct.pack("<3f", *p.pos)
                buf += struct.pack("<3f", *p.rot)
                buf += struct.pack("<3f", *p.scale)
                buf += struct.pack("<H", p.legacy_id)
                buf += struct.pack("<H", len(p.guid_raw))
                buf += p.guid_raw
                buf.append(p.origin)
                buf += struct.pack("<I", p.instance_id)
                buf += struct.pack("<H", len(p.palette_raw))
                buf += p.palette_raw
                buf += struct.pack("<i", p.palette_index)
                buf.append(1 if p.culling_allowed else 0)
    with open(path, "wb") as fh:
        fh.write(buf)
    return len(buf)


def read_trees_dat(map_dir: str) -> list[PlacedTree]:
    path = os.path.join(map_dir, "Terrain", "Trees.dat")
    if not os.path.exists(path):
        return []
    raw = open(path, "rb").read()
    r = Reader(raw)
    version = r.u8()
    if version == 0:
        return []
    trees: list[PlacedTree] = []
    if version < 7:
        # bolge bazli eski kodlama: 64x64 hucce, ushort sayim
        for _ in range(WORLD_SIZE):
            for _ in range(WORLD_SIZE):
                count = r.u16()
                for _ in range(count):
                    legacy_id = r.u16()
                    guid = r.guid() if version >= 6 else ""
                    pos = r.vec3()
                    r.u8()
                    if guid or legacy_id:
                        trees.append(PlacedTree(pos, (0.0, 0.0, 0.0), (1.0, 1.0, 1.0), guid))
        return trees

    count = r.i32()
    for _ in range(count):
        guid = r.guid()
        pos = r.vec3()
        rot = (0.0, 0.0, 0.0)
        scale = (1.0, 1.0, 1.0)
        if version >= 8:
            rot = r.vec3()
            scale = r.vec3()
        r.u8()  # isGenerated
        if guid != "0" * 32:
            trees.append(PlacedTree(pos, rot, scale, guid))
    return trees


# ----------------------------------------------------------------------------- terrain mosaic

@dataclass
class Terrain:
    heights: np.ndarray          # (rows=Z, cols=X) metre cinsinden
    origin_x: float
    origin_z: float
    tile_coords: list[tuple[int, int]]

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


def read_sea_level(map_dir: str) -> tuple[float | None, float | None, float | None]:
    """Deniz yuzeyi iki bagimsiz kaynaktan: Lighting.dat (SeaLevel * 256) ve
    Level.hierarchy'deki Is_Sea_Level hacminin tepe noktasi (Y + Scale_Y/2).
    Doner: (lighting, hacim_tepe, hacim_merkez)."""
    lighting = None
    path = os.path.join(map_dir, "Environment", "Lighting.dat")
    if os.path.exists(path):
        raw = open(path, "rb").read()
        if len(raw) >= 22 and raw[0] >= 5:
            sea = struct.unpack_from("<f", raw, 18)[0]
            lighting = sea * 256.0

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


def read_terrain(map_dir: str) -> Terrain | None:
    hdir = os.path.join(map_dir, "Landscape", "Heightmaps")
    if not os.path.isdir(hdir):
        return None
    tiles: dict[tuple[int, int], np.ndarray] = {}
    for name in os.listdir(hdir):
        if not name.endswith(".heightmap"):
            continue
        parts = name[:-len(".heightmap")].split("_")
        # Tile_x_y_Source
        try:
            tx, ty = int(parts[1]), int(parts[2])
        except (IndexError, ValueError):
            continue
        raw = np.frombuffer(open(os.path.join(hdir, name), "rb").read(), dtype=">u2")
        if raw.size != HEIGHT_RES * HEIGHT_RES:
            raise ValueError(f"{name}: {raw.size} ornek, {HEIGHT_RES ** 2} bekleniyordu")
        tiles[(tx, ty)] = raw.reshape(HEIGHT_RES, HEIGHT_RES)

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
        # tile[hx, hy]: hx -> Z, hy -> X (Landscape.getWorldPosition)
        # yani satir = Z (hx), kolon = X (hy); transpoze yok.
        r0 = (ty - min_y) * CELLS
        c0 = (tx - min_x) * CELLS
        mosaic[r0:r0 + HEIGHT_RES, c0:c0 + HEIGHT_RES] = tile

    # normalized [0,1] -> -1024..+1024 m
    mosaic = -TILE_HEIGHT / 2 + (mosaic / 65535.0) * TILE_HEIGHT
    return Terrain(mosaic, min_x * TILE_SIZE, min_y * TILE_SIZE,
                   sorted(tiles.keys()))


# ----------------------------------------------------------------------------- render

def hillshade(heights: np.ndarray, cell: float) -> np.ndarray:
    gy, gx = np.gradient(heights, cell)
    # isik kuzeybati'dan: normal vektorunu sabit bir yone gore aydinlat
    nx, ny, nz = -gx, -gy, np.ones_like(heights)
    norm = np.sqrt(nx * nx + ny * ny + nz * nz)
    nx, ny, nz = nx / norm, ny / norm, nz / norm
    lx, ly, lz = -0.6, -0.6, 0.53
    shade = np.clip(nx * lx + ny * ly + nz * lz, 0, 1)
    return shade


def render(map_dir: str, objects: ObjectsParse, trees: list[PlacedTree],
           terrain: Terrain, out_dir: str, sea_level: float | None) -> tuple[str, str]:
    os.makedirs(out_dir, exist_ok=True)
    h = terrain.heights
    shade = hillshade(h, CELL_M)

    # yukseklik -> renk (alcak koyu yesil, yuksek gri-kahve)
    hn = np.clip((h + TILE_HEIGHT / 2) / TILE_HEIGHT, 0, 1)
    r = (60 + 120 * hn).astype(np.float64)
    g = (90 + 100 * hn).astype(np.float64)
    b = (60 + 90 * hn).astype(np.float64)
    lit = 0.35 + 0.95 * shade
    rgb = np.stack([r * lit, g * lit, b * lit], axis=-1)

    # deniz: Is_Sea_Level hacminin Y'si altinda kalan her yer su
    water = h <= (sea_level if sea_level is not None else 0.25)
    if water.any():
        rgb[water] = rgb[water] * 0.35 + np.array([38, 86, 140]) * 0.65

    rgb = np.clip(rgb, 0, 255).astype(np.uint8)
    img = Image.fromarray(rgb, "RGB").convert("RGBA")

    # dunya -> piksel
    def px(x: float, z: float) -> tuple[float, float]:
        return ((x - terrain.origin_x) / CELL_M, (z - terrain.origin_z) / CELL_M)

    # obje kapladigi alana kirp (kenar/border karolarini at)
    if objects.placed:
        xs = [p.pos[0] for p in objects.placed]
        zs = [p.pos[2] for p in objects.placed]
        c0 = max(0, int(px(min(xs) - 160, 0)[0]))
        c1 = min(img.width, int(px(max(xs) + 160, 0)[0]))
        r0 = max(0, int(px(0, min(zs) - 160)[1]))
        r1 = min(img.height, int(px(0, max(zs) + 160)[1]))
        img = img.crop((c0, r0, c1, r1))
        offset = (c0, r0)
    else:
        offset = (0, 0)

    scale = 2
    img = img.resize((img.width * scale, img.height * scale), Image.LANCZOS)
    draw = ImageDraw.Draw(img, "RGBA")

    def s(x: float, z: float) -> tuple[float, float]:
        sx, sy = px(x, z)
        return ((sx - offset[0]) * scale, (sy - offset[1]) * scale)

    for t in trees:
        x, y = s(t.pos[0], t.pos[2])
        if 0 <= x < img.width and 0 <= y < img.height:
            draw.ellipse([x - 1.2, y - 1.2, x + 1.2, y + 1.2], fill=(24, 78, 36, 120))

    for p in objects.placed:
        x, y = s(p.pos[0], p.pos[2])
        if 0 <= x < img.width and 0 <= y < img.height:
            draw.rectangle([x - 1.1, y - 1.1, x + 1.1, y + 1.1], fill=(226, 78, 32, 190))

    # olcek cubugu: 1 km
    bar = int(1024 / CELL_M) * scale
    draw.rectangle([20, 20, 20 + bar, 28], fill=(255, 255, 255, 220))
    draw.text((20, 32), "1 km", fill=(255, 255, 255, 235))

    base = os.path.join(out_dir, "terrain.png")
    overlay = os.path.join(out_dir, "objects_overlay.png")
    Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).save(base)
    img.convert("RGB").save(overlay, quality=92)
    return base, overlay


# ----------------------------------------------------------------------------- main

def main() -> int:
    flags = {a for a in sys.argv[1:] if a.startswith("--")}
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 2
    map_dir = args[0]
    out_dir = args[1] if len(args) > 1 else os.path.join("out", os.path.basename(map_dir))

    header = read_level_dat(map_dir)
    objects = read_objects_dat(map_dir)
    trees = read_trees_dat(map_dir)
    terrain = read_terrain(map_dir)
    forest = read_sea_level(map_dir)
    sea_lighting, sea_volume_top, sea_volume_center = forest
    sea_level = sea_lighting if sea_lighting is not None else sea_volume_top

    positions = np.array([p.pos for p in objects.placed]) if objects.placed else np.zeros((0, 3))
    bbox = None
    if len(positions):
        bbox = {
            "x": [round(float(positions[:, 0].min()), 1), round(float(positions[:, 0].max()), 1)],
            "y": [round(float(positions[:, 1].min()), 1), round(float(positions[:, 1].max()), 1)],
            "z": [round(float(positions[:, 2].min()), 1), round(float(positions[:, 2].max()), 1)],
        }

    # zeminle karsilastir: pivot ile zemin arasindaki fark (prefab pivotu != taban olabilir)
    buried = floating = unknown = 0
    worst = []
    deltas: list[float] = []
    if terrain is not None:
        for p in objects.placed:
            th = terrain.sample(p.pos[0], p.pos[2])
            if th is None:
                unknown += 1
                continue
            delta = p.pos[1] - th
            deltas.append(delta)
            if delta < -2.0:
                buried += 1
            elif delta > 2.0:
                floating += 1
                worst.append((round(delta, 1), tuple(round(v, 1) for v in p.pos)))
        worst.sort(reverse=True)
    else:
        unknown = len(objects.placed)

    guid_counts: dict[str, int] = {}
    for p in objects.placed:
        guid_counts[p.guid] = guid_counts.get(p.guid, 0) + 1
    top = sorted(guid_counts.items(), key=lambda kv: -kv[1])[:10]

    report = {
        "map": os.path.basename(map_dir),
        "level": header.__dict__,
        "objects": {
            "version": objects.version,
            "available_instance_id": objects.available_instance_id,
            "count": len(objects.placed),
            "regions_used": objects.region_hits,
            "bytes_total": objects.bytes_total,
            "bytes_consumed": objects.bytes_consumed,
            "trailing_bytes": objects.trailing,
            "bbox": bbox,
            "buried_gt_2m": buried,
            "floating_gt_2m": floating,
            "outside_terrain": unknown,
            "pivot_delta_m_p5_p50_p95": (
                [round(float(v), 2) for v in np.percentile(deltas, [5, 50, 95])]
                if deltas else None
            ),
            "top_guids": [{"guid": g, "count": c} for g, c in top],
        },
        "trees": len(trees),
        "terrain": None if terrain is None else {
            "tiles": len(terrain.tile_coords),
            "rows": int(terrain.heights.shape[0]),
            "cols": int(terrain.heights.shape[1]),
            "origin": [terrain.origin_x, terrain.origin_z],
            "min_m": round(float(terrain.heights.min()), 1),
            "max_m": round(float(terrain.heights.max()), 1),
            "sea_level_m": None if sea_level is None else round(sea_level, 3),
            "sea_level_lighting_m": None if sea_lighting is None else round(sea_lighting, 3),
            "sea_level_volume_top_m": None if sea_volume_top is None else round(sea_volume_top, 3),
            "sea_volume_center_m": None if sea_volume_center is None else round(sea_volume_center, 3),
        },
        "floating_examples": worst[:5],
    }

    if "--roundtrip" in flags:
        import tempfile
        src = os.path.join(map_dir, "Level", "Objects.dat")
        tmp = os.path.join(tempfile.gettempdir(), f"objects_{os.path.basename(map_dir)}.dat")
        written = write_objects_dat(objects, tmp)
        identical = open(tmp, "rb").read() == open(src, "rb").read()
        os.remove(tmp)
        report["roundtrip"] = {
            "bytes_written": written,
            "byte_identical": identical,
        }

    if terrain is not None:
        base, overlay = render(map_dir, objects, trees, terrain, out_dir, sea_level)
        report["images"] = {"terrain": base, "objects": overlay}

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
