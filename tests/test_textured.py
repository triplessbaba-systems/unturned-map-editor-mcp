import hashlib

import numpy as np
import pytest
from PIL import Image

from unturned_mcp import paths
from unturned_mcp.foliage import scatter as scatter_foliage
from unturned_mcp.level import LevelMap
from unturned_mcp.synthetic import build_map
from unturned_mcp.textured import fallback_color, material_coverage, render_textured, sample_materials


def test_synthetic_foliage_overlay(tmp_path):
    build_map(str(tmp_path / "map"))
    level = LevelMap.open(tmp_path / "map")
    scatter_foliage(level, "ab" * 16, rect=[1050, 1050, 1300, 1300],
                    density=20, seed=3, max_instances=200)
    with_foliage = tmp_path / "foliage.png"
    without = tmp_path / "plain.png"
    result = render_textured(level, str(with_foliage), "street", 160, 120,
                             foliage=True, foliage_distance=300)
    render_textured(level, str(without), "street", 160, 120, foliage=False)
    assert result["foliage_requested"]
    assert result["foliage_instances"] > 0
    assert with_foliage.read_bytes() != without.read_bytes()


def test_textured_cameras_and_paint(tmp_path):
    build_map(str(tmp_path / "map"))
    level = LevelMap.open(tmp_path / "map")
    guids = level.terrain.materials[(0, 0)]
    colors = {g: {"color": [20 + i * 25, 30 + i * 20, 40 + i * 15]} for i, g in enumerate(guids)}
    paths = [tmp_path / f"{name}.png" for name in ("top", "street", "hill")]
    for name, path in zip(("top", "street", "hill"), paths, strict=True):
        render_textured(level, str(path), name, 320, 180, material_colors=colors, object_colors={})
        with Image.open(path) as image:
            assert image.size == (320, 180)
            assert len(image.getcolors(320 * 180)) > 20
    assert len({hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}) == 3
    before = paths[0].read_bytes()
    for tile in level.terrain.splat_tiles.values():
        tile[:] = 0
        tile[:, :, 0] = 255
    render_textured(level, str(paths[0]), width=320, height=180, material_colors=colors, object_colors={})
    assert before != paths[0].read_bytes()
    assert fallback_color("missing") != (255, 0, 255)
    assert not np.any(np.all(np.asarray(Image.open(paths[0])) == [255, 0, 255], axis=2))


def test_material_colors_from_texture_averages(tmp_path):
    build_map(str(tmp_path / "map"))
    terrain = LevelMap.open(tmp_path / "map").terrain
    guids = terrain.materials[(0, 0)]
    fake_textures = [Image.new("RGB", (2, 2), (i * 40, 200 - i * 25, 20 + i * 30)) for i in range(5)]
    colors = {g: {"color": np.asarray(img).mean(axis=(0, 1)).tolist()}
              for g, img in zip(guids, fake_textures, strict=False)}
    tile = terrain.splat_tiles[(0, 0)]
    tile[:] = 0
    for i in range(5):
        tile[10, 10 + i, i] = 255
    sampled = sample_materials(terrain, np.array([40 + 4 * i for i in range(5)]),
                               np.full(5, 40), colors)
    assert len({tuple(v) for v in sampled}) == 5
    np.testing.assert_allclose(sampled[0], np.asarray(fake_textures[0])[0, 0] / 255)


def test_texture_pixels_and_coverage(tmp_path):
    build_map(str(tmp_path / "map"))
    terrain = LevelMap.open(tmp_path / "map").terrain
    guids = terrain.materials[(0, 0)]
    tile = terrain.splat_tiles[(0, 0)]
    tile[:] = 0
    x = np.array([40 + 4 * i for i in range(5)], dtype=float)
    z = np.full(5, 40.0)
    for i in range(5):
        tile[10, 10 + i, i] = 255
    texture = np.zeros((2, 2, 3), dtype=np.uint8)
    texture[0, 0] = [211, 21, 35]
    sampled = sample_materials(terrain, x, z, {guids[0]: {"color": [1, 2, 3]}}, {guids[0]: texture})
    np.testing.assert_allclose(sampled[0], np.array([211, 21, 35]) / 255)
    coverage = material_coverage(terrain, x, z)
    assert len(coverage) == 5
    assert all(row["share"] == 0.2 for row in coverage)


def test_native_resolution(tmp_path):
    build_map(str(tmp_path / "map"))
    level = LevelMap.open(tmp_path / "map")
    result = render_textured(level, str(tmp_path / "native.png"), width=160, height=90,
                             native=True, material_colors={}, object_colors={})
    assert (result["native_width"], result["native_height"], result["upscaled"]) == (160, 90, False)
    assert result["terrain_scale"] == 1


def test_synthetic_render_coverage(tmp_path):
    build_map(str(tmp_path / "map"))
    level = LevelMap.open(tmp_path / "map")
    for tile in level.terrain.splat_tiles.values():
        tile[:] = 0
        for i in range(5):
            tile[:, i * 51:(i + 1) * 51, i] = 255
    result = render_textured(level, str(tmp_path / "coverage.png"), width=320, height=180,
                             material_colors={}, object_colors={})
    assert sum(row["share"] > 0 for row in result["material_coverage"]) >= 5


@pytest.mark.integration
def test_pei_top_material_coverage(tmp_path):
    if paths.find_unturned() is None:
        pytest.skip("Unturned not installed")
    level = LevelMap.open(paths.resolve_map("PEI"))
    result = render_textured(level, str(tmp_path / "pei.png"), width=800, height=450,
                             material_colors={}, object_colors={})
    assert sum(row["share"] > 0.01 for row in result["material_coverage"]) >= 5
