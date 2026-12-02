"""Kasaba planlayici: yol agi + parsel + bina + sokak lambasi + agac.

Plan saftir (haritayi degistirmez); `apply_town` uygular. Ajan plani
inceleyip degistirebilir, sonra uygular.
"""
from __future__ import annotations

import math
import random


def terrain_ok(level, x: float, z: float) -> bool:
    t = level.terrain
    if t is None:
        return True
    h = t.sample(x, z)
    if h is None:
        return False
    if t.sea_level is not None and h <= t.sea_level + 2.0:
        return False
    hx = t.sample(x + 4.0, z)
    hz = t.sample(x, z + 4.0)
    if hx is None or hz is None:
        return False
    return abs(hx - h) < 4.0 and abs(hz - h) < 4.0


def _pick(assets, terms, fallback: str, seed: int, kind: str = "Objects") -> str:
    if assets is None:
        return fallback
    hits = []
    for term in terms:
        hits.extend(assets.search(term, limit=8, category=kind))
    if not hits:
        return fallback
    uniq = []
    seen = set()
    for h in hits:
        if h["guid"] not in seen:
            seen.add(h["guid"])
            uniq.append(h)
    return uniq[seed % len(uniq)]["guid"]


def _footprint(info) -> float:
    t = (info.get("type") or "") if info else ""
    return {"Large": 15.0, "Medium": 9.0, "Small": 4.0}.get(t, 8.0)


def plan_town(level, center, radius: float = 160.0, seed: int = 1,
              assets=None, max_houses: int = 18, tree_count: int = 48,
              house_terms=None, shop_terms=None, lamp_terms=None,
              zoning: bool = False, industry_terms=None, military_terms=None,
              military_zone: bool = False) -> dict:
    """Yol, parsel ve bina yerlesimini planlar; haritayi degistirmez."""
    cx, cz = float(center[0]), float(center[1])
    rng = random.Random(seed)
    fallback = {
        "house": "11" * 16,
        "shop": "22" * 16,
        "industry": "66" * 16,
        "military": "77" * 16,
        "lamp": "33" * 16,
        "tree": "44" * 16,
        "fence": "55" * 16,
    }
    house_guid = _pick(assets, house_terms or ["House", "Cabin", "Home"], fallback["house"], seed)
    shop_guid = _pick(assets, shop_terms or ["Store", "Shop", "Market", "Garage"], house_guid, seed + 1)
    industry_guid = _pick(assets, industry_terms or ["Warehouse", "Factory", "Silo", "Depot"],
                          fallback["industry"], seed + 4)
    military_guid = _pick(assets, military_terms or ["Barracks", "Bunker", "Tower", "Military"],
                          fallback["military"], seed + 5)
    lamp_guid = _pick(assets, lamp_terms or ["Streetlight", "Street Light", "Lamp", "Light"],
                      house_guid, seed + 2)
    tree_guid = _pick(assets, ["Pine", "Birch", "Maple"], fallback["tree"], seed + 3, kind="Trees")

    def zone_at(x: float, z: float, role: str) -> str:
        if not zoning:
            return "residential" if role == "house" else "commercial"
        if role == "shop":
            return "commercial"
        d = math.hypot(x - cx, z - cz) / max(1.0, radius)
        if d < 0.32:
            return "commercial"
        if d >= 0.68:
            if military_zone:
                return "military"
            return "industrial"
        return "residential"

    roads = [
        {"points": [[cx - radius, cz], [cx, cz + 8.0], [cx + radius, cz]], "material": 0,
         "role": "main"},
        {"points": [[cx, cz - radius], [cx + 6.0, cz], [cx, cz + radius]], "material": 0,
         "role": "cross"},
    ]

    objects = []
    occupied: list[tuple[float, float, float]] = []

    def add_building(x: float, z: float, yaw: float, role: str) -> None:
        fp = 10.0
        for ox, oz, orad in occupied:
            if math.hypot(x - ox, z - oz) < fp + orad + 3.0:
                return
        if math.hypot(x - cx, z - cz) > radius * 0.92 or not terrain_ok(level, x, z):
            return
        zone = zone_at(x, z, role)
        guid = {"commercial": shop_guid, "residential": house_guid,
                "industrial": industry_guid, "military": military_guid}[zone]
        objects.append({
            "guid": guid, "pos": [round(x, 2), 0.0, round(z, 2)],
            "rot": [0.0, round(yaw % 360.0, 1), 0.0], "scale": [1.0, 1.0, 1.0],
            "role": role, "zone": zone,
        })
        occupied.append((x, z, fp))

    # ana yol boyunca iki taraf
    step = 34.0
    n = max(1, int((radius * 1.6) / step))
    for i in range(n):
        x = cx - radius * 0.8 + i * step
        for side, yaw in ((-1, 180.0), (1, 0.0)):
            z = cz + side * 26.0
            role = "shop" if i % 5 == 2 and side == 1 else "house"
            add_building(x, z, yaw, role)
            if len(objects) >= max_houses:
                break
        if len(objects) >= max_houses:
            break

    # capraz yol boyunca iki taraf
    if len(objects) < max_houses:
        for i in range(n):
            z = cz - radius * 0.8 + i * step
            for side, yaw in ((-1, 270.0), (1, 90.0)):
                x = cx + side * 26.0
                add_building(x, z, yaw, "house")
                if len(objects) >= max_houses:
                    break
            if len(objects) >= max_houses:
                break

    # sokak lambalari (yol boyunca)
    lamps = []
    for road in roads:
        pts = road["points"]
        for t in range(1, 8):
            f = t / 8.0
            idx = min(len(pts) - 2, int(f * (len(pts) - 1)))
            local = f * (len(pts) - 1) - idx
            ax, az = pts[idx]
            bx, bz = pts[idx + 1]
            x = ax + (bx - ax) * local
            z = az + (bz - az) * local
            tx, tz = bx - ax, bz - az
            tl = math.hypot(tx, tz) or 1.0
            nx, nz = -tz / tl, tx / tl
            side = 1 if t % 2 else -1
            lx, lz = x + nx * 9.0 * side, z + nz * 9.0 * side
            if terrain_ok(level, lx, lz):
                lamps.append({
                    "guid": lamp_guid, "pos": [round(lx, 2), 0.0, round(lz, 2)],
                    "rot": [0.0, round(math.degrees(math.atan2(nx * side, nz * side)), 1), 0.0],
                    "scale": [1.0, 1.0, 1.0], "role": "lamp",
                })

    # cevre agaclari
    trees = []
    for _ in range(tree_count):
        ang = rng.uniform(0, 2 * math.pi)
        dist = radius * rng.uniform(1.02, 1.32)
        x, z = cx + math.cos(ang) * dist, cz + math.sin(ang) * dist
        if terrain_ok(level, x, z):
            s = rng.uniform(0.85, 1.15)
            trees.append({"guid": tree_guid, "pos": [round(x, 2), 0.0, round(z, 2)],
                          "scale": [round(s, 2)] * 3, "role": "tree"})

    zone_counts: dict[str, int] = {}
    for obj in objects:
        zone_counts[obj.get("zone", "residential")] = zone_counts.get(
            obj.get("zone", "residential"), 0) + 1
    return {
        "center": [cx, cz],
        "radius": radius,
        "seed": seed,
        "roads": roads,
        "objects": objects + lamps,
        "trees": trees,
        "spawns": [[cx, cz]],
        "bounds": [{"center": [cx, cz], "size": [radius * 2.2, radius * 2.2],
                    "max_zombies": 64}],
        "stats": {
            "roads": len(roads),
            "buildings": len(objects),
            "lamps": len(lamps),
            "trees": len(trees),
            "zones": zone_counts,
        },
    }


def apply_town(level, plan: dict, profile=None, bounds=None) -> dict:
    """Plani uygular: yollar, binalar, lambalar, agaclar, spawn ve sinir."""
    road_ids = []
    for road in plan.get("roads", []):
        res = level.road_add(road["points"], material=road.get("material", 0),
                             loop=road.get("loop", False))
        road_ids.append(res["road"])

    object_ids = []
    for obj in plan.get("objects", []):
        res = level.place(obj["guid"], [obj["pos"]], rot=obj.get("rot", [0, 0, 0]),
                          scale=obj.get("scale", [1, 1, 1]), profile=profile, bounds=bounds)
        object_ids.extend(res["added"])

    tree_count = 0
    for tree in plan.get("trees", []):
        res = level.place_tree(tree["guid"], [tree["pos"]], scale=tree.get("scale", [1, 1, 1]),
                               bounds=bounds)
        tree_count += res["count"]

    if plan.get("spawns"):
        level.set_spawns(plan["spawns"], yaw=plan.get("spawn_yaw", 0.0))

    for bound in plan.get("bounds", []):
        level.nav_add(bound["center"], bound["size"], max_zombies=bound.get("max_zombies", 64))

    return {"roads": len(road_ids), "objects": len(object_ids), "trees": tree_count,
            "spawns": len(plan.get("spawns", [])), "bounds": len(plan.get("bounds", []))}
