"""Cekirdek testler: format, round-trip, duzenleme, dogrulama."""
from __future__ import annotations

import os
import shutil

import pytest

from unturned_mcp import paths
from unturned_mcp.assets import AssetIndex
from unturned_mcp.level import LevelMap, _write_objects, guid_from_raw, guid_to_raw, region_of
from unturned_mcp.nav import flags_for, write_bounds, write_flags
from unturned_mcp.roads import write_materials, write_paths
from unturned_mcp.spawns import write_player_spawns
from unturned_mcp.terrain import load_terrain, read_holes, write_holes
from unturned_mcp.trees import write_trees

INSTALL = paths.find_unturned()
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(INSTALL is None, reason="Unturned kurulu degil"),
]

MAPS = ["PEI", "Washington", "Russia"]


@pytest.fixture(scope="session")
def assets() -> AssetIndex:
    idx = AssetIndex(cache_path=os.path.join(os.getcwd(), "out", "assetdb.json"))
    idx.build()
    return idx


@pytest.fixture(scope="session")
def profile() -> dict:
    from unturned_mcp.pivot import build_from_installed
    return build_from_installed(exclude=str(paths.resolve_map("PEI")))


@pytest.mark.parametrize("name", MAPS)
def test_roundtrip_is_byte_identical(name):
    m = LevelMap.open(paths.resolve_map(name))
    data = _write_objects(m.objects_version, m.available_instance_id, m.objects)
    original = open(os.path.join(m.path, "Level", "Objects.dat"), "rb").read()
    assert data == original
    assert len(data) == len(original)


@pytest.mark.parametrize("name", ["Alpha Valley", "Monolith", "Destruction"])
def test_legacy_objects_roundtrip(name):
    m = LevelMap.open(paths.resolve_map(name))
    assert m.objects_version in (9, 11)
    data = _write_objects(m.objects_version, m.available_instance_id, m.objects)
    original = open(os.path.join(m.path, "Level", "Objects.dat"), "rb").read()
    assert data == original


def test_region_formula():
    # PEI'nin ilk objesi: -1324.297, 249.243 -> bolge (21, 33)
    assert region_of(-1324.297, 249.243) == (21, 33)
    assert region_of(-4096.0, -4096.0) == (0, 0)
    assert region_of(4095.9, 4095.9) == (63, 63)


def test_guid_endianness():
    g = "9556a896aebc456480bd220da7efada0"
    raw = guid_to_raw(g)
    assert len(raw) == 16
    assert guid_from_raw(raw) == g
    assert raw[:4] == bytes.fromhex("96a85695")


def test_all_objects_resolve(assets):
    m = LevelMap.open(paths.resolve_map("PEI"))
    missing = [o for o in m.objects if assets.get(o.guid) is None]
    assert missing == []


def test_place_move_delete(tmp_path, assets):
    src = LevelMap.open(paths.resolve_map("PEI"))
    m = src.fork(tmp_path / "PEI_AI")
    before = len(m.objects)

    fence = assets.search("Fence Wood", limit=1)[0]
    anchor = m.objects[0].pos
    points = [[anchor[0] + i * 4.0, 0.0, anchor[2]] for i in range(10)]
    placed = m.place(fence["guid"], points)
    assert placed["count"] == 10
    in_rect = {p["id"] for p in m.query(rect=[anchor[0] - 10, anchor[2] - 10,
                                             anchor[0] + 60, anchor[2] + 10])}
    assert set(placed["added"]).issubset(in_rect)

    moved = m.move(placed["added"][:3], [1.0, 0.0, 1.0])
    assert len(moved["moved"]) == 3

    deleted = m.delete(placed["added"][-2:])
    assert deleted["removed"] == 2

    m.save(backup=False)
    again = LevelMap.open(m.path)
    assert len(again.objects) == before + 10 - 2
    result = again.validate(assets)
    assert result["ok"], result["errors"]
    assert result["stats"]["missing_asset_guids"] == 0


def test_validate_catches_region_mismatch():
    m = LevelMap.open(paths.resolve_map("PEI"))
    m.objects[0].region = (0, 0)
    result = m.validate()
    assert not result["ok"]
    assert result["stats"]["region_mismatch"] >= 1


def test_trees_roundtrip():
    m = LevelMap.open(paths.resolve_map("PEI"))
    original = open(os.path.join(m.path, "Terrain", "Trees.dat"), "rb").read()
    assert write_trees(m.trees_version, m.trees) == original
    assert len(m.trees) == 1694


def test_spawns_roundtrip():
    m = LevelMap.open(paths.resolve_map("PEI"))
    original = open(os.path.join(m.path, "Spawns", "Players.dat"), "rb").read()
    assert write_player_spawns(m.spawns_version, m.spawns) == original
    assert len(m.spawns) == 22


def test_roads_roundtrip():
    m = LevelMap.open(paths.resolve_map("PEI"))
    paths_raw = open(os.path.join(m.path, "Environment", "Paths.dat"), "rb").read()
    roads_raw = open(os.path.join(m.path, "Environment", "Roads.dat"), "rb").read()
    assert write_paths(m.paths_version, m.roads) == paths_raw
    assert write_materials(m.roads_version, m.road_materials) == roads_raw
    assert len(m.roads) == 23
    assert len(m.road_materials) == 10


def test_nav_roundtrip():
    m = LevelMap.open(paths.resolve_map("PEI"))
    env = os.path.join(m.path, "Environment")
    bounds_raw = open(os.path.join(env, "Bounds.dat"), "rb").read()
    flags_raw = open(os.path.join(env, "Flags_Data.dat"), "rb").read()
    assert write_bounds(m.bounds_version, m.nav_bounds) == bounds_raw
    assert write_flags(m.flags_version, flags_for(m.nav_bounds, m.nav_extras)) == flags_raw
    assert len(m.nav_bounds) == 19
    assert len(m.nav_extras) == 1


def test_holes_roundtrip():
    m = LevelMap.open(paths.resolve_map("PEI"))
    assert m.terrain.holes
    for (tx, ty), _mask in m.terrain.holes.items():
        path = os.path.join(m.path, "Landscape", "Holes", f"Tile_{tx}_{ty}.bin")
        _, parsed = read_holes(open(path, "rb").read())
        assert write_holes(parsed) == open(path, "rb").read()


def test_navmesh_parse_and_coverage():
    m = LevelMap.open(paths.resolve_map("PEI"))
    assert len(m.nav_flags) == 19
    assert sum(f.triangle_count for f in m.nav_flags) == 42642

    info = m.navmesh_info()
    assert info["covered_cells"] > 30000
    points = m.navmesh_at([[-576, 192], [0, 0]])["points"]
    assert points[0]["covered"] is True
    assert points[1]["covered"] is False


def test_create_blank_map(tmp_path):
    dest = tmp_path / "NEW_MAP"
    m = LevelMap.create(str(paths.resolve_map("PEI")), str(dest), spawn=[-576.0, 0.0, 192.0], yaw=90.0)
    assert len(m.objects) == 0
    assert len(m.trees) == 0
    assert len(m.spawns) == 1
    again = LevelMap.open(dest)
    assert len(again.objects) == 0
    assert len(again.spawns) == 1
    assert again.spawns[0].yaw_degrees == 90.0
    assert again.spawns[0].pos[1] > 0  # zemine oturdu


def test_sculpt_persists(tmp_path):
    dest = tmp_path / "SCULPT"
    m = LevelMap.create(str(paths.resolve_map("PEI")), str(dest))
    before = m.terrain.sample(-576.0, 192.0)
    res = m.sculpt("raise", [[-576.0, 192.0]], radius=40.0, strength=12.0)
    assert res["touched"] > 0
    after = m.terrain.sample(-576.0, 192.0)
    assert after > before + 8
    m.save(backup=False)
    again = LevelMap.open(dest)
    assert again.terrain.sample(-576.0, 192.0) == pytest.approx(after, abs=0.1)


def test_terrain_png_roundtrip(tmp_path):
    src = paths.resolve_map("PEI")
    m = LevelMap.open(src)
    d = tmp_path / "TERRAIN"
    (d / "Landscape" / "Heightmaps").mkdir(parents=True)
    for tx, ty in m.terrain.tiles:
        name = f"Tile_{tx}_{ty}_Source.heightmap"
        shutil.copy2(src / "Landscape" / "Heightmaps" / name, d / "Landscape" / "Heightmaps" / name)

    t = load_terrain(str(d))
    png = tmp_path / "height.png"
    t.export_png(str(png))
    t2 = load_terrain(str(d))
    t2.import_png(str(png))
    t2.save(str(d))
    same = 0
    for tx, ty in m.terrain.tiles:
        name = f"Tile_{tx}_{ty}_Source.heightmap"
        same += (open(src / "Landscape" / "Heightmaps" / name, "rb").read()
                 == open(d / "Landscape" / "Heightmaps" / name, "rb").read())
    assert same == len(m.terrain.tiles)


def test_pivot_profile_flags_misplaced(profile):
    m = LevelMap.open(paths.resolve_map("PEI"))
    cand = None
    for o in m.objects:
        e = profile["assets"].get(o.guid)
        if e and e["n"] >= 50 and (e["p95"] - e["p5"]) < 2.0:
            cand = o
            break
    assert cand is not None
    cand.pos = (cand.pos[0], cand.pos[1] + 30.0, cand.pos[2])

    result = m.validate(None, profile)
    flagged = [x for w in result["warnings"] if w["type"] == "misplaced_vs_pivot_profile"
               for x in w["top"] if x["id"] == cand.instance_id]
    assert flagged

    m.snap_to_ground([cand.instance_id], profile, only_floating=False)
    after = next(o for o in m.objects if o.instance_id == cand.instance_id)
    h = m.terrain.sample(after.pos[0], after.pos[2])
    expected = h + profile["assets"][cand.guid]["median"]
    assert after.pos[1] == pytest.approx(expected, abs=0.05)


def test_place_uses_pivot_profile(profile):
    m = LevelMap.open(paths.resolve_map("PEI"))
    guid = None
    for g, e in profile["assets"].items():
        if e["n"] >= 50 and abs(e["median"]) > 0.5 and (e["p95"] - e["p5"]) < 3.0:
            guid = g
            break
    assert guid is not None
    m.place(guid, [[-576.0, 0.0, 192.0]], profile=profile)
    obj = m.objects[-1]
    h = m.terrain.sample(obj.pos[0], obj.pos[2])
    assert obj.pos[1] - h == pytest.approx(profile["assets"][guid]["median"], abs=0.05)


def test_snapshot_restores_terrain(tmp_path):
    dest = tmp_path / "SNAP"
    m = LevelMap.create(str(paths.resolve_map("PEI")), str(dest))
    m.sculpt("raise", [[-576.0, 192.0]], radius=40.0, strength=10.0)
    m.save(backup=False)
    h1 = LevelMap.open(dest).terrain.sample(-576.0, 192.0)

    snap = m.snapshot("before_more")
    m.sculpt("raise", [[-576.0, 192.0]], radius=40.0, strength=20.0)
    m.save(backup=False)
    h2 = LevelMap.open(dest).terrain.sample(-576.0, 192.0)
    assert h2 > h1 + 10

    m.restore(snap["id"])
    h3 = LevelMap.open(dest).terrain.sample(-576.0, 192.0)
    assert h3 == pytest.approx(h1, abs=0.05)


def test_prefab_bounds_build(tmp_path):
    from unturned_mcp.prefabs import build_bounds, load_bounds

    cache = tmp_path / "bounds.json"
    res = build_bounds(paths.require_unturned(), str(cache), limit=5)
    assert res["count"] == 5
    data = load_bounds(str(cache))
    assert data["count"] == 5
    assert all(a["size"][1] > 0 for a in data["assets"].values())
