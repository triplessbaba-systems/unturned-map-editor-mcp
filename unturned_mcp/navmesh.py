"""Environment/Navigation_*.dat: Unity/A* Pathfinding RecastGraph navmesh.

u8 version, center vec3, size vec3, u8 tileXCount, u8 tileZCount.
Per tile (z-major): u16 indexCount + u16 indices, u16 vertexCount + Int3 millimetres.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

import numpy as np

from .binary import Reader

GRID_MIN = -4096.0
GRID_SIZE = 8192.0


@dataclass
class NavFlag:
    center: tuple[float, float, float]
    size: tuple[float, float, float]
    vertices: list[tuple[float, float, float]]
    triangles: list[tuple[int, int, int]]

    @property
    def triangle_count(self) -> int:
        return len(self.triangles)


def read_navmesh(path: str) -> NavFlag | None:
    raw = open(path, "rb").read()
    r = Reader(raw)
    version = r.u8()
    if version == 0:
        return None
    center = r.vec3()
    size = r.vec3()
    tile_x = r.u8()
    tile_z = r.u8()

    vertices: list[tuple[float, float, float]] = []
    triangles: list[tuple[int, int, int]] = []
    for _ in range(tile_x * tile_z):
        index_count = r.u16()
        indices = [r.u16() for _ in range(index_count)]
        vert_count = r.u16()
        base = len(vertices)
        for _ in range(vert_count):
            vertices.append((r.i32() / 1000.0, r.i32() / 1000.0, r.i32() / 1000.0))
        for i in range(0, index_count - 2, 3):
            triangles.append((base + indices[i], base + indices[i + 1], base + indices[i + 2]))
    return NavFlag(center, size, vertices, triangles)


def load_navmeshes(environment_dir: str) -> list[NavFlag]:
    flags: list[NavFlag] = []
    missing = 0
    index = 0
    while missing < 5:
        path = os.path.join(environment_dir, f"Navigation_{index}.dat")
        index += 1
        if not os.path.exists(path):
            missing += 1
            continue
        missing = 0
        flag = read_navmesh(path)
        if flag is not None:
            flags.append(flag)
    return flags


def _point_in_triangle(px, pz, ax, az, bx, bz, cx, cz) -> bool:
    d1 = (px - bx) * (az - bz) - (ax - bx) * (pz - bz)
    d2 = (px - cx) * (bz - cz) - (bx - cx) * (pz - cz)
    d3 = (px - ax) * (cz - az) - (cx - ax) * (pz - az)
    neg = (d1 < 0) or (d2 < 0) or (d3 < 0)
    pos = (d1 > 0) or (d2 > 0) or (d3 > 0)
    return not (neg and pos)


def coverage_grid(flags: list[NavFlag], cell: float = 4.0) -> np.ndarray:
    """XZ kapsama izgarasi: True = en az bir navmesh ucgeni bu hucrenin merkezini kapsiyor."""
    side = int(round(GRID_SIZE / cell))
    grid = np.zeros((side, side), dtype=bool)
    inv = 1.0 / cell
    for flag in flags:
        verts = flag.vertices
        for a, b, c in flag.triangles:
            ax, _ay, az = verts[a]
            bx, _by, bz = verts[b]
            cx, _cy, cz = verts[c]
            x0 = max(0, int((min(ax, bx, cx) - GRID_MIN) * inv))
            x1 = min(side - 1, int((max(ax, bx, cx) - GRID_MIN) * inv))
            z0 = max(0, int((min(az, bz, cz) - GRID_MIN) * inv))
            z1 = min(side - 1, int((max(az, bz, cz) - GRID_MIN) * inv))
            for ix in range(x0, x1 + 1):
                px = GRID_MIN + (ix + 0.5) * cell
                for iz in range(z0, z1 + 1):
                    if grid[iz, ix]:
                        continue
                    pz = GRID_MIN + (iz + 0.5) * cell
                    if _point_in_triangle(px, pz, ax, az, bx, bz, cx, cz):
                        grid[iz, ix] = True
    return grid


def sample_grid(grid: np.ndarray, x: float, z: float, cell: float = 4.0) -> bool:
    side = grid.shape[0]
    ix = int((x - GRID_MIN) / cell)
    iz = int((z - GRID_MIN) / cell)
    if not (0 <= ix < side and 0 <= iz < side):
        return False
    return bool(grid[iz, ix])
