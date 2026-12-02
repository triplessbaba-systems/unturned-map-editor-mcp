"""Tasarim gorusmesi: sorular -> brief -> plan -> harita.

Ajan once `questions()` ile kullaniciya sorar, cevaplari brief'e koyar,
`plan()` ile onizler, `build()` ile uygular.
"""
from __future__ import annotations

import math
import random

from .roadgraph import plan_connectors
from .town import apply_town, plan_town, terrain_ok

QUESTIONS = [
    {"id": "mode", "question": "Harita ne icin? (survival / roleplay / arena)",
     "type": "choice", "choices": ["survival", "roleplay", "arena"], "default": "survival"},
    {"id": "theme", "question": "Tema? (civilian / military / industrial / rural / mixed)",
     "type": "choice", "choices": ["civilian", "military", "industrial", "rural", "mixed"],
     "default": "civilian"},
    {"id": "size", "question": "Olcek? (small / medium / large)",
     "type": "choice", "choices": ["small", "medium", "large"], "default": "medium"},
    {"id": "players", "question": "Kac oyuncu?", "type": "int", "default": 24},
    {"id": "towns", "question": "Kac yerlesim? (0 = moda gore)",
     "type": "int", "default": 0},
    {"id": "density", "question": "Yerlesim yogunlugu? (sparse / normal / dense)",
     "type": "choice", "choices": ["sparse", "normal", "dense"], "default": "normal"},
    {"id": "trees", "question": "Agac yogunlugu? (sparse / normal / dense)",
     "type": "choice", "choices": ["sparse", "normal", "dense"], "default": "normal"},
    {"id": "coast", "question": "Kiyi mi, ic bolge mi? (island / inland / any)",
     "type": "choice", "choices": ["island", "inland", "any"], "default": "any"},
    {"id": "template", "question": "Hangi harita sablonundan baslanacak?",
     "type": "text", "default": "PEI"},
    {"id": "notes", "question": "Eklemek istedigin ozel bir sey?", "type": "text", "default": ""},
]

THEMES = {
    "civilian": {
        "house": ["House", "Cabin", "Home"],
        "shop": ["Store", "Shop", "Market", "Garage"],
        "industry": ["Warehouse", "Factory", "Shed", "Garage"],
        "military": ["Bunker", "Tower", "Barracks", "Military"],
        "lamp": ["Streetlight", "Street Light", "Lamp", "Light"],
    },
    "military": {
        "house": ["Barracks", "Bunker", "Tower", "Military", "House"],
        "shop": ["Warehouse", "Depot", "Military"],
        "industry": ["Warehouse", "Depot", "Factory"],
        "military": ["Barracks", "Bunker", "Tower", "Military"],
        "lamp": ["Floodlight", "Tower", "Streetlight"],
    },
    "industrial": {
        "house": ["Warehouse", "Factory", "Shed", "House"],
        "shop": ["Warehouse", "Factory", "Silo", "Tank"],
        "industry": ["Warehouse", "Factory", "Silo", "Tank", "Depot"],
        "military": ["Bunker", "Tower", "Military"],
        "lamp": ["Floodlight", "Streetlight", "Lamp"],
    },
    "rural": {
        "house": ["Barn", "Cabin", "Farm", "House"],
        "shop": ["Barn", "Silo", "Shed"],
        "industry": ["Barn", "Silo", "Shed"],
        "military": ["Bunker", "Tower"],
        "lamp": ["Streetlight", "Lamp"],
    },
    "mixed": {
        "house": ["House", "Cabin", "Barn", "Warehouse", "Barracks"],
        "shop": ["Store", "Shop", "Warehouse", "Market"],
        "industry": ["Warehouse", "Factory", "Silo", "Depot"],
        "military": ["Barracks", "Bunker", "Tower", "Military"],
        "lamp": ["Streetlight", "Street Light", "Lamp", "Light"],
    },
}

MODES = {
    "survival": {"towns": 2, "houses_per_town": 16, "radius": 160.0},
    "roleplay": {"towns": 3, "houses_per_town": 24, "radius": 170.0},
    "arena": {"towns": 1, "houses_per_town": 8, "radius": 120.0},
}

SIZES = {"small": 0.8, "medium": 1.0, "large": 1.3}
DENSITY = {"sparse": 0.7, "normal": 1.0, "dense": 1.35}
TREES = {"sparse": 24, "normal": 48, "dense": 78}


def normalize_brief(brief: dict | None) -> dict:
    b = dict(brief or {})
    for q in QUESTIONS:
        if q["id"] not in b or b[q["id"]] in (None, ""):
            b[q["id"]] = q["default"]
    for q in QUESTIONS:
        if q["type"] == "choice" and b[q["id"]] not in q["choices"]:
            b[q["id"]] = q["default"]
    mode = MODES[b["mode"]]
    if not b.get("towns"):
        b["towns"] = mode["towns"]
    b["towns"] = max(1, min(8, int(b["towns"])))
    b["players"] = max(1, min(256, int(b["players"])))
    b["radius"] = round(mode["radius"] * SIZES[b["size"]], 1)
    b["houses_per_town"] = max(3, int(mode["houses_per_town"] * DENSITY[b["density"]]))
    b["tree_count"] = TREES[b["trees"]]
    b["terms"] = THEMES.get(b["theme"], THEMES["mixed"])
    return b


def _anchors(level, count: int, radius: float, seed: int) -> list[tuple[float, float]]:
    t = level.terrain
    if t is None:
        return [(0.0, 0.0) for _ in range(count)]
    h, w = t.heights.shape
    min_x = t.origin_x
    max_x = t.origin_x + (w - 1) * 4.0
    min_z = t.origin_z
    max_z = t.origin_z + (h - 1) * 4.0
    mx = (max_x - min_x) * 0.12
    mz = (max_z - min_z) * 0.12
    rng = random.Random(seed)
    found: list[tuple[float, float]] = []
    for _ in range(400):
        if len(found) >= count:
            break
        x = rng.uniform(min_x + mx, max_x - mx)
        z = rng.uniform(min_z + mz, max_z - mz)
        if not terrain_ok(level, x, z):
            continue
        if any(math.hypot(x - ox, z - oz) < radius * 1.8 for ox, oz in found):
            continue
        found.append((x, z))
    if not found:
        cx = (min_x + max_x) / 2
        cz = (min_z + max_z) / 2
        found.append((cx, cz))
    while len(found) < count:
        found.append(found[-1])
    return found[:count]


def plan(level, brief: dict | None, assets=None) -> dict:
    b = normalize_brief(brief)
    stable = (sum(ord(c) for c in b["notes"]) + b["players"] * 7
              + b["towns"] * 13 + len(b["theme"]) * 31)
    anchors = _anchors(level, b["towns"], b["radius"], stable)
    terms = b["terms"]
    roads: list[dict] = []
    objects: list[dict] = []
    trees: list[dict] = []
    bounds: list[dict] = []
    towns: dict[str, dict] = {}

    for i, (ax, az) in enumerate(anchors):
        tp = plan_town(level, [ax, az], radius=b["radius"], seed=i + 1, assets=assets,
                       max_houses=b["houses_per_town"], tree_count=b["tree_count"],
                       house_terms=terms["house"], shop_terms=terms["shop"],
                       lamp_terms=terms["lamp"], zoning=b.get("zoning", True),
                       industry_terms=terms.get("industry"),
                       military_terms=terms.get("military"),
                       military_zone=b["theme"] == "military")
        roads.extend(tp["roads"])
        objects.extend(tp["objects"])
        trees.extend(tp["trees"])
        bounds.extend(tp["bounds"])
        towns[f"town_{i + 1}"] = {"center": [round(ax, 1), round(az, 1)],
                                  "stats": tp["stats"]}

    connectors = plan_connectors(level, anchors, seed=stable)
    roads.extend(connectors["connectors"])

    return {
        "brief": {k: v for k, v in b.items() if k != "terms"},
        "anchors": [[round(x, 1), round(z, 1)] for x, z in anchors],
        "towns": towns,
        "roads": roads,
        "objects": objects,
        "trees": trees,
        "spawns": [[round(anchors[0][0], 1), round(anchors[0][1], 1)]],
        "bounds": bounds,
        "connectors": connectors,
        "stats": {
            "towns": len(anchors),
            "roads": len(roads),
            "connectors": connectors["stats"]["connectors"],
            "connector_length_m": connectors["stats"]["length_m"],
            "objects": len(objects),
            "trees": len(trees),
        },
    }


def build(level, brief: dict | None, assets=None, profile=None, clean: bool = True,
          bounds=None) -> dict:
    if clean:
        level.objects = []
        level.available_instance_id = 1
        level.dirty = True
        level.trees = []
        level.trees_dirty = True
        level.roads = []
        level.paths_dirty = True
        level.spawns = []
        level.spawns_dirty = True
        level.nav_bounds = []
        level.nav_dirty = True

    p = plan(level, brief, assets)
    applied = apply_town(level, p, profile, bounds)
    return {"plan": p, "applied": applied, "cleaned": clean}
