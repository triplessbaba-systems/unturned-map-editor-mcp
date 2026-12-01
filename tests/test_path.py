"""Hermetic navigation graph and simulated path checks."""
from types import SimpleNamespace

import numpy as np
import pytest

from unturned_mcp import paths
from unturned_mcp.level import LevelMap
from unturned_mcp.navmesh import NavFlag, coverage_grid
from unturned_mcp.path import build_graph, nearest_triangle, path_test
from unturned_mcp.synthetic import build_map


def make_level(vertices, triangles):
    flag = NavFlag((0, 0, 0), (100, 100, 100), vertices, triangles)
    level = SimpleNamespace(nav_flags=[flag], terrain=None)
    level._ensure_nav_grid = lambda: coverage_grid(level.nav_flags)
    return level


def test_strip_path_and_same_point():
    vertices = [(0, 0, 0), (8, 0, 0), (0, 0, 8), (8, 0, 8), (16, 0, 0), (16, 0, 8)]
    level = make_level(vertices, [(0, 1, 2), (1, 3, 2), (1, 4, 3), (4, 5, 3)])
    result = path_test(level, [1, 4], [15, 4])
    assert result["found"] and result["simulated"] and result["arrived"] and not result["stuck"]
    assert 14 <= result["length_m"] < 30 and 0 <= result["coverage_pct"] <= 100
    assert 0 <= result["max_gap_m"] <= result["length_m"]
    assert max(np.linalg.norm(np.diff(result["waypoints"], axis=0), axis=1)) <= 2.000001
    same = path_test(level, [1, 4], [1, 4])
    assert same["found"] and same["length_m"] == 0


def test_curved_strip_and_disconnected_island():
    vertices = [(0, 0, 0), (8, 0, 0), (0, 0, 8), (8, 0, 8), (0, 0, 16), (8, 0, 16),
                (50, 0, 50), (58, 0, 50), (50, 0, 58)]
    level = make_level(vertices, [(0, 1, 2), (1, 3, 2), (2, 3, 4), (3, 5, 4), (6, 7, 8)])
    curved = path_test(level, [2, 2], [2, 14])
    assert curved["found"]
    graph = build_graph(level.nav_flags)
    assert all(nearest_triangle(graph, [p[0], p[2]])[2] < 1e-6 for p in curved["waypoints"])
    disconnected = path_test(level, [2, 2], [52, 52])
    assert not disconnected["found"] and disconnected["reason"] == "no_path" and disconnected["stuck"]
    outside = path_test(level, [30, 30], [2, 2])
    assert outside["reason"] == "off_mesh" and outside["start_distance_m"] > 2
    assert path_test(level, [-0.1, 2], [2, 2])["reason"] == "off_mesh"


def test_duplicate_triangles_and_near_vertex_tolerance():
    vertices = [(0, 0, 0), (4, 0, 0), (0, 0, 4), (4.00009, 0, 0), (8, 0, 0), (8, 0, 4)]
    level = make_level(vertices, [(0, 1, 2), (2, 1, 0), (3, 4, 5)])
    graph = build_graph(level.nav_flags)
    assert len(graph["ids"]) == 2
    assert path_test(level, [1, 1], [7, 1])["found"]
    index, projected, distance = nearest_triangle(graph, [-1, 0])
    assert index >= 0 and distance == pytest.approx(1) and projected[0] == pytest.approx(0)
    almost_exact = make_level([(0, 0, 0), (4, 0, 0), (0, 0, 4), (4.00000000005, 0, 0),
                               (8, 0, 0), (8, 0, 4)], [(0, 1, 2), (3, 4, 5)])
    assert path_test(almost_exact, [1, 1], [7, 1])["found"]


def test_no_navmesh_and_invalid_coordinates(tmp_path):
    build_map(str(tmp_path / "SYN"), tiles=1)
    level = LevelMap.open(tmp_path / "SYN")
    result = path_test(level, [100, 100], [200, 200])
    assert result["simulated"] and not result["found"] and result["reason"] == "no_navmesh"
    for point in ([float("nan"), 0], [100000, 0], [1], ["bad", 0], [-100, 0]):
        with pytest.raises(ValueError):
            path_test(level, point, [100, 100])


def test_graph_cache_invalidates_when_flags_replaced():
    level = make_level([(0, 0, 0), (8, 0, 0), (0, 0, 8)], [(0, 1, 2)])
    assert path_test(level, [1, 1], [1, 1])["found"]
    level.nav_flags = []
    assert path_test(level, [1, 1], [1, 1])["reason"] == "no_navmesh"


@pytest.mark.integration
def test_pei_spawn_to_charlottetown():
    if paths.find_unturned() is None:
        pytest.skip("Unturned not installed")
    level = LevelMap.open(paths.resolve_map("PEI"))
    start = level.spawns[19].pos
    # Charlottetown location marker in PEI Environment/Nodes.dat.
    result = path_test(level, [start[0], start[2]], [23.9906005859375, -560.9541625976562])
    assert result["found"] and result["simulated"] and result["arrived"]
    assert result["coverage_pct"] > 90 and result["max_gap_m"] <= 4
