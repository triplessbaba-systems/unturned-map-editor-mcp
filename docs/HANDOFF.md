# Handoff — 2026-11-30

## Durum

- Repo: `triplessbaba-systems/unturned-map-editor-mcp`
- Son commit: `c3bd38e` (prefab bounds + cleanup)
- Sürüm: `0.12.0`
- MCP: **54 araç**, test: **43**, CI: **yeşil** (3.11 + 3.12)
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
- `Bundles/core.masterbundle` 112 MB; 1.233 asset'in **1.111**'i için AABB
  çıkarıldı, 24,8 s.
- PEI'de 4.015 yerleşik objenin gerçek sınırı var; örnek çit 4,2×2,31×0,2 m.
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

## Sıradaki iş: road graph

Tam plan: [docs/MASTER_PLAN.md](MASTER_PLAN.md). Sıradaki P0 paketi.

1. **Road graph.** Düğüm/kenar, kavşak, köprü, bağlantı kontrolü; `town_plan`
   yollarını grafiğe bağla. Her kasaba yola bağlı mı, ölü uç var mı?
2. **Dokulu render.** Godot portu veya Unity headless; sabit üç kamera.
3. **Headless oyun testi.** U3DS ile yükleme + bot yolu.
4. **Komut günlüğü.** Diff özetlerini `.ume/history.jsonl` gibi bir dosyaya
   yaz; oturumlar arası denetim.

Bilinen sınır: 122 asset için bounds yok (ornament, sokak lambası, icicle,
traffic light). Klasör adı eşleşmesi tutmayanlar; isim/`Bundle_Override_Path`
fallback'i ile kapatılabilir.

## Yarın ilk üç komut

```powershell
cd "C:\Users\sekir\OneDrive\Masaüstü\ker\ume"
python -m pip install UnityPy
python -m pytest -q
```

Sonra yukarıdaki 2. adımdaki bundle listesiyle devam.

## Notlar

- `Senior-S/EditorHelper` incelendi; LGPL-2.1 olduğu için kodu kopyalanmadı.
  Yol boyu yerleşim davranışı bağımsız yazıldı.
- Navmesh üretimi hâlâ editörün işi; biz yalnızca okuyup kapsama denetimi
  yapıyoruz.
- Dokulu render ve oyun içi kabul testi de sırada; prefab bounds'tan sonra.
