import numpy as np
import pytest

from unturned_mcp.foliage import (
    FoliageGroup,
    FoliageMap,
    clear,
    info,
    read_foliage,
    scatter,
    write_foliage,
)
from unturned_mcp.level import LevelMap
from unturned_mcp.synthetic import build_map


def _matrix(x, y, z):
    m = np.zeros(16, np.float32)
    m[5] = m[10] = 1.0
    m[12], m[13], m[14], m[15] = x, y, z, 1.0
    return m


def test_foliage_roundtrip():
    data = FoliageMap(version=2, asset_guids=["ab" * 16, "cd" * 16])
    data.tile(0, 0).groups = [
        FoliageGroup("ab" * 16,
                     np.stack([_matrix(1, 2, 3), _matrix(4, 5, 6)]),
                     np.array([0, 1], np.uint8)),
        FoliageGroup("cd" * 16, np.stack([_matrix(7, 8, 9)]), np.array([0], np.uint8)),
    ]
    raw = write_foliage(data)
    again = read_foliage(raw)
    assert again.version == 2
    assert again.instances == 3
    assert again.asset_guids == ["ab" * 16, "cd" * 16]
    group = again.tiles[(0, 0)].groups[0]
    assert group.count == 2
    np.testing.assert_allclose(group.matrices[0, 12:15], [1, 2, 3])
    assert group.flags.tolist() == [0, 1]
    assert write_foliage(again) == raw


def test_foliage_scatter_and_clear(tmp_path):
    build_map(str(tmp_path / "SYN"))
    level = LevelMap.open(tmp_path / "SYN")
    guid = "ab" * 16
    result = scatter(level, guid, rect=[400, 400, 700, 700], density=20.0,
                     seed=7, max_instances=100)
    assert result["added"] > 0
    assert result["instances"] == result["added"]
    assert info(level)["instances"] == result["added"]
    assert level.is_dirty
    level.save(backup=False)
    assert (tmp_path / "SYN" / "Foliage.blob").is_file()

    reopened = LevelMap.open(tmp_path / "SYN")
    assert info(reopened)["instances"] == result["added"]
    removed = clear(reopened, rect=[400, 400, 700, 700])
    assert removed["removed"] == result["added"]
    assert info(reopened)["instances"] == 0
    reopened.save(backup=False)
    assert info(LevelMap.open(tmp_path / "SYN"))["instances"] == 0


def test_foliage_scatter_rejects_bad_guid(tmp_path):
    build_map(str(tmp_path / "SYN"))
    level = LevelMap.open(tmp_path / "SYN")
    with pytest.raises(ValueError):
        scatter(level, "nope", rect=[400, 400, 500, 500])
