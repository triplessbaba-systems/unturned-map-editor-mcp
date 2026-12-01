from types import SimpleNamespace

import numpy as np
import pytest

from unturned_mcp import paths
from unturned_mcp.level import LevelMap
from unturned_mcp.meshrender import (
    material_alpha_settings,
    parse_obj,
    proxy_box,
    rasterize_triangle,
    render_scene,
    transform_vertices,
)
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
    level.place("cd" * 16, [[x + 8, y + 1, z - 8]], snap=False)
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
    assert result["proxy_objects"] > 0 and result["proxy_triangles"] > 0
    from PIL import Image
    image = np.asarray(Image.open(tmp_path / "mesh.png").convert("RGB"))
    assert not np.any(np.all(image == [255, 0, 255], axis=2))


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


@pytest.mark.parametrize("angle", [0, 45, -45])
@pytest.mark.parametrize("front", [True, False])
def test_mesh_proxy_occlusion_three_angles(tmp_path, angle, front):
    guid = "ab" * 16
    vertices, faces = proxy_box((-1, -1, -1), (1, 1, 1))
    np.savez(tmp_path / f"{guid}.npz", count=np.array(1), v0=vertices,
             uv0=np.empty((0, 2), np.float32), f0=faces,
             tex0=np.full((2, 2, 3), [230, 0, 0], np.uint8))
    theta = np.radians(angle)
    cam = np.array([10 * np.sin(theta), 0, 10 * np.cos(theta)])
    forward = -cam / np.linalg.norm(cam)
    right = np.cross(forward, [0, 1, 0])
    up = np.cross(right, forward)
    mesh = SimpleNamespace(guid=guid, pos=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1))
    proxy = SimpleNamespace(guid="cd" * 16, pos=tuple(cam * (0.35 if front else -0.35)),
                            rot=(0, 0, 0), scale=(1, 1, 1))
    image = np.zeros((64, 64, 3), np.uint8)
    rays = np.tile(forward, (64 * 64, 1))
    _, _, stats = render_scene(image, np.full((64, 64), np.inf), rays, cam, forward, right, up, 65,
                               [mesh, proxy], cache_dir=str(tmp_path),
                               bounds={"assets": {proxy.guid: {"min": [-1, -1, -1], "max": [1, 1, 1]}}},
                               object_colors={proxy.guid: {"color": [0, 0, 230]}})
    center = image[32, 32]
    assert (center[2] > center[0]) if front else (center[0] > center[2])
    assert stats["occluded_pixels"] > 0


def test_tree_proxy_uses_depth_buffer(tmp_path):
    tree = SimpleNamespace(guid="ef" * 16, pos=(0, -3, 8), rot=(0, 30, 0), scale=(1, 1, 1))
    image = np.zeros((96, 96, 3), np.uint8)
    rays = np.tile([0, 0, 1], (96 * 96, 1))
    _, depth, stats = render_scene(image, np.full((96, 96), np.inf), rays, np.zeros(3),
                                   np.array([0, 0, 1]), np.array([1, 0, 0]), np.array([0, 1, 0]),
                                   65, [tree], cache_dir=str(tmp_path), tree_ids={id(tree)})
    assert stats["proxy_objects"] == 1 and stats["proxy_triangles"] > 0
    assert np.any(image[:, :, 1] > image[:, :, 0])  # crown
    assert np.any(image[:, :, 0] > image[:, :, 1])  # trunk
    assert np.isfinite(depth).any()
    blocked = np.zeros((96, 96, 3), np.uint8)
    _, _, hidden = render_scene(blocked, np.full((96, 96), 2.0), rays, np.zeros(3),
                                np.array([0, 0, 1]), np.array([1, 0, 0]), np.array([0, 1, 0]),
                                65, [tree], cache_dir=str(tmp_path), tree_ids={id(tree)})
    assert hidden["proxy_pixels"] == 0 and not blocked.any()


def test_proxy_triangle_budget_skips_farthest(tmp_path):
    near = SimpleNamespace(guid="11" * 16, pos=(0, 0, 5), rot=(0, 0, 0), scale=(1, 1, 1))
    far = SimpleNamespace(guid="22" * 16, pos=(0, 0, 10), rot=(0, 0, 0), scale=(1, 1, 1))
    image = np.zeros((32, 32, 3), np.uint8)
    rays = np.tile([0, 0, 1], (32 * 32, 1))
    _, _, stats = render_scene(image, np.full((32, 32), np.inf), rays, np.zeros(3),
                               np.array([0, 0, 1]), np.array([1, 0, 0]), np.array([0, 1, 0]),
                               65, [far, near], cache_dir=str(tmp_path), max_triangles=12)
    assert stats["proxy_objects"] == 1 and stats["skipped_proxies"] == 1
    assert stats["triangles"] <= 12


@pytest.mark.parametrize("angle", [0, 45, -45])
def test_near_proxy_box_hides_far_box(tmp_path, angle):
    theta = np.radians(angle)
    cam = np.array([10 * np.sin(theta), 0, 10 * np.cos(theta)])
    forward = -cam / np.linalg.norm(cam)
    right = np.cross(forward, [0, 1, 0])
    up = np.cross(right, forward)
    near = SimpleNamespace(guid="11" * 16, pos=tuple(cam * 0.3), rot=(0, 0, 0), scale=(1, 1, 1))
    far = SimpleNamespace(guid="22" * 16, pos=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1))
    image = np.zeros((64, 64, 3), np.uint8)
    _, _, stats = render_scene(image, np.full((64, 64), np.inf), np.tile(forward, (4096, 1)),
                               cam, forward, right, up, 65, [far, near], cache_dir=str(tmp_path),
                               bounds={"assets": {g: {"min": [-1, -1, -1], "max": [1, 1, 1]}
                                                  for g in (near.guid, far.guid)}},
                               object_colors={near.guid: {"color": [0, 0, 230]},
                                              far.guid: {"color": [230, 0, 0]}})
    assert image[32, 32, 2] > image[32, 32, 0]
    assert stats["occluded_pixels"] > 0


def test_cutout_holes_preserve_background_and_depth():
    image = np.full((32, 32, 3), [0, 0, 200], dtype=np.uint8)
    depth = np.full((32, 32), 10.0)
    tri = np.array([[0, 0, 2], [32, 0, 2], [0, 32, 2]], float)
    uv = np.array([[0, 0], [0.99, 0], [0, 0.99]])
    texture = np.full((4, 4, 4), [200, 0, 0, 255], np.uint8)
    texture[:, :2, 3] = 0
    stats = {"occluded_pixels": 0, "alpha_cutout_pixels": 0}
    rasterize_triangle(image, depth, tri, uv, texture, mode=1, cutoff=0.5, stats=stats)
    assert stats["alpha_cutout_pixels"] > 0
    assert np.any((image[:, :, 0] == 200) & (depth == 2))
    assert np.any((image[:, :, 2] == 200) & (depth == 10))
    behind = tri.copy()
    behind[:, 2] = 5
    rasterize_triangle(image, depth, behind, uv, fallback=(0, 200, 0))
    assert np.any(image[:, :, 1] == 200)
    assert np.any(image[:, :, 0] == 200)


def test_inferred_cutout_and_material_float_forms():
    texture = np.full((4, 4, 4), 255, np.uint8)
    texture[0, 0, 3] = 0
    assert material_alpha_settings([], "Fence", texture) == (1, 0.5)
    assert material_alpha_settings({}, "Leaf", None) == (1, 0.5)
    assert material_alpha_settings([("_Mode", 3), ("_Cutoff", 0.3)], "Leaf", texture) == (3, 0.3)
    assert material_alpha_settings({"_Mode": 0}, "Leaf", texture) == (0, 0.5)


def test_transparent_blend_does_not_write_depth():
    image = np.full((32, 32, 3), [0, 0, 200], dtype=np.uint8)
    depth = np.full((32, 32), 10.0)
    tri = np.array([[0, 0, 2], [32, 0, 2], [0, 32, 2]], float)
    uv = np.zeros((3, 2))
    texture = np.full((4, 4, 4), [200, 0, 0, 128], np.uint8)
    stats = {"occluded_pixels": 0, "transparent_pixels": 0}
    rasterize_triangle(image, depth, tri, uv, texture, mode=2, stats=stats)
    assert np.allclose(image[5, 5], [100, 0, 99], atol=1)
    assert depth[5, 5] == 10 and stats["transparent_pixels"] > 0
    rasterize_triangle(image, depth, tri, uv, mode=3, fallback=(90, 80, 70))
    assert depth[5, 5] == 10


def test_tree_cutout_mesh_reveals_background(tmp_path):
    guid = "af" * 16
    tex = np.full((4, 4, 4), [0, 200, 0, 255], np.uint8)
    tex[:, :2, 3] = 0
    np.savez(tmp_path / f"{guid}.npz", count=np.array(1),
             v0=np.array([[-2, -2, 5], [2, -2, 5], [-2, 2, 5], [2, 2, 5]], np.float32),
             uv0=np.array([[0, 0], [0.99, 0], [0, 0.99], [0.99, 0.99]], np.float32),
             f0=np.array([[[0, 0], [1, 1], [2, 2]], [[1, 1], [3, 3], [2, 2]]], np.int32),
             tex0_0=tex, mode0_0=np.array(1), cutoff0_0=np.array(0.5))
    tree = SimpleNamespace(guid=guid, pos=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1))
    image = np.full((64, 64, 3), [0, 0, 200], np.uint8)
    rays = np.tile([0, 0, 1], (64 * 64, 1))
    _, depth, stats = render_scene(image, np.full((64, 64), np.inf), rays, np.zeros(3),
                                   np.array([0, 0, 1]), np.array([1, 0, 0]), np.array([0, 1, 0]),
                                   65, [tree], cache_dir=str(tmp_path), tree_ids={id(tree)})
    assert stats["mesh_objects"] == 1 and stats["alpha_cutout_pixels"] > 0
    assert np.any(image[:, :, 1] > 0) and np.any((image[:, :, 2] == 200) & np.isinf(depth))


def test_transparent_triangles_sorted_after_opaque(tmp_path):
    for guid, rgba in (("ab" * 16, [200, 0, 0, 128]), ("cd" * 16, [0, 200, 0, 128])):
        np.savez(tmp_path / f"{guid}.npz", count=np.array(1),
                 v0=np.array([[-2, -2, 0], [0, 2, 0], [2, -2, 0]], np.float32),
                 uv0=np.zeros((3, 2), np.float32), f0=np.array([[[0, 0], [1, 1], [2, 2]]], np.int32),
                 tex0_0=np.full((2, 2, 4), rgba, np.uint8), mode0_0=np.array(2))
    near = SimpleNamespace(guid="ab" * 16, pos=(0, 0, 4), rot=(0, 0, 0), scale=(1, 1, 1))
    far = SimpleNamespace(guid="cd" * 16, pos=(0, 0, 6), rot=(0, 0, 0), scale=(1, 1, 1))
    image = np.full((32, 32, 3), [0, 0, 200], np.uint8)
    rays = np.tile([0, 0, 1], (32 * 32, 1))
    _, depth, stats = render_scene(image, np.full((32, 32), np.inf), rays, np.zeros(3),
                                   np.array([0, 0, 1]), np.array([1, 0, 0]), np.array([0, 1, 0]),
                                   65, [near, far], cache_dir=str(tmp_path))
    assert stats["transparent_triangles"] == 2 and stats["transparent_pixels"] > 0
    assert image[16, 16, 0] > image[16, 16, 1] > 0
    assert np.isinf(depth[16, 16])
