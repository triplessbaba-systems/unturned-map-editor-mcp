"""MCP sunucusunu gercek bir stdio istemcisiyle bastan sona dener."""
import asyncio
import json
import os
import sys
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEST = os.path.join(tempfile.mkdtemp(prefix="ume-mcp-smoke-"), "PEI_AI")


def payload(res) -> dict:
    return json.loads(res.content[0].text)


async def call(session: ClientSession, name: str, args: dict) -> dict:
    res = await session.call_tool(name, args)
    if res.is_error:
        raise RuntimeError(f"{name} hata: {payload(res)}")
    return payload(res)


async def main() -> int:
    if not os.path.isfile(os.path.join(ROOT, "out", "mesh_cache", "index.json")):
        from unturned_mcp.meshrender import build_mesh_cache
        from unturned_mcp.paths import require_unturned
        print("building mesh cache:", build_mesh_cache(require_unturned(), os.path.join(ROOT, "out", "mesh_cache")))
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "unturned_mcp.server"],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": ROOT},
    )
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        init = await session.initialize()
        print("server:", init.server_info.name, init.server_info.version)

        tools = await session.list_tools()
        print("tools:", len(tools.tools), "->", ", ".join(t.name for t in tools.tools))
        game_status = await call(session, "game_check", {})
        assert isinstance(game_status["installed"], bool)
        if not game_status["installed"]:
            missing_game = await call(session, "game_load_test", {"map": "PEI"})
            assert not missing_game["attempted"] and missing_game["reason"] == "not_installed"
        print("game check:", game_status["installed"])

        prompts = await session.list_prompts()
        print("prompts:", ", ".join(p.name for p in prompts.prompts))

        forked = await call(session, "fork_map", {"source": "PEI", "dest": DEST})
        print("fork:", forked["objects"], "obje,", forked["size"])
        walking = await call(session, "game_path_test", {"start": [143.7755, -505.9446],
                                                          "end": [23.9906, -560.9542]})
        assert walking["simulated"] and walking["found"]
        print("simulated path:", round(walking["length_m"], 2), walking["coverage_pct"])

        hits = await call(session, "object_search", {"query": "Fence Wood", "limit": 2})
        fence = hits["results"][0]
        print("asset:", fence["name"], fence["guid"])

        bounds = await call(session, "prefab_bounds", {"guid": fence["guid"]})
        print("bounds:", bounds["bounds"]["size"] if bounds["bounds"] else None)

        points = [[-576.0 + i * 5.0, 0.0, 192.0] for i in range(5)]
        placed = await call(session, "object_place", {"guid": fence["guid"], "points": points})
        print("placed:", placed["added"])

        await call(session, "edit_begin", {"label": "smoke move"})
        await call(session, "object_move", {"ids": placed["added"][:1], "delta": [1.0, 0.0, 0.0]})
        await call(session, "object_move", {"ids": placed["added"][1:2], "delta": [0.0, 0.0, 1.0]})
        grouped = await call(session, "edit_commit", {})
        undone = await call(session, "edit_undo", {})
        redone = await call(session, "edit_redo", {})
        print("txn:", grouped["summary"], "| undo:", undone["summary"],
              "| redo:", redone["summary"])

        pines = await call(session, "object_search", {"query": "Pine", "category": "Trees", "limit": 1})
        pine = pines["results"][0]
        trees = await call(session, "tree_place", {
            "guid": pine["guid"],
            "points": [[-590.0, 0.0, 200.0], [-585.0, 0.0, 205.0], [-580.0, 0.0, 210.0]],
        })
        print("trees:", trees["count"], "->", trees["trees_now"], pine["name"])

        spawn = await call(session, "spawn_set", {"points": [[-576.0, 192.0]], "yaw": 90.0})
        print("spawns:", spawn["spawns"], spawn["points"][0])

        road = await call(session, "road_add", {
            "points": [[-640.0, 192.0], [-576.0, 200.0], [-500.0, 210.0]],
            "material": 0,
        })
        print("road:", road)

        along = await call(session, "object_place_along_road", {
            "road_index": road["road"], "guid": fence["guid"], "spacing": 12.0,
            "offset": 5.0, "side": "both", "seed": 1,
        })
        print("along:", along["placed"])

        graph = await call(session, "road_graph", {
            "points": [[-576.0, 192.0], [0.0, 0.0]], "snap": 6.0,
        })
        print("road graph:", graph["stats"], "reach:", graph["reach"][0]["gap_m"])

        connect = await call(session, "road_connect", {
            "centers": [[-576.0, 192.0], [-520.0, 420.0]], "apply": True,
        })
        print("connect:", connect["stats"], connect["roads"])

        nav = await call(session, "nav_add", {
            "center": [-576.0, 192.0], "size": [400.0, 400.0], "max_zombies": 32,
        })
        print("nav:", nav)

        hole = await call(session, "terrain_hole", {
            "points": [[-600.0, 200.0]], "radius": 12.0, "hole": True,
        })
        print("hole:", hole)

        nm = await call(session, "navmesh_info", {})
        cov = await call(session, "navmesh_coverage", {"points": [[-576.0, 192.0], [0.0, 0.0]]})
        print("navmesh:", nm["flags"], nm["triangles"], cov["points"])

        town = await call(session, "town_plan", {
            "center": [-576.0, 192.0], "radius": 100.0, "seed": 2, "max_houses": 8,
        })
        applied = await call(session, "town_apply", {"plan": town})
        print("town:", town["stats"], applied)

        q = await call(session, "map_questions", {})
        brief = {"mode": "roleplay", "theme": "civilian", "size": "small",
                 "towns": 2, "players": 8}
        design = await call(session, "map_design", {"brief": brief})
        built = await call(session, "map_build", {"brief": brief, "clean": False})
        print("design:", len(q["questions"]), design["stats"], built["applied"])

        sculpt = await call(session, "terrain_sculpt", {
            "mode": "raise", "points": [[-576.0, 192.0]], "radius": 40.0, "strength": 10.0,
        })
        print("sculpt:", sculpt)

        mats = await call(session, "terrain_materials", {"x": -576.0, "z": 192.0})
        paint = await call(session, "terrain_paint", {
            "material_guid": mats["materials"][0],
            "points": [[-576.0, 192.0]],
            "radius": 20.0,
        })
        print("paint:", paint, "tile:", mats["tile"])

        before = await call(session, "map_summary", {})
        moved = await call(session, "object_move", {"ids": placed["added"][:2], "delta": [3.0, 0.0, 3.0]})
        print("moved:", moved["moved"])

        validation = await call(session, "validate_map", {})
        print("validate:", validation["ok"], validation["stats"])

        foliage = await call(session, "foliage_info", {})
        print("foliage:", foliage["instances"], "instances,", len(foliage["assets"]), "assets")

        saved = await call(session, "save_map", {})
        print("saved:", saved["saved"], saved["files"]["objects"]["bytes"], "bayt")

        reopened = await call(session, "open_map", {"path": DEST})
        print("reopened:", reopened["object_count"], "obje,", reopened["trees"], "agac,",
              reopened["spawns"], "spawn (beklenen", before["object_count"], ")")

        shot = await call(session, "render_preview", {})
        print("render:", shot["path"], shot["width"], "x", shot["height"])

        view = await call(session, "render_view", {"width": 320, "height": 180})
        print("view:", view["path"], view["width"], "x", view["height"])

        res = await session.call_tool("look_at_map", {"width": 320, "height": 180})
        block = res.content[0]
        print("look:", block.type, block.mime_type, len(block.data), "base64 chars")
        res = await session.call_tool("look_textured", {"width": 320, "height": 180})
        block = res.content[0]
        assert not res.is_error and block.type == "image" and block.mime_type == "image/png" and block.data
        textured = await call(session, "render_textured", {"width": 320, "height": 180})
        native_view = await call(session, "render_textured", {"width": 1600, "height": 900, "native": True,
                                                              "out_path": os.path.join(ROOT, "out", "smoke_native.png")})
        assert not native_view["upscaled"] and native_view["native_width"] == 1600
        with Image.open(native_view["path"]) as png:
            assert png.size == (1600, 900)
        print("native:", native_view["seconds"], native_view["native_width"], native_view["native_height"])
        compared = await call(session, "compare_views", {"a_path": textured["path"], "b_path": view["path"]})
        assert os.path.isfile(compared["path"])
        print("look_textured:", block.mime_type, len(block.data), "compare:", compared["path"])
        mesh_view = await call(session, "render_textured", {"camera": "street", "mesh": True,
                                                             "width": 320, "height": 180})
        assert mesh_view["mesh_objects"] > 0 and mesh_view["triangles"] > 0
        assert all(k in mesh_view for k in ("alpha_cutout_pixels", "transparent_triangles",
                                            "transparent_pixels", "textures_rgba_loaded"))
        mesh_image = await session.call_tool("look_textured", {"camera": "street", "mesh": True,
                                                                "width": 320, "height": 180})
        assert not mesh_image.is_error and mesh_image.content[0].mime_type == "image/png"
        print("mesh:", mesh_view["mesh_objects"], mesh_view["triangles"], mesh_view["seconds"])
        print("alpha:", mesh_view["alpha_cutout_pixels"], "rgba:", mesh_view["textures_rgba_loaded"])
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
