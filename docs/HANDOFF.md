# Handoff — 2026-11-30

## Durum

- Repo: `triplessbaba-systems/unturned-map-editor-mcp`
- Son commit: `83e3111 Add design interview and multi-town map builder`
- Sürüm: `0.10.0`
- MCP: **46 araç**, test: **37**, CI: **yeşil** (3.11 + 3.12)
- `out/` ve oyun assetleri repoda yok.

Çalışanlar: `Objects.dat` v9/v11/v12, `Trees.dat` v8, `Players.dat` v4,
heightmap sculpt/PNG, 8 katman splatmap, `Holes/*.bin`, `Paths.dat` +
`Roads.dat`, `Bounds.dat` + `Flags_Data.dat`, `Navigation_*.dat` okuma ve 4 m
kapsama ızgarası, yol boyu obje yerleşimi (`object_place_along_road`), kasaba
planlayıcı (`town_plan` / `town_apply`), tasarım görüşmesi (`map_questions` →
brief → `map_design` → `map_build`), pivot profili, sentetik harita,
top-down + 3D önizleme, `look_at_map` (MCP image content), `verify`, `doctor`.

## Sıradaki iş: prefab bounds

Tam plan: [docs/MASTER_PLAN.md](MASTER_PLAN.md). İlk paket P0-1.

Amaç: yerleşim ve doğrulamayı medyan pivot yerine gerçek mesh AABB'si ile
yapmak. `object_place` prefabın tabanını zemine oturtsun; `validate` "havada /
gömülü" kontrolünü gerçek sınırlarla yapsın.

### Denenen

`python -m pip install UnityPy` denendi, kullanıcı işlemi kesti. **UnityPy
kurulmadı**, repoda değişiklik yok. Bu not yazılırken durum temiz.

### Plan

1. **Lisans kontrolü.** UnityPy'nin lisansını doğrula. Copyleft ise MIT projeye
   bağımlılık olarak gömmek yerine opsiyonel `[bounds]` extra olarak tut;
   `prefabs.py` import hatasında pivot profiline düşsün.
2. **Bundle'ı bul.** Yaklaşık 1,4 GB masterbundle:
   ```powershell
   Get-ChildItem "C:\Program Files (x86)\Steam\steamapps\common\Unturned\Bundles" `
     -Recurse -Include *.unity3d,*.masterbundle |
     Sort-Object Length -Descending |
     Select-Object -First 10 FullName, @{n='MB';e={[math]::Round($_.Length/1MB,1)}}
   ```
3. **GUID → prefab adı haritası.** `Bundles/Objects/**/*.dat` içinden `GUID`,
   klasör adı ve varsa `Bundle_Override_Path`. Prefab adı genelde klasör adı
   (`AC_0`, `Fence_Wood_1`).
4. **UnityPy ile oku.** `env = UnityPy.load(bundle)`; `GameObject` nesnelerini
   gez, isimle eşleştir. `MeshFilter.m_Mesh.m_LocalAABB` + transform
   hiyerarşisini kök uzayına çevirip birleşik AABB üret.
5. **Önbellek.** `out/prefab_bounds.json`:
   `{guid: {"min": [x,y,z], "max": [...], "size": [...], "source": "..."}}`.
6. **Modül.** `unturned_mcp/prefabs.py`:
   `build_bounds(install, cache)`, `load_bounds(cache)`, `bounds_for(guid)`.
7. **Entegrasyon.**
   - `LevelMap.place(..., bounds=cache)`: `y = terrain - min.y * scale.y`
     (rotasyonsuz varsayım; döndürülmüş objede AABB yaklaşık).
   - `validate`: `bottom = pos.y + min.y * scale.y`; `bottom > terrain + 1`
     havada, `< terrain - 1` gömülü. Köprü/çatı istisnası için yine uyarı,
     hata değil.
8. **MCP/CLI.** `prefab_bounds_build`, `prefab_bounds(guid)`;
   `python -m unturned_mcp.cli bounds`.
9. **Test.** En az bir vanilla GUID için `size > 0`; sentetik bounds cache ile
   `place` sonrası `pos.y - terrain == -min.y * scale.y`; cache yokken pivot
   profiline düşüş.

### Riskler

- 1,4 GB bundle: tümünü belleğe almak yavaş/ram ağır. Filtreli/gecikmeli okuma
  veya yalnızca haritada kullanılan GUID'ler için tek seferlik çıkarım.
- Prefab adı çakışması; `Bundle_Override_Path` ve asset klasör yolu ile eşle.
- İç içe transformlar ve döndürülmüş child'lar; AABB'yi kök uzayında birleştir.
- Unity sürümü (2018.4 / 2021) ve UnityPy uyumu.
- Lisans.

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
