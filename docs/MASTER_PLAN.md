# Unturned Map Editor MCP — Master Plan

> Kuzey yıldızı: **AI bir haritayı sıfırdan tasarlayıp, kurup, doğrulayıp,
> oynanabilir hale getirip paketleyebilsin; insan sadece zevk kararlarını versin.**
>
> Bugünkü sürüm: `0.24.0` · 68 MCP aracı. Thumbnail için [THUMBNAILS.md](THUMBNAILS.md).

Bu plan, "AI harita yapabilsin" cümlesini mühendislik hedeflerine böler.
Her başlıkta neden, ne, nasıl, hangi araç ve kabul kriteri var.

---

## 1. "Her şeyi yapabilmek" ne demek

Bir harita üretim hattı yedi katmandan oluşuyor. AI'ın "her şeyi" yapabilmesi,
her katmanda en az bir aracının olması ve katmanlar arası sözleşmenin
kopmaması demek.

| Katman | İçerik | Bugün |
|---|---|---|
| L0 bayt | `.dat`, heightmap, splatmap, holes, navmesh, foliage | Kısmen |
| L1 varlık | obje, ağaç, yol, spawn, hacim, asset GUID | Kısmen |
| L2 dünya | sahne grafiği, bölgeler, komşuluk, kurallar | Zayıf |
| L3 tasarım | brief, plan, bölgeleme, yoğunluk, akış | Yeni |
| L4 doğrulama | yapısal, gezinilebilirlik, performans | Orta |
| L5 görme | dokulu render, ekran görüntüsü, eleştiri | Proxy |
| L6 oyun | headless yükleme, bot testi, yayın | Yok |

**Definition of done (ürün):** tek oturumda

```
brief → plan → build → validate → render → in-game load → package
```

ve sonuçta: 0 yapısal hata, %95 navmesh kapsaması, eksik asset yok, performans
bütçesi içinde, insan sadece "bu hoşuma gitmedi" diyor.

---

## 2. Bugünkü durum

Çalışanlar:

- `Objects.dat` v9/v11/v12, `Trees.dat` v8, `Players.dat` v4 okuma/yazma.
- Heightmap sculpt, 16-bit PNG import/export; 8 katman splatmap; holes.
- `Paths.dat` + `Roads.dat`; Bezier spline, yol boyu yerleşim.
- `Bounds.dat` + `Flags_Data.dat`; `Navigation_*.dat` okuma ve 4 m kapsama.
- `Level.hierarchy` su seviyesi ve karo materyalleri.
- 1.233 obje/ağaç asset'i, isimle arama.
- Pivot profili (575 asset), zemine oturtma, doğrulama.
- Sentetik harita, `verify`, `doctor`, top-down ve 3D önizleme, `look_at_map`.
- Tasarım görüşmesi, kasaba planlayıcı, çok kasabalı `map_build`.

Eksikler kısa liste: POI/loot, hacimler, ışık/hava, batching/culling,
harita boyutu, workshop paketleme, gerçek bot, asset thumbnail.

---

## 3. Yetenek matrisi

| Yetenek | Durum | Öncelik |
|---|---|---|
| Obje ekle/taşı/sil | ✅ | — |
| Ağaç ekle | ✅ | — |
| Oyuncu spawn | ✅ | — |
| Terrain sculpt / PNG | ✅ | — |
| Splatmap boyama | ✅ | — |
| Terrain holes | ✅ | — |
| Yol ekle/sil | ✅ | — |
| Zombi sınırı | ✅ | — |
| Navmesh okuma/kapsama | ✅ | — |
| Kasaba planı | ✅ | — |
| Tasarım soruları | ✅ | — |
| Prefab bounds / ayak izi | ✅ | — |
| Obje çarpışma profili | ❌ | P0 |
| Sahne grafiği + undo/diff | ❌ | P0 |
| Terrain sentezi / erozyon | ✅ (sentez; erozyon açık) | P1 |
| Yol grafiği / kavşak | ✅ (analiz + A*) | kavşak görseli P1 |
| Bölgeleme + parsel grameri | ✅ (radyal bölge; parsel açık) | P1 |
| POI / loot / spawn tabloları | ❌ | P1 |
| Foliage okuma/yazma | ✅ (info/scatter/clear/preview) | P1 |
| Hacimler (safezone, arena, su) | ❌ | P1 |
| Işık / sis / hava | ❌ | P1 |
| Batching / culling | ❌ | P1 |
| Harita boyutu / Level.dat | ❌ | P2 |
| Dokulu render | ✅ (materyal, mesh, alpha) | P0 |
| Headless oyun testi | ✅ (yükleme; bot açık) | P1 |
| Workshop paketleme | ✅ (klasör + preview + deps) | P2 |
| Asset thumbnail | ✅ (materyal dokusu + fallback) | P2 |
| Performans bütçesi | ❌ | P1 |
| Görsel eleştiri / rubric | ❌ | P1 |

---

## 4. Güncelleme paketleri

### P0-1 — Prefab bounds ve varlık grafiği

**Neden.** Bugün obje yüksekliği medyan pivotla tahmin ediliyor; bina ayak izi
tip adından (Large/Medium) geliyor. Gerçek mesh sınırı olmadan ne "havada"
kontrolü ne parsel yerleşimi kesin.

**Ne.** Masterbundle'dan her GUID için yerel AABB, dünya ayak izi, yükseklik,
pivot ofseti, çarpışma tipi ve materyal paleti. Thumbnail de aynı okuyucudan.

**Nasıl.** UnityPy ile `Bundles/**/*.unity3d` (veya masterbundle) açılır;
`GameObject` adı asset klasörüyle eşlenir; `MeshFilter`/`MeshRenderer` hiyerarşisi
kök uzayında birleştirilir. Sonuç `out/prefab_bounds.json`:
`{guid: {min, max, size, pivot, colliders, source}}`.

**Araçlar.** `prefab_bounds_build`, `prefab_bounds(guid)`, `asset_thumb(guid)`.
`object_place` otomatik olarak `min.y` tabanını zemine oturtur; `validate`
gerçek taban ile zemin farkını raporlar.

**Kabul.** Vanilla objelerin %95'inde bounds var; düz zeminde taban hatası
< 0,25 m; parsel çakışması gerçek ayak iziyle sıfır.

**Risk.** 1,4 GB bundle, bellek, Unity sürümü, UnityPy lisansı (opsiyonel
`[bounds]` extra).

---

### P0-2 — Sahne grafiği, işlem günlüğü, undo/diff

**Durum (0.12.0).** Temel geldi: `CommandHistory` her mutasyon öncesi durumu
kopyalıyor, commit'te diff çıkarıyor, undo/redo ve rollback yapıyor. Yalnızca
değişen koleksiyonlar kirli işaretleniyor. Eksik: komutların JSON olarak
saklanması ve yeniden oynatılması; undo yığını süreçle sınırlı.

**Neden.** Şu an `LevelMap` listeleri doğrudan mutasyona uğruyor. Ajan "geri al",
"şu planı uygula", "şu 20 objeyi taşı" dediğinde atomiklik ve geri dönüş yok.

**Ne.** Her düzenleme bir `Command` olur: `place_objects`, `move_objects`,
`set_height`, `paint`, `add_road`, `set_spawn`, `add_bound`. Komutlar
transaction içinde çalışır; `commit` diff üretir, `rollback` geri alır.

**Nasıl.** `CommandBus` + `MapState` (nesneler, ağaçlar, yollar, spawn, bounds,
terrain revision). Snapshot zaten var; komut günlüğü snapshot'a bağlanır.

**Araçlar.** `begin_edit`, `commit_edit`, `rollback_edit`, `diff_edit`,
`undo`, `redo`. Her mutasyon aracı `transaction_id` döndürür.

**Kabul.** 100 komutluk rastgele dizide undo/redo sonrası dosya baytları
başlangıca döner; diff `+312/-9/~4` gibi özet verir.

---

### P0-3 — Yol grafiği ve kavşaklar

**Durum (0.13.0).** Grafik ve bağlantı geldi: spline'lar 24 adımda örnekleniyor,
kesişme/uç birleşmesi/6 m yakınlık düğüm üretiyor; `road_graph` bileşen, kavşak,
ölü uç ve yakın kaçırma raporluyor. `road_connect` kasaba merkezlerini su ve dik
yamaçtan kaçınan A* ile bağlıyor; `map_design` bunu kullanıyor. Eksik: kavşak
görseli (mesh/decal), köprü/tünel bayrağı, şerit genişliği düzeltmesi.

**Neden.** Yollar şu an bağımsız spline listesi. Kavşak, bağlantı, köprü,
şerit genişliği ve "her kasaba bağlı mı" sorusu yok.

**Ne.** Düğüm/kenar grafiği: kavşak noktaları, kenar materyali, genişlik,
köprü/tünel bayrağı, bağlantı derecesi. `road_add` otomatik kavşak üretir.

**Nasıl.** Yol uçları 4 m içinde birleşirse tek düğüm; kavşakta iki spline
kesişimi; genişlik `Roads.dat` materyalinden; eğim > %12 ise uyarı; su üstünde
köprü bayrağı.

**Araçlar.** `road_graph`, `road_connect`, `road_junction`, `road_bridge`.
`town_plan` yolları grafiğe bağlar.

**Kabul.** Her kasaba merkezi grafikte birbirine bağlı; kavşak açısı ≥ 45°;
suda 20 m'den uzun desteksiz yol yok.

---

### P1-1 — Terrain sentezi, biyomlar, erozyon

**Durum (0.20.0).** `terrain_generate` island/hills/mountains/flat üretiyor;
beş oktavlı value/ridged noise, kıyı maskesi ve dört katmanlı biyom splatmap'i.
PEI kopyasında island seed 123, 16 karo, U3DS yükleme 0 hata. Erozyon, nehir ve
`terrain_flatten` henüz yok.

**Neden.** Şu an arazi şablon haritadan geliyor; "sıfırdan dağlık ada" üretmek
için heightmap'i dışarıda hazırlamak gerekiyor.

**Ne.** Seed'li prosedürel arazi: ada/kıta, dağ sırası, vadi, nehir, kıyı;
erozyon; biyom maskeleri; yol/kasaba için düzleştirme.

**Nasıl.** NumPy yükseklik alanı + çok oktavlı noise + hidrolik erozyon; kıyı
seviyesi `Lighting.dat` ile uyumlu; nehirler yol grafiğine bağlanır.

**Araçlar.** `terrain_generate(seed, style, size)`, `terrain_erode`,
`terrain_biome(mask)`, `terrain_flatten(points, radius)`.

**Kabul.** Aynı seed aynı heightmap; nehir aşağı akar; kasaba alanlarında eğim
< %8; kıyıda batık bina yok.

---

### P1-2 — Bölgeleme ve yerleşim grameri

**Durum (0.22.0).** `town_plan(zoning=True)` ticari çekirdek, konut halkası ve
sanayi/askeri dış halka üretiyor; binalar `zone` taşıyor. `map_design` varsayılan
açık. Park/otopark, parsel kuralları ve giriş yolları henüz yok.

**Neden.** `town_plan` ızgara benzeri parseller üretiyor. Gerçek kasaba;
merkez, konut, ticaret, sanayi, askeri bölge, park, otopark ve giriş yolları
ister.

**Ne.** Bölge karışımı (residential/commercial/industrial/military/park),
blok üretimi, parsel alt bölme, bina cephesi, arka bahçe, çit, sokak lambası,
elektrik hattı, araç park yerleri.

**Nasıl.** Yol grafiğinden bloklar; her blok bölge kuralına göre parsellere
bölünür; bina asset'i tema + boyut + cephe genişliğiyle seçilir; ayak izi
bounds'tan gelir (P0-1).

**Araçlar.** `settlement_plan(zones, blocks, seed)`, `lot_fill`,
`prop_scatter`, `power_line`.

**Kabul.** Parsel çakışması yok; her bina girişi yola bakıyor (30° tolerans);
bölge karışımı brief ile uyumlu; boş parsel oranı < %10.

---

### P1-3 — POI, loot ve spawn tabloları

**Neden.** Harita "boş" görünmemeli; oyuncu ne yiyecek, ne giyecek, nerede
zombi çıkacak bilmeli.

**Ne.** `Spawns/Items.dat`, `Zombies.dat`, `Vehicles.dat`, `Animals.dat`
okuma/yazma; spawn asset'leri; loot noktaları; askeri/sivil bölge loot
yoğunluğu; araç park noktaları.

**Nasıl.** Spawn tabloları GUID + ağırlık; POI'ler bina içi noktalara
yerleştirilir; yol kenarı araç cepleri; zombi bölgeleri `Bounds.dat` ile
hizalanır.

**Araçlar.** `spawn_tables`, `spawn_table_set`, `loot_scatter`, `vehicle_park`.
`validate` her POI'nin navmesh üzerinde olduğunu kontrol eder.

**Kabul.** Her yerleşimde en az bir loot kümesi; spawn tablosu toplam ağırlığı
1.0; araç noktaları yoldan 3–8 m içeride; %95 POI navmesh üstünde.

---

### P1-4 — Foliage

**Durum (0.21.0).** V1/V2 okuma/yazma, 32 m karo, asset tablosu, interleaved
transform+flag; `foliage_info`, `foliage_scatter`, `foliage_clear` ve
`render_textured(foliage=True)` billboard önizlemesi. PEI: 4.096 karo, 667.254
instance, 7 asset. Henüz biyom/mesafe maskesi ve tam mesh/LOD yok.

**Neden.** 43 MB `Foliage.blob` haritanın görsel yoğunluğunun yarısı. Şu an
sadece dosya olarak duruyor.

**Ne.** Blob okuma, chunk bazlı yoğunluk maskesi, ot/çiçek/çakıl dağıtımı,
yol/kasaba çevresinde seyreltme, LOD.

**Nasıl.** Chunk anahtarı + instance listesi; arazi biyom maskesi ve mesafe
maskesiyle çarpılır; yazma atomik.

**Araçlar.** `foliage_info`, `foliage_scatter(mask, density)`,
`foliage_clear(rect)`.

**Kabul.** Kasaba içi yoğunluk yol kenarında düşük, ormanda yüksek; toplam
instance bütçesi aşılmıyor; bozuk chunk yok.

---

### P1-5 — Hacimler, ışık ve hava

**Neden.** `Level.hierarchy` su hacmi, safezone, deadzone, arena, satın alma
ve efekt hacimlerini tutuyor. Işık ve sis de haritanın karakterini belirliyor.

**Ne.** Hacim ekle/sil/listele; su seviyesi; safezone/deadzone/arena;
`Lighting.dat` keyframe'leri; sis, güneş, ay; hava asset'i.

**Nasıl.** `Level.hierarchy` yazıcısı (formatted KV), `Lighting.dat` yazıcısı;
hacimler için tip + merkez + boyut + normalize yarıçap.

**Araçlar.** `volume_list`, `volume_add`, `volume_delete`, `lighting_get`,
`lighting_set`, `weather_set`.

**Kabul.** Su seviyesi ile `Lighting.dat` aynı; safezone içinde zombi
spawn etmiyor; gece görünürlüğü testte makul.

---

### P0-4 — Dokulu görsel döngü

0.14.0 adds a material preview, street/hill texture sampling, visible terrain
coverage and an MCP image loop. Real mesh rendering remains open. See [RENDER.md](RENDER.md).

**Neden.** Yazılım önizlemesi yerleşimi gösteriyor, materyali göstermiyor.
AI "güzel mi" sorusunu ancak gerçek render ile cevaplar.

**Ne.** Godot portunun headless screenshot yolu veya Unity headless; sabit üç
kamera (kuş bakışı, sokak seviyesi, tepe); PNG + kamera pozu; A/B karşılaştırma.

**Nasıl.** `unturned-godot` core okuyucuları ile masterbundle mesh/materyal;
headless render; görüntüyü MCP image content olarak döndür.

**Araçlar.** `render_textured(camera, size)`, `look_textured(camera)`,
`compare_views(a, b)`.

**Kabul.** 1600×900 PNG < 10 s; aynı kamera iki planda karşılaştırılabilir;
materyal yanlışları (pembe doku) görünür.

---

### P1-6 — Headless oyun kabul testi

0.18.0 adds simulated baked-navmesh A* and a PEI spawn-to-Charlottetown test.
This does not execute an in-game bot; see [PATH_TEST.md](PATH_TEST.md).

0.17.1 provides a map-load harness and hermetic fixtures. Real U3DS 1110390 was
installed on 2026-12-01; a generated `UME_AI` map loaded with 0 errors in 52.8 s.
The first run exposed and fixed an empty road-GUID bug in `Paths.dat`. Bot
traversal remains separate.

**Neden.** Dosya doğrulaması oyunun kabulünü garanti etmiyor.

**Ne.** U3DS (dedicated server) headless başlat, haritayı yükle, logları tara,
çıkış kodunu ve hataları raporla; bot ile spawn'dan kasabaya yürüme testi.

**Nasıl.** SteamCMD ile U3DS indir (CI cache); `+map` ile başlat; `Logs/*.log`
parse; 60 s timeout; hata varsa fail.

**Araçlar.** `game_load_test(map)`, `game_path_test(from, to)`.

**Kabul.** Üretilen harita 0 error ile yükleniyor; bot 5 dakikada hedefe
varıyor; navmesh'siz alanda "stuck" raporu.

---

### P2-1 - Yayın paketi

**Durum (0.23.0).** `package_map` klasörü kopyalıyor, 512×512 `Preview.png`,
`package.json` ve obje/ağaç bağımlılık raporu yazıyor. Steam upload, VDF ve
preview formatı henüz yok.

**Neden.** Harita bitince Workshop'a yüklemek ayrı bir iş.

**Ne.** `Config.json` bağımlılıkları, preview/icon, `English.dat`, sürüm,
changelog, Klasör yapısı; eksik asset raporu; paket boyutu.

**Araçlar.** `workshop_check`, `workshop_package`.

**Kabul.** Paket Curated/Workshop kurallarına uyuyor; eksik mod yok; preview
doğru boyutta.

---

## 5. Faz planı

| Faz | Süre | Çıktı | Çıkış kriteri |
|---|---|---|---|
| 0 | tamam | dosya katmanı, MCP, testler | 0.10.0 |
| 1 | 2 hafta | prefab bounds, command bus, diff | bounds %95, undo testi |
| 2 | 3 hafta | terrain sentezi, yol grafiği | seed'li ada, bağlı yollar |
| 3 | 3 hafta | bölgeleme, POI/loot, foliage | dolu kasaba, loot, ot |
| 4 | 2 hafta | dokulu render, headless test | PNG + 0 error load |
| 5 | 1 hafta | hacimler, ışık, hava | su/seviye uyumu |
| 6 | 1 hafta | workshop, dokümantasyon, sertleştirme | paket + yeşil CI |

Toplam: **12 hafta**. Paralel çalışılırsa 8 hafta.

---

## 6. Mimari hedefler

1. **Scene graph.** Her varlık `entity_id`, tip, transform, asset GUID, bounds,
   bölge. Listeler türetilmiş görünüm olur.
2. **Command bus.** Tüm mutasyonlar komut; commit diff, rollback, undo.
3. **Asset graph.** GUID → isim, tip, bounds, thumbnail, palet, mod kaynağı.
4. **Planner.** Brief → bölge/yoğunluk → kasaba/ yol planı → IR.
5. **Verifier.** Kural motoru: yapısal, gezinilebilirlik, performans, görsel.
6. **Renderer bridge.** Yazılım önizleme + dokulu render + oyun içi.
7. **Schema.** Her dosya için sürüm; yazıcı bilinmeyen sürümü reddeder.

---

## 7. Test ve CI

- **Hermetic:** sentetik harita; her format için round-trip.
- **Real data:** 10 stock map; `doctor`; bounds; navmesh.
- **Golden maps:** 3 referans harita; plan → build → validate aynı sonucu verir.
- **Property-based:** rastgele transform/plan; bölge ve bütünlük invariantları.
- **Headless:** U3DS yükleme + bot yolu (CI'da cache'li).
- **Visual:** sabit kameralar; PNG diff + insan rubric.
- **Performance:** obje sayısı, draw call, bellek, süre bütçesi.

---

## 8. Metrikler

| Metrik | Hedef |
|---|---|
| `validate` hatasız harita | %100 |
| Prefab bounds kapsaması | %95 |
| Navmesh kapsanan POI | %95 |
| Eksik asset | 0 |
| Headless load | 0 error |
| Bot stuck oranı | < %10 |
| 4.000 objeli harita build | < 60 s |
| İnsan düzeltme süresi | < 10 dk |

---

## 9. Riskler

| Risk | Etki | Azaltma |
|---|---|---|
| Masterbundle 1,4 GB | bellek/süre | filtreli, cache'li okuma |
| Unity sürüm farkı | bounds okunamaz | UnityPy + fallback pivot |
| Navmesh üretimi | oynanabilirlik | editör bake veya Recast→Unity |
| Görsel zevk | kalite | insan rubric + A/B |
| Oyun güncellemesi | format kırılır | sürüm kapıları, `doctor` |
| Lisans (UnityPy/EditorHelper) | yayın | opsiyonel bağımlılık, kod kopyalama yok |
| Performans | oyun deneyimi | bütçe + batching |

---

## 10. İlk 10 gün

1. **Gün 1–2:** UnityPy lisans/uyum kontrolü; bundle listesi; tek bir obje
   için AABB çıkarımı.
2. **Gün 3–4:** GUID→prefab eşlemesi; `prefab_bounds.json`; 100 obje testi.
3. **Gün 5:** `object_place` taban oturtma; `validate` gerçek bounds.
4. **Gün 6–7:** Command bus iskeleti; `begin/commit/rollback`; diff.
5. **Gün 8:** `road_graph` düğüm/kenar; kavşak tespiti.
6. **Gün 9:** `town_plan` yollarını grafiğe bağla; bağlantı testi.
7. **Gün 10:** Golden map; CI'ya bounds testi; sürüm 0.11.0.

---

## 11. Yapılmayacaklar

- Oyun assetlerini paketleyip dağıtmak.
- Editörün navmesh bake'ini birebir değiştirmek.
- "Tek tuşla AAA harita" vaadi. Araç üretir ve denetler; zevk kararı insanda.
- Lisansı uyumsuz kodu (EditorHelper, LGPL) kopyalamak.

---

## 12. Bugünkü öncelik

P0-1 (prefab bounds) **0.11.0** ile geldi; **0.13.1**'de 1.154 asset, PEI'de
4.319/4.329 obje, taban oturtma ve bounds doğrulaması çalışıyor.

P0-2 (command bus) **0.12.0** ile temel olarak geldi: transaction, diff,
undo/redo, 56 araç. Komutların veri olarak saklanması sonraya kaldı.

P0-3 (road graph) **0.13.0** ile temel olarak geldi: bileşen/kavşak/ölü uç
analizi ve A* bağlayıcı. Kavşak görseli ve köprü kuralları sonraya kaldı.

P0-4 (dokulu render) **0.14.0** ile geldi: gerçek materyal dokuları, street/hill
piksel örneklemesi, top materyal kapsaması ve MCP image döngüsü. Native 1600×900
tek render 8,77 s; eşzamanlı smoke yükünde 10,69 s.

P0-5 **0.15.1** ile mesh, kutu ve ağaç proksilerini ortak z-buffer'da çizer;
**0.16.0** cutout ve sıralı saydamlığı ekler.

P1-6 **0.17.1** ile gerçek U3DS yüklemesini doğruladı: `UME_AI` 0 hata, 52,8 s.
İlk denemede boş yol GUID'i `Paths.dat`'i bozuyordu; 16 sıfır bayt yazılarak
düzeltildi. Bot yolu açık.

Sıradaki iş:

1. **Hacimler/ışık/hava** — SafeZone, arena, su, sis, gün döngüsü.
2. **Gerçek bot yolu testi** — U3DS plugin/client ile yürüyüş.
3. **Harita boyutu** — Small/Medium/Large dönüşümü.

Yol grafiği kasaba planını ve parsel yerleşimini birbirine bağlar; command bus
artık bu değişiklikleri güvenle denemeyi sağlıyor.

---

## 13. Ek güncelleme fikirleri

Bunlar ana fazlara sığmayan ama ürünü "her şeyi yapabilen" seviyeye çıkaran
küçük/orta işler:

| Fikir | Değer |
|---|---|
| `.ume/brief.json` + `plan.json` kalıcılığı | Aynı haritaya sonraki oturumda kaldığı yerden devam |
| Senaryo kütüphanesi | survival / roleplay / arena için hazır başlangıç planları |
| AI eleştirmen | 3 render + ölçüm + rubrik: kompozisyon, yoğunluk, okunabilirlik |
| Harita diff/merge | İki harita arasında obje/terrain/yol farkı; geri alma |
| Mod bağımlılık yöneticisi | Eksik workshop modlarını ve GUID'leri raporlar |
| Performans bütçesi | Obje, draw call, foliage ve bellek üst sınırı |
| Batching / culling | `Level.hierarchy` + `Visibility.dat` ile statik batch ve culling |
| Harita boyutu | Small/Medium/Large dönüşümü; `Level.dat` yazımı (riskli) |
| Asset thumbnail tarayıcısı | AI'ın isimle değil görüntüyle seçmesi |
| Yerelleştirme | `English.dat`, harita adı/açıklaması, sunucu metinleri |
| Uydu görüntüsü | Gerçek bir görüntüden renk/arazi çıkarımı |
| Multiplayer tutarlılığı | Asset hash, eksik içerik, sürüm uyuşmazlığı |
| Zaman çizelgesi | Snapshot'lardan branch/undo geçmişi |
| Canlı önizleme | Yerel web sunucusu; tarayıcıda harita ve plan |
| İkinci ajan denetimi | Planı başka bir modele inceletip risk listesi alma |

Bu liste, ana planın yerine geçmez; P0/P1 paketleri bittikçe sırayla alınır.

