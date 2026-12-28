# İşaretli satırlar ve proje bağlamı takibi

## Amaç

Model gerektirmeden bulunabilen açık işleri kayda çevirmek ve kaynağı değiştikçe kapatmak.
Tasarım: [karar 0010](../decisions/0010-deterministic-trackers.md).

## Ne izlenir

| Kaynak | Ne kayıt olur | Tür | Ne zaman okunur |
|---|---|---|---|
| Not klasörleri | Okunmasına izin verilen notlarda her `- [ ]` satırı | `task` | Son taramadan sonra değişen ve açık kaydı olan notlar |
| Proje bağlamı, `decisions/` | Karar dosyası ile index arasındaki tutarsızlık | `repo_fix` | Her taramada tamamı |
| Proje bağlamı, `work/` | Kapanan iş dosyasında karar kaydına sorulmamış kararlar | `decision_candidate` | Her taramada tamamı |
| Proje bağlamı, takip listesi | Her `- [ ]` satırı (ertelenen eksiklik) | `repo_fix` | Her taramada tamamı |

### Onay kutuları

- `- [ ]`, `* [ ]` ve `+ [ ]` açık sayılır. Boşluk dışındaki her işaret (`[x]`, `[-]`, `[/]`)
  kapalıdır.
- Kod bloklarındaki (```` ``` ````, `~~~`) kutular örnektir, sayılmaz.
- Not, kanıt için kırpılsa bile kutular notun tamamından okunur.
- Başlık, satırın Markdown işaretlerinden (`#`, baştaki `-`, `**`, ters tırnak) ve sondaki iki
  noktadan arındırılmış halidir; 120 karakterde kesilir. Kesilen satırın tamamı açıklamada durur.
- Kutunun altındaki girintili satırlar kaydın açıklamasıdır. Açıklama, kutudan daha içeride olmayan
  ilk satırda ya da bir sonraki kutuda biter; iç içe kutu ayrı kayıttır. Girintili satır yoksa
  not kaydının açıklaması boştur; not zaten kaydın linkidir.
- Eski bir nota yeni kutu eklemek notu değiştirir; bir sonraki taramada görünür. Hiç dokunulmayan
  eski notlardaki kutular okunmaz.

### Karar kaydı kontrolleri

| Kontrol | Bulgu |
|---|---|
| Index'te satırı olmayan karar dosyası | "Karar 0005 index'te yok" |
| Dosyası olmayan index satırı | "Index'teki karar 0005 dosyası yok" |
| Dosyadaki `status` ile index'teki "Durum" farklı | Büyük/küçük harf ve ters tırnak yok sayılır |
| `superseded by NNNN` ile işaret edilen karar yok | |
| Frontmatter'daki `id` dosya adındaki numaradan farklı | |
| Aynı numara birden fazla dosyada | |
| Karar dosyası var ama index yok | |

`_` ile başlayan dosyalar şablon, `README.md` index'tir; kayıt sayılmaz.

### İş dosyaları

"Kararlar" bölümünde madde olan ve kapanmakta olan bir iş dosyasında "Kalıcı bilgi" altındaki
`**Karar kaydı:**` satırı boşsa bulgu çıkar. Kapanmakta sayılmak için rapor yazılmış, durum
`done` ya da dosya `work/done/` altında olmalıdır. Satırda herhangi bir değer, "yok" dahil,
sorunun cevaplandığı anlamına gelir. Şablon metni (`<...>`) yazılmamış sayılır.

### Takip listesi

Hangi dosya olduğu kaynak eklenirken seçilir ([Kaynaklar](sources.md)); liste olmayabilir. Seçilen
dosya henüz yoksa atlanır, oluşturulduğu ilk taramada okunur. Biçim düz bir onay kutusu listesidir:

```markdown
# Takip

- [ ] siparis-api: `LayerService` hata yolunda log'a token yazıyor (2026-12-27, PRJ-123)
- [ ] portal-ui: harita bileşeninde dispose eksik
```

## Kayıtlar nasıl kapanır

| Kaynakta olan | Kaydın durumu |
|---|---|
| Satır işaretlendi | `done`, gerekçe "işaretlendi" |
| Satır silindi, metni değişti ya da sorun giderildi | `likely_done` |
| Not silindi ya da taşındı | `likely_done` |
| Not okunan klasörlerin dışında kaldı | Değişmez; kayıt açık kalır ama artık güncellenmez |
| Kapanan bulgu geri geldi | `likely_done` → `open` |
| Kullanıcı `done`, `snoozed` ya da `dismissed` yaptı | Takipçi dokunmaz |
| Ertelenen kaydın günü geldi | `snoozed` → `open`; aynı taramada kaynağıyla yeniden karşılaştırılır |

Kaynak erişilemezse (vault ya da proje bağlamı klasörü yoksa) o kaynağın taraması atlanır ve hiçbir
kayıt kapatılmaz.

## Nerede çalışır

- `nudge track` komutu ve Panodaki "Tara" düğmesi (LLM gerekmez).
- `nudge run loose_ends` ve arayüzden agent çalıştırma, agent'tan önce takibi çalıştırır.
- Agent bu kayıtları `list_items`'ta `auto` olarak görür; güncelleyemez ve kapatamaz.

## Kabul ölçütleri

Testlerle sabittir (`tests/test_tracking.py`, `tests/test_context_checks.py`,
`tests/test_project_context.py`, `tests/test_markdown.py`):

1. Açık kutu bir kez kayıt olur ve notuna ref verir.
2. İşaretlenen kutu `done`, silinen kutu `likely_done` olur; geri gelen bulgu yeniden açılır.
3. Yalnızca son taramadan sonra değişen ve açık kaydı olan notlar okunur; değişmeyen notun kayıtları açık kalır.
4. Kullanıcının kararları takipçi tarafından değiştirilmez.
5. Her karar kaydı kontrolü kendi bulgusunu verir; tutarlı bir kayıtta bulgu çıkmaz.
6. Takip listesi yokken hata vermez; oluşturulunca izlenir.
7. Erişilemeyen kaynak hiçbir kaydı kapatmaz.
8. Başlık Markdown işareti taşımaz, girintili satırlar açıklamaya girer; değişmeyen notun açık
   kaydı da aynı kimlikle güncellenir.
9. Takip kaynakları değiştirmez (`tests/test_read_only.py`).
