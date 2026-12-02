"""Oyun kurulumu gerektirmeyen testler: sentetik harita uzerinde tam dongu."""
from __future__ import annotations

import os

import pytest
from PIL import Image

from unturned_mcp.commands import CommandHistory
from unturned_mcp.design import build as design_build
from unturned_mcp.design import normalize_brief
from unturned_mcp.design import plan as design_plan
from unturned_mcp.level import LevelMap, _write_objects
from unturned_mcp.prefabs import _folder_candidates
from unturned_mcp.roadgraph import build_graph, reach
from unturned_mcp.roads import PlacedRoad, RoadJoint, read_paths, write_paths
from unturned_mcp.splat import splat_coord
from unturned_mcp.synthetic import build_map
from unturned_mcp.terrain import load_terrain
from unturned_mcp.town import apply_town, plan_town
from unturned_mcp.view3d import render_view


def test_synthetic_map_opens(tmp_path):
    info = build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    assert len(m.objects) == 0
    assert len(m.trees) == 0
    assert len(m.spawns) == 1
    assert len(m.terrain.tiles) == info["tiles"] ** 2
    assert m.terrain.sea_level == pytest.approx(25.6, abs=0.01)


def test_synthetic_objects_roundtrip(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    original = open(os.path.join(m.path, "Level", "Objects.dat"), "rb").read()
    assert _write_objects(m.objects_version, m.available_instance_id, m.objects) == original


def test_synthetic_full_edit_cycle(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    h0 = m.terrain.sample(512, 512)

    obj_guid = "ab" * 16
    tree_guid = "cd" * 16
    m.place(obj_guid, [[512, 0, 512], [520, 0, 520]])
    m.place_tree(tree_guid, [[500, 0, 500]])
    m.set_spawns([[512, 0, 512]], yaw=90)
    m.sculpt("raise", [[512, 512]], radius=40, strength=12)

    mats = m.materials_at(512, 512)["materials"]
    assert len(mats) == 8
    p = m.paint_material(mats[0], [[512, 512]], radius=24)
    assert p["painted_texels"] > 0
    assert p["layers"] == [0]

    tx, ty, sx, sy = splat_coord(512, 512)
    dominant = int(m.terrain.splat_tiles[(tx, ty)][sx, sy].argmax())
    assert dominant == 0

    m.save(backup=False)
    again = LevelMap.open(tmp_path / "SYN")
    assert len(again.objects) == 2
    assert len(again.trees) == 1
    assert len(again.spawns) == 1
    assert again.spawns[0].yaw_degrees == 90.0
    assert again.terrain.sample(512, 512) > h0 + 8
    assert int(again.terrain.splat_tiles[(tx, ty)][sx, sy].argmax()) == 0
    result = again.validate()
    assert result["ok"], result["errors"]
    assert result["stats"]["spawns_in_water"] == 0


def test_synthetic_terrain_png_roundtrip(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    before = {}
    for tx, ty in m.terrain.tiles:
        name = f"Tile_{tx}_{ty}_Source.heightmap"
        before[(tx, ty)] = open(os.path.join(m.path, "Landscape", "Heightmaps", name), "rb").read()

    png = tmp_path / "height.png"
    m.terrain.export_png(str(png))
    t2 = load_terrain(str(tmp_path / "SYN"))
    t2.import_png(str(png))
    t2.save(str(tmp_path / "SYN"))

    for (tx, ty), original in before.items():
        name = f"Tile_{tx}_{ty}_Source.heightmap"
        assert open(os.path.join(m.path, "Landscape", "Heightmaps", name), "rb").read() == original


def test_synthetic_3d_view(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    out = tmp_path / "view.png"
    result = render_view(m, str(out), width=320, height=180)
    assert result["width"] == 320
    assert out.exists()
    assert out.stat().st_size > 3000
    img = Image.open(out).convert("RGB")
    colors = img.getcolors(maxcolors=1 << 20)
    assert colors is not None and len(colors) > 20


def test_synthetic_roads(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    assert len(m.roads) == 0
    assert len(m.road_materials) == 3

    res = m.road_add([[512, 0, 512], [600, 0, 600], [700, 0, 560]], material=0)
    assert res["joints"] == 3
    m.save(backup=False)
    again = LevelMap.open(tmp_path / "SYN")
    assert len(again.roads) == 1
    assert again.roads[0].material == 0

    again.road_delete([0])
    again.save(backup=False)
    assert len(LevelMap.open(tmp_path / "SYN").roads) == 0


def test_design_brief_defaults():
    b = normalize_brief({"mode": "roleplay", "theme": "military", "size": "small", "density": "dense"})
    assert b["towns"] == 3
    assert b["towns"] > 0
    assert b["theme"] == "military"
    assert b["radius"] < 170.0
    assert b["houses_per_town"] > 16


def test_synthetic_design_build(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    brief = {"mode": "roleplay", "theme": "rural", "size": "small",
             "towns": 2, "players": 8, "density": "normal"}
    plan = design_plan(m, brief)
    assert plan["stats"]["towns"] == 2
    assert plan["stats"]["roads"] >= 5
    assert plan["stats"]["objects"] > 10
    assert design_plan(m, brief) == plan

    res = design_build(m, brief, clean=True)
    assert res["applied"]["roads"] >= 5
    m.save(backup=False)

    again = LevelMap.open(tmp_path / "SYN")
    assert len(again.roads) >= 5
    assert len(again.objects) > 10
    assert len(again.spawns) == 1
    assert again.validate()["ok"]


def test_synthetic_town_zoning(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    plan = plan_town(m, [1024, 1024], radius=160.0, seed=2, assets=None,
                     max_houses=18, zoning=True)
    zones = plan["stats"]["zones"]
    assert zones.get("commercial", 0) > 0
    assert zones.get("residential", 0) > 0
    guids = {obj["zone"]: obj["guid"] for obj in plan["objects"]
             if obj.get("zone") and obj.get("role") != "lamp"}
    assert len(guids) >= 2
    assert len(set(guids.values())) >= 2
    assert all("zone" in obj for obj in plan["objects"] if obj.get("role") != "lamp")


def test_synthetic_town_plan(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    plan = plan_town(m, [1024, 1024], radius=160.0, seed=1, assets=None)
    assert plan["stats"]["roads"] == 2
    assert plan["stats"]["buildings"] >= 10
    assert {o["rot"][1] for o in plan["objects"] if o["role"] != "lamp"} == {0.0, 90.0, 180.0, 270.0}
    assert plan_town(m, [1024, 1024], radius=160.0, seed=1, assets=None) == plan

    res = apply_town(m, plan)
    assert res["roads"] == 2
    assert res["objects"] == plan["stats"]["buildings"] + plan["stats"]["lamps"]
    m.save(backup=False)

    again = LevelMap.open(tmp_path / "SYN")
    assert len(again.roads) == 2
    assert len(again.objects) == res["objects"]
    assert len(again.trees) == res["trees"]
    assert again.validate()["ok"]


def test_synthetic_nav(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    assert len(m.nav_bounds) == 1
    assert m.nav_bounds[0].contains(m.spawns[0].pos[0], m.spawns[0].pos[2])

    res = m.nav_add([1000, 1000], [300, 300], max_zombies=32)
    assert res["bounds"] == 2
    m.save(backup=False)
    again = LevelMap.open(tmp_path / "SYN")
    assert len(again.nav_bounds) == 2
    assert again.nav_bounds[1].max_zombies == 32

    again.nav_delete([1])
    again.save(backup=False)
    assert len(LevelMap.open(tmp_path / "SYN").nav_bounds) == 1


def test_synthetic_holes(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    m.set_holes([[512, 512]], radius=20.0, hole=True)
    m.save(backup=False)

    again = LevelMap.open(tmp_path / "SYN")
    mask = again.terrain.holes[(0, 0)]
    assert not mask[128, 128]
    assert again.validate()["ok"]

    again.set_holes([[512, 512]], radius=20.0, hole=False)
    again.save(backup=False)
    assert LevelMap.open(tmp_path / "SYN").terrain.holes[(0, 0)][128, 128]


def test_synthetic_place_uses_prefab_bounds(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    h = m.terrain.sample(512, 512)
    bounds = {"assets": {"ab" * 16: {"min": [-1, -2, -1], "max": [1, 2, 1],
                                     "size": [2, 4, 2]}}}
    m.place("ab" * 16, [[512, 0, 512]], scale=[2, 2, 2], bounds=bounds)
    obj = m.objects[-1]
    assert obj.pos[1] == pytest.approx(h + 4.0)
    result = m.validate(bounds=bounds)
    assert result["stats"]["objects_with_bounds"] == 1
    assert result["stats"]["bounds_above_2m"] == 0
    assert result["stats"]["bounds_below_2m"] == 0


def test_synthetic_command_bus_undo_redo(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    history = CommandHistory(m)

    history.begin("add two")
    m.place("ab" * 16, [[512, 0, 512], [530, 0, 530]])
    result = history.commit()
    assert result["committed"]
    assert result["diff"]["objects"]["added"] == 2
    assert "obje +2" in result["summary"]
    assert len(m.objects) == 2

    undone = history.undo()
    assert undone["undone"]
    assert m.objects == []
    assert history.status()["undo_depth"] == 0
    assert history.status()["redo_depth"] == 1

    redone = history.redo()
    assert redone["redone"]
    assert len(m.objects) == 2


def test_synthetic_command_bus_rollback(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    history = CommandHistory(m)

    history.begin("will fail")
    m.place("ab" * 16, [[512, 0, 512]])
    m.set_spawns([[600, 600]])
    assert len(m.objects) == 1
    rolled = history.rollback()
    assert rolled["rolled_back"]
    assert m.objects == []
    assert len(m.spawns) == 1
    assert not history.active
    assert history.status()["undo_depth"] == 0


def test_synthetic_command_bus_noop_commit(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    history = CommandHistory(m)
    history.begin("nothing")
    result = history.commit()
    assert not result["committed"]
    assert history.status()["undo_depth"] == 0


def test_synthetic_command_bus_terrain_undo(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    before_h = float(m.terrain.sample(512, 512))
    history = CommandHistory(m)

    history.begin("sculpt")
    m.sculpt("raise", [[512, 512]], radius=48, strength=12)
    committed = history.commit()
    assert committed["diff"]["terrain"]["cells"] > 0
    assert float(m.terrain.sample(512, 512)) > before_h

    history.undo()
    assert float(m.terrain.sample(512, 512)) == pytest.approx(before_h, abs=1e-6)
    assert history.redo_depth == 1

    history.redo()
    assert float(m.terrain.sample(512, 512)) > before_h


def test_synthetic_road_graph_junction(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    m.road_add([[400, 700], [900, 700]])
    m.road_add([[650, 500], [650, 900]])
    graph = build_graph(m.roads)
    assert graph["stats"]["junctions"] == 1
    assert graph["stats"]["components"] == 1
    assert graph["stats"]["dead_ends"] == 4
    assert graph["stats"]["isolated_roads"] == 0
    junction = graph["junctions"][0]
    assert junction["roads"] == [0, 1]
    assert junction["x"] == pytest.approx(650, abs=2)
    assert junction["z"] == pytest.approx(700, abs=2)


def test_synthetic_road_graph_near_miss(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    m.road_add([[400, 700], [600, 700]])
    m.road_add([[620, 700], [800, 700]])
    graph = build_graph(m.roads)
    assert graph["stats"]["components"] == 2
    assert graph["stats"]["near_misses"] == 1
    assert graph["near_misses"][0]["gap_m"] == pytest.approx(20.0, abs=1)
    assert any(i["type"] == "near_miss" for i in graph["issues"])
    points = reach(m.roads, [[500, 700], [610, 760], [500, 900]])
    assert points[0]["connected"] and points[0]["gap_m"] == 0
    assert not points[1]["connected"]
    assert not points[2]["connected"]


def test_synthetic_design_connects_towns(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    brief = {"mode": "survival", "theme": "mixed", "towns": 2, "players": 8,
             "notes": "road graph"}
    plan = design_plan(m, brief)
    assert plan["stats"]["towns"] == 2
    assert plan["stats"]["connectors"] >= 1
    assert plan["connectors"]["stats"]["connectors"] >= 1
    assert all(len(c["points"]) >= 2 for c in plan["connectors"]["connectors"])

    design_build(m, brief, clean=True)
    graph = build_graph(m.roads)
    assert graph["stats"]["components"] == 1
    assert graph["stats"]["isolated_roads"] == 0


def test_prefab_folder_candidates():
    assert _folder_candidates("Fence_Wood_0") == ["fence_wood_0"]
    xmas = _folder_candidates("Ornament_0_XMAS")
    assert xmas[0] == "ornament_0_xmas"
    assert "ornament_0" in xmas
    variant = _folder_candidates("Snowman_Carrot_02")
    assert variant[0] == "snowman_carrot_02"
    assert "snowman_carrot_0" in variant


def test_road_without_asset_writes_zero_guid(tmp_path):
    road = PlacedRoad(0, False, [RoadJoint((0.0, 0.0, 0.0)),
                                 RoadJoint((10.0, 0.0, 0.0))])
    raw = write_paths(6, [road])
    version, roads = read_paths(raw)
    assert version == 6
    assert len(roads) == 1
    assert roads[0].road_asset_raw == b"\x00" * 16
    assert write_paths(6, roads) == raw


def test_synthetic_command_bus_persists(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    history = CommandHistory(m)
    history.begin("persist")
    m.place("ab" * 16, [[512, 0, 512]])
    history.commit()
    log = tmp_path / "SYN" / ".ume" / "history.jsonl"
    assert log.is_file()
    text = log.read_text(encoding="utf-8")
    assert "commit" in text and "obje +1" in text
    again = CommandHistory(m)
    assert again.status()["log"][-1]["action"] == "commit"
    history.undo()
    assert "undo" in log.read_text(encoding="utf-8")


def test_synthetic_place_along_road(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    m.road_add([[512, 700], [1100, 700]], material=0)
    res = m.place_along_road(0, "ab" * 16, spacing=20.0, offset=6.0,
                             side="both", seed=1)
    assert res["placed"] == 58
    assert {round(o.pos[2], 1) for o in m.objects} == {694.0, 706.0}
    assert all(o.rot[1] == 90.0 for o in m.objects)
    m.save(backup=False)
    assert len(LevelMap.open(tmp_path / "SYN").objects) == 58


def test_synthetic_navmesh_empty(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    assert m.navmesh_info()["flags"] == 0
    assert m.navmesh_at([[512, 512]])["points"][0]["covered"] is None


def test_synthetic_snapshot_restores_splat_and_height(tmp_path):
    build_map(str(tmp_path / "SYN"))
    m = LevelMap.open(tmp_path / "SYN")
    m.sculpt("raise", [[512, 512]], radius=40, strength=10)
    m.save(backup=False)
    h1 = m.terrain.sample(512, 512)

    snap = m.snapshot("before")
    m.sculpt("raise", [[512, 512]], radius=40, strength=20)
    mats = m.materials_at(512, 512)["materials"]
    m.paint_material(mats[0], [[512, 512]], radius=24)
    m.save(backup=False)

    m.restore(snap["id"])
    h2 = m.terrain.sample(512, 512)
    assert h2 == pytest.approx(h1, abs=0.05)
    tx, ty, sx, sy = splat_coord(512, 512)
    assert int(m.terrain.splat_tiles[(tx, ty)][sx, sy].argmax()) == 2
