"""Harita modeli: oku, yaz, tasi, sil, dogrula."""
from __future__ import annotations

import json
import math
import os
import shutil
import time
from dataclasses import dataclass, field

from .binary import Reader, Writer
from .guids import guid_from_raw, guid_to_raw
from .nav import NavBound, flags_for, load_nav, write_bounds, write_flags
from .navmesh import NavFlag, coverage_grid, load_navmeshes, sample_grid
from .prefabs import bounds_for
from .roadgraph import build_graph
from .roads import (
    PlacedRoad,
    RoadJoint,
    RoadMaterial,
    bezier_points,
    read_materials,
    read_paths,
    smooth_tangents,
    write_materials,
    write_paths,
)
from .spawns import PlayerSpawn, read_player_spawns, write_player_spawns
from .terrain import Terrain, load_terrain
from .trees import PlacedTree, read_trees, write_trees

REGION_SIZE = 128.0  # Regions.REGION_SIZE
WORLD_MIN = -4096.0  # Regions.WORLD_SIZE_MIN
REGION_COUNT = 64

LEVEL_SIZES = ["Tiny", "Small", "Medium", "Large", "Insane"]


def region_of(x: float, z: float) -> tuple[int, int]:
    """Unturned'un bolge izgarasi: 8192 m'lik dunya, 64x64 hucre, 128 m hucre."""
    rx = int(math.floor((x - WORLD_MIN) / REGION_SIZE))
    ry = int(math.floor((z - WORLD_MIN) / REGION_SIZE))
    return (min(REGION_COUNT - 1, max(0, rx)), min(REGION_COUNT - 1, max(0, ry)))


@dataclass
class PlacedObject:
    pos: tuple[float, float, float]
    rot: tuple[float, float, float]
    scale: tuple[float, float, float]
    legacy_id: int
    guid: str
    guid_raw: bytes
    origin: int
    instance_id: int
    palette_guid: str
    palette_raw: bytes
    palette_index: int
    culling: bool
    region: tuple[int, int]
    legacy_name: str = ""

    @property
    def expected_region(self) -> tuple[int, int]:
        return region_of(self.pos[0], self.pos[2])

    def as_dict(self) -> dict:
        return {
            "id": self.instance_id,
            "guid": self.guid,
            "position": [round(v, 3) for v in self.pos],
            "rotation": [round(v, 3) for v in self.rot],
            "scale": [round(v, 3) for v in self.scale],
            "region": list(self.region),
        }


@dataclass
class LevelMap:
    path: str
    level_version: int
    steam_id: int
    size_index: int
    level_type: int | None
    config: dict
    objects: list[PlacedObject]
    available_instance_id: int
    objects_version: int
    trees: list[PlacedTree]
    trees_version: int
    spawns: list[PlayerSpawn]
    spawns_version: int
    roads: list[PlacedRoad]
    road_materials: list[RoadMaterial]
    paths_version: int
    roads_version: int
    nav_bounds: list[NavBound]
    nav_extras: list[NavBound]
    nav_flags: list[NavFlag]
    bounds_version: int
    flags_version: int
    terrain: Terrain | None
    dirty: bool = False
    trees_dirty: bool = False
    spawns_dirty: bool = False
    paths_dirty: bool = False
    roads_dirty: bool = False
    nav_dirty: bool = False
    _nav_grid: object = field(default=None, init=False, repr=False)
    _snap_dir: str = field(default="", init=False)

    # ------------------------------------------------------------------ open

    @classmethod
    def open(cls, path: str | os.PathLike) -> LevelMap:
        p = os.path.abspath(str(path))
        obj_path = os.path.join(p, "Level", "Objects.dat")
        if not os.path.exists(obj_path):
            raise FileNotFoundError(f"Objects.dat yok: {obj_path}")

        level = cls._read_level_dat(os.path.join(p, "Level.dat"))
        config = {}
        cfg_path = os.path.join(p, "Config.json")
        if os.path.exists(cfg_path):
            try:
                config = json.loads(open(cfg_path, encoding="utf-8-sig").read())
            except json.JSONDecodeError:
                config = {}

        version, available, objects = _read_objects(open(obj_path, "rb").read())
        if not available and objects:
            available = max(o.instance_id for o in objects) + 1
        trees_version, trees = (8, [])
        trees_path = os.path.join(p, "Terrain", "Trees.dat")
        if os.path.exists(trees_path):
            trees_version, trees = read_trees(open(trees_path, "rb").read())
        spawns_version, spawns = (4, [])
        spawns_path = os.path.join(p, "Spawns", "Players.dat")
        if os.path.exists(spawns_path):
            spawns_version, spawns = read_player_spawns(open(spawns_path, "rb").read())

        paths_version, roads = (6, [])
        paths_path = os.path.join(p, "Environment", "Paths.dat")
        if os.path.exists(paths_path):
            paths_version, roads = read_paths(open(paths_path, "rb").read())
        roads_version, road_materials = (2, [])
        roads_path = os.path.join(p, "Environment", "Roads.dat")
        if os.path.exists(roads_path):
            roads_version, road_materials = read_materials(open(roads_path, "rb").read())

        bounds_version, flags_version, nav_bounds, nav_extras = load_nav(os.path.join(p, "Environment"))
        nav_flags = load_navmeshes(os.path.join(p, "Environment"))

        terrain = load_terrain(p)

        m = cls(
            path=p,
            level_version=level[0],
            steam_id=level[1],
            size_index=level[2],
            level_type=level[3],
            config=config,
            objects=objects,
            available_instance_id=available,
            objects_version=version,
            trees=trees,
            trees_version=trees_version,
            spawns=spawns,
            spawns_version=spawns_version,
            roads=roads,
            road_materials=road_materials,
            paths_version=paths_version,
            roads_version=roads_version,
            nav_bounds=nav_bounds,
            nav_extras=nav_extras,
            nav_flags=nav_flags,
            bounds_version=bounds_version,
            flags_version=flags_version,
            terrain=terrain,
        )
        m._snap_dir = os.path.join(p, ".ume", "snapshots")
        return m

    @staticmethod
    def _read_level_dat(path: str) -> tuple[int, int, int, int | None]:
        raw = open(path, "rb").read()
        r = Reader(raw)
        version = r.u8()
        steam_id = r.u64()
        size_idx = r.u8() if not r.eof() else 2
        level_type = r.u8() if not r.eof() else None
        return version, steam_id, size_idx, level_type

    # ------------------------------------------------------------------ summary

    @property
    def name(self) -> str:
        return os.path.basename(self.path)

    @property
    def size_name(self) -> str:
        return LEVEL_SIZES[self.size_index] if 0 <= self.size_index < len(LEVEL_SIZES) else "?"

    @property
    def is_dirty(self) -> bool:
        return bool(self.dirty or self.trees_dirty or self.spawns_dirty
                    or self.paths_dirty or self.roads_dirty or self.nav_dirty
                    or getattr(self, "_foliage_dirty", False)
                    or (self.terrain is not None
                        and (self.terrain.dirty or self.terrain.splat_dirty
                             or self.terrain.holes_dirty)))

    def summary(self, assets=None) -> dict:
        xs = [o.pos[0] for o in self.objects]
        zs = [o.pos[2] for o in self.objects]
        ys = [o.pos[1] for o in self.objects]
        top: dict[str, int] = {}
        for o in self.objects:
            top[o.guid] = top.get(o.guid, 0) + 1
        top_list = sorted(top.items(), key=lambda kv: -kv[1])[:10]
        out = {
            "name": self.name,
            "path": self.path,
            "size": self.size_name,
            "level_dat_version": self.level_version,
            "objects_version": self.objects_version,
            "object_count": len(self.objects),
            "available_instance_id": self.available_instance_id,
            "trees": len(self.trees),
            "spawns": len(self.spawns),
            "roads": len(self.roads),
            "road_materials": len(self.road_materials),
            "nav_bounds": len(self.nav_bounds),
            "navmesh": {
                "flags": len(self.nav_flags),
                "triangles": sum(f.triangle_count for f in self.nav_flags),
            },
            "dirty": self.is_dirty,
            "bbox": {
                "x": [round(min(xs), 1), round(max(xs), 1)],
                "y": [round(min(ys), 1), round(max(ys), 1)],
                "z": [round(min(zs), 1), round(max(zs), 1)],
            } if xs else None,
            "top_objects": [
                {"guid": g, "count": c, "name": assets.get(g)["name"] if assets and assets.get(g) else None}
                for g, c in top_list
            ],
        }
        if self.terrain:
            out["terrain"] = {
                "tiles": len(self.terrain.tiles),
                "min_m": round(float(self.terrain.heights.min()), 1),
                "max_m": round(float(self.terrain.heights.max()), 1),
                "sea_level_m": round(self.terrain.sea_level, 3) if self.terrain.sea_level is not None else None,
                "sea_source": self.terrain.sea_source,
            }
        else:
            out["terrain"] = None
        return out

    # ------------------------------------------------------------------ edit

    def _new_id(self) -> int:
        i = self.available_instance_id
        self.available_instance_id += 1
        return i

    def place(self, guid: str, points, rot=(0.0, 0.0, 0.0), scale=(1.0, 1.0, 1.0),
              snap: bool = True, profile=None, pivot: bool = True,
              bounds: dict | None = None) -> dict:
        g = guid.replace("-", "").lower()
        if len(g) != 32:
            raise ValueError("GUID 32 karakter hex olmali")
        raw = guid_to_raw(g)
        entry = bounds_for(bounds, g) if bounds else None
        offset = 0.0
        if entry is None and pivot and profile:
            prof = profile.get("assets", {}).get(g)
            if prof:
                offset = float(prof.get("median", 0.0))
        added = []
        for point in points:
            x, y, z = (float(point[0]), float(point[1]), float(point[2]))
            if snap and self.terrain is not None:
                h = self.terrain.sample(x, z)
                if h is not None:
                    y = (h - float(entry["min"][1]) * float(scale[1])
                         if entry is not None else h + offset)
            obj = PlacedObject(
                pos=(x, y, z),
                rot=(float(rot[0]), float(rot[1]), float(rot[2])),
                scale=(float(scale[0]), float(scale[1]), float(scale[2])),
                legacy_id=0,
                guid=g,
                guid_raw=raw,
                origin=0,
                instance_id=self._new_id(),
                palette_guid="0" * 32,
                palette_raw=b"\x00" * 16,
                palette_index=-1,
                culling=True,
                region=region_of(x, z),
            )
            self.objects.append(obj)
            added.append(obj.instance_id)
        if added:
            self.dirty = True
        return {"added": added, "count": len(added)}

    def _find(self, ids) -> dict[int, PlacedObject]:
        wanted = set(int(i) for i in ids)
        return {o.instance_id: o for o in self.objects if o.instance_id in wanted}

    def move(self, ids, delta) -> dict:
        found = self._find(ids)
        dx, dy, dz = (float(delta[0]), float(delta[1]), float(delta[2]))
        for o in found.values():
            o.pos = (o.pos[0] + dx, o.pos[1] + dy, o.pos[2] + dz)
            o.region = region_of(o.pos[0], o.pos[2])
        if found:
            self.dirty = True
        return {"moved": sorted(found), "missing": sorted(set(int(i) for i in ids) - set(found))}

    def move_to(self, ids, positions) -> dict:
        found = self._find(ids)
        moved, missing = [], []
        for i, pos in zip([int(x) for x in ids], positions, strict=False):
            o = found.get(i)
            if o is None:
                missing.append(i)
                continue
            o.pos = (float(pos[0]), float(pos[1]), float(pos[2]))
            o.region = region_of(o.pos[0], o.pos[2])
            moved.append(i)
        if moved:
            self.dirty = True
        return {"moved": moved, "missing": missing}

    def delete(self, ids) -> dict:
        wanted = set(int(i) for i in ids)
        before = len(self.objects)
        self.objects = [o for o in self.objects if o.instance_id not in wanted]
        removed = before - len(self.objects)
        if removed:
            self.dirty = True
        return {"removed": removed, "missing": sorted(wanted - set(o.instance_id for o in self.objects))}

    def place_tree(self, guid: str, points, rot=(0.0, 0.0, 0.0), scale=(1.0, 1.0, 1.0),
                   snap: bool = True, bounds: dict | None = None) -> dict:
        if self.trees_version and self.trees_version < 6:
            raise ValueError("Trees.dat v5: agaclarin GUID'i yok, yazim desteklenmiyor")
        g = guid.replace("-", "").lower()
        if len(g) != 32:
            raise ValueError("GUID 32 karakter hex olmali")
        entry = bounds_for(bounds, g) if bounds else None
        added = []
        for point in points:
            x, y, z = (float(point[0]), float(point[1]), float(point[2]))
            if snap and self.terrain is not None:
                h = self.terrain.sample(x, z)
                if h is not None:
                    y = h - float(entry["min"][1]) * float(scale[1]) if entry else h
            self.trees.append(PlacedTree((x, y, z), (float(rot[0]), float(rot[1]), float(rot[2])),
                                         (float(scale[0]), float(scale[1]), float(scale[2])), g, False))
            added.append(len(self.trees) - 1)
        if added:
            self.trees_dirty = True
        return {"added": added, "count": len(added), "trees_now": len(self.trees)}

    def set_spawns(self, points, yaw: float = 0.0, snap: bool = True,
                   alternate: bool = False) -> dict:
        out: list[PlayerSpawn] = []
        for p in points:
            if len(p) == 2:
                x, z = float(p[0]), float(p[1])
                y = 0.0
            else:
                x, y, z = float(p[0]), float(p[1]), float(p[2])
            if snap and self.terrain is not None:
                h = self.terrain.sample(x, z)
                if h is not None:
                    y = h
            out.append(PlayerSpawn((x, y, z), float(yaw), alternate))
        self.spawns = out
        self.spawns_dirty = True
        return {"spawns": len(out), "points": [s.as_dict() for s in out]}

    def road_add(self, points, material: int = 0, loop: bool = False,
                 snap: bool = True) -> dict:
        pts: list[tuple[float, float, float]] = []
        for p in points:
            if len(p) == 2:
                x, z = float(p[0]), float(p[1])
                y = 0.0
            else:
                x, y, z = float(p[0]), float(p[1]), float(p[2])
            if snap and self.terrain is not None:
                h = self.terrain.sample(x, z)
                if h is not None:
                    y = h + 0.05
            pts.append((x, y, z))
        if len(pts) < 2:
            raise ValueError("Yol icin en az 2 nokta gerekli")
        if self.road_materials and not (0 <= int(material) < len(self.road_materials)):
            raise ValueError(f"materyal {material} yok; 0..{len(self.road_materials) - 1}")
        tangents = smooth_tangents(pts)
        joints = [RoadJoint(p, t0, t1) for p, (t0, t1) in zip(pts, tangents, strict=True)]
        self.roads.append(PlacedRoad(int(material), bool(loop), joints))
        self.paths_dirty = True
        return {"road": len(self.roads) - 1, "joints": len(joints), "material": int(material)}

    def road_delete(self, indices) -> dict:
        wanted = {int(i) for i in indices}
        before = len(self.roads)
        self.roads = [r for i, r in enumerate(self.roads) if i not in wanted]
        removed = before - len(self.roads)
        if removed:
            self.paths_dirty = True
        return {"removed": removed}

    def place_along_road(self, road_index: int, guid: str, spacing: float = 20.0,
                         offset: float = 6.0, side: str = "both",
                         yaw_offset: float = 0.0, scale=(1.0, 1.0, 1.0),
                         scale_jitter: float = 0.0, jitter: float = 0.0,
                         seed: int = 0, profile=None, bounds: dict | None = None) -> dict:
        """Yolun tangentine gore obje dizer: sokak lambasi, cit, ev, tabela.

        offset: merkez cizgiden metre; side: both/left/right; yaw_offset: derece.
        """
        import random

        if not (0 <= int(road_index) < len(self.roads)):
            raise ValueError(f"yol {road_index} yok; 0..{len(self.roads) - 1}")
        if side not in ("both", "left", "right"):
            raise ValueError("side: both/left/right")
        road = self.roads[int(road_index)]
        pts = bezier_points(road, steps=32)
        if len(pts) < 2:
            return {"placed": 0, "road": road_index, "ids": []}

        cum = [0.0]
        for a, b in zip(pts, pts[1:], strict=False):
            cum.append(cum[-1] + math.dist((a[0], a[2]), (b[0], b[2])))
        total = cum[-1]
        if total <= 0.0 or spacing <= 0.0:
            return {"placed": 0, "road": road_index, "ids": []}

        rng = random.Random(seed)
        sides = [1.0] if side == "left" else ([-1.0] if side == "right" else [1.0, -1.0])
        cursor = spacing * 0.5
        seg = 0
        items: list[tuple[float, float, float]] = []
        yaws: list[float] = []
        scales: list[tuple[float, float, float]] = []
        while cursor <= total:
            while seg + 1 < len(cum) - 1 and cum[seg + 1] < cursor:
                seg += 1
            span = max(1e-6, cum[seg + 1] - cum[seg])
            t = (cursor - cum[seg]) / span
            a, b = pts[seg], pts[seg + 1]
            px = a[0] + (b[0] - a[0]) * t
            pz = a[2] + (b[2] - a[2]) * t
            tx, tz = b[0] - a[0], b[2] - a[2]
            tl = math.hypot(tx, tz) or 1.0
            nx, nz = -tz / tl, tx / tl
            yaw = math.degrees(math.atan2(tx, tz)) + yaw_offset
            for s in sides:
                lateral = offset + (rng.uniform(-jitter, jitter) if jitter else 0.0)
                items.append((px + nx * lateral * s, 0.0, pz + nz * lateral * s))
                yaws.append(yaw)
                k = 1.0 + (rng.uniform(-scale_jitter, scale_jitter) if scale_jitter else 0.0)
                scales.append((scale[0] * k, scale[1] * k, scale[2] * k))
            cursor += spacing

        ids: list[int] = []
        for (x, _y, z), yaw, sc in zip(items, yaws, scales, strict=True):
            res = self.place(guid, [[x, 0.0, z]], rot=[0.0, yaw, 0.0], scale=sc,
                             profile=profile, pivot=True, bounds=bounds)
            ids.extend(res["added"])
        return {"placed": len(ids), "road": int(road_index), "ids": ids[:200]}

    def nav_add(self, center, size, difficulty: str = "", max_zombies: int = 64,
                spawn_zombies: bool = True, hyper_agro: bool = False,
                max_boss_zombies: int = -1) -> dict:
        if len(center) == 2:
            cx, cz = float(center[0]), float(center[1])
            cy = (self.terrain.sea_level if self.terrain and self.terrain.sea_level is not None else 0.0) + 50.0
        else:
            cx, cy, cz = (float(center[0]), float(center[1]), float(center[2]))
        if len(size) == 2:
            sx, sz = float(size[0]), float(size[1])
            sy = 200.0
        else:
            sx, sy, sz = (float(size[0]), float(size[1]), float(size[2]))
        bound = NavBound((cx, cy, cz), (sx, sy, sz), difficulty, int(max_zombies),
                         bool(spawn_zombies), bool(hyper_agro), int(max_boss_zombies))
        self.nav_bounds.append(bound)
        self.nav_dirty = True
        return {"bounds": len(self.nav_bounds), "bound": bound.as_dict()}

    def nav_delete(self, indices) -> dict:
        wanted = {int(i) for i in indices}
        before = len(self.nav_bounds)
        self.nav_bounds = [b for i, b in enumerate(self.nav_bounds) if i not in wanted]
        removed = before - len(self.nav_bounds)
        if removed:
            self.nav_dirty = True
        return {"removed": removed}

    def _ensure_nav_grid(self):
        if self._nav_grid is None:
            self._nav_grid = coverage_grid(self.nav_flags)
        return self._nav_grid

    def navmesh_info(self) -> dict:
        if not self.nav_flags:
            return {"flags": 0, "triangles": 0, "covered_cells": 0, "note": "navmesh yok"}
        grid = self._ensure_nav_grid()
        return {
            "flags": len(self.nav_flags),
            "triangles": sum(f.triangle_count for f in self.nav_flags),
            "covered_cells": int(grid.sum()),
            "cell_m": 4.0,
        }

    def navmesh_at(self, points) -> dict:
        if not self.nav_flags:
            return {"flags": 0, "points": [{"x": p[0], "z": p[1], "covered": None} for p in points]}
        grid = self._ensure_nav_grid()
        return {
            "flags": len(self.nav_flags),
            "points": [{"x": p[0], "z": p[1], "covered": sample_grid(grid, p[0], p[1])}
                       for p in points],
        }

    def sculpt(self, mode: str, points, radius: float = 32.0, strength: float = 5.0,
               target: float | None = None) -> dict:
        if self.terrain is None:
            raise ValueError("Bu haritada heightmap yok")
        return self.terrain.brush(mode, points, radius, strength, target)

    def paint_material(self, material_guid: str, points, radius: float = 32.0,
                       strength: float = 1.0) -> dict:
        if self.terrain is None:
            raise ValueError("Bu haritada heightmap yok")
        return self.terrain.paint_material(material_guid, points, radius, strength)

    def set_holes(self, points, radius: float = 16.0, hole: bool = True) -> dict:
        if self.terrain is None:
            raise ValueError("Bu haritada heightmap yok")
        return self.terrain.set_hole(points, radius, hole)

    def materials_at(self, x: float, z: float) -> dict:
        if self.terrain is None:
            return {"materials": []}
        tx, ty = int(math.floor(x / 1024.0)), int(math.floor(z / 1024.0))
        return {"tile": [tx, ty], "materials": self.terrain.tile_materials(tx, ty)}

    def snap_to_ground(self, ids=None, profile=None, only_floating: bool = True,
                       bounds: dict | None = None) -> dict:
        """Objeleri zemine (ve assetin medyan pivot farkina) oturtur.

        only_floating=True: sadece profilden belirgin sapanlari duzeltir; kopru/cati gibi
        mesru yuksek objelere dokunmaz. bounds varsa gercek prefab tabani kullanilir.
        """
        if self.terrain is None:
            raise ValueError("Bu haritada heightmap yok")
        profile_assets = (profile or {}).get("assets", {})
        wanted = None if ids is None else set(int(i) for i in ids)
        moved: list[int] = []
        for o in self.objects:
            if wanted is not None and o.instance_id not in wanted:
                continue
            h = self.terrain.sample(o.pos[0], o.pos[2])
            if h is None:
                continue
            entry_b = bounds_for(bounds, o.guid) if bounds else None
            if entry_b is not None:
                expected = h - float(entry_b["min"][1]) * float(o.scale[1])
            else:
                entry = profile_assets.get(o.guid)
                expected = h + (entry["median"] if entry else 0.0)
            if only_floating and abs(o.pos[1] - expected) <= 8.0:
                continue
            o.pos = (o.pos[0], expected, o.pos[2])
            o.region = region_of(o.pos[0], o.pos[2])
            moved.append(o.instance_id)
        if moved:
            self.dirty = True
        return {"moved": len(moved), "ids": moved[:100], "basis": "bounds" if bounds else "profile"}

    def query(self, rect=None, guid=None, limit=100) -> list[dict]:
        rows = self.objects
        if guid:
            g = guid.replace("-", "").lower()
            rows = [o for o in rows if o.guid == g]
        if rect:
            x0, z0, x1, z1 = rect
            rows = [o for o in rows if x0 <= o.pos[0] <= x1 and z0 <= o.pos[2] <= z1]
        return [o.as_dict() for o in rows[:limit]]

    # ------------------------------------------------------------------ validate

    def validate(self, assets=None, profile=None, bounds=None) -> dict:
        errors: list[dict] = []
        warnings: list[dict] = []
        seen: dict[int, int] = {}
        missing_assets: dict[str, int] = {}
        missing_trees: dict[str, int] = {}
        misplaced: list[dict] = []
        spawn_outside = 0
        spawn_in_water = 0
        spawn_below = 0
        bounds_above = 0
        bounds_below = 0
        bounds_known = 0
        region_bad = 0
        outside = 0
        no_terrain = 0
        deltas: list[float] = []
        profile_assets = (profile or {}).get("assets", {})

        for o in self.objects:
            seen[o.instance_id] = seen.get(o.instance_id, 0) + 1
            if o.expected_region != o.region:
                region_bad += 1
                if region_bad <= 5:
                    errors.append({"type": "region_mismatch", "id": o.instance_id,
                                   "stored": list(o.region), "expected": list(o.expected_region)})
            if abs(o.pos[0]) > 4096 or abs(o.pos[2]) > 4096:
                outside += 1
                if outside <= 5:
                    errors.append({"type": "outside_world", "id": o.instance_id,
                                   "position": list(o.pos)})
            if assets is not None and assets.get(o.guid) is None:
                missing_assets[o.guid] = missing_assets.get(o.guid, 0) + 1
            if self.terrain is not None:
                h = self.terrain.sample(o.pos[0], o.pos[2])
                if h is None:
                    no_terrain += 1
                else:
                    delta = o.pos[1] - h
                    deltas.append(delta)
                    entry = profile_assets.get(o.guid)
                    if entry and entry.get("n", 0) >= 5:
                        spread = max(entry["p95"] - entry["median"], entry["median"] - entry["p5"], 0.0)
                        threshold = max(8.0, min(32.0, 2.0 * spread))
                        dev = delta - entry["median"]
                        if abs(dev) > threshold:
                            misplaced.append({
                                "id": o.instance_id,
                                "guid": o.guid,
                                "name": assets.get(o.guid)["name"] if assets and assets.get(o.guid) else None,
                                "delta_m": round(delta, 2),
                                "expected_m": entry["median"],
                                "deviation_m": round(dev, 2),
                            })
                    entry_b = bounds_for(bounds, o.guid) if bounds else None
                    if entry_b is not None:
                        bounds_known += 1
                        bottom = o.pos[1] + float(entry_b["min"][1]) * float(o.scale[1])
                        bd = bottom - h
                        if bd > 2.0:
                            bounds_above += 1
                        elif bd < -2.0:
                            bounds_below += 1

        dupes = {i: c for i, c in seen.items() if c > 1}
        for i, c in list(dupes.items())[:5]:
            errors.append({"type": "duplicate_instance_id", "id": i, "count": c})

        for t in self.trees:
            if assets is not None and assets.get(t.guid) is None:
                missing_trees[t.guid] = missing_trees.get(t.guid, 0) + 1

        for s in self.spawns:
            if self.terrain is None:
                continue
            h = self.terrain.sample(s.pos[0], s.pos[2])
            if h is None:
                spawn_outside += 1
                continue
            if self.terrain.sea_level is not None and h <= self.terrain.sea_level:
                spawn_in_water += 1
            if s.pos[1] < h - 2.0:
                spawn_below += 1

        bad_roads = 0
        for i, road in enumerate(self.roads):
            problem = None
            if len(road.joints) < 2:
                problem = "fewer than 2 joints"
            elif self.road_materials and not (0 <= road.material < len(self.road_materials)):
                problem = "material index out of range"
            if problem:
                bad_roads += 1
                if bad_roads <= 5:
                    warnings.append({"type": "road", "index": i, "problem": problem})

        if bad_roads:
            warnings.append({
                "type": "road_geometry",
                "count": bad_roads,
                "note": "Yol 2'den az joint'e sahip veya materyal indeksi gecersiz.",
            })

        road_graph_stats = {"components": 0, "junctions": 0, "dead_ends": 0,
                            "near_misses": 0, "isolated": 0}
        if self.roads:
            graph = build_graph(self.roads)
            road_graph_stats = {
                "components": graph["stats"]["components"],
                "junctions": graph["stats"]["junctions"],
                "dead_ends": graph["stats"]["dead_ends"],
                "near_misses": graph["stats"]["near_misses"],
                "isolated": graph["stats"]["isolated_roads"],
            }
            if len(self.roads) > 1 and road_graph_stats["components"] > 1:
                warnings.append({
                    "type": "road_disconnected",
                    "components": road_graph_stats["components"],
                    "sizes": sorted((len(c["roads"]) for c in graph["components"]),
                                    reverse=True)[:10],
                    "note": "Yol agi birden fazla bilesene ayriliyor; kasaba baglantisi kopuk olabilir.",
                })
            if graph["near_misses"]:
                warnings.append({
                    "type": "road_near_miss",
                    "count": len(graph["near_misses"]),
                    "top": graph["near_misses"][:8],
                    "note": "Bir yolun ucnoktasi baska yola 6-40 m mesafede; birlestirmeyi dusun.",
                })

        spawns_outside_nav = 0
        if self.nav_bounds:
            for s in self.spawns:
                if not any(b.contains(s.pos[0], s.pos[2]) for b in self.nav_bounds):
                    spawns_outside_nav += 1
            if spawns_outside_nav:
                warnings.append({
                    "type": "spawns_outside_nav",
                    "count": spawns_outside_nav,
                    "note": "Bu spawn noktalari hicbir zombi/nav sinirinin icinde degil.",
                })
        bounds_outside = sum(1 for b in self.nav_bounds
                             if abs(b.center[0]) > 4096 or abs(b.center[2]) > 4096)

        spawns_without_navmesh = 0
        if self.nav_flags and self.spawns:
            grid = self._ensure_nav_grid()
            for s in self.spawns:
                if not sample_grid(grid, s.pos[0], s.pos[2]):
                    spawns_without_navmesh += 1
            if spawns_without_navmesh:
                warnings.append({
                    "type": "spawns_without_navmesh",
                    "count": spawns_without_navmesh,
                    "note": "Spawn noktasi pişirilmiş navmesh'in uzerinde degil; zombi yolu buradan gecmez.",
                })

        if spawn_outside or spawn_in_water or spawn_below:
            warnings.append({
                "type": "spawnpoints",
                "outside_terrain": spawn_outside,
                "in_water": spawn_in_water,
                "below_terrain": spawn_below,
                "note": "Spawn noktalari suyun/arazinin altindaysa oyuncu dogdugunda duser veya bogulur.",
            })

        if missing_assets:
            warnings.append({
                "type": "missing_assets",
                "count": len(missing_assets),
                "top": [{"guid": g, "count": c} for g, c in
                        sorted(missing_assets.items(), key=lambda kv: -kv[1])[:10]],
            })

        if missing_trees:
            warnings.append({
                "type": "missing_tree_assets",
                "count": len(missing_trees),
                "top": [{"guid": g, "count": c} for g, c in
                        sorted(missing_trees.items(), key=lambda kv: -kv[1])[:10]],
            })

        if misplaced:
            warnings.append({
                "type": "misplaced_vs_pivot_profile",
                "count": len(misplaced),
                "top": misplaced[:10],
                "note": "Objenin zemine gore yuksekligi, ayni assetin resmi haritalardaki medyanindan sapmis.",
            })

        if bounds_known and (bounds_above or bounds_below):
            warnings.append({
                "type": "bounds_vs_terrain",
                "known": bounds_known,
                "above_2m": bounds_above,
                "below_2m": bounds_below,
                "note": "Prefab tabani zemine gore 2 m'den fazla sapmis; kopru/cati mesru olabilir.",
            })

        if deltas:
            import numpy as np
            p5, p50, p95 = np.percentile(deltas, [5, 50, 95])
            warnings.append({
                "type": "pivot_vs_terrain",
                "note": "Prefab pivotu taban degil; bu sayilar hata degil, bilgi.",
                "p5": round(float(p5), 2), "p50": round(float(p50), 2), "p95": round(float(p95), 2),
                "below_2m": sum(1 for d in deltas if d < -2),
                "above_2m": sum(1 for d in deltas if d > 2),
            })

        stats = {
            "objects": len(self.objects),
            "trees": len(self.trees),
            "spawns": len(self.spawns),
            "roads": len(self.roads),
            "bad_roads": bad_roads,
            "nav_bounds": len(self.nav_bounds),
            "spawns_outside_nav": spawns_outside_nav,
            "bounds_outside_world": bounds_outside,
            "navmesh_flags": len(self.nav_flags),
            "spawns_without_navmesh": spawns_without_navmesh,
            "objects_with_bounds": bounds_known,
            "bounds_above_2m": bounds_above,
            "bounds_below_2m": bounds_below,
            "duplicate_ids": len(dupes),
            "region_mismatch": region_bad,
            "outside_world": outside,
            "outside_terrain": no_terrain,
            "missing_asset_guids": len(missing_assets),
            "missing_tree_guids": len(missing_trees),
            "misplaced_vs_profile": len(misplaced),
            "spawns_in_water": spawn_in_water,
            "spawns_outside_terrain": spawn_outside,
            "road_components": road_graph_stats["components"],
            "road_junctions": road_graph_stats["junctions"],
            "road_dead_ends": road_graph_stats["dead_ends"],
            "road_near_misses": road_graph_stats["near_misses"],
            "road_isolated": road_graph_stats["isolated"],
        }
        return {"ok": not errors, "stats": stats, "errors": errors, "warnings": warnings}

    # ------------------------------------------------------------------ save

    def save(self, backup: bool = True) -> dict:
        if not self.is_dirty:
            return {"saved": False, "reason": "degisiklik yok", "path": self.path}
        if backup:
            self.snapshot("auto_before_save")

        files: dict[str, dict] = {}
        if self.dirty:
            data = _write_objects(self.objects_version, self.available_instance_id, self.objects)
            path = os.path.join(self.path, "Level", "Objects.dat")
            _atomic_write(path, data)
            self.dirty = False
            files["objects"] = {"bytes": len(data), "path": path, "count": len(self.objects)}
        if self.trees_dirty:
            data = write_trees(self.trees_version, self.trees)
            path = os.path.join(self.path, "Terrain", "Trees.dat")
            _atomic_write(path, data)
            self.trees_dirty = False
            self.trees_version = max(8, self.trees_version)
            files["trees"] = {"bytes": len(data), "path": path, "count": len(self.trees)}
        if self.spawns_dirty:
            data = write_player_spawns(self.spawns_version or 4, self.spawns)
            path = os.path.join(self.path, "Spawns", "Players.dat")
            _atomic_write(path, data)
            self.spawns_dirty = False
            files["spawns"] = {"bytes": len(data), "path": path, "count": len(self.spawns)}
        if self.paths_dirty:
            data = write_paths(self.paths_version, self.roads)
            path = os.path.join(self.path, "Environment", "Paths.dat")
            _atomic_write(path, data)
            self.paths_dirty = False
            self.paths_version = max(6, self.paths_version)
            files["paths"] = {"bytes": len(data), "path": path, "count": len(self.roads)}
        if self.roads_dirty:
            data = write_materials(self.roads_version, self.road_materials)
            path = os.path.join(self.path, "Environment", "Roads.dat")
            _atomic_write(path, data)
            self.roads_dirty = False
            self.roads_version = max(2, self.roads_version)
            files["road_materials"] = {"bytes": len(data), "path": path,
                                       "count": len(self.road_materials)}
        if self.nav_dirty:
            bpath = os.path.join(self.path, "Environment", "Bounds.dat")
            fpath = os.path.join(self.path, "Environment", "Flags_Data.dat")
            bdata = write_bounds(self.bounds_version, self.nav_bounds)
            fdata = write_flags(self.flags_version, flags_for(self.nav_bounds, self.nav_extras))
            _atomic_write(bpath, bdata)
            _atomic_write(fpath, fdata)
            self.nav_dirty = False
            files["nav_bounds"] = {"bytes": len(bdata), "path": bpath,
                                   "count": len(self.nav_bounds)}
        if self.terrain is not None and (self.terrain.dirty or self.terrain.splat_dirty
                                         or self.terrain.holes_dirty):
            files["terrain"] = self.terrain.save(self.path)
        if getattr(self, "_foliage_dirty", False):
            from .foliage import save_foliage
            result = save_foliage(self)
            if result:
                files["foliage"] = result
        return {"saved": True, "path": self.path, "files": files}

    # ------------------------------------------------------------------ create / fork / snapshot

    @classmethod
    def create(cls, template: str, dest: str, clear_objects: bool = True,
               clear_trees: bool = True, clear_spawns: bool = True,
               clear_roads: bool = True, spawn: list[float] | None = None,
               yaw: float = 0.0) -> LevelMap:
        """Sablon haritadan yeni harita uretir: objeleri/agaclari/spawnlari/yollari temizler."""
        src = cls.open(template)
        m = src.fork(dest)
        if clear_objects:
            m.objects = []
            m.available_instance_id = 1
            m.dirty = True
        if clear_trees and m.trees:
            m.trees = []
            m.trees_dirty = True
        if clear_roads and m.roads:
            m.roads = []
            m.paths_dirty = True
        if spawn is not None:
            m.set_spawns([spawn], yaw=yaw)
        elif clear_spawns and m.spawns:
            m.spawns = []
            m.spawns_dirty = True
        m.save(backup=False)
        return m

    def fork(self, dest: str | os.PathLike) -> LevelMap:
        dest = os.path.abspath(str(dest))
        if os.path.exists(dest):
            raise FileExistsError(f"hedef zaten var: {dest}")
        shutil.copytree(self.path, dest)
        return LevelMap.open(dest)

    def _snapshot_files(self) -> list[str]:
        files = ["Level/Objects.dat"]
        for rel in ("Terrain/Trees.dat", "Spawns/Players.dat",
                    "Environment/Paths.dat", "Environment/Roads.dat",
                    "Environment/Bounds.dat", "Environment/Flags_Data.dat"):
            if os.path.exists(os.path.join(self.path, rel)):
                files.append(rel)
        if self.terrain is not None:
            for tx, ty in sorted(self.terrain.tiles):
                files.append(f"Landscape/Heightmaps/Tile_{tx}_{ty}_Source.heightmap")
            for tx, ty in sorted(self.terrain.splat_tiles):
                files.append(f"Landscape/Splatmaps/Tile_{tx}_{ty}_Source.splatmap")
            for tx, ty in sorted(self.terrain.holes):
                files.append(f"Landscape/Holes/Tile_{tx}_{ty}.bin")
        return files

    def snapshot(self, label: str = "manual") -> dict:
        import zipfile

        os.makedirs(self._snap_dir, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
        sid = f"{stamp}_{label}"
        d = os.path.join(self._snap_dir, sid)
        os.makedirs(d, exist_ok=True)
        files = self._snapshot_files()
        archive = os.path.join(d, "files.zip")
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for rel in files:
                src = os.path.join(self.path, *rel.split("/"))
                if os.path.exists(src):
                    zf.write(src, rel)
        meta = {
            "id": sid,
            "label": label,
            "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "objects": len(self.objects),
            "trees": len(self.trees),
            "spawns": len(self.spawns),
            "available_instance_id": self.available_instance_id,
            "archive": "files.zip",
            "files": files,
        }
        with open(os.path.join(d, "meta.json"), "w", encoding="utf-8") as fh:
            json.dump(meta, fh, indent=2)
        if label.startswith("auto_"):
            self._prune_auto_snapshots(keep=3)
        return meta

    def _prune_auto_snapshots(self, keep: int = 3) -> None:
        autos = sorted(
            s["id"] for s in self.list_snapshots() if s.get("label", "").startswith("auto_")
        )
        for old in autos[:-keep]:
            shutil.rmtree(os.path.join(self._snap_dir, old), ignore_errors=True)

    def list_snapshots(self) -> list[dict]:
        if not os.path.isdir(self._snap_dir):
            return []
        out = []
        for name in sorted(os.listdir(self._snap_dir), reverse=True):
            meta_path = os.path.join(self._snap_dir, name, "meta.json")
            if os.path.exists(meta_path):
                out.append(json.load(open(meta_path, encoding="utf-8")))
        return out

    def restore(self, snapshot_id: str) -> dict:
        import zipfile

        d = os.path.join(self._snap_dir, snapshot_id)
        meta_path = os.path.join(d, "meta.json")
        if not os.path.exists(meta_path):
            raise FileNotFoundError(snapshot_id)
        meta = json.load(open(meta_path, encoding="utf-8"))
        restored = 0
        archive = meta.get("archive")
        if archive and os.path.exists(os.path.join(d, archive)):
            root = os.path.abspath(self.path) + os.sep
            with zipfile.ZipFile(os.path.join(d, archive)) as zf:
                for name in zf.namelist():
                    target = os.path.abspath(os.path.join(self.path, *name.split("/")))
                    if not target.startswith(root):
                        continue
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    with zf.open(name) as src, open(target, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    restored += 1
        else:
            files = meta.get("files") or ["Level/Objects.dat"]
            for rel in files:
                src = os.path.join(d, *rel.split("/"))
                if not os.path.exists(src):
                    continue
                dst = os.path.join(self.path, *rel.split("/"))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst)
                restored += 1
        fresh = LevelMap.open(self.path)
        self.objects = fresh.objects
        self.trees = fresh.trees
        self.spawns = fresh.spawns
        self.roads = fresh.roads
        self.road_materials = fresh.road_materials
        self.nav_bounds = fresh.nav_bounds
        self.nav_extras = fresh.nav_extras
        self.nav_flags = fresh.nav_flags
        self._nav_grid = None
        self.terrain = fresh.terrain
        self.available_instance_id = fresh.available_instance_id
        self.objects_version = fresh.objects_version
        self.trees_version = fresh.trees_version
        self.spawns_version = fresh.spawns_version
        self.paths_version = fresh.paths_version
        self.roads_version = fresh.roads_version
        self.bounds_version = fresh.bounds_version
        self.flags_version = fresh.flags_version
        self.dirty = self.trees_dirty = self.spawns_dirty = False
        self.paths_dirty = self.roads_dirty = self.nav_dirty = False
        return {"restored": snapshot_id, "files": restored, "objects": len(self.objects),
                "trees": len(self.trees), "spawns": len(self.spawns),
                "roads": len(self.roads), "nav_bounds": len(self.nav_bounds)}


# ---------------------------------------------------------------------- binary io


def _read_objects(raw: bytes) -> tuple[int, int, list[PlacedObject]]:
    r = Reader(raw)
    version = r.u8()
    if 2 < version < 3:
        r.u64()
    available = r.u32() if version > 8 else 0
    out: list[PlacedObject] = []
    for rx in range(REGION_COUNT):
        for ry in range(REGION_COUNT):
            count = r.u16()
            for _ in range(count):
                pos = r.vec3()
                rot = r.vec3()
                scale = r.vec3() if version > 3 else (1.0, 1.0, 1.0)
                legacy_id = r.u16()
                legacy_name = r.string() if 6 <= version <= 9 else ""
                guid_raw = r.guid_raw() if version > 7 else b""
                origin = r.u8() if version > 6 else 0
                instance_id = r.u32() if version > 8 else 0
                palette_raw, palette_index = b"", 0
                if version >= 11:
                    palette_raw = r.guid_raw()
                    palette_index = r.i32()
                culling = r.bool() if version >= 12 else False
                out.append(PlacedObject(
                    pos=pos, rot=rot, scale=scale, legacy_id=legacy_id,
                    guid=guid_from_raw(guid_raw), guid_raw=guid_raw, origin=origin,
                    instance_id=instance_id, palette_guid=guid_from_raw(palette_raw),
                    palette_raw=palette_raw, palette_index=palette_index,
                    culling=culling, region=(rx, ry), legacy_name=legacy_name,
                ))
    if r.remaining not in (0,):
        raise ValueError(f"Objects.dat sonunda {r.remaining} bayt arti kaldi; format uyusmuyor")
    return version, available, out


def _write_objects(version: int, available: int, objects: list[PlacedObject]) -> bytes:
    if version < 9:
        raise ValueError(f"yazici v9+ destekliyor, harita v{version}")
    w = Writer()
    w.u8(version)
    if version > 8:
        w.u32(available)
    by_region: dict[tuple[int, int], list[PlacedObject]] = {}
    for o in objects:
        by_region.setdefault(o.region, []).append(o)
    for rx in range(REGION_COUNT):
        for ry in range(REGION_COUNT):
            recs = by_region.get((rx, ry), [])
            w.u16(len(recs))
            for o in recs:
                w.vec3(o.pos)
                w.vec3(o.rot)
                w.vec3(o.scale)
                w.u16(o.legacy_id)
                if 6 <= version <= 9:
                    w.u8(len(o.legacy_name.encode("utf-8")))
                    w.raw(o.legacy_name.encode("utf-8"))
                if version > 7:
                    w.guid_raw(o.guid_raw)
                if version > 6:
                    w.u8(o.origin)
                if version > 8:
                    w.u32(o.instance_id)
                if version >= 11:
                    w.guid_raw(o.palette_raw)
                    w.i32(o.palette_index)
                if version >= 12:
                    w.bool(o.culling)
    return w.bytes()


def _atomic_write(path: str, data: bytes) -> None:
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def _count_trees(path: str) -> int:
    if not os.path.exists(path):
        return 0
    raw = open(path, "rb").read()
    r = Reader(raw)
    version = r.u8()
    if version == 0:
        return 0
    if version < 7:
        n = 0
        for _ in range(REGION_COUNT):
            for _ in range(REGION_COUNT):
                c = r.u16()
                for _ in range(c):
                    r.u16()
                    if version >= 6:
                        r.guid_raw()
                    r.vec3()
                    r.u8()
                    n += 1
        return n
    count = r.i32()
    return max(0, count)
