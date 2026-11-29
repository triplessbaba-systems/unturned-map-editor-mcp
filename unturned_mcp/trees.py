"""Terrain/Trees.dat: v8 duz liste (GUID + transform + isGenerated).

PEI: 1 + 4 + 1694*55 = 93.175 bayt. Bu denklem formatin dogrulamasi.
"""
from __future__ import annotations

from dataclasses import dataclass

from .binary import Reader, Writer
from .level import guid_from_raw, guid_to_raw

RECORD_SIZE = 55


@dataclass
class PlacedTree:
    pos: tuple[float, float, float]
    rot: tuple[float, float, float]
    scale: tuple[float, float, float]
    guid: str
    generated: bool

    def as_dict(self) -> dict:
        return {
            "guid": self.guid,
            "position": [round(v, 2) for v in self.pos],
            "rotation": [round(v, 2) for v in self.rot],
            "scale": [round(v, 3) for v in self.scale],
        }


def read_trees(raw: bytes) -> tuple[int, list[PlacedTree]]:
    r = Reader(raw)
    version = r.u8()
    if version == 0:
        return version, []
    if version < 7:
        # bolge bazli eski kodlama: 64x64 hucre, her agac icin legacy id + (v6+) GUID + pozisyon
        trees: list[PlacedTree] = []
        for _ in range(64):
            for _ in range(64):
                count = r.u16()
                for _ in range(count):
                    legacy_id = r.u16()
                    guid = guid_from_raw(r.guid_raw()) if version >= 6 else ""
                    pos = r.vec3()
                    generated = r.bool()
                    if guid or legacy_id:
                        trees.append(PlacedTree(pos, (0.0, 0.0, 0.0), (1.0, 1.0, 1.0), guid, generated))
        if r.remaining:
            raise ValueError(f"Trees.dat sonunda {r.remaining} bayt arti kaldi")
        return version, trees
    count = r.i32()
    trees = []
    for _ in range(count):
        guid_raw = r.take(r.u16())
        pos = r.vec3()
        rot = r.vec3() if version >= 8 else (0.0, 0.0, 0.0)
        scale = r.vec3() if version >= 8 else (1.0, 1.0, 1.0)
        generated = r.bool()
        trees.append(PlacedTree(pos, rot, scale, guid_from_raw(guid_raw), generated))
    if r.remaining:
        raise ValueError(f"Trees.dat sonunda {r.remaining} bayt arti kaldi")
    return version, trees


def write_trees(version: int, trees: list[PlacedTree]) -> bytes:
    version = max(8, version)
    w = Writer()
    w.u8(version)
    valid = [t for t in trees if t.guid]
    w.i32(len(valid))
    for t in valid:
        w.guid_raw(guid_to_raw(t.guid))
        w.vec3(t.pos)
        w.vec3(t.rot)
        w.vec3(t.scale)
        w.bool(t.generated)
    return w.bytes()
