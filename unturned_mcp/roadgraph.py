"""Yol grafigi: dugum, kenar, kavsak, bilesen ve baglanti plani.

Unturned'un `Paths.dat` formati grafik tutmaz; yollar ayri Bezier
spline'laridir. Bu modul spline'lari ornekleyip kesisme, uc birlesmesi ve
yakinliktan bir grafik cikarir. Dosyaya yazmaz; analiz ve plan uretir.

Kavramlar:
- event: bir yol uzerinde ucnokta, kavsak veya baska yolun ucnoktasinin
  izdusumu; `pos` polyline boyunca kesirli indeks.
- node: birbirine 1 m icinde kalan eventlerin kumesi.
- edge: ayni yol uzerinde iki komsu node arasindaki parca.
"""
from __future__ import annotations

import heapq
import math
import random
from dataclasses import dataclass

from .roads import PlacedRoad, bezier_points

STEPS = 24
COINCIDE_M = 1.0


@dataclass
class Polyline:
    road: int
    points: list[tuple[float, float]]
    lengths: list[float]

    @property
    def end_pos(self) -> float:
        return float(len(self.points) - 1)

    def at(self, pos: float) -> tuple[float, float]:
        if pos <= 0:
            return self.points[0]
        if pos >= self.end_pos:
            return self.points[-1]
        i = int(pos)
        f = pos - i
        ax, az = self.points[i]
        bx, bz = self.points[i + 1]
        return (ax + (bx - ax) * f, az + (bz - az) * f)

    def length_at(self, pos: float) -> float:
        if pos <= 0:
            return 0.0
        if pos >= self.end_pos:
            return self.lengths[-1]
        i = int(pos)
        f = pos - i
        return self.lengths[i] + f * (self.lengths[i + 1] - self.lengths[i])


def _polyline(road: PlacedRoad, index: int, steps: int = STEPS) -> Polyline:
    raw = bezier_points(road, steps=steps)
    pts = [(float(p[0]), float(p[2])) for p in raw]
    lengths = [0.0]
    for a, b in zip(pts, pts[1:], strict=False):
        lengths.append(lengths[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    return Polyline(index, pts, lengths)


def _cross(ax: float, az: float, bx: float, bz: float) -> float:
    return ax * bz - az * bx


def _segment_intersection(a, b, c, d):
    """Iki 2D parca kesisirse (t, u, x, z); paralel/ayni dogru ise None."""
    rx, rz = b[0] - a[0], b[1] - a[1]
    sx, sz = d[0] - c[0], d[1] - c[1]
    denom = _cross(rx, rz, sx, sz)
    if abs(denom) < 1e-9:
        return None
    qx, qz = c[0] - a[0], c[1] - a[1]
    t = _cross(qx, qz, sx, sz) / denom
    u = _cross(qx, qz, rx, rz) / denom
    if -1e-6 <= t <= 1.0 + 1e-6 and -1e-6 <= u <= 1.0 + 1e-6:
        t = min(1.0, max(0.0, t))
        u = min(1.0, max(0.0, u))
        return t, u, a[0] + rx * t, a[1] + rz * t
    return None


def _project(p, a, b) -> tuple[float, float, float]:
    """Noktanin parcaya izdusumu: (mesafe, t, x, z)."""
    vx, vz = b[0] - a[0], b[1] - a[1]
    wx, wz = p[0] - a[0], p[1] - a[1]
    denom = vx * vx + vz * vz
    if denom < 1e-9:
        return math.hypot(wx, wz), 0.0, a[0], a[1]
    t = min(1.0, max(0.0, (wx * vx + wz * vz) / denom))
    qx, qz = a[0] + vx * t, a[1] + vz * t
    return math.hypot(p[0] - qx, p[1] - qz), t, qx, qz


def _bbox(points):
    xs = [p[0] for p in points]
    zs = [p[1] for p in points]
    return min(xs), min(zs), max(xs), max(zs)


class _UnionFind:
    def __init__(self, n: int):
        self.parent = list(range(n))
        self.rank = [0] * n

    def find(self, a: int) -> int:
        while self.parent[a] != a:
            self.parent[a] = self.parent[self.parent[a]]
            a = self.parent[a]
        return a

    def union(self, a: int, b: int) -> bool:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        if self.rank[ra] < self.rank[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        if self.rank[ra] == self.rank[rb]:
            self.rank[ra] += 1
        return True


@dataclass
class _Event:
    id: int
    road: int
    pos: float
    x: float
    z: float


def _nearest_other(road_index: int, p, polylines, snap: float):
    """p noktasina en yakin baska yol parcasi: (dist, road, pos, x, z)."""
    best = None
    for pl in polylines:
        if pl.road == road_index:
            continue
        for i in range(len(pl.points) - 1):
            dist, t, qx, qz = _project(p, pl.points[i], pl.points[i + 1])
            if best is None or dist < best[0]:
                best = (dist, pl.road, i + t, qx, qz)
    if best is None or best[0] > snap:
        return None
    return best


def build_graph(roads: list[PlacedRoad], snap: float = 6.0,
                steps: int = STEPS) -> dict:
    """Spline listesinden dugum/kenar/bilesen grafigi cikarir."""
    polylines = [_polyline(r, i, steps) for i, r in enumerate(roads)]
    events: list[_Event] = []
    endpoint_event: dict[tuple[int, str], int] = {}
    link_pairs: list[tuple[int, int]] = []

    def add(road: int, pos: float) -> int:
        pl = polylines[road]
        x, z = pl.at(pos)
        e = _Event(len(events), road, pos, x, z)
        events.append(e)
        return e.id

    for pl in polylines:
        endpoint_event[(pl.road, "start")] = add(pl.road, 0.0)
        endpoint_event[(pl.road, "end")] = add(pl.road, pl.end_pos)

    # Kesişmeler.
    for i in range(len(polylines)):
        for j in range(i + 1, len(polylines)):
            a, b = polylines[i], polylines[j]
            abox, bbox = _bbox(a.points), _bbox(b.points)
            if (abox[0] - snap > bbox[2] or bbox[0] - snap > abox[2]
                    or abox[1] - snap > bbox[3] or bbox[1] - snap > abox[3]):
                continue
            for sa in range(len(a.points) - 1):
                pa, pb = a.points[sa], a.points[sa + 1]
                for sb in range(len(b.points) - 1):
                    pc, pd = b.points[sb], b.points[sb + 1]
                    hit = _segment_intersection(pa, pb, pc, pd)
                    if hit is None:
                        continue
                    t, u, _, _ = hit
                    add(a.road, sa + t)
                    add(b.road, sb + u)

    # Ucnokta -> baska yolun govdesi: kisa bir baglanti.
    for pl in polylines:
        for end in ("start", "end"):
            pos = 0.0 if end == "start" else pl.end_pos
            found = _nearest_other(pl.road, pl.at(pos), polylines, snap)
            if found is None:
                continue
            _, other_road, other_pos, _, _ = found
            projection = add(other_road, other_pos)
            link_pairs.append((endpoint_event[(pl.road, end)], projection))

    # Eventleri dugumlere indirge: 1 m icinde veya acik bagi olanlar ayni.
    uf = _UnionFind(len(events))
    for a in range(len(events)):
        for b in range(a + 1, len(events)):
            if math.hypot(events[a].x - events[b].x, events[a].z - events[b].z) <= COINCIDE_M:
                uf.union(a, b)
    for a, b in link_pairs:
        uf.union(a, b)

    groups: dict[int, list[_Event]] = {}
    for e in events:
        groups.setdefault(uf.find(e.id), []).append(e)
    node_of_event: dict[int, int] = {}
    nodes: list[dict] = []
    root_node: dict[int, int] = {}
    for root, group in groups.items():
        nid = len(nodes)
        root_node[root] = nid
        xs = [e.x for e in group]
        zs = [e.z for e in group]
        roads_here = sorted({e.road for e in group})
        nodes.append({
            "id": nid,
            "x": round(sum(xs) / len(xs), 2),
            "z": round(sum(zs) / len(zs), 2),
            "roads": roads_here,
            "degree": 0,
            "_events": group,
        })
    for e in events:
        node_of_event[e.id] = root_node[uf.find(e.id)]

    edges: list[dict] = []
    for pl in polylines:
        road_events = sorted((e for e in events if e.road == pl.road), key=lambda e: e.pos)
        for a, b in zip(road_events, road_events[1:], strict=False):
            na, nb = node_of_event[a.id], node_of_event[b.id]
            if na == nb:
                continue
            length = pl.length_at(b.pos) - pl.length_at(a.pos)
            if length < 1.0:
                continue
            edges.append({"road": pl.road, "from": na, "to": nb,
                          "length_m": round(length, 1)})
            nodes[na]["degree"] += 1
            nodes[nb]["degree"] += 1

    for node in nodes:
        node.pop("_events", None)
        road_count = len(node["roads"])
        if road_count > 1 or node["degree"] > 2:
            node["kind"] = "junction"
        elif node["degree"] == 1:
            node["kind"] = "endpoint"
        elif node["degree"] == 0:
            node["kind"] = "isolated"
        else:
            node["kind"] = "through"

    # Dugum bilesenleri ve yol bilesenleri.
    nuf = _UnionFind(len(nodes))
    for e in edges:
        nuf.union(e["from"], e["to"])
    comp_nodes: dict[int, list[int]] = {}
    for node in nodes:
        comp_nodes.setdefault(nuf.find(node["id"]), []).append(node["id"])
    comp_index: dict[int, int] = {}
    components: list[dict] = []
    for root, ids in comp_nodes.items():
        cid = len(components)
        comp_index[root] = cid
        road_ids = sorted({r for nid in ids for r in nodes[nid]["roads"]})
        components.append({
            "id": cid,
            "roads": road_ids,
            "nodes": len(ids),
            "edges": sum(1 for e in edges if nuf.find(e["from"]) == root),
        })
    road_component = [-1] * len(roads)
    for comp in components:
        for r in comp["roads"]:
            road_component[r] = comp["id"]

    junctions = [n for n in nodes if n["kind"] == "junction"]
    dead_ends = [n for n in nodes if n["kind"] == "endpoint"]
    isolated_nodes = [n for n in nodes if n["kind"] == "isolated"]
    isolated_roads: list[int] = []
    if len(roads) > 1:
        for r in range(len(roads)):
            cid = road_component[r]
            if cid >= 0 and len(components[cid]["roads"]) == 1:
                isolated_roads.append(r)

    near_misses: list[dict] = []
    seen_pairs: set[tuple[int, int]] = set()
    for pl in polylines:
        if pl.end_pos <= 0:
            continue
        for end in ("start", "end"):
            node = nodes[node_of_event[endpoint_event[(pl.road, end)]]]
            if node["degree"] != 1 or len(node["roads"]) != 1:
                continue
            pos = 0.0 if end == "start" else pl.end_pos
            p = pl.at(pos)
            found = _nearest_other(pl.road, p, polylines, 40.0)
            if found is None:
                continue
            dist, other, _, qx, qz = found
            if dist <= snap:
                continue
            pair = (min(pl.road, other), max(pl.road, other))
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            near_misses.append({
                "road": pl.road, "end": end,
                "other": other, "gap_m": round(dist, 1),
                "x": round(p[0], 1), "z": round(p[1], 1),
                "target": [round(qx, 1), round(qz, 1)],
            })

    issues: list[dict] = []
    if len(components) > 1 and len(roads) > 1:
        issues.append({
            "type": "disconnected_network",
            "components": len(components),
            "sizes": sorted((len(c["roads"]) for c in components), reverse=True),
            "note": "Yol agi birden fazla bilesene ayriliyor; kasaba baglantisi kopuk olabilir.",
        })
    if isolated_roads:
        issues.append({
            "type": "isolated_roads",
            "roads": isolated_roads,
            "note": "Bu yollar baska hicbir yola degmiyor.",
        })
    if near_misses:
        issues.append({
            "type": "near_miss",
            "count": len(near_misses),
            "top": near_misses[:8],
            "note": "Ucnokta baska yola 6-40 m mesafede; snap toleransini artir veya yolu uzat.",
        })

    total_length = sum(e["length_m"] for e in edges)
    return {
        "roads": len(roads),
        "nodes": nodes,
        "edges": edges,
        "components": components,
        "road_component": road_component,
        "junctions": junctions,
        "dead_ends": dead_ends,
        "near_misses": near_misses,
        "issues": issues,
        "stats": {
            "roads": len(roads),
            "nodes": len(nodes),
            "edges": len(edges),
            "junctions": len(junctions),
            "components": len(components),
            "dead_ends": len(dead_ends),
            "isolated_roads": len(isolated_roads),
            "near_misses": len(near_misses),
            "isolated_nodes": len(isolated_nodes),
            "length_m": round(total_length, 1),
        },
    }


def nearest_road(roads: list[PlacedRoad], x: float, z: float,
                 steps: int = STEPS) -> dict | None:
    """Noktaya en yakin yol: mesafe, yol indeksi, izdusum noktasi."""
    best = None
    for i, road in enumerate(roads):
        pl = _polyline(road, i, steps)
        for s in range(len(pl.points) - 1):
            dist, t, qx, qz = _project((x, z), pl.points[s], pl.points[s + 1])
            if best is None or dist < best["distance_m"]:
                best = {
                    "road": i,
                    "distance_m": round(dist, 2),
                    "point": [round(qx, 2), round(qz, 2)],
                    "pos": s + t,
                }
    return best


def reach(roads: list[PlacedRoad], points, snap: float = 12.0) -> list[dict]:
    out = []
    for p in points:
        x, z = float(p[0]), float(p[1])
        near = nearest_road(roads, x, z)
        out.append({
            "x": round(x, 1),
            "z": round(z, 1),
            "road": near["road"] if near else None,
            "gap_m": near["distance_m"] if near else None,
            "connected": bool(near and near["distance_m"] <= snap),
        })
    return out


def _quadratic(a, m, b, t: float) -> tuple[float, float]:
    u = 1.0 - t
    return (u * u * a[0] + 2 * u * t * m[0] + t * t * b[0],
            u * u * a[1] + 2 * u * t * m[1] + t * t * b[1])


def _route(a, b, offset: float, samples: int = 12) -> list[tuple[float, float]]:
    dx, dz = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dz) or 1.0
    px, pz = -dz / length, dx / length
    mid = ((a[0] + b[0]) / 2 + px * offset, (a[1] + b[1]) / 2 + pz * offset)
    return [_quadratic(a, mid, b, i / samples) for i in range(samples + 1)]


def _simplify(points: list[tuple[float, float]], tolerance: float = 10.0,
              max_points: int = 14) -> list[tuple[float, float]]:
    """Douglas-Peucker; uzun güzergahi birkac kontrol noktasina indirir."""
    if len(points) <= 2:
        return points

    def rdp(lo: int, hi: int, keep: list[int]) -> None:
        if hi <= lo + 1:
            return
        ax, az = points[lo]
        bx, bz = points[hi]
        dx, dz = bx - ax, bz - az
        seg = math.hypot(dx, dz) or 1.0
        best, best_i = -1.0, -1
        for i in range(lo + 1, hi):
            px, pz = points[i]
            dist = abs((px - ax) * dz - (pz - az) * dx) / seg
            if dist > best:
                best, best_i = dist, i
        if best > tolerance:
            keep.append(best_i)
            rdp(lo, best_i, keep)
            rdp(best_i, hi, keep)

    keep = [0, len(points) - 1]
    rdp(0, len(points) - 1, keep)
    keep = sorted(set(keep))
    out = [points[i] for i in keep]
    if len(out) > max_points:
        step = (len(out) - 1) / (max_points - 1)
        out = [out[round(i * step)] for i in range(max_points)]
    return out


def _astar_route(level, a, b, cell: float = 16.0, margin: float = 260.0,
                 slope_limit: float = 4.0):
    """Arazi maliyetli A*: su ve dik yamactan kacinir. Bulamazsa None."""
    terrain = level.terrain
    if terrain is None:
        return None
    h, w = terrain.heights.shape
    min_x = terrain.origin_x
    max_x = terrain.origin_x + (w - 1) * 4.0
    min_z = terrain.origin_z
    max_z = terrain.origin_z + (h - 1) * 4.0

    x0 = max(min_x, min(a[0], b[0]) - margin)
    z0 = max(min_z, min(a[1], b[1]) - margin)
    x1 = min(max_x, max(a[0], b[0]) + margin)
    z1 = min(max_z, max(a[1], b[1]) + margin)
    cols = max(2, int(math.ceil((x1 - x0) / cell)) + 1)
    rows = max(2, int(math.ceil((z1 - z0) / cell)) + 1)
    if cols * rows > 220_000:
        cell *= 2.0
        cols = max(2, int(math.ceil((x1 - x0) / cell)) + 1)
        rows = max(2, int(math.ceil((z1 - z0) / cell)) + 1)

    sea = terrain.sea_level
    heights: dict[tuple[int, int], float | None] = {}
    passable: dict[tuple[int, int], bool] = {}

    def world(cx: int, cz: int) -> tuple[float, float]:
        return x0 + cx * cell, z0 + cz * cell

    def height(cx: int, cz: int):
        key = (cx, cz)
        if key not in heights:
            if 0 <= cx < cols and 0 <= cz < rows:
                wx, wz = world(cx, cz)
                heights[key] = terrain.sample(wx, wz)
            else:
                heights[key] = None
        return heights[key]

    def ok(cx: int, cz: int) -> bool:
        key = (cx, cz)
        if key in passable:
            return passable[key]
        h0 = height(cx, cz)
        good = h0 is not None
        if good and sea is not None:
            good = h0 > sea + 2.0
        if good:
            wx, wz = world(cx, cz)
            for dx, dz in ((4.0, 0.0), (0.0, 4.0)):
                hx = terrain.sample(wx + dx, wz + dz)
                hz = terrain.sample(wx, wz + dz)
                if hx is None or hz is None or abs(hx - h0) > slope_limit or abs(hz - h0) > slope_limit:
                    good = False
                    break
        passable[key] = good
        return good

    def nearest_ok(cx: int, cz: int) -> tuple[int, int] | None:
        if ok(cx, cz):
            return cx, cz
        for radius in range(1, 7):
            for dx in range(-radius, radius + 1):
                for dz in range(-radius, radius + 1):
                    if abs(dx) != radius and abs(dz) != radius:
                        continue
                    nx, nz = cx + dx, cz + dz
                    if 0 <= nx < cols and 0 <= nz < rows and ok(nx, nz):
                        return nx, nz
        return None

    sx = max(0, min(cols - 1, int(round((a[0] - x0) / cell))))
    sz = max(0, min(rows - 1, int(round((a[1] - z0) / cell))))
    gx = max(0, min(cols - 1, int(round((b[0] - x0) / cell))))
    gz = max(0, min(rows - 1, int(round((b[1] - z0) / cell))))
    start = nearest_ok(sx, sz)
    goal = nearest_ok(gx, gz)
    if start is None or goal is None:
        return None

    open_heap: list[tuple[float, int, float, float]] = []
    heapq.heappush(open_heap, (math.hypot(goal[0] - start[0], goal[1] - start[1]), 0,
                               start[0], start[1]))
    came: dict[tuple[int, int], tuple[int, int]] = {}
    gscore: dict[tuple[int, int], float] = {start: 0.0}
    found = False
    while open_heap:
        _, _, cx, cz = heapq.heappop(open_heap)
        if (cx, cz) == goal:
            found = True
            break
        base = gscore.get((cx, cz), 0.0)
        h0 = height(cx, cz)
        for dx in (-1, 0, 1):
            for dz in (-1, 0, 1):
                if dx == 0 and dz == 0:
                    continue
                nx, nz = cx + dx, cz + dz
                if not (0 <= nx < cols and 0 <= nz < rows) or not ok(nx, nz):
                    continue
                step = cell * (math.sqrt(2.0) if dx and dz else 1.0)
                h1 = height(nx, nz)
                slope = abs((h1 or 0.0) - (h0 or 0.0)) / step
                cost = step * (1.0 + 5.0 * slope * slope)
                ng = base + cost
                key = (nx, nz)
                if ng < gscore.get(key, float("inf")):
                    gscore[key] = ng
                    came[key] = (cx, cz)
                    hx = math.hypot(goal[0] - nx, goal[1] - nz)
                    heapq.heappush(open_heap, (ng + hx, ng, nx, nz))
    if not found:
        return None

    cells = [(goal[0], goal[1])]
    cur = goal
    while cur != start:
        cur = came[cur]
        cells.append(cur)
    cells.reverse()
    pts = [world(cx, cz) for cx, cz in cells]
    pts[0] = (a[0], a[1])
    pts[-1] = (b[0], b[1])
    return _simplify(pts)


def plan_connectors(level, centers, loop: bool = False, seed: int = 1,
                    snap: float = 8.0, material: int = 0) -> dict:
    """Kasaba merkezlerini minimum yayilan agacla baglar; saf plan uretir."""
    from .town import terrain_ok

    pts: list[tuple[float, float]] = []
    starts: list[dict] = []
    for center in centers:
        x, z = float(center[0]), float(center[1])
        near = nearest_road(level.roads, x, z)
        if near and near["distance_m"] <= snap:
            px, pz = near["point"]
            starts.append({"point": (px, pz), "road": near["road"],
                           "component": -1, "moved_m": near["distance_m"]})
        else:
            starts.append({"point": (x, z), "road": None,
                           "component": -1, "moved_m": 0.0})
        pts.append(starts[-1]["point"])

    if level.roads:
        graph = build_graph(level.roads, snap)
        for s in starts:
            if s["road"] is not None:
                s["component"] = graph["road_component"][s["road"]]

    n = len(pts)
    if n < 2:
        return {"connectors": [], "warnings": [],
                "stats": {"connectors": 0, "length_m": 0.0, "skipped": 0,
                          "terrain_conflicts": 0, "astar": 0}}

    pairs = [(math.hypot(pts[i][0] - pts[j][0], pts[i][1] - pts[j][1]), i, j)
             for i in range(n) for j in range(i + 1, n)]
    rng = random.Random(seed)
    pairs.sort(key=lambda p: (round(p[0], 3), rng.random()))
    uf = _UnionFind(n)
    connectors: list[dict] = []
    warnings: list[dict] = []
    skipped = 0
    conflicts = 0
    length_total = 0.0
    astar_count = 0

    for dist, i, j in pairs:
        if uf.find(i) == uf.find(j):
            continue
        a, b = pts[i], pts[j]
        if dist < 12.0:
            uf.union(i, j)
            skipped += 1
            continue
        if starts[i]["component"] >= 0 and starts[i]["component"] == starts[j]["component"]:
            uf.union(i, j)
            skipped += 1
            continue

        chosen = None
        mode = "astar"
        route = _astar_route(level, a, b)
        if route:
            chosen = route
        else:
            mode = "offset"
            for factor in (0.12, -0.12, 0.22, -0.22, 0.35, -0.35, 0.5, -0.5):
                candidate = _route(a, b, dist * factor)
                if all(terrain_ok(level, x, z) for x, z in candidate):
                    chosen = candidate
                    break
        if chosen is None:
            chosen = _route(a, b, 0.0)
            mode = "straight"
            conflicts += 1
            warnings.append({
                "type": "terrain_conflict",
                "from_town": i, "to_town": j,
                "note": "Arazi egimi/su nedeniyle temiz bir güzergah bulunamadi; düz hat denendi.",
            })
        route = chosen
        route_len = sum(math.hypot(bx - ax, bz - az)
                        for (ax, az), (bx, bz) in zip(route, route[1:], strict=False))
        uf.union(i, j)
        length_total += route_len
        astar_count += 1 if mode == "astar" else 0
        connectors.append({
            "points": [[round(x, 1), round(z, 1)] for x, z in route],
            "material": material,
            "role": "connector",
            "from_town": i,
            "to_town": j,
            "length_m": round(route_len, 1),
            "route": mode,
        })

    if loop and n > 2 and uf.find(0) != uf.find(n - 1):
        route = _astar_route(level, pts[n - 1], pts[0]) or _route(pts[n - 1], pts[0], 0.0)
        if not all(terrain_ok(level, x, z) for x, z in route):
            conflicts += 1
        route_len = sum(math.hypot(bx - ax, bz - az)
                        for (ax, az), (bx, bz) in zip(route, route[1:], strict=False))
        length_total += route_len
        connectors.append({
            "points": [[round(x, 1), round(z, 1)] for x, z in route],
            "material": material, "role": "connector_loop",
            "from_town": n - 1, "to_town": 0,
            "length_m": round(route_len, 1),
            "route": "astar",
        })

    return {
        "connectors": connectors,
        "starts": [{"point": [round(p[0], 1), round(p[1], 1)],
                    "road": s["road"], "moved_m": round(s["moved_m"], 2)}
                   for p, s in zip(pts, starts, strict=True)],
        "warnings": warnings,
        "stats": {
            "connectors": len(connectors),
            "length_m": round(length_total, 1),
            "skipped": skipped,
            "terrain_conflicts": conflicts,
            "astar": astar_count,
        },
    }
