"""Simulated A* walking over baked navigation triangles, not a game bot."""
from __future__ import annotations

import heapq
import itertools
import math
import time

import numpy as np

from .navmesh import sample_grid

EPSILON = 1e-4
MAX_SNAP_M = EPSILON  # numeric tolerance, not permission to walk off the mesh


def _vertex_ids(vertices):
    unique, inverse = np.unique(vertices, axis=0, return_inverse=True)
    # Game navmesh vertices are stored in millimetres, so distinct positions on
    # this lattice cannot be within 0.1 mm. Avoid spatial hashing for that case.
    if np.all(np.abs(unique * 1000 - np.rint(unique * 1000)) < 1e-7):
        lattice = np.rint(unique * 1000).astype(np.int64)
        _, first, lattice_ids = np.unique(lattice, axis=0, return_index=True, return_inverse=True)
        return unique, first[lattice_ids[inverse]]
    bins = {}
    representative = np.arange(len(unique))
    offsets = tuple(itertools.product((-1, 0, 1), repeat=3))
    for i, point in enumerate(unique):
        key = tuple(np.floor(point / EPSILON).astype(np.int64))
        match = None
        for offset in offsets:
            for j in bins.get(tuple(key[k] + offset[k] for k in range(3)), ()):
                if np.linalg.norm(point - unique[j]) <= EPSILON:
                    match = representative[j]
                    break
            if match is not None:
                break
        if match is not None:
            representative[i] = match
        bins.setdefault(key, []).append(i)
    return unique, representative[inverse]


def build_graph(flags):
    """Deduplicate 3D triangles and index triangles incident on each vertex."""
    pieces = []
    for flag in flags:
        if flag.triangles:
            vertices = np.asarray(flag.vertices, dtype=np.float64)
            pieces.append(vertices[np.asarray(flag.triangles, dtype=np.int64)])
    if not pieces:
        return None
    triangles = np.concatenate(pieces)
    vertices, inverse = _vertex_ids(triangles.reshape(-1, 3))
    ids = inverse.reshape(-1, 3)
    canonical = np.sort(ids, axis=1)
    _, first = np.unique(canonical, axis=0, return_index=True)
    first.sort()
    ids = ids[first]
    triangles = vertices[ids]
    # Degenerate triangles cannot provide a walkable surface.
    area = np.linalg.norm(np.cross(triangles[:, 1] - triangles[:, 0],
                                   triangles[:, 2] - triangles[:, 0]), axis=1)
    ids = ids[area > 1e-10]
    triangles = triangles[area > 1e-10]
    if not len(ids):
        return None
    incident = {}
    for i, row in enumerate(ids):
        for vertex in row:
            incident.setdefault(int(vertex), []).append(i)
    return {"vertices": vertices, "ids": ids, "triangles": triangles,
            "centers": triangles.mean(axis=1), "incident": incident}


def nearest_triangle(graph, point):
    """Closest XZ point on triangles, interpolating Y with barycentric weights."""
    triangles = graph["triangles"]
    p = np.asarray(point, dtype=np.float64)
    a, b, c = (triangles[:, i, :][:, [0, 2]] for i in range(3))
    ab, ac, ap = b - a, c - a, p - a
    denom = ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0]
    safe = np.where(np.abs(denom) < 1e-12, 1.0, denom)
    u = (ap[:, 0] * ac[:, 1] - ap[:, 1] * ac[:, 0]) / safe
    v = (ab[:, 0] * ap[:, 1] - ab[:, 1] * ap[:, 0]) / safe
    inside = (np.abs(denom) >= 1e-12) & (u >= 0) & (v >= 0) & (u + v <= 1)
    best_d2 = np.where(inside, 0.0, np.inf)
    best = triangles[:, 0] * (1 - u - v)[:, None] + triangles[:, 1] * u[:, None] + triangles[:, 2] * v[:, None]
    for i, j in ((0, 1), (1, 2), (2, 0)):
        start, end = triangles[:, i], triangles[:, j]
        edge = end[:, [0, 2]] - start[:, [0, 2]]
        length = np.sum(edge * edge, axis=1)
        t = np.clip(np.sum((p - start[:, [0, 2]]) * edge, axis=1) / np.maximum(length, 1e-30), 0, 1)
        closest = start + t[:, None] * (end - start)
        d2 = np.sum((closest[:, [0, 2]] - p) ** 2, axis=1)
        update = d2 < best_d2
        best_d2[update] = d2[update]
        best[update] = closest[update]
    index = int(np.argmin(best_d2))
    return index, best[index], float(np.sqrt(best_d2[index]))


def _astar(graph, start, goal):
    centers, ids, incident = graph["centers"], graph["ids"], graph["incident"]
    scores = {start: 0.0}
    previous = {}
    queue = [(float(np.linalg.norm(centers[start] - centers[goal])), 0.0, start)]
    visited = set()
    while queue:
        _, cost, node = heapq.heappop(queue)
        if node in visited:
            continue
        visited.add(node)
        if node == goal:
            chain = [node]
            while node in previous:
                node = previous[node]
                chain.append(node)
            return list(reversed(chain)), len(visited)
        neighbors = set()
        for vertex in ids[node]:
            neighbors.update(incident[int(vertex)])
        for nxt in neighbors:
            if nxt in visited:
                continue
            new_cost = cost + float(np.linalg.norm(centers[node] - centers[nxt]))
            if new_cost < scores.get(nxt, math.inf):
                scores[nxt] = new_cost
                previous[nxt] = node
                heuristic = float(np.linalg.norm(centers[nxt] - centers[goal]))
                heapq.heappush(queue, (new_cost + heuristic, new_cost, nxt))
    return None, len(visited)


def _sample_path(points, spacing=2.0):
    points = np.asarray(points, dtype=float)
    lengths = np.linalg.norm(np.diff(points, axis=0), axis=1)
    total = float(lengths.sum())
    if total < 1e-9:
        return points[:1], 0.0
    stops = np.r_[0.0, np.cumsum(lengths)]
    # Keep corners as well as regular samples so connecting waypoints does not cut portals.
    distances = np.unique(np.r_[np.arange(0, total, spacing), stops, total])
    idx = np.minimum(np.searchsorted(stops, distances, side="right") - 1, len(lengths) - 1)
    fraction = (distances - stops[idx]) / np.maximum(lengths[idx], 1e-30)
    return points[idx] + fraction[:, None] * (points[idx + 1] - points[idx]), total


def path_test(level, start, end):
    started = time.perf_counter()
    points = []
    for point in (start, end):
        if not isinstance(point, (tuple, list)) or len(point) != 2:
            raise ValueError("Koordinatlar [x,z] olmali")
        try:
            p = [float(value) for value in point]
        except (TypeError, ValueError) as exc:
            raise ValueError("Koordinatlar sonlu sayilar olmali") from exc
        if not all(math.isfinite(value) and -4096 <= value < 4096 for value in p):
            raise ValueError("Koordinat dunya sinirlari disinda veya sonlu degil")
        if getattr(level, "terrain", None) is not None and level.terrain.sample(*p) is None:
            raise ValueError("Koordinat harita arazisi disinda")
        points.append(p)
    result = {"simulated": True, "found": False, "start": points[0], "end": points[1],
              "reason": "no_navmesh", "length_m": 0.0, "waypoints": [], "coverage_pct": 0.0,
              "max_gap_m": 0.0, "triangles": 0, "seconds": 0.0, "stuck": True, "arrived": False}
    cached = getattr(level, "_path_graph_cache", None)
    if cached is None or cached[0] is not level.nav_flags:
        graph = build_graph(level.nav_flags)
        level._path_graph_cache = (level.nav_flags, graph)
    else:
        graph = cached[1]
    if graph is not None:
        result["triangles"] = len(graph["ids"])
        source, start_p, start_gap = nearest_triangle(graph, points[0])
        target, end_p, end_gap = nearest_triangle(graph, points[1])
        result.update(start_projection=start_p.tolist(), end_projection=end_p.tolist(),
                      start_distance_m=start_gap, end_distance_m=end_gap)
        if max(start_gap, end_gap) > MAX_SNAP_M:
            result["reason"] = "off_mesh"
        else:
            chain, expanded = _astar(graph, source, target)
            result["expanded"] = expanded
            if chain is None:
                result["reason"] = "no_path"
            else:
                route = [start_p]
                if len(chain) > 1:
                    route.append(graph["centers"][chain[0]])
                    for a, b in zip(chain, chain[1:], strict=False):
                        shared = set(graph["ids"][a]) & set(graph["ids"][b])
                        route.append(graph["vertices"][list(sorted(shared))].mean(axis=0))
                        route.append(graph["centers"][b])
                route.append(end_p)
                sampled, length = _sample_path(route)
                grid = level._ensure_nav_grid()
                covered = [sample_grid(grid, float(p[0]), float(p[2])) for p in sampled]
                longest = current = 0.0
                for i, ok in enumerate(covered):
                    if ok:
                        current = 0.0
                    elif i:
                        current += float(np.linalg.norm(sampled[i] - sampled[i - 1]))
                        longest = max(longest, current)
                result.update(found=True, stuck=False, arrived=end_gap <= 2.0, reason=None,
                              waypoints=sampled.tolist(), length_m=length,
                              coverage_pct=100.0 * sum(covered) / len(covered), max_gap_m=longest)
    result["seconds"] = round(time.perf_counter() - started, 4)
    return result
