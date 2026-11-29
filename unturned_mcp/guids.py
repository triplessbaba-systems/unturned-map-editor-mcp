"""Canonical GUID <-> .NET Guid bayt duzeni.

River.ReadGuid 16 baytlik .NET Guid yazar: ilk 4, 2 ve 2 baytlik gruplar ters,
son 8 bayt oldugu gibi. Bu cevrilmezse asset veritabaniyla karsilastirma tutmaz.
"""
from __future__ import annotations


def guid_from_raw(raw: bytes) -> str:
    if len(raw) != 16:
        return ""
    return (raw[0:4][::-1] + raw[4:6][::-1] + raw[6:8][::-1] + raw[8:]).hex()


def guid_to_raw(guid: str) -> bytes:
    g = guid.replace("-", "").lower()
    if len(g) != 32:
        raise ValueError("GUID 32 karakter hex olmali")
    b = bytes.fromhex(g)
    return b[0:4][::-1] + b[4:6][::-1] + b[6:8][::-1] + b[8:]
