import numpy as np
import pytest

from unturned_mcp.level import LevelMap
from unturned_mcp.synthetic import build_map
from unturned_mcp.terrain_gen import generate


def test_terrain_generate_island_deterministic(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    sea = m.terrain.sea_level
    first = generate(m, "island", seed=42, amplitude=90)
    heights = m.terrain.heights.copy()
    assert first["min_m"] < sea < first["max_m"]
    assert heights[0, 0] < sea
    assert heights[heights.shape[0] // 2, heights.shape[1] // 2] > sea
    assert first["splat_tiles"] == len(m.terrain.splat_tiles)

    second = generate(m, "island", seed=42, amplitude=90)
    np.testing.assert_allclose(m.terrain.heights, heights)
    assert second["min_m"] == first["min_m"]

    other = generate(m, "island", seed=43, amplitude=90)
    assert other["max_m"] != first["max_m"] or other["min_m"] != first["min_m"]


def test_terrain_generate_saves_and_reopens(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    generate(m, "hills", seed=7, amplitude=60)
    expected = m.terrain.sample(512, 512)
    m.save(backup=False)
    again = LevelMap.open(tmp_path / "SYN")
    assert again.terrain.sample(512, 512) == pytest.approx(expected, abs=0.02)
    weights = next(iter(again.terrain.splat_tiles.values()))
    assert weights.shape == (256, 256, 8)
    assert int(weights[:, :, :4].sum(axis=2).min()) > 0


def test_terrain_generate_rejects_bad_input(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    with pytest.raises(ValueError):
        generate(m, "nope")
    with pytest.raises(ValueError):
        generate(m, "island", amplitude=0)
