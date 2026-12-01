"""Islem gecmisi: transaction, diff, undo/redo.

Her mutasyon oncesi hafiza durumu kopyalanir. Commit'te once/sonra farki
ozetlenir; undo yiginina onceki durum itilir. Boylece agent "ne degisti"
sorusunu sayiyla gorur ve tek adimda geri alabilir.

Kapsam: objeler, agaclar, spawn'lar, yollar, nav sinirlari ve arazi
(yukseklik, splat, delik). Navmesh salt okunur oldugu icin disarida.
"""
from __future__ import annotations

import copy
import json
import os
import time
from dataclasses import dataclass, field
from typing import Any

from .level import LevelMap


@dataclass
class MapState:
    objects: list
    available_instance_id: int
    trees: list
    spawns: list
    roads: list
    road_materials: list
    nav_bounds: list
    nav_extras: list
    heights: Any = None
    splat: dict = field(default_factory=dict)
    holes: dict = field(default_factory=dict)
    materials: dict = field(default_factory=dict)


def capture(level: LevelMap) -> MapState:
    terrain = level.terrain
    return MapState(
        objects=[copy.copy(o) for o in level.objects],
        available_instance_id=level.available_instance_id,
        trees=[copy.copy(t) for t in level.trees],
        spawns=[copy.copy(s) for s in level.spawns],
        roads=copy.deepcopy(level.roads),
        road_materials=copy.deepcopy(level.road_materials),
        nav_bounds=copy.deepcopy(level.nav_bounds),
        nav_extras=copy.deepcopy(level.nav_extras),
        heights=None if terrain is None else terrain.heights.copy(),
        splat={k: v.copy() for k, v in (terrain.splat_tiles.items() if terrain else [])},
        holes={k: v.copy() for k, v in (terrain.holes.items() if terrain else [])},
        materials={k: list(v) for k, v in (terrain.materials.items() if terrain else [])},
    )


def _object_key(o) -> int:
    return o.instance_id


def _counter(rows, key):
    out: dict = {}
    for row in rows:
        k = key(row)
        out[k] = out.get(k, 0) + 1
    return out


def _list_delta(before, after, key) -> dict:
    a = _counter(before, key)
    b = _counter(after, key)
    added = sum(max(0, b[k] - a.get(k, 0)) for k in b)
    removed = sum(max(0, a[k] - b.get(k, 0)) for k in a)
    return {"added": added, "removed": removed, "modified": 0}


def diff_states(before: MapState, level: LevelMap) -> dict:
    """Onceki durum ile canli harita arasindaki fark. Sadece degisen anahtarlar."""
    out: dict = {}

    a_objs = {_object_key(o): o for o in before.objects}
    b_objs = {_object_key(o): o for o in level.objects}
    added = [i for i in b_objs if i not in a_objs]
    removed = [i for i in a_objs if i not in b_objs]
    modified = sum(1 for i in b_objs if i in a_objs and a_objs[i] != b_objs[i])
    if added or removed or modified:
        out["objects"] = {
            "added": len(added),
            "removed": len(removed),
            "modified": modified,
            "ids": {"added": added[:50], "removed": removed[:50]},
        }

    trailers = _list_delta(
        before.trees, level.trees,
        lambda t: (t.guid, t.pos, t.rot, t.scale, t.generated),
    )
    if trailers["added"] or trailers["removed"]:
        out["trees"] = trailers

    spawns = _list_delta(
        before.spawns, level.spawns,
        lambda s: (s.pos, s.yaw_degrees, s.alternate),
    )
    if spawns["added"] or spawns["removed"]:
        out["spawns"] = spawns

    roads = _list_delta(
        before.roads, level.roads,
        lambda r: (r.material, r.is_loop,
                   tuple((j.vertex, j.tangent0, j.tangent1, j.mode, j.offset,
                          j.ignore_terrain) for j in r.joints)),
    )
    if before.road_materials != level.road_materials:
        roads["modified"] = roads.get("modified", 0) + 1
    if roads["added"] or roads["removed"] or roads["modified"]:
        out["roads"] = roads

    nav = _list_delta(
        before.nav_bounds, level.nav_bounds,
        lambda b: (b.center, b.size, b.difficulty, b.max_zombies,
                   b.spawn_zombies, b.hyper_agro, b.max_boss_zombies),
    )
    if before.nav_extras != level.nav_extras:
        nav["modified"] = nav.get("modified", 0) + 1
    if nav["added"] or nav["removed"] or nav["modified"]:
        out["nav_bounds"] = nav

    terrain: dict = {}
    if before.heights is not None and level.terrain is not None:
        after_heights = level.terrain.heights
        if before.heights.shape == after_heights.shape:
            delta = before.heights != after_heights
            cells = int(delta.sum())
            if cells:
                terrain["cells"] = cells
                terrain["max_delta_m"] = round(float(
                    abs(before.heights.astype("float64") - after_heights.astype("float64")).max()
                ), 3)
        else:
            terrain["cells"] = int(after_heights.size)
    if level.terrain is not None:
        changed_splat = [t for t in set(before.splat) | set(level.terrain.splat_tiles)
                         if t not in before.splat or t not in level.terrain.splat_tiles
                         or not (before.splat[t] == level.terrain.splat_tiles[t]).all()]
        if changed_splat:
            terrain["splat_tiles"] = len(changed_splat)
        changed_holes = [t for t in set(before.holes) | set(level.terrain.holes)
                         if t not in before.holes or t not in level.terrain.holes
                         or not (before.holes[t] == level.terrain.holes[t]).all()]
        if changed_holes:
            terrain["holes_tiles"] = len(changed_holes)
    if terrain:
        out["terrain"] = terrain

    return out


def summarize(diff: dict) -> str:
    parts: list[str] = []
    labels = {"objects": "obje", "trees": "agac", "spawns": "spawn",
              "roads": "yol", "nav_bounds": "sinir"}
    for key, label in labels.items():
        row = diff.get(key)
        if not row:
            continue
        bits = []
        for name, prefix in (("added", "+"), ("removed", "-"), ("modified", "~")):
            value = row.get(name, 0)
            if value:
                bits.append(f"{prefix}{value}")
        if bits:
            parts.append(f"{label} {' '.join(bits)}")
    terrain = diff.get("terrain") or {}
    if terrain.get("cells"):
        parts.append(f"arazi {terrain['cells']} hucre ({terrain.get('max_delta_m', 0)} m)")
    if terrain.get("splat_tiles"):
        parts.append(f"{terrain['splat_tiles']} splat karosu")
    if terrain.get("holes_tiles"):
        parts.append(f"{terrain['holes_tiles']} delik karosu")
    return ", ".join(parts) if parts else "degisiklik yok"


def _mark_dirty(level: LevelMap, diff: dict) -> None:
    """Sadece degisen koleksiyonlari kirli isaretle; kaydetme gereksiz dosya yazmasin."""
    if "objects" in diff:
        level.dirty = True
    if "trees" in diff:
        level.trees_dirty = True
    if "spawns" in diff:
        level.spawns_dirty = True
    if "roads" in diff:
        level.paths_dirty = True
    if "nav_bounds" in diff:
        level.nav_dirty = True
    terrain = diff.get("terrain") or {}
    if level.terrain is not None:
        if terrain.get("cells"):
            level.terrain.dirty = set(level.terrain.tiles)
        if terrain.get("splat_tiles"):
            level.terrain.splat_dirty = set(level.terrain.splat_tiles)
        if terrain.get("holes_tiles"):
            level.terrain.holes_dirty = set(level.terrain.holes)
    level._nav_grid = None


def restore(level: LevelMap, state: MapState, diff: dict | None = None) -> None:
    level.objects = state.objects
    level.available_instance_id = state.available_instance_id
    level.trees = state.trees
    level.spawns = state.spawns
    level.roads = state.roads
    level.road_materials = state.road_materials
    level.nav_bounds = state.nav_bounds
    level.nav_extras = state.nav_extras
    if level.terrain is not None:
        level.terrain.heights = state.heights
        level.terrain.splat_tiles = state.splat
        level.terrain.holes = state.holes
        level.terrain.materials = state.materials
    _mark_dirty(level, diff if diff is not None else {
        "objects": {}, "trees": {}, "spawns": {},
        "roads": {}, "nav_bounds": {},
        "terrain": {"cells": 1, "splat_tiles": 1, "holes_tiles": 1},
    })


class CommandHistory:
    """Tek harita icin undo/redo yigini. Sunucu tarafindan tutulur."""

    def __init__(self, level: LevelMap, max_depth: int = 20):
        self.level = level
        self.max_depth = max_depth
        self._before: MapState | None = None
        self._label = ""
        self._id = 0
        self._started = 0.0
        self.undo_stack: list[dict] = []
        self.redo_stack: list[dict] = []
        self.log: list[dict] = self._load_log()

    def _log_path(self) -> str:
        return os.path.join(self.level.path, ".ume", "history.jsonl")

    def _load_log(self) -> list[dict]:
        path = self._log_path()
        try:
            with open(path, encoding="utf-8") as fh:
                rows = []
                for line in fh:
                    try:
                        rows.append(json.loads(line))
                    except ValueError:
                        continue
                return rows[-50:]
        except OSError:
            return []

    def _append_log(self, record: dict) -> None:
        try:
            os.makedirs(os.path.dirname(self._log_path()), exist_ok=True)
            with open(self._log_path(), "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
        except OSError:
            pass

    @property
    def active(self) -> bool:
        return self._before is not None

    @property
    def undo_depth(self) -> int:
        return len(self.undo_stack)

    @property
    def redo_depth(self) -> int:
        return len(self.redo_stack)

    def begin(self, label: str = "manual") -> dict:
        if self._before is not None:
            raise RuntimeError(f"Zaten aktif islem var: {self._label}; once commit/rollback")
        self._id += 1
        self._before = capture(self.level)
        self._label = label or "manual"
        self._started = time.time()
        return {
            "txn": self._id,
            "label": self._label,
            "active": True,
            "objects": len(self.level.objects),
            "undo_depth": len(self.undo_stack),
        }

    def _entry(self, diff: dict, state: MapState) -> dict:
        return {
            "id": self._id,
            "label": self._label,
            "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "seconds": round(time.time() - self._started, 2),
            "diff": diff,
            "summary": summarize(diff),
            "state": state,
            "objects": len(state.objects),
            "trees": len(state.trees),
        }

    def commit(self) -> dict:
        if self._before is None:
            raise RuntimeError("Aktif islem yok; once edit_begin cagir")
        diff = diff_states(self._before, self.level)
        entry = self._entry(diff, self._before)
        self._reset()
        if not diff:
            return {"committed": False, "id": entry["id"], "label": entry["label"],
                    "summary": "degisiklik yok", "diff": {}}
        self.undo_stack.append(entry)
        if len(self.undo_stack) > self.max_depth:
            self.undo_stack.pop(0)
        self.redo_stack.clear()
        self.log.append({k: entry[k] for k in
                         ("id", "label", "time", "seconds", "summary", "objects", "trees")})
        self.log = self.log[-50:]
        self._append_log({"action": "commit", "id": entry["id"], "label": entry["label"],
                          "time": entry["time"], "summary": entry["summary"],
                          "objects": entry["objects"], "trees": entry["trees"]})
        return {"committed": True, "id": entry["id"], "label": entry["label"],
                "summary": entry["summary"], "diff": diff,
                "undo_depth": len(self.undo_stack)}

    def rollback(self) -> dict:
        if self._before is None:
            raise RuntimeError("Aktif islem yok")
        diff = diff_states(self._before, self.level)
        entry = self._entry(diff, self._before)
        restore(self.level, self._before, diff)
        self._reset()
        self._append_log({"action": "rollback", "id": entry["id"], "label": entry["label"],
                          "time": entry["time"], "summary": entry["summary"]})
        return {"rolled_back": True, "id": entry["id"], "label": entry["label"],
                "summary": entry["summary"], "diff": diff}

    def undo(self) -> dict:
        if self._before is not None:
            raise RuntimeError("Aktif islem var; once commit/rollback")
        if not self.undo_stack:
            return {"undone": False, "reason": "geri alinacak islem yok"}
        entry = self.undo_stack.pop()
        current = capture(self.level)
        self.redo_stack.append({
            "id": entry["id"], "label": entry["label"], "time": entry["time"],
            "diff": entry["diff"], "summary": entry["summary"], "state": current,
            "objects": len(current.objects), "trees": len(current.trees),
        })
        restore(self.level, entry["state"], entry["diff"])
        record = {"action": "undo", "id": entry["id"], "label": entry["label"],
                  "time": entry["time"], "summary": entry["summary"]}
        self.log.append(record)
        self._append_log(record)
        return {"undone": True, "id": entry["id"], "label": entry["label"],
                "summary": entry["summary"], "objects": len(self.level.objects),
                "trees": len(self.level.trees), "undo_depth": len(self.undo_stack),
                "redo_depth": len(self.redo_stack), "needs_save": True}

    def redo(self) -> dict:
        if self._before is not None:
            raise RuntimeError("Aktif islem var; once commit/rollback")
        if not self.redo_stack:
            return {"redone": False, "reason": "yinelenecek islem yok"}
        entry = self.redo_stack.pop()
        current = capture(self.level)
        self.undo_stack.append({
            "id": entry["id"], "label": entry["label"], "time": entry["time"],
            "diff": entry["diff"], "summary": entry["summary"], "state": current,
            "objects": len(current.objects), "trees": len(current.trees),
        })
        restore(self.level, entry["state"], entry["diff"])
        record = {"action": "redo", "id": entry["id"], "label": entry["label"],
                  "time": entry["time"], "summary": entry["summary"]}
        self.log.append(record)
        self._append_log(record)
        return {"redone": True, "id": entry["id"], "label": entry["label"],
                "summary": entry["summary"], "objects": len(self.level.objects),
                "trees": len(self.level.trees), "undo_depth": len(self.undo_stack),
                "redo_depth": len(self.redo_stack), "needs_save": True}

    def status(self) -> dict:
        return {
            "active": self.active,
            "label": self._label if self.active else None,
            "undo_depth": len(self.undo_stack),
            "redo_depth": len(self.redo_stack),
            "max_depth": self.max_depth,
            "next_undo": self.undo_stack[-1]["summary"] if self.undo_stack else None,
            "next_redo": self.redo_stack[-1]["summary"] if self.redo_stack else None,
            "log": self.log[-10:],
        }

    def reset(self) -> None:
        self._before = None
        self._label = ""
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.log.clear()

    def _reset(self) -> None:
        self._before = None
        self._label = ""
        self._started = 0.0
