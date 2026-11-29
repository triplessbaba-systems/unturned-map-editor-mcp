"""Her duzenleme turunu bir harita kopyasinda uygular ve hangi dosyanin degistigini gosterir.

Kullanim:
    python tools/proof_edits.py --map PEI
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unturned_mcp import paths  # noqa: E402
from unturned_mcp.assets import AssetIndex  # noqa: E402
from unturned_mcp.level import LevelMap  # noqa: E402
from unturned_mcp.pivot import default_cache, load_profile  # noqa: E402

TRACKED = [
    "Level/Objects.dat",
    "Terrain/Trees.dat",
    "Spawns/Players.dat",
    "Landscape/Heightmaps/Tile_-1_0_Source.heightmap",
    "Landscape/Heightmaps/Tile_-2_0_Source.heightmap",
    "Landscape/Splatmaps/Tile_-1_0_Source.splatmap",
    "Landscape/Splatmaps/Tile_-2_0_Source.splatmap",
]


def digest(path: str) -> dict:
    data = open(path, "rb").read()
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()[:16]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", default="PEI")
    ap.add_argument("--dest", default=os.path.join("out", "proof", "PEI_EDIT"))
    args = ap.parse_args()

    src = LevelMap.open(paths.resolve_map(args.map))
    if os.path.exists(args.dest):
        shutil.rmtree(args.dest)

    tracked = [f for f in TRACKED if os.path.exists(os.path.join(src.path, *f.split("/")))]
    before = {f: digest(os.path.join(src.path, *f.split("/"))) for f in tracked}

    assets = AssetIndex(cache_path=os.path.join(os.getcwd(), "out", "assetdb.json"))
    assets.build()
    fence = assets.search("Fence Wood", limit=1)[0]
    pine = assets.search("Pine", limit=1, category="Trees")[0]
    profile = load_profile(default_cache())

    m = src.fork(args.dest)
    anchor = (-576.0, 192.0)

    near = sorted(m.objects, key=lambda o: (o.pos[0] - anchor[0]) ** 2 + (o.pos[2] - anchor[1]) ** 2)
    moved_id = near[0].instance_id
    deleted_id = near[1].instance_id
    m.move([moved_id], [2.0, 0.0, 2.0])
    m.delete([deleted_id])
    placed = m.place(fence["guid"], [[anchor[0] + i * 4, 0, anchor[1] + 20] for i in range(3)],
                     profile=profile)
    trees = m.place_tree(pine["guid"], [[anchor[0] + i * 8, 0, anchor[1] - 20] for i in range(2)])
    m.set_spawns([[anchor[0], 0.0, anchor[1]]], yaw=90)

    before_h = m.terrain.sample(*anchor)
    m.sculpt("raise", [anchor], radius=24, strength=8)
    after_h = m.terrain.sample(*anchor)
    mats = m.materials_at(*anchor)["materials"]
    paint = m.paint_material(mats[0], [anchor], radius=16)

    saved = m.save(backup=False)
    after = {f: digest(os.path.join(m.path, *f.split("/"))) for f in tracked}

    again = LevelMap.open(args.dest)
    validation = again.validate(assets, profile)

    changed = [f for f in tracked if before[f]["sha256"] != after[f]["sha256"]]
    untouched = [f for f in tracked if f not in changed]

    print(json.dumps({
        "source": src.path,
        "dest": m.path,
        "operations": {
            "moved_object": moved_id,
            "deleted_object": deleted_id,
            "placed_objects": placed["count"],
            "placed_trees": trees["count"],
            "spawns": len(again.spawns),
            "height_before": round(before_h, 2),
            "height_after": round(after_h, 2),
            "painted_texels": paint["painted_texels"],
        },
        "files": {
            f: {"before": before[f], "after": after[f], "changed": f in changed}
            for f in tracked
        },
        "changed": changed,
        "untouched": untouched,
        "saved": saved["files"],
        "reopened": {
            "objects": len(again.objects),
            "trees": len(again.trees),
            "spawns": len(again.spawns),
            "validate_ok": validation["ok"],
            "stats": validation["stats"],
        },
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
