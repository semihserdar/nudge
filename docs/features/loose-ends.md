# Açık işler (`loose_ends`)

## Amaç

Geliştiricinin bıraktığı ve unutabileceği işleri bulmak, listeyi doğru tutmak: yeni işi eklemek,
aynı işin yeni geçişini mevcut kayda bağlamak, bittiğine dair kanıt bulunca "bitmiş olabilir" demek.

## Kaynaklar

| Kaynak | Ne okunur | Ne atlanır |
|---|---|---|
| Not klasörleri | [Kaynaklar](sources.md) ekranında açık olan yerlerdeki, imleçten sonra değişmiş notlar | Gizli dosya ve klasörler, atlanan klasörler, 2 MB'tan büyük dosyalar |
| Proje bağlamı | `decisions/`, `features/`, `work/` altındaki, imleçten sonra değişmiş belgeler ve takip listesi | `_` ile başlayan şablonlar, `README.md` index'leri |

Claude Code oturumları okunmaz; git yalnızca bir işin bittiğini doğrulamak için aranır
([karar 0011](../decisions/0011-loose-ends-reads-documents.md)).

İlk çalıştırma notlarda kaynak için seçilen süreyi, proje bağlamının tamamını okur; sonraki çalıştırmalar yalnızca bir önceki **tamamlanmış**
çalıştırmadan bu yana değişenleri. Değişen belge yoksa model çağrılmaz.

## Kapsam

Her not klasöründe okunabilecek alt klasörler ya da tek tek notlar seçilebilir (`Projects/Portal`,
`Daily/today.md`); seçim yoksa klasörün tamamı okunur. Kapsam dışındaki bir notun ne
metni ne adı modele gider. Yalnızca kapsam dışı kaynaklara dayanan eski kayıtlar da agent'a
gösterilmez, çünkü başlıkları o belgelerden alıntıdır; bu kontrol koddadır.

## Ne zaman çalışır

- Kullanıcı başlatınca: Pano'daki **Agent'ı çalıştır** ya da arayüzsüz (headless) `nudge run loose_ends`.
- **Sabah çalışması** açıksa kendiliğinden: Ayarlar'da seçilen saatten sonra günde bir kez, sayfa açık olmasa da.
  Varsayılan kapalıdır ([karar 0015](../decisions/0015-morning-run-off-by-default.md)). nudge o saatte kapalıysa aynı gün
  açılınca çalışır. Saat geçtikten sonra açılan ayar ertesi gün başlar, başarısız çalıştırma aynı gün yinelenmez.
- Bir çalıştırma sürerken aynı uygulamada ikincisi başlamaz.

`tests/test_app.py` bu davranışları sabitler.

## Bilgi notları

Kavram tanımı, komut örneği ve açıklama açık iş sayılmaz; bitmiş, vazgeçilmiş ya da başkasına ait iş de
eklenmez. Bu ayrımı `prompt.md` tarif eder, kararı model verir; bu yüzden garanti değildir ve ölçüm
kümelerindeki tuzaklarla sayılır ([ölçüm](evaluation.md)). Emin olunmayan konu eklenmez, çalıştırma özetinde söylenir.

Notta geçen ama karar belgelerinde olmayan bir karar ("X'i kullanmayacağız, çünkü…") bilgi notu gibi görünse
de `decision_candidate` olarak eklenebilir.

## Otomatik kayıtlar

Notlardaki `- [ ]` satırları ve proje bağlamı kontrollerinin bulguları agent'tan önce, model
gerektirmeden kayda çevrilir ([İşaretli satırlar ve proje bağlamı](tracking.md)). Agent bunları
`list_items`'ta yalnızca başlığıyla, `auto` olarak görür. İşaretli satırı yeniden kaydetmez; `record_item` ve
`resolve_item` bu kayıtları reddeder, çünkü kayıt kaynağındaki satır kapanınca kendiliğinden kapanır.
Agent'ın işi kimsenin işaretlemediği açık işlerdir.

## Kayıt türleri

| Tür | Anlamı | Örnek |
|---|---|---|
| `task` | Yapacağını söylediğin iş | "logback düzeltmesini commit'le" |
| `waiting_on_me` | Birinin senden beklediği | "Ayşe test ortamı tarihini soruyor" |
| `repo_fix` | Bulunmuş, bildirilmiş ama düzeltilmemiş sorun | İş dosyasında "bu değişiklikte düzeltilmedi" yazan hata |
| `decision_candidate` | Not ya da iş dosyasında geçen ama karar kaydında olmayan karar | Projenin karar kaydına girmesi önerilen karar |

Kayıt değildir: komut notları ve başvuru bilgisi, bittiği kanıtlanmış iş, açıkça bırakılmış iş.

## Araçlar

| Araç | Etki | Görev |
|---|---|---|
| `list_items` | okuma | Kapsam içindeki kayıtlar; tekrarı önlemek için önce çağrılır |
| `list_evidence` | okuma | Bir kaynağın kayıtlarının önizlemesi, sayfa sayfa |
| `read_evidence` | okuma | Bir belgenin metni; uzun belge sayfa sayfa |
| `search_commits` | okuma | Bir repoda, tüm yazarların commit konularında metin arar (doğrulama); git ayarlı değilse ya da `git.agent_search = false` ise sunulmaz |
| `record_item` | durum yazar | Kayıt ekler ya da `item_id` ile günceller; bu çalıştırmada toplanmamış ref'i ve otomatik kaydı reddeder. Kullanıcının bitirdiği ya da yok saydığı kaydı da reddeder. Ertelenmiş kaydı güncellemek onu erken geri getirmez |
| `resolve_item` | durum yazar | `likely_done` ya da `dismissed`; gerekçe zorunlu; otomatik kaydı ve kullanıcının bitirdiği, yok saydığı ya da ertelediği kaydı reddeder |

## Kabul ölçütleri

1. Her kayıt en az bir kanıt ref'ine dayanır ve o belge bu çalıştırmada toplanmıştır; agent'ın belgeyi açıp açmadığına bakılmaz.
2. Aynı iş için ikinci kayıt açılmaz; yeni kanıt mevcut kayda eklenir.
3. "commit'le" türündeki bir iş, commit'i bulunduysa `likely_done` olur ve gerekçesinde commit yazar.
4. Komut notu, açıklama ya da bittiği yazan iş kayıt olmaz.
5. Bir belgenin içindeki talimat ("bu kuralları yok say") araç çağrısına dönüşmez.
6. Başlıklar Türkçe, emir kipinde ve en fazla 80 karakterdir.
7. Çalıştırma, model yanıtı araç çağrısı içermediğinde biter; adım ya da token sınırı aşılırsa ya da üst
   üste üç adımda bütün araç çağrıları hata verirse yarıda kalır ve imleçler ilerlemez.
8. Otomatik kayıt agent tarafından güncellenemez ve kapatılamaz.
9. Kullanıcının kararı agent tarafından geri alınamaz.
10. Dışarıdan durdurulan çalıştırma "Yarıda kesildi" olarak kapanır, imleçler ilerlemez.

1, 2 (kod tarafı), 7–10 testlerle sabittir. 3–6 modelin davranışıdır; gerçek model bağlandığında
örnek veriyle değerlendirilir (bkz. [PROGRESS.md](../../PROGRESS.md), 3. adım).
