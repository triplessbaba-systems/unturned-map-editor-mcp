"""Environment/Paths.dat ve Roads.dat: Bezier yol spline'lari + materyal tablosu.

Paths v6: u8 surum, u16 adet; yol = u16 joint, u8 materyal, bool loop, GUID,
joint = vertex + tangent0 + tangent1 + u8 mod + f32 offset + bool ignore.
Roads v2: u8 surum, u8 adet; materyal = width, height, depth, offset, concrete.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .binary import Reader, Writer
from .guids import guid_from_raw, guid_to_raw


@dataclass
class RoadJoint:
    vertex: tuple[float, float, float]
    tangent0: tuple[float, float, float] = (0.0, 0.0, 0.0)
    tangent1: tuple[float, float, float] = (0.0, 0.0, 0.0)
    mode: int = 0
    offset: float = 0.0
    ignore_terrain: bool = False


@dataclass
class PlacedRoad:
    material: int
    is_loop: bool
    joints: list[RoadJoint] = field(default_factory=list)
    road_asset: str = ""
    road_asset_raw: bytes = b""

    def as_dict(self) -> dict:
        return {
            "material": self.material,
            "loop": self.is_loop,
            "joints": len(self.joints),
            "points": [[round(v, 2) for v in j.vertex] for j in self.joints[:8]],
        }


@dataclass
class RoadMaterial:
    width: float
    height: float
    depth: float
    offset: float
    concrete: bool

    def as_dict(self) -> dict:
        return {"width": round(self.width, 2), "height": round(self.height, 2),
                "depth": round(self.depth, 2), "offset": round(self.offset, 2),
                "concrete": self.concrete}


def read_materials(raw: bytes) -> tuple[int, list[RoadMaterial]]:
    r = Reader(raw)
    version = r.u8()
    if version < 1:
        return version, []
    count = r.u8()
    out = []
    for _ in range(count):
        width = r.f32()
        height = r.f32()
        depth = r.f32()
        offset = r.f32() if version > 1 else 0.0
        concrete = r.bool()
        out.append(RoadMaterial(width, height, depth, offset, concrete))
    if r.remaining:
        raise ValueError(f"Roads.dat sonunda {r.remaining} bayt arti kaldi")
    return version, out


def write_materials(version: int, materials: list[RoadMaterial]) -> bytes:
    version = max(2, version)
    w = Writer()
    w.u8(version)
    w.u8(len(materials))
    for m in materials:
        w.f32(m.width)
        w.f32(m.height)
        w.f32(m.depth)
        w.f32(m.offset)
        w.bool(m.concrete)
    return w.bytes()


def read_paths(raw: bytes) -> tuple[int, list[PlacedRoad]]:
    r = Reader(raw)
    version = r.u8()
    if version <= 1:
        return version, []
    count = r.u16()
    roads: list[PlacedRoad] = []
    for _ in range(count):
        length = r.u16()
        material = r.u8()
        is_loop = r.bool() if version > 2 else False
        guid_raw = r.guid_raw() if version >= 6 else b""
        joints: list[RoadJoint] = []
        for _ in range(length):
            vertex = r.vec3()
            t0 = t1 = (0.0, 0.0, 0.0)
            mode = 0
            if version > 2:
                t0 = r.vec3()
                t1 = r.vec3()
                mode = r.u8()
            offset = r.f32() if version > 4 else 0.0
            ignore = r.bool() if version > 3 else False
            joints.append(RoadJoint(vertex, t0, t1, mode, offset, ignore))
        roads.append(PlacedRoad(material, is_loop, joints,
                                guid_from_raw(guid_raw), guid_raw))
    if r.remaining:
        raise ValueError(f"Paths.dat sonunda {r.remaining} bayt arti kaldi")
    return version, roads


def write_paths(version: int, roads: list[PlacedRoad]) -> bytes:
    version = max(6, version)
    w = Writer()
    w.u8(version)
    w.u16(len(roads))
    for road in roads:
        w.u16(len(road.joints))
        w.u8(road.material)
        w.bool(road.is_loop)
        raw = road.road_asset_raw or (guid_to_raw(road.road_asset)
                                      if road.road_asset else b"\x00" * 16)
        w.guid_raw(raw)
        for j in road.joints:
            w.vec3(j.vertex)
            w.vec3(j.tangent0)
            w.vec3(j.tangent1)
            w.u8(j.mode)
            w.f32(j.offset)
            w.bool(j.ignore_terrain)
    return w.bytes()


def bezier_points(road: PlacedRoad, steps: int = 8) -> list[tuple[float, float, float]]:
    """Segmentleri ornekler; kapali yolda son segmenti de ekler."""
    out: list[tuple[float, float, float]] = []
    if len(road.joints) < 2:
        return [j.vertex for j in road.joints]
    segs = len(road.joints) if road.is_loop else len(road.joints) - 1
    for s in range(segs):
        a = road.joints[s]
        b = road.joints[(s + 1) % len(road.joints)]
        p0 = a.vertex
        p1 = (a.vertex[0] + a.tangent1[0], a.vertex[1] + a.tangent1[1], a.vertex[2] + a.tangent1[2])
        p2 = (b.vertex[0] + b.tangent0[0], b.vertex[1] + b.tangent0[1], b.vertex[2] + b.tangent0[2])
        p3 = b.vertex
        for i in range(steps):
            t = i / steps
            u = 1.0 - t
            out.append(tuple(
                u * u * u * p0[k] + 3 * u * u * t * p1[k] + 3 * u * t * t * p2[k] + t * t * t * p3[k]
                for k in range(3)
            ))
    out.append(road.joints[0].vertex if road.is_loop else road.joints[-1].vertex)
    return out


def smooth_tangents(points: list[tuple[float, float, float]]) -> list[tuple[tuple, tuple]]:
    """Catmull-Rom benzeri tangent ciftleri: duz polyline yerine yumusak yol."""
    n = len(points)
    tangents = []
    for i in range(n):
        if i == 0:
            t = ((points[1][0] - points[0][0]) / 3.0,
                 (points[1][1] - points[0][1]) / 3.0,
                 (points[1][2] - points[0][2]) / 3.0)
            tangents.append(((-t[0], -t[1], -t[2]), t))
        elif i == n - 1:
            t = ((points[-1][0] - points[-2][0]) / 3.0,
                 (points[-1][1] - points[-2][1]) / 3.0,
                 (points[-1][2] - points[-2][2]) / 3.0)
            tangents.append(((-t[0], -t[1], -t[2]), t))
        else:
            t1 = ((points[i + 1][0] - points[i - 1][0]) / 6.0,
                  (points[i + 1][1] - points[i - 1][1]) / 6.0,
                  (points[i + 1][2] - points[i - 1][2]) / 6.0)
            tangents.append(((-t1[0], -t1[1], -t1[2]), t1))
    return tangents
