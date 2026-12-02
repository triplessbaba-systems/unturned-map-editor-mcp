# Unturned haritasını AI'a yaptırmak

**Sorunun kısa cevabı:** Evet, yapılabilir. Ama "AI dosyaları okuyup anlar, sonra ne yapacağını bilir" cümlesindeki üç adımın hiçbiri kendiliğinden olmuyor. Dosyalar binary. LLM'in onları okuması tek başına anlamak sayılmıyor. Anladıktan sonra "ne yapacağını bilmek" de tasarım zevki meselesi, format meselesi değil.

Bu yazı o üç boşluğu tek tek dolduruyor ve sonunda çalışan bir kanıt bırakıyor: bu oturumda Unturned'ün kendi kurulumundan PEI, Washington ve Russia haritalarını baytı baytına okudum, üçünü de sıfır artık baytla ayrıştırdım, aynı baytlarla geri yazdım ve üstünden harita görüntüsü çizdim.

---

## 1. Önce yanlış varsayımı düzeltelim

Önceki cevabımda "harita dosyaları düz metin" demiştim. **Yanlış.** Gerçek dosyalara bakınca ortaya çıkan tablo şu:

`Maps/PEI/Level/Objects.dat` 371.833 bayt ve ilk baytı `0x0C`, yani sürüm 12. İçinde tek bir okunabilir kelime yok. Aynı şey `Environment/Roads.dat`, `Spawns/Players.dat`, `Environment/Navigation_*.dat` ve `Landscape/` altındaki karolar için de geçerli. Haritanın *konfigürasyon* kısmı (`Config.json`, `Level.hierarchy`, `English.dat`) metin; *geometri ve yerleşim* kısmı binary.

Bu ayrım önemli, çünkü "AI dosyayı okur" cümlesini ikiye bölüyor:

- **Binary katman:** Bu katman parser'ın işi. Model 371 KB'lik bir float dizisini context'e alıp "anlamaz"; alsa da bir şey kazanmaz.
- **Anlam katmanı:** "Burada 4.329 obje var, 119 bölgeye dağılmış, su yüzeyi 25.6 m, şu köy şu koyun kuzeyinde." LLM'in çalışması gereken yer burası.

İnternette dolaşan bilgiler de güvenilir değil. Örneğin 57 Studios'un "Level File Management" sayfası `Level.dat`'ın isim, GUID, sis ve zorluk ayarlarını tuttuğunu yazıyor. Gerçek `Level.dat` **10 bayt**:

```
01 | AD 2B 90 04 01 00 10 01 | 02
^     ^                        ^
sürüm  SteamID (8 bayt)        boyut
```

İsim, GUID, sis yok. Level asset GUID'i `Config.json` içinde, açıklama `English.dat` içinde, sis `Lighting.dat` keyframe'lerinde. Yani bir AI'ın "önce dokümantasyonu okuması" yetmiyor; **kurulumdaki gerçek dosyaya bakması** gerekiyor. Bu oturumda yaptığım şey tam olarak buydu.

---

## 2. Harita gerçekte neyden oluşuyor

PEI'nin klasörünü açtığımızda çıkan tablo (boyutlar gerçek):

| Dosya | Boyut | Format | Ne tutuyor |
|---|---:|---|---|
| `Level.dat` | 10 B | binary | sürüm, yazar SteamID, harita boyutu |
| `Config.json` | 447 B | JSON | `Use_Legacy_Ground`, batching, level asset GUID'i |
| `Level/Objects.dat` | 371.833 B | binary v12 | 4.329 yerleştirilmiş obje |
| `Terrain/Trees.dat` | 93.175 B | binary v8 | 1.694 ağaç/kaya |
| `Landscape/Heightmaps/*` | 16 × 132.098 B | 257×257 BE uint16 | 4×4 karo, her karo 1024 m |
| `Landscape/Splatmaps/*` | 16 × 524.288 B | 256×256×8 bayt | 8 katmanlı zemin karışımı |
| `Landscape/Holes/*` | 8.193 B | 1 bit/hücre | oyulmuş mağara ağızları |
| `Environment/Navigation_0..18.dat` | 19 dosya | binary | pişirilmiş navmesh, bölge bölge |
| `Environment/Lighting.dat` | 268 B | binary | gün döngüsü keyframe'leri |
| `Environment/Nodes.dat` | 812 B | binary | safezone, deadzone, arena hacimleri |
| `Level.hierarchy` | 1,3 MB | metin (formatted KV) | su hacmi, hacimler, karo materyalleri |
| `Foliage.blob` | 43,5 MB | binary | çimen/çiçek instance'ları |

Bu tablodan çıkan üç şey var.

**Birincisi:** harita altı ayrı alt sistemden oluşuyor: arazi, objeler, yollar, spawn tabloları, hacimler, navmesh. Hepsi GUID ve koordinatla birbirine bağlı, her birinin kendi hata modu var.

**İkincisi:** en büyük dosya dekor: 43 MB `Foliage.blob` içinde PEI'de yüz binlerce çimen instance'ı var; portun README'sine göre Germany'de bu sayı 7,2 milyon. Bir AI'ın bunu "okuması" anlamsız; üretmesi de gereksiz. Çimeni elle koymazsın, kural yazarsın.

**Üçüncüsü:** asıl bilgi harita klasöründe değil. Objelerin *şekli*, pivotu, kapladığı alan `Unturned/Bundles` altındaki ~1,4 GB'lık masterbundle içinde. Harita klasörü sadece "şu GUID, şu koordinat, şu açı" diyor. Yani "objeyi yere oturt" demek için önce prefab'ın nerede bittiğini bilmen gerekiyor. Bu, işin en çok küçümsenen kısmı ve ileride geri döneceğim.

### `Objects.dat`'ın tam yapısı

Bunu tahmin etmiyorum; dosyayı ayrıştırıp uzunluğu tutturdum. Sürüm 12'nin kayıt düzeni:

```
başlık   : uint8 sürüm (=12), uint32 availableInstanceID
gövde    : 64×64 bölge; her bölge uint16 adet
kayıt    : Vector3 pozisyon        (12 B)
           Vector3 Euler açı       (12 B, derece)
           Vector3 scale           (12 B)
           uint16 legacy ID        ( 2 B)
           GUID                    (18 B: uint16 uzunluk + 16 B)
           uint8 placementOrigin   ( 1 B)
           uint32 instanceID       ( 4 B)
           GUID materyal paleti    (18 B)
           int32 palet index       ( 4 B)
           bool culling izni       ( 1 B)
```

Toplam **84 bayt/kayıt**. Kontrol:

```
5 (başlık) + 4096×2 (bölge sayıları) + 4.329×84 (kayıt) = 371.833
```

Dosyanın tam boyutu bu. Artık bayt **sıfır**. Aynı kodla Washington 5.271, Russia 15.282 objeyi yine sıfır artıkla okudu. Yani format çözüldü, tahmin değil.

Buradaki tuzaklar, bir yazıcı yazmaya kalkınca ortaya çıkacak olanlar:

- **GUID 16 bayt değil, 18 bayt.** Başındaki `uint16` uzunluk öneki. Bunu atlarsan tüm dosya kayar; benim ilk denemem tam olarak böyle çöktü.
- **`availableInstanceID` obje sayısı değil.** 4.777 yazıyor, obje 4.329. Aradaki fark silinmiş objelerin artığı. Yazarken bu sayacı düşürürsen yeni objeler eski ID'leri tekrar kullanır.
- **Bölge ızgarası pozisyondan türetilir.** Objeyi taşıdığında yeni bölgeye yeniden koyman gerekir; yoksa akış (streaming) yüklerken obje kaybolur.
- **Bilinmeyen alanlar korunmalı.** `placementOrigin`, palet GUID'i, culling izni. Bunları "ben yazmıyorum" diye sıfırlarsan harita bozulmaz ama editörün bazı davranışları değişir. Round-trip testi bunun için var.

### Arazi matematiği

Karo başına 1.024 m, 257×257 örnek, dikey aralık 2.048 m ve **eksen takası** var:

```
worldX = tileX * 1024 + hy / 256 * 1024
worldY = -1024 + height * 2048
worldZ = tileY * 1024 + hx / 256 * 1024
```

Yani heightmap'in `x` ekseni dünyada `Z`, `y` ekseni dünyada `X`. Bunu bir kere yanlış yaparsan ada aynaya döner, kimse fark etmez ta ki bir yol virajı ters yöne kıvrılana kadar. Benim ilk çizimimde karolar transpoze oldu ve ada kare kare kaydı; düzeltince PEI'nin ortasındaki lagün ortaya çıktı.

Deniz seviyesi araziden gelmiyor ve iki ayrı yerde duruyor: `Environment/Lighting.dat` içinde `SeaLevel` (yüzey = `SeaLevel × 256`) ve `Level.hierarchy` içindeki `Is_Sea_Level` hacminin tepe noktası (`Y + Scale_Y / 2`). PEI'de ikisi de aynı sayıyı veriyor: **25.600** ve **25.601**. Hacmin *merkezi* 10.31; onu yüzey sanırsan kıyıyı yanlış çizersin. Ben ilk denemede 0 kabul ettim, PEI'nin bütün kıyısını kara çizdim; ikinci denemede merkezi kullandım, ada fazla şişti. Üçüncüde iki kaynağı karşılaştırınca lagün ve adacıklar yerine oturdu.

---

## 3. "Anlamak" dört katman demek

Bir haritayı AI'a yaptırmak isteyen herkes aynı hatayı yapıyor: en üstteki niyet ile en alttaki bayt arasında doğrudan köprü kurmaya çalışıyor. "Şuraya bir kasaba kur" deyip modelden `.dat` çıktısı beklemek, "şu oyunu yaz" deyip makine kodu beklemek gibi.

Doğru ayrım şu:

| Katman | İçerik | Kim yapar |
|---|---|---|
| L3 niyet | "kuzeyde balıkçı köyü, güneyde askeri üs, aralarında virajlı yol" | insan + LLM |
| L2 anlam | bölge grafiği, yol ağı, obje kümeleri, spawn yoğunluğu | LLM + kural motoru |
| L1 yapı | bölge ızgarası, transformlar, GUID'ler, sürüm alanları | deterministik kod |
| L0 bayt | little-endian float, uint16 uzunluk öneki, bool | deterministik kod |

LLM L3 ve L2'de iyi. L1'de ancak şema verilirse idare eder. L0'da **hiç** güvenilir değil; orada bir tek yanlış bayt 371 KB'lik dosyayı çöp yapar ve hata mesajı da alamazsın.

Bu yüzden doğru benzetme **derleyici**:

```
tasarım planı  →  sahne modeli (IR)  →  yazıcı (compiler)  →  dosyalar
                        ↑                     ↓
                   doğrulayıcı  ←  render (göz)  ←  asset veritabanı (kelime dağarcığı)
```

Kimse LLM'e makine kodu yazdırmıyor; kaynak kod yazdırıp derliyor, sonra test ediyor. Burada "kaynak kod" senin sahne modelin, "derleyici" senin yazıcın, "test" doğrulayıcı ve render.

---

## 4. Multi-editor yolu neden tuzak

GitHub'da gördüğün o projeler muhtemelen editörün state'ini ağ üzerinden senkronize eden client yamaları. Çalışma biçimleri şu: editörde bir insan obje taşıyor, mod bunu diğer client'lara yolluyor. Yani bir uzaktan kumanda.

Bu yolun üç somut problemi var:

1. **Verim.** Her işlem çalışan Unity client'ın ana thread'inden geçer. 4.329 objeyi tek tek koymak, kare başına bir işlemle dakikalar sürer. Dosya yazıcısı aynı işi milisaniyede yapar.
2. **Kırılganlık.** Editörün private metodlarına Harmony ile giriyorsun. Her Unturned güncellemesinde kırılır. Dosya formatı ise sürüm numarası taşıyor; şu an geçerli sürüm 12 ve değiştiğinde numara artıyor, yani yazıcın sürümü kontrol edebiliyor.
3. **Durum.** Harita, çalışan bir oyunun belleğinde. Oyun kapalıyken hiçbir şey yapamazsın. Oysa AI'ın en verimli çalıştığı zaman, oyun kapalıyken toplu üretim yaptığı zaman.

Ama bu yolu tamamen çöpe atma. Onun verdiği tek şey var: **gerçek görüntü**. Kendi render'ın senin modelinin resmi; oyunun render'ı gerçeğin. Navmesh'i de ancak oyunun editörü pişirebiliyor. Yani multi-editor'ı temel alma, **son adımda görsel hakem** olarak kullan.

---

## 5. Doğru mimari

MCP burada sadece taşıyıcı. Aynı işi CLI ile de yaparsın. MCP'nin faydası, araç şemasını modele standart biçimde vermesi ve modelin hangi aracı ne zaman çağıracağını görmesi.

### Araç yüzeyi

Modelin göreceği araçlar **niyet** seviyesinde olmalı:

```
map.list()                      → kurulu haritalar
map.open(path)                  → özet: boyut, sınırlar, deniz seviyesi, eksik assetler
map.summary()                   → sayımlar, bölge dağılımı, sürümler

terrain.get(rect, res)          → yükseklik ızgarası
terrain.sculpt(brush, points)   → raise / lower / smooth / flatten
terrain.paint(layer, points)    → splat katmanı
terrain.holes(points, on)       → mağara ağzı

object.search("ahşap çit")      → GUID listesi (asset DB'den)
object.place(guid, transforms)  → toplu yerleştirme, zemine oturtma
object.query(rect | guid)       → mevcut objeler
object.move(ids, delta)         → taşıma + bölge yeniden kovalama
object.delete(ids)

road.add(points, width, asset)  → Bezier spline
spawn.set(type, points, table)  → oyuncu/zombi/araç/item
volume.add(type, center, size)  → safezone, deadzone, arena

render.preview(camera, size)    → PNG
validate(rules)                 → bulgular: havada, gömülü, çakışan, harita dışı, çözülemeyen GUID
snapshot.create() / restore(id) → geri alma
apply(plan)                     → atomik yazma + diff
```

Tasarım kuralları:

- **Model asla ham bayt görmez.** `place` çağrısı `[x,y,z]` alır, 84 baytlık kaydı kendisi üretir.
- **Her mutasyon bir diff döner.** "312 obje eklenecek, 4 taşınacak, 9 silinecek." Model bunu görmeden uygulamamalı.
- **Yazma atomik.** Önce geçici klasöre yaz, doğrula, sonra takas et. Editörde her işlem geri alınamıyor; kaydetmeden çıkınca da kayboluyor. Snapshot senin undo'n olacak.
- **Snapshot.** Klasörü git ile sürümlemek en pratiği; 371 KB'lik binary dosyalar diff'lenmez ama snapshot'lanır.
- **Idempotent yazıcı.** Aynı plan iki kez uygulanınca aynı baytlar çıkmalı.

### Asset veritabanı: kelime dağarcığı

Model "ahşap çit" diyebilmeli, GUID ezberlememeli. Bunun için `Bundles/**/*.dat` ve workshop klasörlerini tarayıp şu indeksi çıkarman gerekiyor:

```
GUID → isim (English.dat), tip (Object/Resource/Vehicle), kategori,
        legacy ID, masterbundle yolu, prefab bounds, materyal paleti
```

Bu indeks olmadan AI kör: elinde 4.329 GUID var ama hangisi ev, hangisi kaya, hangisi çit bilmiyor. Bu, projenin en değerli ve en az konuşulan parçası.

### Göz: render

Metin ajanı estetik yargılayamaz. İki katmanlı çözüm:

1. **Top-down ortho preview.** Heightmap'ten hillshade, objeler nokta olarak. Oyun gerekmez, saniyede üretir, yerleşim hatalarını (yolun suya girmesi, köyün yamaca sıkışması) anında gösterir. Bu yazının sonundaki görüntüler bu.
2. **Gerçek render.** Godot portunun headless screenshot yolu (`SCREENSHOT_PATH=... --resolution 1600x900`) tam bu iş için var: haritayı gerçek mesh ve materyallerle çizip PNG veriyor. Alternatif, editöre küçük bir screenshot endpoint'i koymak.

İkincisi olmadan "güzel mi" sorusuna cevap yok. Birincisi olmadan da her denemede 40 saniye beklemek zorundasın.

---

## 6. Zor kısımlar, risk sırasına göre

Buraya kadar her şey "yapılır" görünüyor. Şimdi gerçekten can yakan yerler.

### 6.1 Navmesh: dışarıdan üretilemez

PEI'de 19 ayrı `Navigation_*.dat` var; bunlar Unity'nin pişirdiği navmesh'in bölge bölge dökümü. Format okunabiliyor, port bunu yapıyor ve hatta üstünde "şurada kopukluk var" diye hata analizi yapıyor. Ama **üretmek** başka iş: doğru geometri, doğru agent yarıçapı, doğru bölge sınırları, doğru bağlantılar.

Sonuç: AI'ın ürettiği haritada zombilerin yürümesini istiyorsan son adımda editörde navmesh pişirmen gerekiyor. Bu tek başına "tamamen otomatik, el değmeden oynanabilir harita" fikrini bitiriyor. Gerçekçi hedef "AI üretir, editörde tek tuşla navmesh" olmalı.

### 6.2 Prefab pivotu: "havada mı" sorusunun cevabı yok

Naif doğrulama şu: objenin Y'si ile zeminin Y'sini karşılaştır, 2 m'den fazla fark varsa havada. Bunu PEI'de çalıştırdım: 4.329 objenin **869'u** "havada" çıktı. Ama bunların çoğu köprü, çatı, iskele, yığılmış kasa. Çünkü prefab'ın pivotu her zaman tabanında değil.

Ölçtüğüm dağılım (obje Y'si eksi zemin Y'si, metre):

| Harita | p5 | medyan | p95 |
|---|---:|---:|---:|
| PEI | -2,41 | 0,20 | 14,64 |
| Washington | -0,11 | 0,26 | 9,79 |
| Russia | -13,18 | 0,29 | 60,62 |

Russia'da objelerin %5'i zeminin 13 m *altında*, %5'i 60 m *üstünde* ve bu tamamen normal. Demek ki "havada obje" tespiti için prefab'ın gerçek sınır kutusu şart. O da 1,4 GB'lık masterbundle'ı açmayı gerektiriyor. Bu, işin en büyük gizli maliyeti.

### 6.3 Asset kayması

Harita sadece GUID taşıyor. Workshop modu kaldırıldıysa obje sessizce kaybolur; hata vermez, sadece görünmez. AI'ın ürettiği haritada kullandığı her GUID'in kurulu olduğunu doğrulaması ve eksikleri raporlaması gerekir. "Sessiz kaybolma" bir doğrulayıcının yakalayabileceği en değerli hata sınıfı.

### 6.4 Zevk

Bu yazının en kısa maddesi ama en büyük riski. Model, "bu köyün silueti iyi mi, yol gözü yoruyor mu, oyuncu nereye bakacak" sorularını metinden cevaplayamaz. Ekran görüntüsü verse bile insan tasarımcı seviyesinde kompozisyon kurması bugünkü modellerde yok. Bu yüzden ürün **"AI level compiler + critic"** olmalı: üretir, doğrular, alternatif sunar; son kararı insan verir.

### 6.5 Sürüm kayması

Format sürüm numaralı ve dallanmış: `version > 8`, `version >= 11`, `version >= 12` gibi kapılar var. Bir gün 13 gelir. Yazıcın bilmediği sürümü **reddetmeli**, tahmin ederek yazmamalı. Ayrıca editör açıkken dosya kilitli; yazıcı bunu kontrol etmeli.

### 6.6 Ölçek

Germany'de 7,2 milyon foliage instance'ı var. Her şeyi belleğe alan bir araç bellek sınırına dayanır. Tasarım "bölge bölge yükle, gerektiğinde boşalt" olmalı. Aksi halde prototip güzel çalışır, gerçek haritada patlar.

---

## 7. Yol haritası ve kabul kriterleri

Süreler tek kişi + AI için kaba tahmin.

**Faz 0 — Oku ve göster (tamamlandı, ~1 gün).**
Kabul: üç harita sıfır artık baytla ayrışsın; top-down görüntü oyunun kendi `Map.png`'siyle aynı coğrafyayı göstersin. Bu yazının sonunda kanıtı var.

**Faz 1 — Yaz ve round-trip (Objects.dat ayağı tamam, ~1 gün; kalanı 3-5 gün).**
Kabul: PEI'yi oku, hiçbir şeyi değiştirmeden yaz, çıktı bayt bayt aynı olsun. Bu oturumda `Objects.dat` için geçti: PEI 371.833, Washington 450.961, Russia 1.291.885 bayt, üçü de **bayt bayt aynı**. Kalan: `Trees.dat`, arazi karoları, yollar, spawn tabloları ve asıl kritik olan oyun testi — tek bir objenin yerini değiştir, oyunda aç, obje yeni yerinde dursun, geri kalan 4.328 obje yerinde kalsın.

**Faz 2 — Anlamlı işlemler + doğrulayıcı (~1-2 hafta).**
Kabul: `place`, `move`, `delete`, `road.add`, `spawn.set` çalışsın; `validate` en az şu sınıfları yakalasın: çözülemeyen GUID, harita dışı, aynı yerde çakışan, zemine göre şüpheli yükseklik, bölge dışı obje.

**Faz 3 — Asset veritabanı (~2-4 gün).**
Kabul: "köy evi", "çit", "kaya" gibi sorgular GUID döndürsün; her GUID'in tipi ve bounds'u olsun. Bu adım 6.2'yi de çözer.

**Faz 4 — Göz (~1 hafta).**
Kabul: tek komutla 1600×900 PNG; aynı kamera açısından iki farklı planın görüntüsü alınabilsin. Bu, "AI kendi işini görsün" eşiği.

**Faz 5 — Navmesh (~1-3 hafta, belirsiz).**
Seçenekler: editörde elle pişirme (en güvenli), Unity'yi headless çalıştırıp pişirme (kırılgan), Recast ile kendi navmesh'ini üretip Unity formatına çevirme (en zor). Bu faz olmadan harita "gezilebilir" olur, "oynanabilir" olmaz.

Toplam: dolu dolu 1,5-2 ay. MVP (Faz 0-2) 2-3 hafta.

---

## 8. Bu sistem neyi gerçekten iyi yapar

Abartmadan:

- **Heightmap'ten arazi.** Elindeki DEM'i, resmi veya konsept çizimi doğrudan terrain'e çevirmek. AI'ın en güçlü olduğu yer burası; iş matematik.
- **Yol ağı.** Nokta listesinden Bezier spline, araziye oturtma, viraj yumuşatma, köprü kararı. Kurallı iş.
- **Obje serpiştirme.** "Yol kenarına 8 m aralıkla çit, köy içine 3-5 katlı binalar, ormana seyrek ağaç" gibi kuralları binlerce objeye uygulamak. İnsanın saatlerini alan, modelin saniyesini alan iş.
- **Spawn dengeleme.** Yürüme mesafesi, görüş hattı, loot yoğunluğu gibi ölçülebilir kriterlerle tablo üretmek.
- **Mevcut haritayı remix.** PEI'yi al, yol ağını değiştir, köyleri taşı. Sıfırdan yapmaktan çok daha güvenilir.
- **Doğrulama.** 15.282 objeyi gözle kontrol etmek yerine "şu 37 obje şüpheli" listesi almak.

Neyi yapamaz:

- "Şu tepeye güzel bir kasaba kur." Estetik karar.
- Oynanış ritmi, pacing, keşif duygusu.
- Navmesh'siz oynanabilirlik.
- Mod bağımlılığı olmadan eksiksiz harita.

---

## 9. Hukuk tarafı, kısa

Formatı okuyup yazmak serbest; tersine mühendislik mod yazmak için yaygın ve SDG'nin mod desteğiyle çelişmiyor. Dikkat edilecekler: oyunun assetlerini (masterbundle, `Assembly-CSharp.dll`, sesler) paketin içine koyup dağıtma. Ürettiğin harita dosyaları senin; ama içindeki GUID'ler oyunun/modların assetlerine işaret eder, o yüzden haritayı açan kişinin oyunu ve gerekli modları kurulu olmalı. Workshop'a yüklerken de bağımlılıkları `Config.json` üzerinden doğru bildirmen gerekir.

---

## 10. Kanıt: bu oturumda ne yapıldı

Makinede Unturned kuruluydu (`C:\Program Files (x86)\Steam\steamapps\common\Unturned\Maps\...`). Formatı çözmek için tek bir açık kaynak referans kullandım: `jlucaso1/unturned-godot` (MIT), Unturned'ün kendi `River.cs` ve `LevelObjects.cs` okuyucularının portu. Sonra kendi parser'ımı yazdım ve gerçek dosyalarla sınadım.

**Parser:** `tools/levelprobe.py` (563 satır, sadece numpy + Pillow; okuyucu + v12 yazıcı + render).

**Çalıştırma:**

```
python tools/levelprobe.py "C:\...\Unturned\Maps\PEI" out\PEI --roundtrip
```

`--roundtrip` dosyayı okur, bellekte yeniden kurar, geçici bir yola yazar ve orijinalle karşılaştırır.

**Sonuç (üç harita, aynı kod):**

| Harita | Boyut | Obje | Artık bayt | Ağaç | Su yüzeyi | Round-trip |
|---|---:|---:|---:|---:|---:|---|
| PEI | Medium | 4.329 | 0 | 1.694 | 25,6 m | bayt bayt aynı (371.833 B) |
| Washington | Medium | 5.271 | 0 | 6.689 | 25,6 m | bayt bayt aynı (450.961 B) |
| Russia | Large | 15.282 | 0 | 12.321 | 25,6 m | bayt bayt aynı (1.291.885 B) |

Su yüzeyi üç haritada da 25,6 m çünkü `Lighting.dat`'taki oran 0,1 ve `0,1 × 256 = 25,6`. `Is_Sea_Level` hacimlerinin *merkezleri* ise farklı: 10,31 / -3,59 / 12,25. Yani merkez haritaya göre değişiyor, tepe sabit; kutular farklı derinlikte. Bu, "tek bir doğru kaynak var" varsayımının neden yanlış olduğunun en net örneği.

Round-trip artık dört dosya ailesinde: `Objects.dat` (v9/v11/v12), `Trees.dat` (v8), `Spawns/Players.dat` (v4) ve heightmap karoları. Ağaç, spawn ve arazi yazıcıları da bayt bayt tutuyor; ayrıntılı tablo `docs/FORMAT.md` içinde.

**Üretilen görüntüler** yerelde `out/` altında oluşuyor ve depoya girmiyor:

- `out/PEI/objects_overlay.png` — 16 karo, 4.329 obje, 1.694 ağaç
- `out/Washington/objects_overlay.png` — 5.271 obje
- `out/demo/before.png` / `after.png` — düzenleme öncesi/sonrası

**Ham raporlar:** `out/PEI/report.json`, `out/Washington/report.json` (yerel üretim).

Bu üç dosya, "AI dosyaların mantığını okuyup anlayabilir mi" sorusunun cevabını tahmin olmaktan çıkarıyor: anladı, çünkü bayt bayt tutturdu.

---

## 11. Sonuç

Format bir oturumda çözüldü. Asıl engel **temsil ve geri bildirim**: haritayı modelin anlayacağı bir sahne grafiğine çevirmek ve ona kendi işini görebileceği bir göz vermek.

İkinci engel **zevk**. O da çözülmez, ancak yönetilir: insan son kararı verir, AI alternatif üretir ve doğrular.

Üçüncü engel **navmesh ve prefab geometrisi**. Bunlar "son %20" gibi görünüp işin %80'ini yiyen kısımlar.

Buna göre doğru ürün tanımı şu:

> AI, haritanın kaynak kodunu yazar; derleyici onu Unturned'ün dosyalarına çevirir; doğrulayıcı ve render denetler; insan beğenir.

"AI haritayı yapar" cümlesi bu haliyle doğru. "AI haritayı tasarlar" cümlesi bugün için fazla iyimser.

---

## 12. Analizden sonra: çalışan sürüm

Bu metin yazıldıktan sonra `unturned_mcp/` yazıldı. 68 araçlı bir MCP sunucusu, 112 test ve iki demo var.

**Demo 1 — mevcut harita:** PEI kopyasında 4.329 obje → 24 çit eklendi → 3 obje taşındı → 2 obje silindi → 4.351. Kaydedildi, yeniden açıldı, sayı yine 4.351. `validate`: 0 bölge hatası, 0 çakışan ID, 0 eksik asset.

**Demo 2 — sıfırdan harita:** PEI şablonundan objeler/ağaçlar temizlendi, 90 m yarıçapta 20 m'lik tepe yapıldı, 60 çam dikildi, 16 çit çekildi, spawn tepeye kondu. Kaydedilen haritada `validate` tamamen temiz: 16 obje, 60 ağaç, 1 spawn, 0 eksik asset, 0 su içi spawn, 0 pivot sapması.

**Round-trip durumu:** `Objects.dat` (4.329 obje), `Trees.dat` (1.694 ağaç), `Spawns/Players.dat` (22 spawn) bayt bayt aynı geri yazılıyor. Arazi PNG export → import → save döngüsü 16/16 karoyu bayt bayt koruyor. Kurulu 10 haritanın hepsinde `Objects.dat` round-trip tutuyor; bu, sürüm 9, 11 ve 12'yi kapsıyor.

**Splatmap:** PEI'nin 16 karosunda 8 katmanlı materyal listesi okunuyor; bir noktaya çim boyamak komşu ağırlıkları normalize ediyor ve 15 dokunulmamış karo bayt bayt aynı kalıyor. Yeni haritada zemin artık sadece şablonun rengi değil.

**Pivot profili:** 7 resmi haritadan 575 asset için "zemine göre normal yükseklik" çıkarıldı. PEI'de 4.329 objenin 26'sı sapmış görünüyor (%0,6). +30 m kaydırılan bir elektrik direği profilde yakalandı ve `object_snap_ground` ile yerine oturtuldu. Prefab bounds olmadan "havada mı" sorusuna verilebilecek en dürüst cevap bu.

**Göz:** `render_view` perspektif bir yazılım renderer'ı: heightmap'i ışın izleyerek araziyi, suyu, sisi, obje kutlelerini, ağaçları ve spawn'ları çiziyor. `look_at_map` aynı görüntüyü MCP'de **image content** olarak döndürüyor; ajan dosya yolu değil piksel alıyor. Oyunun materyalleri yok, ama haritanın üç boyutlu duruşu artık görünür. `verify` komutu sentetik haritada kur → düzenle → kaydet → aç → doğrula → iki görünümü çiz zincirini tek komutta çalıştırıyor.

**Yollar:** `Paths.dat` v6 (23 yol) ve `Roads.dat` (10 materyal) PEI'de bayt bayt round-trip ediyor. `road_add` Catmull-Rom benzeri tangentlerle Bezier spline üretiyor; `road_delete` siliyor. Top-down önizlemede yollar çiziliyor.

**Zombi sinirlari:** `Bounds.dat` (19 sinir) ve `Flags_Data.dat` (20 kayit; biri yetim) bayt bayt round-trip ediyor. `nav_add` XZ merkez + boyutla yeni zombi bolgesi aciyor; `validate` oyuncu spawn'larinin hicbir sinirin icinde olmadigini yakaliyor.

**Delikler:** `Landscape/Holes/*.bin` 1 bit/hucre; `terrain_hole` 4 m'lik hucrelerde magara agzi aciyor veya kapatiyor. Dokunulmayan karolar bayt bayt ayni kaliyor; top-down onizlemede delikler koyu gorunuyor.

**Navmesh:** `Environment/Navigation_*.dat` (RecastGraph, Int3 milimetre) cozuluyor: PEI'de 19 flag, 42.642 ucgen. XZ kapsama izgarasi 4 m hucreyle cikariliyor; `navmesh_coverage` bir noktanin pişirilmiş ağın uzerinde olup olmadigini soyluyor ve `validate` spawn'lari buna gore uyariyor. Uretim hala editorde; okuma ve denetim artik bizde.

**Yol boyu yerlesim:** `object_place_along_road` yolun Bezier spline'ini yay uzunluguna gore ornekliyor; objeleri merkez cizgiden `offset` kadar yana, iki tarafli veya tek tarafli, yol tangentine gore dondurerek diziyor. `scale_jitter` ile deterministik boyut cesitliligi veriyor. Sentetik testte 588 m'lik duz yolda 20 m aralikla 58 obje, ±6 m yan offset ve 90° yaw uretildi.

**Kasaba planlayici:** `town_plan` saf bir JSON plan uretiyor: ana yol + capraz yol, yol boyunca iki tarafli parseller, parsellerde yolа bakan binalar (0/90/180/270 yaw), sokak lambalari, cevre agaclari, spawn ve zombi siniri. Ayni seed ayni plani veriyor. `town_apply` plani uyguluyor; ajan plani once inceleyip degistirebiliyor, sonra uyguluyor. Sentetik testte 18 bina, 14 lamba, 48 agac, 2 yol; kaydedip acinca 32 obje, 48 agac, 2 yol, dogrulama temiz.

**Tasarim gorusmesi:** `map_questions` ajanin kullaniciya sormasi gereken sorulari donduruyor: survival/roleplay/arena, tema, olcek, oyuncu sayisi, yerlesim sayisi, yogunluk, agac, kiyi/ic bolge, sablon. `map_design` brief'i cok kasabali plana ceviriyor; `map_build` temizleyip uyguluyor. MCP `design_map` prompt'u bu akisi hatirlatiyor. Yani ajan harita yapmadan once "ne tur bir harita istiyorsun" diye soruyor.

**Prefab bounds:** `core.masterbundle` UnityPy ile okunuyor; 1.233 asset'in 1.154'ü icin yerel AABB cikti. PEI'de 4.329 objenin 4.319'unda gercek sinir var. `object_place` artik medyan pivot yerine prefabin `min.y` degerini zemine oturtuyor; `validate` taban-zemin farkini gercek bounds ile raporluyor.

**Command bus:** her mutasyondan once hafiza durumu kopyalaniyor; commit obje/agac/spawn/yol/sinir/arazi farkini ozetliyor. `edit_undo` ve `edit_redo` tek adimda geri aliyor; yalnizca degisen koleksiyonlar kirli isaretleniyor. Boylece ajan "20 objeyi tasi, begenmezsem geri al" diyebiliyor.

**Yol grafigi:** Bezier spline'lari 24 adimda orneklenip kesisme, uc birlesmesi ve 6 m yakinliktan dugum/kenar grafigi cikariliyor. `road_graph` bilesen, kavsak, olu uc ve yakin kacirma raporluyor; `validate` ayni sayilari warning olarak tasiyor. `road_connect` kasaba merkezlerini A* ile birlestiriyor: su ve dik yamac maliyetli, güzergah Douglas-Peucker ile 3-14 noktaya iniyor. Tasarim plani artik zincir yerine bu arazi-maliyetli baglayiciyi kullaniyor.

**Foliage:** `Foliage.blob` V1/V2 okunuyor ve V2 yaziliyor; 32 m karo, asset tablosu, 16 float transform ve clear-when-baked bayragi. PEI'de 4.096 karo, 667.254 instance, 7 asset; yaz/oku sayilari korunuyor. `foliage_info`, `foliage_scatter`, `foliage_clear` var; `render_textured(foliage=True)` yakin bitkileri depth-culled billboard olarak ciziyor.

**Terrain sentezi:** `terrain_generate` island/hills/mountains/flat modlari; bes oktavli value/ridged noise, kiyi maskesi ve grass/dirt/rock/sand splatmap'i. Ayni seed ayni arazi. PEI kopyasinda island seed 123, 16 karo, yukseklik -10,39..112,74 m; kaydedilen harita gercek U3DS'de 0 hata ile yuklendi.

**Bölgeleme:** `town_plan(zoning=True)` merkezde ticari, halkada konut, dişta sanayi/askeri bina secer; `map_design` varsayilan acik. Plan `stats.zones` ve obje `zone` alani tasiyor.

**Workshop paketi:** `package_map` haritayi klasore kopyaliyor, 512x512 Preview.png, package.json ve obje/agac bagimlilik raporu uretiyor. Varsayilan hedef out/workshop/<name>; Steam upload kapsam disi.

**Asset thumbnail:** `asset_thumbnail(guid)` ilk MeshRenderer materyalinin `_MainTex` dokusunu UnityPy ile cikarip MCP image olarak donduruyor; bulunamazsa deterministik renkli karo. Sonuclar out/thumbnails altinda cache'leniyor.

Yol haritası durumu: Faz 0 tamam; Faz 1 tamam; Faz 2 büyük ölçüde çalışıyor; Faz 3 tamam (1.233 asset); dokulu/mesh render, U3DS yükleme ve Foliage okuma/yazma çalışıyor. Kalan: gerçek bot, terrain sentezi, Foliage render. Detaylar `MCP.md` içinde.

Sıradaki adım: üretilen bir haritayı oyunda açıp log okumak. Dosya tarafı tutuyor; kalan belirsizlik oyunun kabulü. O test geçerse yol ve navmesh fazına geçilebilir.
