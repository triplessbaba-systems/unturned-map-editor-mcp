from types import SimpleNamespace

import numpy as np
import pytest

from unturned_mcp import paths
from unturned_mcp.level import LevelMap
from unturned_mcp.meshrender import parse_obj, rasterize_triangle, render_scene, transform_vertices
from unturned_mcp.synthetic import build_map
from unturned_mcp.textured import render_textured


def test_obj_fan_and_negative_indices():
    vertices, uv, faces = parse_obj("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\n"
                                    "vt 0 0\nvt 1 0\nvt 1 1\nvt 0 1\nf -4/1 -3/2 -2/3 -1/4\n")
    assert vertices.shape == (4, 3) and uv.shape == (4, 2) and faces.shape == (2, 3, 2)
    assert faces[1, :, 0].tolist() == [0, 2, 3]


def test_depth_and_uv():
    image = np.zeros((32, 32, 3), dtype=np.uint8)
    depth = np.full((32, 32), np.inf)
    tri = np.array([[3, 3, 3], [28, 3, 3], [3, 28, 3]], float)
    uv = np.array([[0, 0], [0, 0], [0, 0]], float)
    tex = np.array([[[0, 0, 200], [200, 0, 0]], [[200, 0, 0], [0, 0, 200]]], np.uint8)
    assert rasterize_triangle(image, depth, tri, uv, tex) > 0
    assert image[5, 5].tolist() == [200, 0, 0]
    assert rasterize_triangle(image, depth, tri * [1, 1, 2], uv, fallback=(0, 200, 0)) == 0
    assert rasterize_triangle(image, depth, tri * [1, 1, 0.5], uv, fallback=(0, 0, 200)) > 0
    assert image[5, 5].tolist() == [0, 0, 200]
    assert image[31, 31].tolist() == [0, 0, 0]
    assert rasterize_triangle(image, depth, tri * [1, 1, -1], uv) == 0
    blocked = np.full((32, 32), 2.0)
    assert rasterize_triangle(image, blocked, tri, uv) == 0


def test_near_clipping_and_second_texture_color():
    image = np.zeros((32, 32, 3), dtype=np.uint8)
    depth = np.full((32, 32), np.inf)
    tri = np.array([[10, 10, 0.05], [28, 5, 2], [10, 28, 2]], float)
    uv = np.tile([0.99, 0.99], (3, 1))
    texture = np.zeros((2, 2, 3), np.uint8)
    texture[0, 0] = [0, 0, 255]
    assert rasterize_triangle(image, depth, tri, uv, texture) > 0
    assert np.any(image[:, :, 2] == 255)


def test_rotation_yaw():
    point = transform_vertices(np.array([[1, 0, 0]]), [0, 0, 0], [0, 90, 0], [1, 1, 1])
    np.testing.assert_allclose(point[0], [0, 0, -1], atol=1e-7)


def test_scene_reads_cached_mesh(tmp_path):
    guid = "ab" * 16
    np.savez(tmp_path / f"{guid}.npz", count=np.array(1),
             v0=np.array([[-1, -1, 4], [1, -1, 4], [0, 1, 4]], dtype=np.float32),
             uv0=np.zeros((3, 2), np.float32),
             f0=np.array([[[0, 0], [2, 0], [1, 0]]], np.int32),
             tex0=np.array([[[200, 0, 0]]], np.uint8))
    obj = SimpleNamespace(guid=guid, pos=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1))
    image = np.zeros((32, 32, 3), np.uint8)
    rays = np.tile([0, 0, 1], (32 * 32, 1))
    drawn, _, stats = render_scene(image, np.full((32, 32), np.inf), rays, np.zeros(3),
                                np.array([0, 0, 1]), np.array([1, 0, 0]), np.array([0, 1, 0]),
                                65, [obj], cache_dir=str(tmp_path))
    assert id(obj) in drawn and stats["triangles"] == 1 and image[:, :, 0].max() > 0


def test_synthetic_mesh_render(tmp_path, monkeypatch):
    build_map(str(tmp_path / "map"))
    level = LevelMap.open(tmp_path / "map")
    x, _, z = level.spawns[0].pos
    x, z = x + 15, z + 10
    y = level.terrain.sample(x, z)
    level.place("ab" * 16, [[x, y + 4, z]], snap=False)
    cache = tmp_path / "out" / "mesh_cache"
    cache.mkdir(parents=True)
    np.savez(cache / ("ab" * 16 + ".npz"), count=np.array(1),
             v0=np.array([[-8, -4, 0], [8, -4, 0], [0, 8, 0]], np.float32),
             uv0=np.zeros((3, 2), np.float32),
             f0=np.array([[[0, 0], [2, 0], [1, 0]], [[0, 0], [1, 0], [2, 0]]], np.int32),
             tex0=np.full((2, 2, 3), [120, 50, 30], np.uint8))
    monkeypatch.chdir(tmp_path)
    result = render_textured(level, str(tmp_path / "mesh.png"), camera="street", width=320, height=180,
                             mesh=True, material_colors={}, object_colors={}, material_textures={})
    assert result["mesh_objects"] > 0 and result["triangles"] > 0


@pytest.mark.integration
def test_pei_mesh_has_fence_and_occlusion(tmp_path):
    from pathlib import Path
    if paths.find_unturned() is None or not Path("out/mesh_cache/b2ff709de7a54b09a11a1b3b344e88e5.npz").is_file():
        pytest.skip("PEI or local mesh cache not available")
    level = LevelMap.open(paths.resolve_map("PEI"))
    result = render_textured(level, str(tmp_path / "pei_mesh.png"), camera="street", width=320, height=180,
                             mesh=True)
    assert "b2ff709de7a54b09a11a1b3b344e88e5" in result["mesh_guids"]
    assert result["occluded_pixels"] > 0
