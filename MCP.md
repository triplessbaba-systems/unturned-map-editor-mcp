# Unturned Map Editor MCP

`game_path_test(start=[x,z], end=[x,z])` runs simulated A* on baked navmesh,
not an in-game bot. See [PATH_TEST.md](docs/PATH_TEST.md) for metrics and limits.

`game_check()` discovers U3DS; `game_load_test(map, timeout=120)` tests a map
in a disposable server copy and returns structured evidence. A generated map
loaded with 0 errors on 2026-12-01. See [GAME_TEST.md](docs/GAME_TEST.md).

`render_textured(camera="top", width=800, height=450)` writes a preview and reports
cache coverage and native resolution. `look_textured` returns PNG image content;
`compare_views(a_path, b_path)` writes a side-by-side comparison. See [render setup](docs/RENDER.md).
Pass `native=True` to `render_textured` to render at the requested dimensions; its
result includes texture mode, terrain scale, fallback counts and material coverage.
Pass `mesh=True` with `camera="street"` or `camera="hill"` after building the local
mesh cache; `max_distance` and `max_triangles` limit work. `look_textured` supports
the same mesh controls. See [mesh setup](docs/MESH.md).
Mesh mode rasterizes fallback boxes and tree geometry into the same depth buffer;
proxy, mesh and skipped-proxy triangle statistics are returned separately.
Mesh statistics include RGBA textures, discarded cutout pixels and transparent triangles/pixels.

Unturned haritalarını dosya seviyesinde okuyup yazan bir MCP sunucusu. Model ham bayt görmez; araçlar semantik çalışır.

## Araçlar (68)

**Harita**

| Araç | İş |
|---|---|
| `list_maps` | Kurulu haritaları listeler |
| `open_map` | Harita açar (`"PEI"` veya tam yol) |
| `fork_map` | Kopyalar, kopyayı çalışma haritası yapar |
| `map_create` | Şablondan yeni harita: objeler/ağaçlar temiz, isteğe bağlı spawn |
| `map_summary` | Boyut, obje/ağaç/spawn sayısı, sınırlar, deniz seviyesi |
| `save_map` | Atomik yazma (önce snapshot) |

**Objeler**

| Araç | İş |
|---|---|
| `object_search` | İsimle asset arar ("fence", "house", "bridge") |
| `asset_thumbnail` | GUID materyal dokusundan thumbnail; MCP image content |
| `object_place` | GUID + noktalarla yerleştirir, zemine oturtur |
| `object_move` / `object_delete` / `object_query` | Taşı / sil / sorgula |
| `object_snap_ground` | Pivot profiline göre zemine oturtur |

**Arazi**

| Araç | İş |
|---|---|
| `terrain_height` | Zemin yüksekliği + su durumu |
| `terrain_sculpt` | `raise/lower/smooth/flatten/set` fırçası |
| `terrain_generate` | Seed'li island/hills/mountains/flat + biyom splatmap'i |
| `terrain_materials` | Noktanın 8 karo materyali (GUID) |
| `terrain_paint` | Materyal GUID'i ile zemin boyama |
| `terrain_hole` | Arazide delik açar / kapatır |
| `foliage_info` | Foliage.blob sürüm, karo/instance ve asset adları |
| `foliage_scatter` | Rect içine tohumlu, arazi-uyumlu foliage instance'ları ekler |
| `foliage_clear` | Foliage'ı rect ve/veya asset GUID ile siler |
| `terrain_export_png` | 16-bit yükseklik haritası (4 m/piksel) |
| `terrain_import_png` | PNG'den yükseklik al (isteğe bağlı rect) |

**Ağaç, spawn, doğrulama**

| Araç | İş |
|---|---|
| `tree_place` / `tree_query` | Ağaç/kaya yerleştir, listele |
| `spawn_set` / `spawn_list` | Oyuncu spawn noktaları |
| `road_materials` / `road_list` | Yol materyalleri ve mevcut yollar |
| `road_add` / `road_delete` | Bezier yol ekle / sil |
| `object_place_along_road` | Yol boyunca obje diz: tangent yaw, offset, scale jitter |
| `road_graph` | Uçnokta, kavşak, bileşen, ölü uç, yakın kaçırma; nokta erişimi |
| `road_connect` | Kasaba merkezlerini A* ile bağlar; `apply=true` yolları ekler |
| `prefab_bounds_build` | Masterbundle'dan prefab AABB önbelleği (UnityPy) |
| `prefab_bounds` | GUID'in yerel min/max/size değerleri |
| `town_plan` | Kasaba plani: yollar, parseller, binalar, lambalar, agaclar; `zoning=true` |
| `town_apply` | Plani uygular; plan JSON'u duzenlenebilir |
| `map_questions` | Kullaniciya sorulacak tasarim sorulari |
| `map_design` | Brief'i cok kasabali plana cevirir |
| `map_build` | Brief'ten haritayi kurar (temizle + uygula) |
| `package_map` | Workshop klasörü + Preview.png + package.json + eksik asset raporu |
| `nav_bounds` | Zombi/nav sinirlarini listeler |
| `nav_add` / `nav_delete` | XZ merkez + boyutla sinir ekle / sil |
| `navmesh_info` | Pisirilmis navmesh: flag, ucgen, kapsanan hucre |
| `navmesh_coverage` | Noktalar navmesh uzerinde mi? |
| `validate_map` | Bölge, çakışan ID, dünya dışı, eksik asset, spawn, pivot sapması |
| `pivot_profile_build` | Resmi haritalardan GUID başına pivot istatistiği |
| `render_preview` | Top-down PNG |
| `render_view` | Perspektif 3D PNG (heightmap + obje/agac proksileri) |
| `render_textured` | Materyal/doku, mesh, alpha, foliage ve kamera presetleri |
| `look_textured` | Dokulu render'i MCP image content olarak dondurur |
| `compare_views` | Iki goruntuyu yan yana karsilastirir |
| `look_at_map` | Ayni goruntuyu **image content** olarak dondurur; ajan pikseli gorur |
| `game_check` | U3DS kurulumunu ve yollarini bulur |
| `game_load_test` | Haritayi izole U3DS kopyasinda yukler; log/hata/exit code dondurur |
| `snapshot` / `list_snapshots` / `restore_snapshot` | Dosya snapshot'ı (kalıcı) |
| `edit_begin` / `edit_commit` / `edit_rollback` | Bellek içi transaction grubu |
| `edit_undo` / `edit_redo` | Son commit'i geri al / yeniden uygula |
| `edit_history` | Aktif işlem, undo/redo derinliği, son diff özetleri; `.ume/history.jsonl` |

## Kurulum

```powershell
python -m pip install "mcp>=2" numpy pillow
```

Tek başına:

```powershell
python -m unturned_mcp.server
```

## OpenCode

`opencode.json`:

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "unturned-map-editor": {
      "type": "local",
      "command": ["python", "-m", "unturned_mcp.server"],
      "enabled": true,
      "environment": {
        "PYTHONPATH": "C:\\Users\\sekir\\OneDrive\\Masaüstü\\ker\\ume"
      }
    }
  }
}
```

Claude Desktop:

```json
{
  "mcpServers": {
    "unturned-map-editor": {
      "command": "python",
      "args": ["-m", "unturned_mcp.server"],
      "env": { "PYTHONPATH": "C:\\Users\\sekir\\OneDrive\\Masaüstü\\ker\\ume" }
    }
  }
}
```

## Akışlar

**Mevcut haritayı düzenle**

```
fork_map(source="PEI", dest="C:\\work\\PEI_AI")
object_search("Fence Wood")
object_place(guid="40921a1a...", points=[[-576,0,192], [-571,0,192]])
validate_map()
render_preview("C:\\work\\after.png")
save_map()
```

**Sıfırdan harita**

```
map_create(template="PEI", dest="C:\\work\\NEW", spawn=[-576, 192], yaw=90)
terrain_sculpt("raise", points=[[-576,192]], radius=90, strength=20)
tree_place(guid="<pine>", points=[[-560,0,200], [-570,0,205]])
spawn_set(points=[[-576,192]], yaw=90)
save_map()
```

**Yükseklik haritasından arazi**

```
terrain_import_png("C:\\work\\dem.png")
terrain_export_png("C:\\work\\check.png")
save_map()
```

**Yol**

```
road_materials()
road_add([[-640, 192], [-576, 200], [-500, 210]], material=0)
object_place_along_road(0, "<fence guid>", spacing=12, offset=4.5, side="both",
                        yaw_offset=0, scale=[1, 1, 1], scale_jitter=0.08)
road_list()
save_map()
```

**Zombi siniri**

```
nav_bounds()
nav_add([-576, 192], [400, 400], max_zombies=32)
validate_map()      # spawns_outside_nav kontrolu
save_map()
```

**Magara agzi**

```
terrain_hole([[-600, 200]], radius=12, hole=True)
terrain_hole([[-600, 200]], radius=12, hole=False)   # kapat
save_map()
```

**Navmesh kapsama**

```
navmesh_info()                       # 19 flag, 42.642 ucgen
navmesh_coverage([[-576, 192], [0, 0]])
# -> ilki True (karada), ikincisi False (lagun)
```

**Kasaba**

```
plan = town_plan([-576, 192], radius=160, seed=1)
# plan["stats"] -> roads 2, buildings 18, lamps 14, trees 48
town_apply(plan)
render_preview("C:\\work\\town.png")
```

**Tasarim gorusmesi (ajan once sorar)**

```
map_questions()
brief = {"mode": "roleplay", "theme": "civilian", "size": "medium",
         "players": 24, "towns": 2, "density": "normal"}
map_design(brief)          # plani goster, onay al
map_build(brief, clean=true)
save_map()
```

MCP istemcisi `design_map` prompt'unu da gorebilir; ajan once sorulari
sormadan harita kurmamali.

**Bozuk yerleşimi bul ve düzelt**

```
pivot_profile_build()          # bir kez; out/pivot_stats.json
validate_map()                 # misplaced_vs_pivot_profile
object_snap_ground(ids=[283])  # sadece seçili objeler
```

**Prefab bounds**

```
prefab_bounds_build()          # ~25 s; out/prefab_bounds.json
prefab_bounds("<fence guid>")  # min/max/size
object_place(...)              # varsa tabanı gerçek min.y ile zemine oturtur
```

`prefab_bounds_build` UnityPy ister: `python -m pip install UnityPy`.
Cache yoksa yerleşim pivot profiline düşer.

**İşlem grubu ve geri alma**

```
edit_begin("kasaba yolu")
road_add([...]); object_place_along_road(...); nav_add(...)
edit_commit()      # {"summary": "obje +24, yol +1, sinir +1", ...}
edit_undo()        # son commit'i geri al (bellekte)
edit_redo()        # yeniden uygula
edit_history()     # aktif işlem, undo/redo derinliği
save_map()         # kalıcı yap
```

Her mutasyon aracı (`object_place`, `terrain_sculpt`, `map_build`...) açık
transaction yoksa kendi işlemini otomatik commit eder. Undo/redo bellekte
çalışır; `save_map` çağrılmadan diske yazılmaz. Snapshot'lar dosya düzeyinde
kalıcıdır, command bus ise hızlı deneme içindir.

**Yol grafiği ve kasaba bağlantısı**

```
road_graph(points=[[-576,192]])   # bileşen, kavşak, ölü uç, nokta erişimi
road_connect(centers=[[-576,192],[-300,400]], apply=false)  # sadece plan
road_connect(centers=[[-576,192],[-300,400]], apply=true)   # yolları ekle
```

`road_connect` A* ile su ve dik yamaçtan kaçınır; güzergah 3-14 kontrol
noktasına sadeleşir. `apply=true` çağrısı `road_add` ile aynı transaction
içinde çalışır, hata olursa hiçbir yol eklenmez.

`road_graph` çıktısındaki `components > 1` her zaman hata değildir: PEI'nin
vanilla yolları da 20+ ayrı parçadır. Yeni haritada kasaba yolları birleşmiyorsa
`road_connect` veya `road_add` ile kapat.

## Kurallar

- **Orijinali düzenleme.** `Maps/PEI` gibi kurulu haritalar `Program Files` altında; `fork_map` veya `map_create` kullan.
- **Oyun kapalıyken kaydet.** Editör/açık oyun dosyayı kilitler.
- **Kaydetmeden önce `validate_map`.** `ok: false` ise yazma.
- **`object_snap_ground` dikkatli.** `only_floating=true` bile köprü/çatı gibi meşru yüksek objeleri düşürebilir; mümkünse `ids` ver.
- **Navmesh üretilmez.** Zombi yolu için haritayı editörde açıp navmesh'i pişirmen gerekir.
- **Splatmap boyama yok.** Zemin materyali henüz yazılmıyor.

## Test

```powershell
python -m pytest tests -q          # 112 test (88 sentetik, 24 entegrasyon)
python -m pytest -m "not integration" -q   # oyun kurulumu olmadan
python tests\mcp_smoke.py          # gerçek stdio istemcisiyle uçtan uca
python -m unturned_mcp.cli doctor  # 10 kurulu haritanin okuma/yazma taramasi
```

`doctor` sonucu: 10/10 haritada `Objects.dat` bayt bayt round-trip (v9, v11 ve v12). Ağaçlar v8 haritalarda bayt bayt; v6 harita yazınca v8'e yükseliyor; v5'te GUID olmadığı için ağaç yazımı kapalı.

Son çalıştırma:

```
tools: 68
fork: 4329 obje, Medium
placed: [4777, 4778, 4779, 4780, 4781]
trees: 3 -> 1697 Pine #1
spawns: 1 {'position': [-576.0, 33.3, 192.0], 'yaw': 90.0, 'alternate': False}
sculpt: {'mode': 'raise', 'touched': 317, 'dirty_tiles': 1}
validate: True {'objects': 4334, 'trees': 1697, 'spawns': 1, 'duplicate_ids': 0,
                'region_mismatch': 0, 'outside_world': 0, 'outside_terrain': 0,
                'missing_asset_guids': 0, 'missing_tree_guids': 0,
                'misplaced_vs_profile': 26, 'spawns_in_water': 0}
reopened: 4334 obje, 1697 agac, 1 spawn
```

## Format notları

| Dosya | Format |
|---|---|
| `Level/Objects.dat` | v12: `uint8` sürüm, `uint32` availableInstanceID, 64×64 bölge (`uint16` adet), kayıt 84 bayt |
| `Terrain/Trees.dat` | v8: `uint8` sürüm, `int32` adet, kayıt 55 bayt (GUID + pos + rot + scale + bool) |
| `Spawns/Players.dat` | v4: `uint8` sürüm, `uint8` adet, kayıt 14 bayt (3 float + yaw/2 + alternate) |
| `Landscape/Heightmaps/*` | 257×257 big-endian `uint16`, 1024 m karo, 2048 m dikey |
| `Landscape/Splatmaps/*` | 256×256×8 bayt; `(sx*256+sy)*8+layer`; sx←Z, sy←X |
| `Environment/Lighting.dat` | `SeaLevel × 256` = su yüzeyi |

- GUID 18 bayt: `uint16` uzunluk + 16 bayt .NET Guid. Ham baytlar karışık-endian; canonical string'e çevrilmezse asset araması tutmaz.
- Bölge: `floor((x + 4096) / 128)`, `floor((z + 4096) / 128)`. 24.882 objede test edildi.
- Ağaç: PEI `1 + 4 + 1694×55 = 93.175` bayt.
- Spawn: PEI `2 + 22×14 = 310` bayt.
