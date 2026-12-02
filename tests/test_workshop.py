import json

import pytest

from unturned_mcp.level import LevelMap
from unturned_mcp.synthetic import build_map
from unturned_mcp.workshop import package_map


def test_package_map_copies_and_writes_metadata(tmp_path):
    build_map(str(tmp_path / "SYN"))
    level = LevelMap.open(tmp_path / "SYN")
    dest = tmp_path / "pkg"
    result = package_map(level, "SYN_Test", dest, preview=True)
    assert (dest / "Level" / "Objects.dat").is_file()
    assert (dest / "Preview.png").is_file()
    meta = json.loads((dest / "package.json").read_text(encoding="utf-8"))
    assert meta["name"] == "SYN_Test"
    assert meta["counts"]["objects"] == len(level.objects)
    assert result["ready"]
    with pytest.raises(FileExistsError):
        package_map(level, "SYN_Test", dest, preview=False)


def test_package_map_rejects_bad_name(tmp_path):
    build_map(str(tmp_path / "SYN"))
    level = LevelMap.open(tmp_path / "SYN")
    with pytest.raises(ValueError):
        package_map(level, "../escape", tmp_path / "pkg", preview=False)
