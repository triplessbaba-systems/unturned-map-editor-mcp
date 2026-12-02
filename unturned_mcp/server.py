"""Unturned Map Editor MCP sunucusu.

Calistirma:
    python -m unturned_mcp.server

Araçlar harita dosyalarini semantik seviyede yonetir; model ham bayt gormez.
"""
from __future__ import annotations

import functools
import os
from pathlib import Path

from mcp.server.mcpserver import Image, MCPServer

from . import __version__, paths
from .assets import AssetIndex
from .commands import CommandHistory
from .design import QUESTIONS
from .design import build as build_design
from .design import plan as plan_design
from .foliage import clear as clear_foliage
from .foliage import info as foliage_stats
from .foliage import scatter as scatter_foliage
from .game import game_check as check_game_install
from .game import game_load_test as run_game_load_test
from .level import LevelMap
from .path import path_test
from .pivot import build_from_installed, default_cache, load_profile
from .prefabs import bounds_for, load_bounds
from .prefabs import build_bounds as build_prefab_bounds
from .render import render_map
from .roadgraph import build_graph as build_road_graph
from .roadgraph import plan_connectors
from .roadgraph import reach as road_reach
from .terrain_gen import generate as generate_terrain
from .textured import compare_views as compare_textured_views
from .textured import render_textured as render_textured_image
from .thumbnails import make_thumbnail
from .town import apply_town as apply_town_plan
from .town import plan_town as make_town_plan
from .view3d import render_view as render_3d
from .workshop import package_map as package_map_folder

server = MCPServer(
    "unturned-map-editor",
    version=__version__,
    instructions=(
        "Unturned harita dosyalarini okur ve yazar. Sifirdan harita istenirse once "
        "map_questions cagir ve kullaniciya sorulari sor; cevaplari brief yap, "
        "map_design ile plani goster, onay al, sonra map_build ile uygula. "
        "Obje koymadan once object_search ile GUID bul. Degisiklikten sonra validate ve "
        "render_preview/look_at_map calistir, en son save_map. Harita acikken dosyalar kilitli olabilir."
    ),
)

_state: dict = {"map": None, "assets": None, "profile": None, "bounds": None,
                "history": None}


def _map() -> LevelMap:
    m = _state["map"]
    if m is None:
        raise RuntimeError("Once open_map(path) veya fork_map(source, dest) cagir.")
    return m


def _assets() -> AssetIndex:
    idx = _state["assets"]
    if idx is None:
        idx = AssetIndex(cache_path=os.path.join(os.getcwd(), "out", "assetdb.json"))
        idx.build()
        _state["assets"] = idx
    return idx


def _profile() -> dict:
    prof = _state["profile"]
    if prof is None:
        prof = load_profile(default_cache())
        if not prof.get("assets"):
            prof = build_from_installed()
        _state["profile"] = prof
    return prof


def _bounds() -> dict:
    b = _state["bounds"]
    if b is None:
        b = load_bounds(os.path.join(os.getcwd(), "out", "prefab_bounds.json"))
        _state["bounds"] = b
    return b


def _history() -> CommandHistory:
    h = _state.get("history")
    m = _map()
    if h is None or h.level is not m:
        h = CommandHistory(m)
        _state["history"] = h
    return h


def _reset_history() -> None:
    _state["history"] = None


def _txn(label: str):
    """Mutasyonu otomatik transaction'a sarar; disaridan begin/commit varsa dokunmaz."""
    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            history = _history()
            implicit = not history.active
            if implicit:
                history.begin(label)
            try:
                result = fn(*args, **kwargs)
            except BaseException:
                if implicit and history.active:
                    history.rollback()
                raise
            if implicit:
                committed = history.commit()
                if isinstance(result, dict) and committed.get("committed"):
                    result.setdefault("txn", {
                        "id": committed["id"],
                        "label": committed["label"],
                        "summary": committed["summary"],
                    })
            return result
        return wrapper
    return decorator


def _resolve(name_or_path: str) -> str:
    p = Path(name_or_path)
    if p.is_dir():
        return str(p.resolve())
    for base in [paths.maps_dir(), paths.bundles_dir() / "Workshop" / "Maps"]:
        cand = base / name_or_path
        if cand.is_dir():
            return str(cand.resolve())
    raise FileNotFoundError(f"Harita bulunamadi: {name_or_path}")


@server.tool()
def list_maps() -> dict:
    """Kurulu haritalari listeler (Unturned/Maps altindakiler)."""
    return {
        "install": str(paths.find_unturned() or ""),
        "maps": [{"name": p.name, "path": str(p)} for p in paths.list_maps()],
    }


@server.tool()
def open_map(path: str) -> dict:
    """Bir haritayi acar. path: harita adi ("PEI") veya tam klasor yolu."""
    m = LevelMap.open(_resolve(path))
    _state["map"] = m
    _reset_history()
    return m.summary(_assets())


@server.tool()
def fork_map(source: str, dest: str) -> dict:
    """Haritayi kopyalar ve kopyayi calisma haritasi yapar. Orijinal degismez."""
    src = LevelMap.open(_resolve(source))
    m = src.fork(dest)
    _state["map"] = m
    _reset_history()
    return {"source": src.path, "dest": m.path, "objects": len(m.objects),
            "trees": len(m.trees), "spawns": len(m.spawns), "size": m.size_name}


@server.tool()
def map_create(template: str, dest: str, spawn: list[float] | None = None,
               yaw: float = 0.0, clear_objects: bool = True, clear_trees: bool = True) -> dict:
    """Sablondan yeni harita uretir: objeler/agaclar temizlenir, istege bagli spawn konur."""
    sp = None
    if spawn:
        sp = [spawn[0], 0.0, spawn[1]] if len(spawn) == 2 else [spawn[0], spawn[1], spawn[2]]
    m = LevelMap.create(_resolve(template), dest, clear_objects=clear_objects,
                        clear_trees=clear_trees, spawn=sp, yaw=yaw)
    _state["map"] = m
    _reset_history()
    return {"dest": m.path, "objects": len(m.objects), "trees": len(m.trees),
            "spawns": len(m.spawns), "size": m.size_name}


@server.tool()
def map_summary() -> dict:
    """Acik haritanin ozeti: boyut, obje sayisi, sinirlar, deniz seviyesi, en sik objeler."""
    return _map().summary(_assets())


@server.tool()
def package_map(name: str, dest: str = "", preview: bool = True,
                overwrite: bool = False) -> dict:
    """Haritayi workshop klasorune kopyalar; Preview.png ve package.json uretir."""
    return package_map_folder(_map(), name, dest or None, _assets(), preview, overwrite)


@server.tool()
def object_search(query: str, limit: int = 10, category: str = "") -> dict:
    """Isimle obje asset'i arar. Ornek: "fence", "house", "wall", "tree"."""
    idx = _assets()
    if not idx.assets:
        idx.build()
    hits = idx.search(query, limit=limit, category=category or None)
    return {"query": query, "count": len(hits), "results": hits}


@server.tool()
def asset_thumbnail(guid: str, size: int = 128) -> Image:
    """GUID icin materyal dokusundan thumbnail uretir; yoksa renkli fallback."""
    info = _assets().get(guid)
    path = make_thumbnail(guid, size, (info or {}).get("name"), paths.find_unturned())
    return Image(path=path)


@server.tool()
@_txn("object_place")
def object_place(guid: str, points: list[list[float]], rot: list[float] | None = None,
                 scale: list[float] | None = None, snap: bool = True, pivot: bool = True) -> dict:
    """Objeleri GUID ile yerlestirir. snap=True ise zemine, pivot=True ise assetin medyan pivotuna oturtur."""
    r = rot or [0.0, 0.0, 0.0]
    s = scale or [1.0, 1.0, 1.0]
    return _map().place(guid, points, r, s, snap, _profile() if pivot else None, pivot,
                        bounds=_bounds() if pivot else None)


@server.tool()
@_txn("object_move")
def object_move(ids: list[int], delta: list[float]) -> dict:
    """Objeleri instance ID ile tasir. delta: [dx, dy, dz]."""
    return _map().move(ids, delta)


@server.tool()
@_txn("object_delete")
def object_delete(ids: list[int]) -> dict:
    """Objeleri instance ID ile siler."""
    return _map().delete(ids)


@server.tool()
def object_query(rect: list[float] | None = None, guid: str = "", limit: int = 100) -> dict:
    """Objeleri sorgular. rect: [min_x, min_z, max_x, max_z]."""
    rows = _map().query(rect=rect, guid=guid or None, limit=limit)
    return {"count": len(rows), "objects": rows}


@server.tool()
@_txn("tree_place")
def tree_place(guid: str, points: list[list[float]], rot: list[float] | None = None,
               scale: list[float] | None = None, snap: bool = True) -> dict:
    """Agac/kaya yerlestirir. GUID'ler object_search(category="Trees") ile bulunur."""
    return _map().place_tree(guid, points, rot or [0, 0, 0], scale or [1, 1, 1], snap)


@server.tool()
def tree_query(rect: list[float] | None = None, limit: int = 100) -> dict:
    """Yerlestirilmis agaclari listeler. rect: [min_x, min_z, max_x, max_z]."""
    m = _map()
    rows = m.trees
    if rect:
        x0, z0, x1, z1 = rect
        rows = [t for t in rows if x0 <= t.pos[0] <= x1 and z0 <= t.pos[2] <= z1]
    out = [{"index": i, **t.as_dict()} for i, t in enumerate(rows[:limit])]
    return {"count": len(rows), "trees": out}


@server.tool()
@_txn("spawn_set")
def spawn_set(points: list[list[float]], yaw: float = 0.0, alternate: bool = False) -> dict:
    """Oyuncu spawn noktalarini ayarlar. points: [[x,z], ...] veya [[x,y,z], ...]."""
    norm = []
    for p in points:
        norm.append([p[0], p[1], p[2]] if len(p) >= 3 else [p[0], 0.0, p[1]])
    return _map().set_spawns(norm, yaw=yaw, alternate=alternate)


@server.tool()
def spawn_list() -> dict:
    """Mevcut oyuncu spawn noktalarini listeler."""
    return {"count": len(_map().spawns), "spawns": [s.as_dict() for s in _map().spawns]}


@server.tool()
def road_materials() -> dict:
    """Yol materyallerini (genislik, yukseklik, beton mu) listeler."""
    m = _map()
    return {"materials": [{"index": i, **mat.as_dict()} for i, mat in enumerate(m.road_materials)]}


@server.tool()
def road_list() -> dict:
    """Yollari listeler: materyal, loop, joint sayisi, ilk noktalar."""
    m = _map()
    return {"count": len(m.roads), "roads": [r.as_dict() for r in m.roads]}


@server.tool()
@_txn("road_add")
def road_add(points: list[list[float]], material: int = 0, loop: bool = False) -> dict:
    """Noktalardan Bezier yol ekler. points: [[x,z], ...]; y zemine oturtulur."""
    norm = [[p[0], 0.0, p[1]] if len(p) == 2 else [p[0], p[1], p[2]] for p in points]
    return _map().road_add(norm, material=material, loop=loop)


@server.tool()
@_txn("road_delete")
def road_delete(indices: list[int]) -> dict:
    """Yol indeksleriyle siler."""
    return _map().road_delete(indices)


@server.tool()
@_txn("object_place_along_road")
def object_place_along_road(road_index: int, guid: str, spacing: float = 20.0,
                            offset: float = 6.0, side: str = "both",
                            yaw_offset: float = 0.0, scale: list[float] | None = None,
                            scale_jitter: float = 0.0, jitter: float = 0.0,
                            seed: int = 0) -> dict:
    """Yol boyunca obje dizer. side: both/left/right; offset merkezden metre."""
    return _map().place_along_road(
        road_index, guid, spacing, offset, side, yaw_offset,
        scale or [1.0, 1.0, 1.0], scale_jitter, jitter, seed, _profile(), _bounds(),
    )


@server.tool()
def road_graph(points: list[list[float]] | None = None, snap: float = 6.0) -> dict:
    """Yol grafigi: ucnokta, kavsak, bilesen, olu uc ve yakin kacirmalar.

    points verilirse her noktanin en yakin yola uzakligini ve bagli olup
    olmadigini da dondurur (kasaba merkezi testi).
    """
    m = _map()
    graph = build_road_graph(m.roads, snap=snap)
    graph["reach"] = road_reach(m.roads, points or [])
    return graph


@server.tool()
@_txn("road_connect")
def road_connect(centers: list[list[float]], loop: bool = False, seed: int = 1,
                 snap: float = 8.0, material: int = 0, apply: bool = False) -> dict:
    """Kasaba merkezlerini arazi-maliyetli A* ile baglar; apply=True ise yollari ekler."""
    m = _map()
    plan = plan_connectors(m, centers, loop=loop, seed=seed, snap=snap, material=material)
    if not apply:
        return {"applied": False, **plan}
    added = []
    for connector in plan["connectors"]:
        res = m.road_add(connector["points"], material=material,
                         loop=connector.get("role") == "connector_loop")
        added.append(res["road"])
    return {"applied": True, "roads": added, **plan}


@server.tool()
def nav_bounds() -> dict:
    """Zombi/nav sinirlarini listeler."""
    m = _map()
    return {"count": len(m.nav_bounds), "bounds": [b.as_dict() for b in m.nav_bounds]}


@server.tool()
@_txn("nav_add")
def nav_add(center: list[float], size: list[float], difficulty: str = "",
            max_zombies: int = 64, spawn_zombies: bool = True,
            hyper_agro: bool = False, max_boss_zombies: int = -1) -> dict:
    """XZ merkez ve boyutla zombi siniri ekler. center/size 2 veya 3 bilesen olabilir."""
    return _map().nav_add(center, size, difficulty, max_zombies, spawn_zombies,
                          hyper_agro, max_boss_zombies)


@server.tool()
@_txn("nav_delete")
def nav_delete(indices: list[int]) -> dict:
    """Nav sinirlarini indeksle siler."""
    return _map().nav_delete(indices)


@server.tool()
def navmesh_info() -> dict:
    """Pişirilmiş navmesh: flag sayisi, ucgen sayisi, kapsanan 4 m hucre."""
    return _map().navmesh_info()


@server.tool()
def navmesh_coverage(points: list[list[float]]) -> dict:
    """Noktalarin pişirilmiş navmesh uzerinde olup olmadigini soyler. points: [[x,z], ...]."""
    return _map().navmesh_at(points)


@server.tool()
def town_plan(center: list[float], radius: float = 160.0, seed: int = 1,
              max_houses: int = 18, zoning: bool = False) -> dict:
    """Kasaba plani uretir: yollar, parseller, binalar, lambalar, agaclar. Haritayi degistirmez."""
    return make_town_plan(_map(), center, radius, seed, _assets(), max_houses, zoning=zoning)


@server.tool()
@_txn("town_apply")
def town_apply(plan: dict) -> dict:
    """town_plan ciktisini uygular; plan duzenlenebilir."""
    return apply_town_plan(_map(), plan, _profile(), _bounds())


@server.tool()
def map_questions() -> dict:
    """Harita tasarimi icin kullaniciya sorulacak sorular. Once bunlari sor."""
    return {
        "questions": QUESTIONS,
        "flow": [
            "1. Bu sorulari kullaniciya sor.",
            "2. Cevaplari tek bir brief sozlugunde topla.",
            "3. map_design(brief) ile plani goster, onay al.",
            "4. map_build(brief, clean=true) ile uygula.",
            "5. save_map, render_preview, look_at_map.",
        ],
    }


@server.tool()
def map_design(brief: dict) -> dict:
    """Brief'i plana cevirir; haritayi degistirmez."""
    return plan_design(_map(), brief, _assets())


@server.tool()
@_txn("map_build")
def map_build(brief: dict, clean: bool = True) -> dict:
    """Brief'ten haritayi kurar: yerlesimler, yollar, agaclar, spawn, sinirlar."""
    return build_design(_map(), brief, _assets(), _profile(), clean, _bounds())


@server.prompt()
def design_map() -> str:
    return (
        "Harita yapmadan once kullaniciya map_questions ciktisindeki sorulari sor. "
        "Cevaplari brief olarak topla, map_design ile plani goster, onay al, sonra "
        "map_build ile uygula. Kaydettikten sonra render_preview ve look_at_map ile "
        "sonucu goster."
    )


@server.tool()
@_txn("terrain_sculpt")
def terrain_sculpt(mode: str, points: list[list[float]], radius: float = 32.0,
                   strength: float = 5.0, target: float | None = None) -> dict:
    """Arazi fircasi. mode: raise|lower|smooth|flatten|set. points: [[x,z], ...]."""
    return _map().sculpt(mode, points, radius, strength, target)


@server.tool()
@_txn("terrain_generate")
def terrain_generate(mode: str = "island", seed: int = 1, amplitude: float = 80.0,
                     biome: bool = True) -> dict:
    """Seed'li arazi uretir: island|hills|mountains|flat + biyom splatmap'i."""
    return generate_terrain(_map(), mode, seed, amplitude, biome)


@server.tool()
def terrain_materials(x: float, z: float) -> dict:
    """Verilen noktanin karo materyallerini (8 LandscapeMaterial GUID) dondurur."""
    return _map().materials_at(x, z)


@server.tool()
@_txn("terrain_paint")
def terrain_paint(material_guid: str, points: list[list[float]], radius: float = 32.0,
                  strength: float = 1.0) -> dict:
    """Zemin materyali boyar. points: [[x,z], ...]. GUID, terrain_materials'tan gelir."""
    return _map().paint_material(material_guid, points, radius, strength)


@server.tool()
@_txn("terrain_hole")
def terrain_hole(points: list[list[float]], radius: float = 16.0, hole: bool = True) -> dict:
    """Arazide delik acar (hole=True) veya kapatir. points: [[x,z], ...]."""
    return _map().set_holes(points, radius, hole)


@server.tool()
def terrain_export_png(out_path: str) -> dict:
    """Araziyi 16-bit yukseklik haritasi olarak PNG'ye yazar (4 m/piksel)."""
    t = _map().terrain
    if t is None:
        return {"error": "heightmap yok"}
    return t.export_png(out_path)


@server.tool()
@_txn("terrain_import_png")
def terrain_import_png(path: str, rect: list[float] | None = None) -> dict:
    """PNG'den arazi yuksekligi alir. rect: [min_x, min_z, max_x, max_z]."""
    t = _map().terrain
    if t is None:
        return {"error": "heightmap yok"}
    return t.import_png(path, rect)


@server.tool()
def terrain_height(x: float, z: float) -> dict:
    """Verilen dunya koordinatinda zemin yuksekligi ve su durumu."""
    m = _map()
    if m.terrain is None:
        return {"error": "heightmap yok"}
    h = m.terrain.sample(x, z)
    return {
        "x": x, "z": z, "height_m": None if h is None else round(h, 3),
        "sea_level_m": m.terrain.sea_level,
        "is_water": None if h is None or m.terrain.sea_level is None else h <= m.terrain.sea_level,
    }


@server.tool()
def foliage_info() -> dict:
    """Foliage.blob: surum, karo/instance sayisi ve kullanilan assetler."""
    return foliage_stats(_map(), paths.find_unturned())


@server.tool()
def foliage_scatter(asset_guid: str, rect: list[float] | None = None,
                    density: float = 4.0, seed: int = 1,
                    scale_min: float = 0.75, scale_max: float = 1.25,
                    max_instances: int = 20000) -> dict:
    """Rect icinde (100 m2 basina density) foliage instance'lari ekler.

    rect: [x0,z0,x1,z1]; verilmezse arazi sinirlari. Kaydetmek icin save_map.
    Command bus kapsamaz; Foliage.blob ayri buyuk bir dosyadir.
    """
    if scale_min <= 0 or scale_max < scale_min:
        raise ValueError("scale_min/scale_max gecersiz")
    return scatter_foliage(_map(), asset_guid, rect, density, seed,
                           (scale_min, scale_max), max_instances)


@server.tool()
def foliage_clear(rect: list[float] | None = None, asset_guid: str = "") -> dict:
    """Foliage instance'larini rect ve/veya asset GUID ile siler."""
    return clear_foliage(_map(), rect, asset_guid or None)


@server.tool()
def validate_map() -> dict:
    """Tutarlilik kontrolu: bolge, cakisan ID, dunya disi, eksik asset, spawn, pivot sapmasi."""
    return _map().validate(_assets(), _profile(), _bounds())


@server.tool()
def pivot_profile_build(exclude: str = "") -> dict:
    """Resmi haritalardan GUID basina pivot istatistigi cikarir (cache: out/pivot_stats.json)."""
    prof = build_from_installed(exclude=exclude or None)
    _state["profile"] = prof
    return {"count": prof["count"], "maps": prof["maps"], "cache": default_cache()}


@server.tool()
def prefab_bounds_build(limit: int = 0) -> dict:
    """Masterbundle'dan prefab AABB'lerini cikarir (cache: out/prefab_bounds.json)."""
    cache = os.path.join(os.getcwd(), "out", "prefab_bounds.json")
    res = build_prefab_bounds(paths.require_unturned(), cache, limit or None)
    _state["bounds"] = load_bounds(cache)
    return res


@server.tool()
def prefab_bounds(guid: str) -> dict:
    """Bir GUID'in yerel AABB'sini ve asset adini dondurur."""
    entry = bounds_for(_bounds(), guid.replace("-", "").lower())
    info = _assets().get(guid) if entry else None
    return {"guid": guid, "bounds": entry, "asset": info}


@server.tool()
@_txn("object_snap_ground")
def object_snap_ground(ids: list[int] | None = None, only_floating: bool = True) -> dict:
    """Objeleri zemine oturtur. only_floating=True ise sadece profilden sapanlari duzeltir."""
    return _map().snap_to_ground(ids, _profile(), only_floating=only_floating,
                                 bounds=_bounds())


@server.tool()
def render_textured(camera: str = "top", width: int = 800, height: int = 450,
                    out_path: str = "", native: bool = False, mesh: bool = False,
                    max_distance: float = 250.0, max_triangles: int = 500000,
                    foliage: bool = False, foliage_distance: float = 140.0,
                    foliage_max: int = 30000) -> dict:
    """Splat agirlikli perspektif onizleme uretir."""
    m = _map()
    out = out_path or os.path.join(os.getcwd(), "out", f"textured_{m.name}_{camera}.png")
    return render_textured_image(m, out, camera, width, height, _assets(), _bounds(), native=native,
                                 mesh=mesh, max_distance=max_distance, max_triangles=max_triangles,
                                 foliage=foliage, foliage_distance=foliage_distance,
                                 foliage_max=foliage_max)


@server.tool()
def look_textured(camera: str = "top", width: int = 800, height: int = 450, mesh: bool = False,
                  max_distance: float = 250.0, max_triangles: int = 500000,
                  foliage: bool = False, foliage_distance: float = 140.0,
                  foliage_max: int = 30000) -> Image:
    """Splat agirlikli onizlemeyi PNG olarak dondurur."""
    result = render_textured(camera, width, height, mesh=mesh, max_distance=max_distance,
                             max_triangles=max_triangles, foliage=foliage,
                             foliage_distance=foliage_distance, foliage_max=foliage_max)
    return Image(path=result["path"])


@server.tool()
def compare_views(a_path: str, b_path: str) -> dict:
    """Iki ayni boyutlu goruntuyu karsilastirir."""
    return compare_textured_views(a_path, b_path, os.path.join(os.getcwd(), "out", "comparison.png"))


@server.tool()
def render_preview(out_path: str = "") -> dict:
    """Top-down PNG onizleme. Yeni/degisen objeleri vurgulamak icin once object_place kullan."""
    m = _map()
    out = out_path or os.path.join(os.getcwd(), "out", f"preview_{m.name}.png")
    return render_map(m, out)


@server.tool()
def render_view(camera: list[float] | None = None, target: list[float] | None = None,
                width: int = 640, height: int = 360, out_path: str = "") -> dict:
    """Perspektif 3D onizleme (heightmap + obje/agac proksileri). camera/target: [x,y,z]."""
    m = _map()
    out = out_path or os.path.join(os.getcwd(), "out", f"view_{m.name}.png")
    return render_3d(m, out, camera, target, width, height, assets=_assets())


@server.tool()
def look_at_map(camera: list[float] | None = None, target: list[float] | None = None,
                width: int = 640, height: int = 360) -> Image:
    """Haritaya bakar ve goruntuyu dogrudan dondurur; ajan pikseli gorur, sadece yol degil."""
    m = _map()
    out = os.path.join(os.getcwd(), "out", f"look_{m.name}.png")
    render_3d(m, out, camera, target, width, height, assets=_assets())
    return Image(path=out)


@server.tool()
def snapshot(label: str = "manual") -> dict:
    """Mevcut Objects.dat'in snapshot'ini alir."""
    return _map().snapshot(label)


@server.tool()
def list_snapshots() -> dict:
    """Alinan snapshot'lari listeler."""
    return {"snapshots": _map().list_snapshots()}


@server.tool()
def restore_snapshot(snapshot_id: str) -> dict:
    """Snapshot'a geri doner."""
    result = _map().restore(snapshot_id)
    _reset_history()
    return result


@server.tool()
def edit_begin(label: str = "manual") -> dict:
    """Cok adimli duzenleme icin transaction baslatir. Sonra edit_commit veya edit_rollback."""
    return _history().begin(label)


@server.tool()
def edit_commit() -> dict:
    """Acik transaction'i kapatir; diff ozeti ve undo derinligi dondurur."""
    return _history().commit()


@server.tool()
def edit_rollback() -> dict:
    """Acik transaction'daki tum degisiklikleri geri alir."""
    return _history().rollback()


@server.tool()
def edit_undo() -> dict:
    """Son commit'i geri alir (hafizada; kalici yapmak icin save_map)."""
    return _history().undo()


@server.tool()
def edit_redo() -> dict:
    """Geri alinan son commit'i yeniden uygular."""
    return _history().redo()


@server.tool()
def edit_history() -> dict:
    """Transaction durumu, undo/redo derinligi ve son islem ozetleri."""
    return _history().status()


@server.tool()
def game_path_test(start: list[float], end: list[float]) -> dict:
    """Pismis navmesh uzerinde A* yuruyecek yolu simule eder; oyun botu degildir."""
    return path_test(_map(), start, end)


@server.tool()
def game_check() -> dict:
    """U3DS kurulumunu kontrol eder; oyunun istemcisini U3DS saymaz."""
    return check_game_install()


@server.tool()
def game_load_test(map: str, timeout: float = 120.0) -> dict:
    """Haritayi izole U3DS kopyasinda yuklemeyi dener."""
    return run_game_load_test(map, timeout)


@server.tool()
def save_map() -> dict:
    """Degisiklikleri diske yazar (once otomatik snapshot alir)."""
    return _map().save()


def main() -> None:
    server.run("stdio")


if __name__ == "__main__":
    main()
