"""Unturned'un River okuyucusu / yazicisi.

GUID 16 bayt degil: uint16 uzunluk oneki + 16 bayt. String 1 bayt uzunluk + UTF-8.
Bu iki detay atlanirsa dosya sessizce kayar.
"""
from __future__ import annotations

import struct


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

    def bool(self) -> bool:
        return self.u8() != 0

    def string(self) -> str:
        return self.take(self.u8()).decode("utf-8", errors="replace")

    def guid_raw(self) -> bytes:
        return self.take(self.u16())

    def eof(self) -> bool:
        return self.pos >= len(self.data)

    @property
    def remaining(self) -> int:
        return len(self.data) - self.pos


class Writer:
    def __init__(self):
        self.buf = bytearray()

    def raw(self, b: bytes) -> None:
        self.buf += b

    def u8(self, v: int) -> None:
        self.buf.append(v & 0xFF)

    def u16(self, v: int) -> None:
        self.buf += struct.pack("<H", v)

    def i32(self, v: int) -> None:
        self.buf += struct.pack("<i", v)

    def u32(self, v: int) -> None:
        self.buf += struct.pack("<I", v)

    def f32(self, v: float) -> None:
        self.buf += struct.pack("<f", v)

    def vec3(self, v: tuple[float, float, float]) -> None:
        self.buf += struct.pack("<3f", *v)

    def bool(self, v: bool) -> None:
        self.buf.append(1 if v else 0)

    def guid_raw(self, b: bytes) -> None:
        self.u16(len(b))
        self.buf += b

    def bytes(self) -> bytes:
        return bytes(self.buf)
