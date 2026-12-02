"""Workshop-ready map folder: copy, preview and dependency report."""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

NAME = re.compile(r"[A-Za-z0-9 _.-]{1,64}")


def _dependencies(level, assets=None) -> dict:
    objects = sorted({o.guid for o in level.objects})
    trees = sorted({t.guid for t in level.trees})
    missing = []
    if assets is not None:
        missing = sorted({g for g in objects + trees if assets.get(g) is None})
    return {
        "object_guids": len(objects),
        "tree_guids": len(trees),
        "missing_guids": missing,
    }


def package_map(level, name: str, dest: str | Path | None = None,
                assets=None, preview: bool = True, overwrite: bool = False) -> dict:
    if not NAME.fullmatch(name):
        raise ValueError("name 1-64 karakter; harf, rakam, bosluk, _ . -")
    target = Path(dest) if dest else Path.cwd() / "out" / "workshop" / name
    target = target.resolve()
    source = Path(level.path).resolve()
    if target == source or source in target.parents:
        raise ValueError("hedef harita klasorunun icinde olamaz")
    if target.exists():
        if not overwrite:
            raise FileExistsError(f"hedef zaten var: {target}")
        shutil.rmtree(target)

    def ignore(directory, names):
        return {n for n in names if n == ".ume"}

    shutil.copytree(source, target, ignore=ignore)
    deps = _dependencies(level, assets)
    result = {
        "name": name,
        "path": str(target),
        "counts": {"objects": len(level.objects), "trees": len(level.trees),
                   "spawns": len(level.spawns), "roads": len(level.roads)},
        "dependencies": deps,
        "preview": None,
        "ready": not deps["missing_guids"],
    }
    if preview:
        from .textured import render_textured
        preview_path = target / "Preview.png"
        rendered = render_textured(level, str(preview_path), "top", 512, 512, native=True)
        result["preview"] = str(preview_path)
        result["preview_seconds"] = rendered.get("seconds")
    meta = target / "package.json"
    meta.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    result["package_json"] = str(meta)
    return result
