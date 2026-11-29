"""Spawns/Players.dat: surum + adet + 14 baytlik kayitlar.

Kayit: x,y,z (3 float), yaw (yarim derece bayt, 0-179), alternate (bool).
PEI: 2 + 22*14 = 310 bayt.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass


@dataclass
class PlayerSpawn:
    pos: tuple[float, float, float]
    yaw_degrees: float
    alternate: bool

    def as_dict(self) -> dict:
        return {
            "position": [round(v, 2) for v in self.pos],
            "yaw": round(self.yaw_degrees, 1),
            "alternate": self.alternate,
        }


def read_player_spawns(raw: bytes) -> tuple[int, list[PlayerSpawn]]:
    if len(raw) < 2:
        return 0, []
    version, count = raw[0], raw[1]
    if version == 0:
        return version, []
    out: list[PlayerSpawn] = []
    for i in range(count):
        off = 2 + i * 14
        if off + 14 > len(raw):
            break
        x, y, z = struct.unpack_from("<3f", raw, off)
        yaw = raw[off + 12] * 2.0
        alternate = raw[off + 13] != 0
        out.append(PlayerSpawn((x, y, z), yaw, alternate))
    return version, out


def write_player_spawns(version: int, spawns: list[PlayerSpawn]) -> bytes:
    if len(spawns) > 255:
        raise ValueError("Players.dat en fazla 255 spawn tutuyor (adet uint8)")
    buf = bytearray([version or 4, len(spawns)])
    for s in spawns:
        yaw = int(round((s.yaw_degrees % 360.0) / 2.0)) & 0xFF
        buf += struct.pack("<3f", *s.pos)
        buf.append(yaw)
        buf.append(1 if s.alternate else 0)
    return bytes(buf)
