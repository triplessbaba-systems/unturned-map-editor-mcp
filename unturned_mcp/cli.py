"""Komut satiri: demo, round-trip, arama, render."""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil

from . import paths
from .assets import AssetIndex
from .design import QUESTIONS
from .design import build as build_design
from .design import plan as plan_design
from .game import game_check, game_load_test
from .level import LevelMap, _write_objects
from .path import path_test
from .pivot import build_from_installed, default_cache, load_profile
from .prefabs import bounds_for, load_bounds
from .prefabs import build_bounds as build_prefab_bounds
from .render import render_map
from .synthetic import build_map
from .terrain_gen import generate as generate_terrain
from .thumbnails import make_thumbnail
from .town import apply_town, plan_town
from .view3d import render_view as render_3d
from .workshop import package_map


def _print(obj) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def cmd_game_check(args) -> None:
    _print(game_check())


def cmd_game_load(args) -> None:
    _print(game_load_test(args.map, args.timeout))


def cmd_path_test(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    _print(path_test(m, [args.x0, args.z0], [args.x1, args.z1]))


def _assets(install=None) -> AssetIndex:
    idx = AssetIndex(install=install, cache_path=os.path.join(os.getcwd(), "out", "assetdb.json"))
    idx.build()
    return idx


def _bounds() -> dict:
    return load_bounds(os.path.join(os.getcwd(), "out", "prefab_bounds.json"))


def cmd_summary(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    _print(m.summary(_assets() if args.assets else None))


def cmd_package(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    _print(package_map(m, args.name, args.dest or None, assets=_assets(),
                       preview=not args.no_preview, overwrite=args.overwrite))


def cmd_roundtrip(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    data = _write_objects(m.objects_version, m.available_instance_id, m.objects)
    original = open(os.path.join(m.path, "Level", "Objects.dat"), "rb").read()
    _print({
        "map": m.name,
        "objects": len(m.objects),
        "bytes_written": len(data),
        "bytes_original": len(original),
        "byte_identical": data == original,
    })


def cmd_search(args) -> None:
    _print({"results": _assets().search(args.query, limit=args.limit)})


def cmd_thumbnail(args) -> None:
    idx = _assets()
    info = idx.get(args.guid)
    path = make_thumbnail(args.guid, args.size, (info or {}).get("name"),
                          paths.find_unturned())
    _print({"guid": args.guid, "name": (info or {}).get("name"), "path": path})


def cmd_fork(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.source))
    f = m.fork(args.dest)
    _print({"source": m.path, "dest": f.path, "objects": len(f.objects)})


def cmd_place(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    x, z = args.near
    rot = [0.0, args.rot, 0.0]
    points = []
    for i in range(args.count):
        px = x + (i - args.count / 2) * args.spacing
        points.append([px, 0.0, z])
    res = m.place(args.guid, points, rot=rot, profile=load_profile(default_cache()), bounds=_bounds())
    _print({"placed": res, "objects_now": len(m.objects), "saved": False})


def cmd_render(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    _print(render_map(m, args.out))


def cmd_validate(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    _print(m.validate(_assets() if args.assets else None, load_profile(default_cache()), _bounds()))


def cmd_profile(args) -> None:
    prof = build_from_installed(exclude=args.exclude or None)
    _print({"count": prof["count"], "maps": prof["maps"], "cache": default_cache()})


def cmd_snap(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    prof = load_profile(default_cache())
    ids = args.ids if args.ids else None
    _print({"snapped": m.snap_to_ground(ids, prof, only_floating=not args.all), "saved": False})


def cmd_view(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    _print(render_3d(m, args.out, camera=args.camera, target=args.target,
                     width=args.width, height=args.height, assets=_assets()))


def cmd_verify(args) -> None:
    dest = args.dest
    if os.path.exists(dest):
        shutil.rmtree(dest)
    info = build_map(dest)
    m = LevelMap.open(dest)
    ax, az = m.spawns[0].pos[0], m.spawns[0].pos[2]

    m.place("ab" * 16, [[ax + i * 6.0, 0.0, az + 18.0] for i in range(6)])
    m.place_tree("cd" * 16, [[ax + i * 9.0, 0.0, az - 20.0] for i in range(8)])
    m.sculpt("raise", [[ax, az]], radius=60.0, strength=15.0)
    m.set_spawns([[ax, 0.0, az]], yaw=90.0)
    mats = m.materials_at(ax, az)["materials"]
    paint = m.paint_material(mats[0], [[ax, az]], radius=30.0)
    road = m.road_add([[ax - 50.0, az - 20.0], [ax, az], [ax + 60.0, az + 20.0]], material=0)
    saved = m.save(backup=False)

    again = LevelMap.open(dest)
    validation = again.validate()
    out_dir = os.path.dirname(dest) or "."
    top = render_map(again, os.path.join(out_dir, "top.png"))
    view = render_3d(again, os.path.join(out_dir, "view.png"),
                     width=args.width, height=args.height)

    _print({
        "ok": validation["ok"],
        "map": info["path"],
        "objects": len(again.objects),
        "trees": len(again.trees),
        "spawns": len(again.spawns),
        "roads": len(again.roads),
        "painted_texels": paint["painted_texels"],
        "road": road,
        "saved": saved["files"],
        "validate_stats": validation["stats"],
        "images": {"top": top["path"], "view": view["path"]},
    })


def cmd_doctor(args) -> None:
    from unturned_mcp.trees import write_trees

    rows = []
    for p in paths.list_maps():
        row = {"map": p.name}
        try:
            m = LevelMap.open(p)
            original = open(os.path.join(m.path, "Level", "Objects.dat"), "rb").read()
            row.update({
                "objects": len(m.objects),
                "objects_version": m.objects_version,
                "objects_roundtrip": _write_objects(m.objects_version, m.available_instance_id, m.objects) == original,
                "trees": len(m.trees),
                "trees_version": m.trees_version,
                "spawns": len(m.spawns),
                "terrain_tiles": len(m.terrain.tiles) if m.terrain else 0,
            })
            if m.trees and m.trees_version >= 6:
                source = open(os.path.join(m.path, "Terrain", "Trees.dat"), "rb").read()
                row["trees_roundtrip"] = write_trees(m.trees_version, m.trees) == source
                if m.trees_version < 8:
                    row["trees_note"] = "v8'e yukseltilir; yazim formati degisir"
            elif m.trees:
                row["trees_note"] = "v5: GUID yok, agac yazimi desteklenmiyor"
        except Exception as exc:
            row["error"] = f"{type(exc).__name__}: {exc}"
        rows.append(row)
    _print({"count": len(rows), "maps": rows})


def cmd_sculpt(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    x, z = args.at
    res = m.sculpt(args.mode, [[x, z]], radius=args.radius, strength=args.strength,
                   target=args.target)
    _print({"sculpt": res, "height_now": m.terrain.sample(x, z), "saved": False})


def cmd_tree(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    x, z = args.near
    points = [[x + (i - args.count / 2) * args.spacing, 0.0, z] for i in range(args.count)]
    _print({"trees": m.place_tree(args.guid, points, scale=[args.scale] * 3), "saved": False})


def cmd_spawn(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    x, z = args.at
    _print({"spawns": m.set_spawns([[x, 0.0, z]], yaw=args.yaw), "saved": False})


def cmd_roads(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    _print({
        "count": len(m.roads),
        "materials": [{"index": i, **mat.as_dict()} for i, mat in enumerate(m.road_materials)],
        "roads": [r.as_dict() for r in m.roads],
    })


def cmd_road_add(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    _print({"road": m.road_add(args.point, material=args.material, loop=args.loop), "saved": False})


def cmd_road_del(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    _print({"deleted": m.road_delete(args.index), "saved": False})


def cmd_along(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    res = m.place_along_road(
        args.road, args.guid, spacing=args.spacing, offset=args.offset, side=args.side,
        yaw_offset=args.yaw_offset, scale=args.scale, scale_jitter=args.scale_jitter,
        jitter=args.jitter, seed=args.seed, profile=load_profile(default_cache()),
        bounds=_bounds())
    saved = {"saved": False, "reason": "dry run"} if args.dry_run else m.save(backup=True)
    _print({"along": res, "save": saved})


def cmd_nav(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    _print({"count": len(m.nav_bounds), "bounds": [b.as_dict() for b in m.nav_bounds]})


def cmd_nav_add(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    res = m.nav_add(args.center, args.size, difficulty=args.difficulty,
                    max_zombies=args.max_zombies, spawn_zombies=not args.no_spawn,
                    hyper_agro=args.hyper_agro, max_boss_zombies=args.max_boss)
    _print({"nav": res, "saved": False})


def cmd_nav_del(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    _print({"deleted": m.nav_delete(args.index), "saved": False})


def cmd_navmesh(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    if args.at:
        _print(m.navmesh_at([args.at]))
    else:
        _print(m.navmesh_info())


def cmd_town_plan(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    x, z = args.at
    plan = plan_town(m, [x, z], radius=args.radius, seed=args.seed,
                     assets=_assets() if args.assets else None, max_houses=args.houses)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(plan, fh, indent=2)
        _print({"plan": args.out, "stats": plan["stats"]})
    else:
        _print(plan)


def cmd_town_apply(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    with open(args.plan, encoding="utf-8") as fh:
        plan = json.load(fh)
    applied = apply_town(m, plan, load_profile(default_cache()), _bounds())
    saved = {"saved": False, "reason": "dry run"} if args.dry_run else m.save(backup=True)
    _print({"applied": applied, "save": saved})


def cmd_save(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    _print(m.save(backup=not args.no_backup))


def cmd_questions(args) -> None:
    _print({"questions": QUESTIONS})


def cmd_bounds(args) -> None:
    cache = os.path.join(os.getcwd(), "out", "prefab_bounds.json")
    _print(build_prefab_bounds(paths.require_unturned(), cache, args.limit or None))


def cmd_bounds_info(args) -> None:
    b = load_bounds(os.path.join(os.getcwd(), "out", "prefab_bounds.json"))
    entry = bounds_for(b, args.guid)
    info = _assets().get(args.guid) if entry else None
    _print({"guid": args.guid, "bounds": entry, "asset": info})


def cmd_design(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    brief = {}
    if args.brief:
        with open(args.brief, encoding="utf-8") as fh:
            brief = json.load(fh)
    assets = _assets() if args.assets else None
    if args.apply:
        res = build_design(m, brief, assets, load_profile(default_cache()), clean=not args.keep,
                           bounds=_bounds())
        saved = m.save(backup=True)
        _print({"stats": res["plan"]["stats"], "applied": res["applied"], "save": saved})
        return
    p = plan_design(m, brief, assets)
    if args.plan:
        with open(args.plan, "w", encoding="utf-8") as fh:
            json.dump(p, fh, indent=2)
        _print({"plan": args.plan, "stats": p["stats"], "towns": p["towns"]})
    else:
        _print(p)


def cmd_create(args) -> None:
    dest = args.dest
    if os.path.exists(dest):
        if not args.force:
            raise SystemExit(f"hedef var, --force ile sil: {dest}")
        shutil.rmtree(dest)
    sp = [args.spawn[0], 0.0, args.spawn[1]] if args.spawn else None
    m = LevelMap.create(str(paths.resolve_map(args.template)), dest, spawn=sp, yaw=args.yaw)
    _print({"dest": m.path, "objects": len(m.objects), "trees": len(m.trees),
            "spawns": len(m.spawns)})


def cmd_terrain_export(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    _print(m.terrain.export_png(args.out))


def cmd_terrain_import(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    _print(m.terrain.import_png(args.png))


def cmd_terrain_generate(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    res = generate_terrain(m, args.mode, args.seed, args.amplitude, not args.no_biome)
    saved = m.save(backup=not args.no_backup)
    _print({"generate": res, "saved": saved})


def cmd_materials(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    x, z = args.at
    _print(m.materials_at(x, z))


def cmd_paint(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    x, z = args.at
    res = m.paint_material(args.guid, [[x, z]], radius=args.radius, strength=args.strength)
    _print({"paint": res, "saved": False})


def cmd_hole(args) -> None:
    m = LevelMap.open(paths.resolve_map(args.map))
    x, z = args.at
    _print({"holes": m.set_holes([[x, z]], radius=args.radius, hole=not args.fill), "saved": False})


def cmd_newmap(args) -> None:
    dest = args.dest
    if os.path.exists(dest):
        if not args.force:
            raise SystemExit(f"hedef var, --force ile sil: {dest}")
        shutil.rmtree(dest)

    src = LevelMap.open(paths.resolve_map(args.template))
    anchor = _dense_anchor(src)
    m = LevelMap.create(str(src.path), dest, spawn=None)
    ax, az = anchor

    hill = m.sculpt("raise", [[ax, az]], radius=args.radius, strength=args.strength)
    m.set_spawns([[ax, 0.0, az]], yaw=args.yaw)

    pine = _assets().search("Pine", limit=1, category="Trees")
    tree_guid = pine[0]["guid"] if pine else _assets().search("Birch", limit=1, category="Trees")[0]["guid"]
    tree_points = []
    for i in range(args.trees):
        ang = i * 2.399963  # altin aci
        r = 30 + (i % 9) * 14
        x, z = ax + r * math.cos(ang), az + r * math.sin(ang)
        h = m.terrain.sample(x, z)
        if h is None or (m.terrain.sea_level is not None and h <= m.terrain.sea_level + 1):
            continue
        tree_points.append([x, 0.0, z])

    fence = _assets().search("Fence Wood", limit=1)[0]

    t = m.place_tree(tree_guid, tree_points)
    road = m.road_add([[ax - 60.0, az - 20.0], [ax - 10.0, az + 4.0],
                       [ax + 50.0, az + 10.0], [ax + 110.0, az + 20.0]], material=0)
    f = m.place_along_road(0, fence["guid"], spacing=12.0, offset=4.5, side="both",
                           profile=load_profile(default_cache()), bounds=_bounds())
    saved = m.save(backup=False)
    reopened = LevelMap.open(dest)
    validation = reopened.validate(_assets(), load_profile(default_cache()))
    shot = render_map(reopened, args.out or os.path.join(os.getcwd(), "out", "demo", "newmap.png"),
                      highlight=set(f["ids"]))

    _print({
        "dest": dest,
        "anchor": [round(ax, 1), round(az, 1)],
        "hill": hill,
        "trees": t["count"],
        "fences": f["placed"],
        "road": road,
        "roads": len(reopened.roads),
        "spawns": len(reopened.spawns),
        "spawn_height": round(reopened.spawns[0].pos[1], 2) if reopened.spawns else None,
        "saved": saved,
        "validate_ok": validation["ok"],
        "validate_stats": validation["stats"],
        "image": shot["path"],
    })


def _dense_anchor(m: LevelMap) -> tuple[float, float]:
    """Obje yogunlugunun en yuksek oldugu 128 m'lik bolgenin merkezi."""
    counts: dict[tuple[int, int], list[float]] = {}
    for o in m.objects:
        counts.setdefault(o.region, []).append(o.pos[0])
    best = max(counts.items(), key=lambda kv: len(kv[1]))
    (rx, ry), xs = best
    x = (rx + 0.5) * 128.0 - 4096.0
    z = (ry + 0.5) * 128.0 - 4096.0
    return x, z


def _find_land_row(m: LevelMap, anchor: tuple[float, float], half: int, spacing: float) -> tuple[float, float]:
    ax, az = anchor
    t = m.terrain
    if t is None:
        return ax, az
    best = (ax, az)
    best_score = -1
    for dz in range(0, 900, 40):
        for sign in (1, -1):
            z = az + sign * dz
            points = [ax + (i - half) * spacing for i in range(half * 2 + 1)]
            hs = [t.sample(x, z) for x in points]
            if any(h is None for h in hs):
                continue
            ok = sum(1 for h in hs if t.sea_level is None or h > t.sea_level + 1.0)
            if ok > best_score:
                best_score = ok
                best = (ax, z)
            if ok == len(hs):
                return ax, z
    return best


def cmd_demo(args) -> None:
    src = LevelMap.open(paths.resolve_map(args.map))
    before_png = os.path.join(os.getcwd(), "out", "demo", "before.png")
    after_png = os.path.join(os.getcwd(), "out", "demo", "after.png")

    if os.path.exists(args.dest):
        if not args.force:
            raise SystemExit(f"hedef var, --force ile sil: {args.dest}")
        shutil.rmtree(args.dest)

    idx = _assets()
    fences = idx.search("fence", limit=5)
    if not fences:
        fences = idx.search("wall", limit=5)
    if not fences:
        raise SystemExit("asset bulunamadi")

    m = src.fork(args.dest)
    before_count = len(m.objects)
    anchor = _dense_anchor(m)
    spacing = 4.0
    count = 24
    x, z = _find_land_row(m, anchor, count // 2, spacing)

    points = [[x + (i - count // 2) * spacing, 0.0, z] for i in range(count)]
    placed = m.place(fences[0]["guid"], points, rot=[0.0, 0.0, 0.0],
                     profile=load_profile(default_cache()), bounds=_bounds())
    placed_ids = set(placed["added"])

    near = sorted(
        (o for o in m.objects if o.instance_id not in placed_ids),
        key=lambda o: (o.pos[0] - x) ** 2 + (o.pos[2] - z) ** 2,
    )
    move_ids = [o.instance_id for o in near[:3]]
    moved = m.move(move_ids, [2.0, 0.0, 2.0])
    delete_ids = [o.instance_id for o in near[3:5]]
    deleted = m.delete(delete_ids)

    snap = m.snapshot("before_save")
    saved = m.save(backup=False)
    reopened = LevelMap.open(args.dest)
    validation = reopened.validate(_assets(), load_profile(default_cache()))

    before = render_map(src, before_png)
    after = render_map(reopened, after_png, highlight=placed_ids)

    _print({
        "source": src.path,
        "dest": m.path,
        "asset": fences[0],
        "anchor": [round(x, 1), round(z, 1)],
        "counts": {
            "before": before_count,
            "placed": placed["count"],
            "deleted": deleted["removed"],
            "after_expected": before_count + placed["count"] - deleted["removed"],
            "after_reopened": len(reopened.objects),
        },
        "moved": moved,
        "deleted_ids": delete_ids,
        "snapshot": snap,
        "save": saved,
        "validate_ok": validation["ok"],
        "validate_stats": validation["stats"],
        "images": {"before": before["path"], "after": after["path"]},
    })


def _cmd(sub, name: str, func, *positional, **options):
    sp = sub.add_parser(name)
    for arg in positional:
        sp.add_argument(arg)
    for arg, opts in options.items():
        sp.add_argument("--" + arg.replace("_", "-"), **opts)
    sp.set_defaults(func=func)
    return sp


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="unturned-map-editor", description="Unturned level tools")
    sub = p.add_subparsers(dest="cmd", required=True)

    _cmd(sub, "game-check", cmd_game_check)
    _cmd(sub, "game-load", cmd_game_load, "map", timeout={"type": float, "default": 120.0})
    sp = sub.add_parser("path-test")
    sp.add_argument("map")
    for name in ("x0", "z0", "x1", "z1"):
        sp.add_argument(name, type=float)
    sp.set_defaults(func=cmd_path_test)

    _cmd(sub, "summary", cmd_summary, "map", assets={"action": "store_true"})
    _cmd(sub, "package", cmd_package, "map", "name",
         dest={"default": ""}, no_preview={"action": "store_true"},
         overwrite={"action": "store_true"})
    _cmd(sub, "roundtrip", cmd_roundtrip, "map")
    _cmd(sub, "search", cmd_search, "query", limit={"type": int, "default": 10})
    _cmd(sub, "thumbnail", cmd_thumbnail, "guid", size={"type": int, "default": 128})
    _cmd(sub, "fork", cmd_fork, "source", "dest")
    _cmd(
        sub, "place", cmd_place, "map",
        guid={"required": True},
        near={"nargs": 2, "type": float, "required": True},
        count={"type": int, "default": 10},
        spacing={"type": float, "default": 6.0},
        rot={"type": float, "default": 0.0},
    )
    _cmd(sub, "render", cmd_render, "map", "out")
    _cmd(sub, "validate", cmd_validate, "map", assets={"action": "store_true"})
    _cmd(
        sub, "demo", cmd_demo,
        map={"default": "PEI"},
        dest={"default": os.path.join("out", "demo", "PEI_AI")},
        force={"action": "store_true"},
    )

    _cmd(
        sub, "sculpt", cmd_sculpt, "map",
        mode={"required": True},
        at={"nargs": 2, "type": float, "required": True},
        radius={"type": float, "default": 32.0},
        strength={"type": float, "default": 5.0},
        target={"type": float, "default": None},
    )
    _cmd(
        sub, "tree", cmd_tree, "map",
        guid={"required": True},
        near={"nargs": 2, "type": float, "required": True},
        count={"type": int, "default": 30},
        spacing={"type": float, "default": 8.0},
        scale={"type": float, "default": 1.0},
    )
    _cmd(
        sub, "spawn", cmd_spawn, "map",
        at={"nargs": 2, "type": float, "required": True},
        yaw={"type": float, "default": 0.0},
    )
    _cmd(sub, "roads", cmd_roads, "map")
    _cmd(
        sub, "road-add", cmd_road_add, "map",
        point={"action": "append", "nargs": 2, "type": float, "required": True},
        material={"type": int, "default": 0},
        loop={"action": "store_true"},
    )
    _cmd(sub, "road-del", cmd_road_del, "map", index={"nargs": "+", "type": int, "required": True})
    _cmd(
        sub, "along", cmd_along, "map",
        road={"type": int, "required": True},
        guid={"required": True},
        spacing={"type": float, "default": 20.0},
        offset={"type": float, "default": 6.0},
        side={"default": "both"},
        yaw_offset={"type": float, "default": 0.0},
        scale={"nargs": 3, "type": float, "default": [1.0, 1.0, 1.0]},
        scale_jitter={"type": float, "default": 0.0},
        jitter={"type": float, "default": 0.0},
        seed={"type": int, "default": 0},
        dry_run={"action": "store_true"},
    )
    _cmd(sub, "nav", cmd_nav, "map")
    _cmd(
        sub, "nav-add", cmd_nav_add, "map",
        center={"nargs": 2, "type": float, "required": True},
        size={"nargs": 2, "type": float, "required": True},
        difficulty={"default": ""},
        max_zombies={"type": int, "default": 64},
        no_spawn={"action": "store_true"},
        hyper_agro={"action": "store_true"},
        max_boss={"type": int, "default": -1},
    )
    _cmd(sub, "nav-del", cmd_nav_del, "map", index={"nargs": "+", "type": int, "required": True})
    _cmd(sub, "navmesh", cmd_navmesh, "map", at={"nargs": 2, "type": float, "default": None})
    _cmd(
        sub, "town-plan", cmd_town_plan, "map",
        at={"nargs": 2, "type": float, "required": True},
        radius={"type": float, "default": 160.0},
        seed={"type": int, "default": 1},
        houses={"type": int, "default": 18},
        out={"default": ""},
        assets={"action": "store_true"},
    )
    _cmd(sub, "town-apply", cmd_town_apply, "map", "plan", dry_run={"action": "store_true"})
    _cmd(sub, "save", cmd_save, "map", no_backup={"action": "store_true"})
    _cmd(sub, "questions", cmd_questions)
    _cmd(sub, "bounds", cmd_bounds, limit={"type": int, "default": 0})
    _cmd(sub, "bounds-info", cmd_bounds_info, guid={"required": True})
    _cmd(
        sub, "design", cmd_design, "map",
        brief={"default": ""},
        plan={"default": ""},
        apply={"action": "store_true"},
        keep={"action": "store_true"},
        assets={"action": "store_true"},
    )
    _cmd(
        sub, "create", cmd_create,
        template={"default": "PEI"},
        dest={"required": True},
        spawn={"nargs": 2, "type": float, "default": None},
        yaw={"type": float, "default": 0.0},
        force={"action": "store_true"},
    )
    _cmd(sub, "terrain-export", cmd_terrain_export, "map", "out")
    _cmd(sub, "terrain-import", cmd_terrain_import, "map", "png")
    _cmd(sub, "terrain-generate", cmd_terrain_generate, "map",
         mode={"choices": ["island", "hills", "mountains", "flat"], "default": "island"},
         seed={"type": int, "default": 1},
         amplitude={"type": float, "default": 80.0},
         no_biome={"action": "store_true"},
         no_backup={"action": "store_true"})
    _cmd(sub, "materials", cmd_materials, "map", at={"nargs": 2, "type": float, "required": True})
    _cmd(
        sub, "paint", cmd_paint, "map",
        guid={"required": True},
        at={"nargs": 2, "type": float, "required": True},
        radius={"type": float, "default": 32.0},
        strength={"type": float, "default": 1.0},
    )
    _cmd(
        sub, "hole", cmd_hole, "map",
        at={"nargs": 2, "type": float, "required": True},
        radius={"type": float, "default": 16.0},
        fill={"action": "store_true"},
    )
    _cmd(
        sub, "newmap", cmd_newmap,
        template={"default": "PEI"},
        dest={"default": os.path.join("out", "demo", "NEW_MAP")},
        radius={"type": float, "default": 90.0},
        strength={"type": float, "default": 20.0},
        trees={"type": int, "default": 70},
        yaw={"type": float, "default": 90.0},
        out={"default": ""},
        force={"action": "store_true"},
    )
    _cmd(sub, "profile", cmd_profile, exclude={"default": ""})
    _cmd(
        sub, "snap", cmd_snap, "map",
        ids={"nargs": "*", "type": int, "default": None},
        all={"action": "store_true"},
    )
    _cmd(
        sub, "view", cmd_view, "map", "out",
        camera={"nargs": 3, "type": float, "default": None},
        target={"nargs": 3, "type": float, "default": None},
        width={"type": int, "default": 640},
        height={"type": int, "default": 360},
    )
    _cmd(
        sub, "verify", cmd_verify,
        dest={"default": os.path.join("out", "verify", "SYN")},
        width={"type": int, "default": 640},
        height={"type": int, "default": 360},
    )
    _cmd(sub, "doctor", cmd_doctor)
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    args.func(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
