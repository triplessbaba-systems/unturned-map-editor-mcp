"""Environment/Bounds.dat + Flags_Data.dat: zombi spawn bolgeleri.

Bounds.dat: u8 surum, u8 adet, bolge = center vec3 + size vec3.
Flags_Data.dat: u8 surum, u8 adet, bolge = difficulty string, u8 maxZombies,
bool spawnZombies (v>2), bool hyperAgro (v>=4), i32 maxBossZombies (v>=5).
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from .binary import Reader, Writer


@dataclass
class NavBound:
    center: tuple[float, float, float]
    size: tuple[float, float, float]
    difficulty: str = ""
    max_zombies: int = 64
    spawn_zombies: bool = True
    hyper_agro: bool = False
    max_boss_zombies: int = -1

    def contains(self, x: float, z: float) -> bool:
        return (abs(x - self.center[0]) <= self.size[0] * 0.5
                and abs(z - self.center[2]) <= self.size[2] * 0.5)

    def as_dict(self) -> dict:
        return {
            "center": [round(v, 1) for v in self.center],
            "size": [round(v, 1) for v in self.size],
            "difficulty": self.difficulty,
            "max_zombies": self.max_zombies,
            "spawn_zombies": self.spawn_zombies,
            "hyper_agro": self.hyper_agro,
            "max_boss_zombies": self.max_boss_zombies,
        }


def read_bounds(raw: bytes) -> tuple[int, list[NavBound]]:
    r = Reader(raw)
    version = r.u8()
    if version == 0:
        return version, []
    count = r.u8()
    out = []
    for _ in range(count):
        center = r.vec3()
        size = r.vec3()
        out.append(NavBound(center, size))
    if r.remaining:
        raise ValueError(f"Bounds.dat sonunda {r.remaining} bayt arti kaldi")
    return version, out


def write_bounds(version: int, bounds: list[NavBound]) -> bytes:
    w = Writer()
    w.u8(version or 1)
    w.u8(len(bounds))
    for b in bounds:
        w.vec3(b.center)
        w.vec3(b.size)
    return w.bytes()


def read_flags(raw: bytes) -> tuple[int, list[NavBound]]:
    r = Reader(raw)
    version = r.u8()
    if version == 0:
        return version, []
    n = r.u8()
    out = []
    for _ in range(n):
        difficulty = r.string()
        max_z = r.u8() if version > 1 else 64
        spawn = r.bool() if version > 2 else True
        hyper = r.bool() if version >= 4 else False
        max_boss = r.i32() if version >= 5 else -1
        out.append(NavBound((0, 0, 0), (0, 0, 0), difficulty, max_z, spawn, hyper, max_boss))
    return version, out


def write_flags(version: int, bounds: list[NavBound]) -> bytes:
    v = version or 1
    w = Writer()
    w.u8(v)
    w.u8(len(bounds))
    for b in bounds:
        data = b.difficulty.encode("utf-8")
        w.u8(len(data))
        w.raw(data)
        if v > 1:
            w.u8(b.max_zombies)
        if v > 2:
            w.bool(b.spawn_zombies)
        if v >= 4:
            w.bool(b.hyper_agro)
        if v >= 5:
            w.i32(b.max_boss_zombies)
    return w.bytes()


def load_nav(environment_dir: str) -> tuple[int, int, list[NavBound], list[NavBound]]:
    bounds_path = os.path.join(environment_dir, "Bounds.dat")
    flags_path = os.path.join(environment_dir, "Flags_Data.dat")
    if not os.path.exists(bounds_path):
        return 0, 0, [], []
    bv, bounds = read_bounds(open(bounds_path, "rb").read())
    extras: list[NavBound] = []
    fv = 0
    if os.path.exists(flags_path):
        fv, flags = read_flags(open(flags_path, "rb").read())
        for i, f in enumerate(flags):
            if i < len(bounds):
                b = bounds[i]
                b.difficulty = f.difficulty
                b.max_zombies = f.max_zombies
                b.spawn_zombies = f.spawn_zombies
                b.hyper_agro = f.hyper_agro
                b.max_boss_zombies = f.max_boss_zombies
            else:
                extras.append(f)
    return bv, fv, bounds, extras


def flags_for(bounds: list[NavBound], extras: list[NavBound] | None = None) -> list[NavBound]:
    out = [NavBound(b.center, b.size, b.difficulty, b.max_zombies,
                    b.spawn_zombies, b.hyper_agro, b.max_boss_zombies) for b in bounds]
    out.extend(extras or [])
    return out
