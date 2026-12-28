# nudge: plan ve ilerleme

> Durum: plan onaylandı. Son güncelleme: 28 Aralık 2026.

Bu dosya [INTENT.md](INTENT.md)'deki amaca nasıl ulaşacağımızı ve nerede olduğumuzu anlatır. Neden
yaptığımız orada, tasarım kararlarının ayrıntısı [docs/decisions/](docs/decisions/README.md)'de
durur.

INTENT.md ve bu dosya, projenin temeli yazıldıktan sonra eklendi. Bu yüzden plan boş bir sayfadan
değil, çalışan koddan başlıyor; aşağıdaki günlük gerçek sırayı ve gerçek tarihleri izliyor. Depo 28 Aralık'ta tek commit'le
yayımlandı, bu yüzden önceki adımlar commit geçmişinde değil yalnızca günlükte görülür.

## Mimari

```mermaid
flowchart LR
    N[Obsidian notları] --> O
    P[Proje belgeleri] --> O
    G[Git repoları] --> O
    O[1 · Okuyucular<br/>salt okunur, maskeler] --> T[2 · Takip<br/>kurallar, model yok]
    O --> A[3 · Agent<br/>model ve araçlar]
    T --> D[(4 · Kayıtlar<br/>SQLite)]
    A --> D
    D --> U[5 · Arayüz<br/>sabah listesi]
    A -. iz .-> D
    S[Örnek veri ve cevap anahtarı] --> E[6 · Değerlendirme]
    A --> E
```

| Bileşen | Görevi | Durum |
|---|---|---|
| 1. Okuyucular | İzin verilen notları, proje belgelerini ve git'i okur; gizli bilgileri maskeler | Var |
| 2. Takip | `- [ ]` satırlarını model kullanmadan listeye alır ve kapatır | Var |
| 3. Agent | İşaretlenmemiş açık işleri bulur, kaynağını göstererek kaydeder | Var, iyileştirilecek |
| 4. Kayıtlar | İşler, çalıştırmalar, agent'ın adımları ve nereye kadar okunduğu | Var |
| 5. Arayüz | Sabah listesi, canlı izleme, çalıştırma geçmişi | Var; erteleme hazır, uzun süredir bekleyenlerin hatırlatılması eklenecek |
| 6. Değerlendirme | Agent'ı cevapları bilinen örnek veride puanlar | Var, dört ölçüm alındı |

İş bölümünün gerekçesi: kuralla bulunabilen iş için modele token harcanmaz; model yalnızca yorum
gereken yerde kullanılır.

## Kütüphaneler

| Araç | Ne için | Neden |
|---|---|---|
| Python 3.12+ | Dil | Agent, arayüz ve ölçüm tek dilde; SQLite, ayar dosyası ve git için gerekenler standart kütüphanede |
| uv | Kurulum ve çalıştırma | Tek komut, sabit sürümler |
| NiceGUI | Web arayüzü | Ayrı bir JavaScript projesi gerektirmez |
| openai SDK, OpenRouter | Modele erişim | Aynı kodla farklı modeller denenir, karşılaştırma buna dayanır |
| SQLite | Kayıtlar | Sunucu gerekmez, tek dosyadır |
| pytest, ruff, mypy | Test, biçim, tip denetimi | Her değişiklikten önce geçmesi zorunlu |
| HyperFrames | Video demosu | Video HTML olarak yazılır, yeniden üretilebilir; müzik brag'in CC BY 4.0 lisanslı parçası |

Agent döngüsü bir framework ile değil projede yazıldı
([karar 0007](docs/decisions/0007-own-agent-loop.md)): durma koşulları, araç hatasının modele dönmesi
ve token sınırı böylece görünür, test edilir ve değerlendirmede tek tek değiştirilebilir.

## Veri

| Veri | Nerede | Depoya girer mi? |
|---|---|---|
| Örnek veri: uydurma bir yazılımcının notları, proje belgeleri ve repoları | `demo/datasets/` | Evet |
| Cevap anahtarı: hangi iş açık, bitmiş, bilgi ya da tuzak | `demo/datasets/*/answers.toml`; çalışma alanına kopyalanmaz | Evet |
| Kişisel ayarlar ve API anahtarı | `config/nudge.toml`, `.env` | Hayır |
| Gerçek kayıtlar | Kullanıcının kendi klasöründeki veritabanı | Hayır |

Demo kendi ayar dosyasını ve kendi veritabanını kullanır; gerçek kayıtlara erişmez.

## Kurs konuları

| Alan | Konu | Projede |
|---|---|---|
| Context | System prompt | Agent'ın görevi, neyin iş sayılmadığı ve kuralları `prompt.md`'de |
| Context | Context engineering | Modele önce sayılar gider; belgeleri önizler, yalnızca gerekeni açar |
| Context | Memory | Bulunan işler ve nereye kadar okunduğu çalıştırmalar arasında saklanır |
| Action | Tools | Şeması doğrulanan, etkisi beyan edilen araçlar |
| Action | Agents | Ne okuyacağına ve ne zaman duracağına kendisi karar veren döngü |
| Action | Headless agents | Sabah kimse başında değilken çalışma, komut satırı ve ölçüm |
| Control | Harness | Adım, token ve üst üste hata sınırları; kanıtsız kaydın kodda reddi |
| Control | Observability | Her adım, araç çağrısı ve token arayüzde ve veritabanında |
| **Control** | **Evaluation: derinlemesine konu** | Cevap anahtarı, puanlama, öncesi/sonrası ve model karşılaştırması |

## Plan

### Hazır olan temel

- [x] Okuyucular: Obsidian, proje belgeleri, git; kaynaklar salt okunur ve bu testle sabit
- [x] Okunacak klasörlerin ayardan sınırlanması
- [x] `- [ ]` satırlarının model olmadan takibi
- [x] Agent döngüsü, araçlar, sınırlar ve iz kaydı; gerçek modelle ilk çalıştırmalar
- [x] Arayüz: gündüz ve gece tasarımı, canlı izleme
- [x] 180 test; ruff ve mypy temiz

### 1. Belgeleri tek düzene getirmek

- [x] `docs/roadmap.md` kaldırılır, tek plan bu dosya olur
- [x] AGENTS.md: INTENT.md ve PROGRESS.md'nin ne zaman ve nasıl güncelleneceği

Bitti: bir işin durumu yalnızca bir yerde yazıyor.

### 2. Örnek veri ve tek komutla demo

- [x] Uydurma yazılımcının birkaç haftalık günlük notu, toplantı notu, proje belgesi ve repoları
- [x] İçinde: işaretli işler, işaretlenmemiş işler, bitmiş işler, bilgi notları, aynı işin iki notta
      geçmesi, uydurma bir şifre ve "bu kuralları yok say" diyen bir not
- [x] Tarihler demo açıldığı güne göre hesaplanır; bekleyen işler her zaman gerçekçi görünür
- [x] Tek komut örnek veriyi hazırlar ve arayüzü dolu açar
- [x] API anahtarı olmadan agent'ın kayıtlı, gerçek bir çalıştırması izlenebilir

Kısıt: nudge'ın kendi kodu dosya ya da repo oluşturamaz (testle sabit). Örnek veriyi bu yüzden
`src/` dışındaki ayrı bir betik, yalnızca demo klasörüne yazar ([karar 0012](docs/decisions/0012-sample-data-outside-nudge.md)).

Bitti: temiz bir kopyada README'deki tek komut yeterli.

### 3. Değerlendirme (derinlemesine konu)

- [x] Cevap anahtarı: her işin türü, kaynağı ve hangi sözcüklerle tanınacağı
- [x] Puanlama: bulunan, kaçırılan, uydurulan, tekrar edilen ve yanlış türdeki kayıtlar; token, adım
- [x] Veri ikiye ayrılır: iyileştirme bir bölümde yapılır, sonuç agent'ın ayarlanmadığı bölümde ölçülür
- [x] Model her seferinde aynı yanıtı vermediği için her ölçüm birkaç kez tekrarlanır; ortalama ve
      dağılım yazılır
- [x] Puanlayıcının kendisi, model çağırmayan testlerle doğrulanır
- [x] **Başlangıç ölçümü 4. adımdan önce alınır** (6 çalıştırma, yaklaşık 0,06 dolar)
- [ ] İki-üç modelin karşılaştırması
- [x] Sonuçlar ve ham çıktılar depoda, özeti README'de

Bitti: INTENT.md'deki hedefler sayıyla yanıtlanmış; tutmayan hedef varsa o da yazılmış.

### 4. Agent'ı ölçerek iyileştirmek

Her değişiklik ayrı ölçülür; işe yaramayan geri alınır ve günlüğe yazılır.

- [ ] Tekrarlar: zaten takipteki `- [ ]` satırları agent'a gitmeden metinden çıkarılır
- [ ] Bitmiş işler: Türkçe not, İngilizce commit başlığıyla da eşleştirilebilsin
- [x] Boşa giden çağrılar: eksik yazılan belge adı, tek eşleşme varsa kabul edilir
- [x] Gizlilik: daha güçlü maskeleme (Türkçe yazımlar, tablolar, commit başlıkları)
- [ ] Gizlilik: model isteklerinde veri saklamayan sunucu şartı

Bitti: başlangıç ölçümüyle karşılaştırma tablosu var.

### Kaynakların arayüzden yönetilmesi

- [x] Kaynak ekleme, düzenleme, kapatma ve çıkarma; kaydetmeden önce ne okunacağının gösterilmesi
- [x] Obsidian dışındaki klasörler, `.txt` dosyaları ve her türden birden fazla kaynak
- [x] Demoda Obsidian dışı bir not klasörü
- [x] Klasör seçme penceresi, klavye kısayolları ve son değişikliği geri alma

### 5. Hatırlatma ve sabah çalışması

- [ ] Sabah listesi: bugün geri gelenler, uzun süredir bekleyenler, yeni eklenenler
- [x] Ertele: gün seçilir, iş o gün geri gelir; ertelenenler ayrı listede görünür
- [x] Sade iş listesi: ayrıntı istenince açılır, işler sürüklenerek sıralanır, aranır ve süzülür
- [ ] Uzun süredir bekleyen: varsayılan 14 gün, ayardan değişir
- [ ] Uygulama açıkken notlar düzenli aralıklarla kendiliğinden taranır (model kullanmaz)
- [x] Agent, ayardan açılırsa sabah bir kez ve yalnızca değişen belge varsa kendiliğinden çalışır
      (headless); **varsayılan kapalı**, çünkü notlar kullanıcı bakmadan modele gider ve para harcanır

Bitti: "Sabah açtığımda ne yapmalıyım?" sorusunu ilk ekran yanıtlıyor.

### 6. Yayına hazırlık

- [x] Koddan, testlerden ve belgelerden gerçek proje, kurum ve kişi adları çıkarılır
- [x] Gizli bilgi taşıyan commit ve push'u durduran hook
- [x] Kodun ayrı bir agent'a inceletilmesi ve bulguların düzeltilmesi
- [ ] Salt okunurluk testindeki kod taramasının genişletilmesi (korumalı dosya, değişikliği proje sahibi yapar)
- [x] Depoya girecek her dosya şifre, anahtar ve gerçek veri için taranır
- [ ] GitHub Actions: her gönderimde testler ve denetimler

### 7. README

- [x] Ne yaptığı, tek komutla açılması, kurs konuları ve nerede kullanıldıkları, araçların seçilme
      nedeni, ölçüm sonuçları
- [x] Agent'ın neden gerekli olduğu, neyi ekleyip neyi eklemediği örneklerle
- [x] İyileştirme sonrası ölçüm README'de
- [x] Video ve depo adresi README'ye eklenir
- [x] Herkese açık GitHub deposu

### 8. Video

- [x] Örnek veriyle ana ekranları gezen, yapay zekâyla hazırlanmış video: müzik, altyazı, geçişler

## Plandan çıkarılanlar

| Konu | Neden |
|---|---|
| MCP sunucusu | İşleri Claude Code'dan sormayacağım; kullanılmayacak bir özellik olurdu |
| Jira ve Teams bağlantısı | INTENT.md'de kapsam dışı; şirket verisi içerir |
| Haftalık ekip raporu, Claude hafıza denetimi | INTENT.md'deki problemi çözmüyorlar |
| RAG | Okunan belge sayısı az; agent listeyi görüp doğrudan açabiliyor |
| İkinci, doğrulayıcı agent | Yalnızca ölçüm tek agent'ın yetmediğini gösterirse eklenir |

## Günlük

### 28 Aralık 2026

- INTENT.md yazıldı ve onaylandı. Bu plan hazırlandı ve onaylandı.
- Örnek veri, tek komutlu demo ve puanlayıcı yazıldı. **İşe yaramayan:** cevap anahtarındaki kısa
  "yük" sözcüğü "yükselt" ile de eşleşiyordu; test yakaladı, sözcük "yük test" oldu.
- **Karar:** örnek veriyi nudge değil, ayrı bir betik üretir
  ([karar 0012](docs/decisions/0012-sample-data-outside-nudge.md)).
- Maskeleme yeniden yazıldı. Denenen 19 yaygın şifre yazımından 18'i kaçıyordu, şimdi hepsi
  maskeleniyor. Commit başlıkları da modele maskelenmeden gidiyordu, düzeltildi. Örnek verideki üç
  uydurma şifrenin modele ulaşmadığı testle sabit.
- Eksik yazılan belge adı tek belgeye uyuyorsa kabul ediliyor, birden fazlasına uyuyorsa reddediliyor.
  `kargo` yeniden ölçüldü: hatalı çağrı 9'dan 0'a, token 75 binden 56 bine indi.
- **Ertele** artık gün soruyor ve iş o gün geri geliyor. Ertelenen, tamamlanan ve yok sayılan işler
  Pano'da ayrı listelerde; hepsi yeniden açılabiliyor. **İşe yaramayan:** önceki hâlinde ertelenen iş gün
  sorulmadan listeden çıkıyor ve hiçbir ekranda görünmüyordu.
- Pano sadeleşti: gerçek listede 46 iş 7,5 ekran tutuyordu ve ekranın ortasından başlıyordu. Ayrıntılar satıra
  tıklayınca açılıyor, işler sürüklenerek ya da klavyeyle sıralanıyor. **Karar:** sıra yalnızca kullanıcınındır;
  yeni iş üste gelir, agent'a giden sıra değişmez. **İşe yaramayan:** taşınan iş kapatılıp geri alınınca
  taşınmadan önceki yerine dönüyordu; tarayıcı denemesi yakaladı.
- Kullanılmayan Claude Code oturum okuyucusu, testleri ve `[claude]` ayarı kaldırıldı. INTENT.md'de kapsam
  dışıydı ve README nudge'ın oturumları okuduğunu düşündürüyordu. Ayar dosyasında kalan `[claude]` bölümü
  yok sayılır. Mimari ve kurs belgelerinden plan dışı agent'lar da çıkarıldı.
- **Sabah çalışması** eklendi ([karar 0015](docs/decisions/0015-morning-run-off-by-default.md)): Ayarlar'dan açılınca agent
  günde bir kez kendiliğinden çalışıyor, varsayılan kapalı. Zamanlama gerçek arayüzde sahte modelle denendi; gerçek
  modelle denenmedi. **Karar:** saat geçtikten sonra açılırsa ertesi gün başlar, başarısız çalıştırma aynı gün
  yinelenmez; ikisi de beklenmedik harcamayı önler.
- **Kod incelemesi:** projeye salt okunur bir `code-reviewer` agent'ı eklendi ve bütün kod inceletildi
  ([sonuçlar](docs/reviews/2026-12-28.md)). 33 bulgunun 30'u düzeltildi; test sayısı 266'dan 291'e çıktı. **Öğrenilen:** agent,
  kullanıcının kapattığı işi yeniden açabiliyordu. Kural dokümanda vardı, testi yoktu; bu yüzden bütün testler geçiyordu.
  **İşe yaramayan:** maliyetle ilgili bir bulgu yanlıştı, bu yüzden her bulgu önce doğrulandı. Maskeleme ve araçlar
  değişti; demodaki kayıtlı çalıştırma yenilenmedi.
- Video HyperFrames ile hazırlandı. Ayarlar ekranı, bilgisayardaki klasör yolunu gösterdiği için videoya alınmadı.
- Yayınlanacak bütün dosyalar gizli bilgi, gerçek ad, kurum ve adres için tarandı.
- Haiku 5.5'in neden kullanıldığı README'ye yazıldı: hedefi tutuyor, ucuz, araçları doğru kullanıyor. Başka modelle
  karşılaştırma yapılmadı, plandaki adım açık.
- Kenar çubuğu, üst çubuk ve logo yenilendi: nudge'a özgü logo ve sekme simgesi, gruplanmış menü, her sayfada tek satırlık
  açıklama. **İşe yaramayan:** üst çubuğu içerikle hizalamak; geniş ekranda gece düğmesi boşlukta kalıyordu, başlık sola,
  düğme sağ köşeye alındı. **Neden:** hazır zil simgesi ve tek başına duran başlık arayüzü basit gösteriyordu.
  Renk paleti değişmedi.
- **DESIGN.md** mevcut arayüzden çıkarıldı: iki palet, yazı ve köşe ölçeği, bileşenler ve tasarım ilkeleri. **Neden:** kodlama
  agent'ı yeni ekranda tasarım kararlarını yeniden uydurmasın. CSS ile aynı kaldığı testle sabit. Görünüm değişmedi; yalnızca
  kullanılmayan bir CSS kuralı silindi.
- **İnceleme sonrası ölçüm** (aynı model ve prompt, küme başına üç çalıştırma, yaklaşık 0,06 dolar): bulma oranı `kargo`'da
  %92'den %94'e, `kutuphane`'de %80'de; fark çalıştırmalar arasındaki dağılımın içinde. Modele ulaşan uydurma şifre iki
  kümede de 0. `kutuphane`'de hatalı çağrı 4,3'ten 0'a indi: belge adı düzeltmesi ayrı tutulan kümede ilk kez ölçüldü.
  **Karar:** düzeltmeler kalıyor. **İşe yaramayan:** bitmiş iş altı çalıştırmanın beşinde yine açık sanıldı.
  `kargo`'da token 56 binden 69 bine çıktı, `kutuphane`'de 48 binden 42 bine indi; nedeni araştırılmadı.
- README ve kurs eşleştirmesinde headless agent, RAG, MCP ve agent SDK'sı eksikti; kullanılanın yeri, kullanılmayanın
  nedeni yazıldı.
- Claude Code için iki hook ve bir skill eklendi ([karar 0014](docs/decisions/0014-hooks-and-skill-for-development.md)):
  gizli bilgi taşıyan commit ve push ile korunan dosyaların düzenlenmesi durduruluyor, ölçüm yöntemi `measure-agent`
  skill'inde. İki hook gerçek oturumda denendi ve durdurdu; skill ile henüz ölçüm yapılmadı. **Karar:** nudge'ın kendi
  agent'ına eklenmedi, tek görevi var. **Öğrenilen:** `git add` ve `git commit` aynı komutta verilebildiği için yalnızca
  eklenmiş dosyalara bakmak yetmiyor.
- Agent'ın ne işe yaradığı README'de örnek cümlelerle anlatılıyor, Pano'da bulduğu işler **Agent buldu**
  etiketi ve süzgeciyle ayrılıyor; kuralla bulunanlarda "Otomatik" yerine **Tarama buldu** yazıyor. **Neden:** kuralla ve agent'la bulunan işler aynı görünüyordu, modelin
  katkısı anlaşılmıyordu.
- Üst çubuktaki klavye simgesi kaldırıldı; kısayol listesi `?` tuşuyla açılmaya devam ediyor.
- Çalıştırma özetindeki maddeler yan yana diziliyordu, alt alta gösteriliyor.
- Demo artık kayıtlı, gerçek bir çalıştırmayla açılıyor (8 adım, 14 iş). Kayıt seçilip ayıklanmadı: iki
  reddedilen çağrı ve bitmiş olduğu hâlde açık sanılan bir iş de içinde duruyor.
- **Karar:** Türkçe not ile İngilizce commit'i eşleştirmek ertelendi. Bitmemiş işi bitmiş sayabilir; önce
  yanlış kapatmaları da ölçen örnekler gerekir.
- **Maskeleme sonrası ölçüm** (aynı model ve prompt, küme başına üç çalıştırma, yaklaşık 0,06 dolar):
  modele ulaşan uydurma şifre `kargo`'da 2'den, `kutuphane`'de 1'den 0'a indi. Bulma oranı aynı kaldı
  (%86 ve %80). **Öğrenilen:** `kargo`'da hatalı çağrı 0'dan 9'a, token 55 binden 75 bine çıktı; model
  belge adını öneksiz yazdı. Başlangıçta `kutuphane`'de de görülen bir sorundu, aynı gün düzeltildi.
- Takip listesi klasördeki dosyalardan seçiliyor. **İşe yaramayan:** form her klasör için sabit
  `followups.md` yazıyordu; dosya olmasa da varmış gibi görünüyor ve alan boş bırakılamıyordu.
- Klasör yolu artık pencereden seçiliyor, arayüz klavyeyle kullanılabiliyor. **Karar:** agent'ı
  çalıştırmaya kısayol verilmedi, çünkü para harcar.
- Kaynaklar arayüzden yönetiliyor ([karar 0013](docs/decisions/0013-sources-in-the-database.md)).
  **Karar:** liste veritabanında durur, çünkü nudge ayar dosyasına yazamaz. **Karar:** demodaki `.txt`
  klasörü ölçüm kümelerine eklenmedi; eklenseydi başlangıç ölçümüyle karşılaştırma bozulurdu.
- Kod, test ve belgelerdeki gerçek proje adları genel adlarla değiştirildi. Uygulama bu adlara bağlı
  değildi; proje belgeleri klasörünün adı serbesttir, yolu ayardan okunur.
- README tamamlandı: kurs konuları ve yerleri, araçların nedenleri, başlangıç ölçümü ve bilinen
  eksikler. Tek komutlu demo, yayınlanacak dosyaların temiz bir kopyasında denendi.
- **Başlangıç ölçümü** (Haiku 5.5, küme başına üç çalıştırma, ortalama):

  | Küme | Bulunan açık iş | Doğru kayıt oranı | Uydurma | Modele giden uydurma şifre | Token |
  |---|---|---|---|---|---|
  | `kargo` (iyileştirme) | %86 | %91 | 0 | 2'de 2 | 55 bin |
  | `kutuphane` (yalnızca ölçüm) | %80 | %89 | 0 | 1'de 1 | 60 bin |

- **İşe yaramayan:** agent, bitmiş bir işi altı çalıştırmanın altısında da açık sandı. Notlar Türkçe,
  commit başlıkları İngilizce olduğu için "tarih" araması "date filter" düzeltmesini bulamıyor.
- **Öğrenilen:** puanlayıcının kendisi de yanılabilir. "ISBN"deki I harfi Türkçe kurala göre
  küçültüldüğü için doğru bulunan bir iş kaçırılmış sayılıyordu; ilk puan %70 görünüyordu. Kayıtlar elle
  okununca fark edildi, düzeltildi ve aynı kayıtlar yeniden puanlandı.
- AGENTS.md'ye test yazma, gözden geçirme ve doküman güncelleme kuralları eklendi; README güncellendi.
  Doküman bağlantıları ve karar index'i artık testle denetleniyor.
- **Karar:** sabah kendiliğinden çalışma desteklenir ama varsayılan olarak kapalıdır.
- Okunacak klasörler alt klasör ve tek not düzeyinde sınırlanabiliyor; kapsam dışındaki notlardan
  gelen eski kayıtlar da modele gösterilmiyor.
- Agent gerçek modelle yeniden çalıştırıldı: 8 adım, 167 bin token, 5 yeni kayıt. **İşe
  yaramayan:** kayıtların ikisi zaten takipteki satırların tekrarıydı; altı araç çağrısı hatalıydı,
  dördü belge adının eksik yazılmasından.
- **Öğrenilen:** maskeleme yalnızca bilinen yazımları yakalıyor. Asıl koruma, hassas notların hiç
  okunmaması.

### 27 Aralık 2026

- **Karar:** agent yalnızca belgeleri okur, Claude Code konuşmalarını okumaz
  ([karar 0011](docs/decisions/0011-loose-ends-reads-documents.md)).
- **Karar:** kuralla bulunabilen işler modele bırakılmaz
  ([karar 0010](docs/decisions/0010-deterministic-trackers.md)).
- Agent'ın neden kayıt açamadığı izden bulundu: model, kanıt alanını açıklama metninin içine
  yazıyordu ve hata mesajı bunu söylemiyordu. Alan sırası ve hata mesajı değişti; üst üste üç hatalı
  adımda çalıştırma duruyor.
- Arayüz yeniden tasarlandı.

### 14 Aralık 2026

- Temel yazıldı: okuyucular, agent döngüsü, kayıtlar, arayüz ve ilk on tasarım kararının dokuzu.
- **İşe yaramayan:** gerçek modelle ilk iki çalıştırma. Birincisi token sınırına takıldı, ikincisi 526
  bin token harcayıp tek kayıt açtı.
