# Handoff — 2026-12-02

## 0.24.0 asset thumbnails

`asset_thumbnail(guid, size=128)` extracts the first prefab material texture via
UnityPy and returns MCP image content; unreadable assets get a deterministic
fallback tile. Results cache under `out/thumbnails/`. See
[THUMBNAILS.md](THUMBNAILS.md).

## 0.23.0 workshop package

`package_map` copies a map, writes a 512×512 `Preview.png`, `package.json` and
an object/tree dependency report. MCP `package_map` and CLI `package` target
`out/workshop/<name>` by default. See [WORKSHOP.md](WORKSHOP.md).

## 0.22.0 town zoning

Town plans assign commercial core, residential ring and industrial/military
outer-ring buildings with distinct asset terms. `town_plan(..., zoning=True)`
opts in and `map_design` enables it by default. See [ZONING.md](ZONING.md).

## 0.21.0 foliage preview

`render_textured(..., foliage=True)` draws nearby foliage as depth-culled
billboards before meshes. Foliage format fixes: 32 m tiles and interleaved
65-byte matrix+flag records. PEI round-trip and a modified 30-instance map
loaded in real U3DS with 0 errors. See [FOLIAGE.md](FOLIAGE.md).

## 0.20.1 command log

`CommandHistory` appends commit/rollback/undo/redo summaries to
`<map>/.ume/history.jsonl`; a new session loads the last 50 records. Undo state
itself stays in memory. See `commands.py`.

## 0.20.0 terrain synthesis

`terrain_generate` builds deterministic island/hills/mountains/flat heightmaps
and a four-layer grass/dirt/rock/sand splatmap. PEI copy, island seed 123
amplitude 100: 16 tiles, heights -10.39..112.74 m; saved map loaded in real
U3DS with 0 errors in 95.8 s. See [TERRAIN.md](TERRAIN.md).

## 0.19.0 foliage read/write

`Foliage.blob` V2 is parsed and written with 64 m tiles, asset table, 16-float
matrices and clear-when-baked flags. PEI round-trip preserves 4,096 tiles,
667,254 instances and seven assets; a modified PEI with 30 scattered grass
instances loaded in real U3DS with 0 errors. `foliage_info`, `foliage_scatter`
and `foliage_clear` are available. See [FOLIAGE.md](FOLIAGE.md).

## 0.18.0 simulated navigation

`game_path_test` and CLI `path-test` search the baked triangle graph. A PEI spawn
to the Charlottetown marker succeeds; this is simulation, not an in-game bot.
See [PATH_TEST.md](PATH_TEST.md). A real client/plugin bot remains separate.

## 0.17.1 real U3DS acceptance

U3DS 1110390 was installed to `C:\steamcmd\u3ds` (1.74 GB) with SteamCMD. A
generated `UME_AI` map (32 roads) loaded in the disposable server copy with
`success=true`, 0 errors, 108 warnings, 52.8 s and intentional shutdown. The first
run exposed an empty road-GUID bug in `Paths.dat`; writing 16 zero bytes fixed it.
See [GAME_TEST.md](GAME_TEST.md). Bot path testing remains separate.

## 0.17.0 headless load harness

`game_check` and `game_load_test` discover a dedicated server and attempt map loading
in a disposable copy. The harness is now verified against real U3DS.

## 0.16.0 mesh alpha

Prefab RGBA cache, cutout and sorted transparency are available; rebuild local mesh
caches after upgrading. Ground `Foliage.blob` remains out of scope. See [MESH.md](MESH.md).

## 0.15.1 shared depth buffer

Mesh mode draws AABB and tree fallback geometry through the same depth buffer;
triangle and distance limits apply to both. See [MESH.md](MESH.md).

## 0.15.0 mesh preview

Opt-in street/hill mesh previews use local OBJ caches and a terrain-aware depth
buffer. See [MESH.md](MESH.md) for setup, measurements and proxy limitations.

## 0.14.0 material-colour preview

`textured.py` indexes local UnityPy texture averages and supplies them to splat-weighted
previews. It provides three MCP tools and fallback and upscaling counts.
Street/hill now sample locally cached texture pixels; top reports per-material hit coverage
and native 1600×900 measured 8.773 s on PEI in the profiled local run.
CI run `46669782777` is green on 3.11 and 3.12.
See [RENDER.md](RENDER.md) for setup, measurements and limitations.

## Durum

- Repo: `triplessbaba-systems/unturned-map-editor-mcp`
- Son commit: `2b02774` + local `0.24.0` thumbnails
- Sürüm: `0.24.0`
- MCP: **68 araç**, test: **112 geçti + 1 atlandı** (U3DS ile 113), CI: **yeşil** (3.11 + 3.12)
- `out/` ve oyun assetleri repoda yok.

Çalışanlar: `Objects.dat` v9/v11/v12, `Trees.dat` v8, `Players.dat` v4,
heightmap sculpt/PNG, 8 katman splatmap, `Holes/*.bin`, `Paths.dat` +
`Roads.dat`, `Bounds.dat` + `Flags_Data.dat`, `Navigation_*.dat` okuma ve 4 m
kapsama ızgarası, yol boyu obje yerleşimi (`object_place_along_road`), kasaba
planlayıcı (`town_plan` / `town_apply`), tasarım görüşmesi (`map_questions` →
brief → `map_design` → `map_build`), pivot profili, sentetik harita,
top-down + 3D önizleme, `look_at_map` (MCP image content), `verify`, `doctor`.

## Prefab bounds (tamamlandı)

- UnityPy lisansı MIT; kuruldu.
- `Bundles/core.masterbundle` 112 MB; 1.233 asset'in **1.154**'ü için AABB
  çıkarıldı, 26 s.
- PEI'de 4.329 objenin **4.319**'unda gerçek sınır var; örnek çit 4,2×2,31×0,2 m.
- Eksik mesh referansları (Unity varsayılan kaynakları) atlanıyor; yalnızca
  collider'ı olan prefablar için Box/Sphere/Capsule/MeshCollider yedeği var.
- Mevsim eki (`_XMAS`, `_HW`) ve varyant numarası eşleşmeyince taban prefab
  deneniyor; eşleşme türü cache'te `match` alanında.
- `object_place` / `place_along_road` / kasaba / tasarım artık `min.y` tabanını
  zemine oturtuyor; `validate` bounds-zen farkını raporluyor.
- `prefabs.py`, `prefab_bounds_build`, `prefab_bounds(guid)`, `bounds`,
  `bounds-info`; testler 39.

## Command bus (tamamlandı, temel)

- `commands.py`: `capture` / `diff_states` / `restore` / `CommandHistory`.
- `edit_begin`, `edit_commit`, `edit_rollback`, `edit_undo`, `edit_redo`,
  `edit_history`.
- Her mutasyon aracı açık transaction yoksa kendi işlemini otomatik commit eder;
  böylece tek `object_place` bile geri alınabilir.
- Diff: obje ekle/sil/taşı, ağaç, spawn, yol, nav sınırı, arazi hücresi, splat
  ve delik karosu. Özet: `obje +22, agac +33, yol +2`.
- Undo/redo bellekte; kaydetmek için `save_map`. Yalnızca değişen koleksiyonlar
  kirli işaretlenir. 4 sentetik test.

Eksik: komutlar veri olarak saklanmıyor (replay için yeniden uygulanabilir
JSON komut listesi yok); undo yığını süreçle sınırlı.

## Road graph (temel tamamlandı)

- `roadgraph.py`: 24 adımlı polyline örnekleme; segment kesişmesi, uçnokta
  izdüşümü ve 1 m kümeleme ile düğüm/kenar grafiği.
- `road_graph` çıktısı: bileşenler, kavşaklar, ölü uçlar, 6–40 m yakın
  kaçırmalar, verilen noktaların yola uzaklığı. PEI: 23 yol, 22 bileşen,
  1 gerçek kavşak; vanilla yolların çoğu ayrı parça.
- `validate` yeni istatistikler: `road_components`, `road_junctions`,
  `road_dead_ends`, `road_near_misses`, `road_isolated`.
- `plan_connectors`: merkezleri MST ile bağlar; A* su/dik yamaç maliyetli,
  Douglas-Peucker 3–14 kontrol noktası. `road_connect(apply=true)` tek
  transaction'da ekler.
- `map_design` çok kasabalı planda bu bağlayıcıyı kullanır; 2 kasaba testi
  5 yol ve tek bileşen veriyor.

Eksik: kavşak görseli (intersection mesh/decal), köprü kuralları, `road_connect`
sonrası otomatik junction prop'u.

## Sıradaki işler

Tam plan: [docs/MASTER_PLAN.md](MASTER_PLAN.md).

1. **Hacimler/ışık/hava.** SafeZone, arena, su, sis, gün döngüsü.
2. **Gerçek bot yolu testi.** U3DS plugin/client ile yürüme.
3. **Kavşak görseli.** Spline kesişmelerine intersection mesh/decal.
4. **Harita boyutu.** Small/Medium/Large dönüşümü.
4. **Hacimler/ışık/hava.** SafeZone, arena, su, sis, gün döngüsü.
4. **Kavşak görseli.** Spline kesişmelerine intersection mesh/decal.

Bilinen sınır: 79 asset için bounds yok; çoğu oyun dosyasında prefabı olmayan
görev notu/kar varyantı. 10 PEI objesi bu yüzden pivot profiline düşüyor.

## Yarın ilk üç komut

```powershell
cd "C:\Users\sekir\OneDrive\Masaüstü\ker\ume"
$env:UNTURNED_U3DS = "C:\steamcmd\u3ds"
python -m pytest -q
python -m unturned_mcp.cli game-load PEI
```

Sonra yukarıdaki 2. adımdaki bundle listesiyle devam.

## Notlar

- `Senior-S/EditorHelper` incelendi; LGPL-2.1 olduğu için kodu kopyalanmadı.
  Yol boyu yerleşim davranışı bağımsız yazıldı.
- Navmesh üretimi hâlâ editörün işi; biz yalnızca okuyup kapsama denetimi
  yapıyoruz.
- Gerçek mesh/occlusion ve U3DS yükleme tamamlandı; bot yolu sırada.
