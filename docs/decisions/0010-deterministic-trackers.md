# 0010. Model gerektirmeyen işler deterministik takipçilerle bulunur

- Durum: kabul
- Tarih: 2026-12-27

## Bağlam

Kullanıcı hatırlaması gereken satırları Obsidian'da `- [ ]` ile işaretliyor. Proje bağlamı
(`project-context`) kararları ve iş dosyalarını belli bir biçimde tutuyor, ertelenen eksiklikler için
de bir takip listesi planlanıyor. Bunlardan iş çıkarmak yorum gerektirmez. Kararlar dışındaki
konuları Claude zaten sorulunca listeleyebiliyor; nudge'ın farkı, sormadan ve zaman içinde
takip etmesi.

## Karar

`tracking` paketi model çağırmadan kayıt üretir ve kapatır:

- Obsidian'da imleçten sonra değişmiş ya da açık kaydı bulunan notlardaki her `- [ ]` satırı bir `task` kaydıdır.
- Proje bağlamında karar kaydı ile index'i karşılaştırılır, kapanan iş dosyalarında karar kaydına
  sorulmamış kararlar aranır, takip listesindeki açık satırlar izlenir. Repo küçük olduğu için her
  seferinde tamamı okunur.

Takipçinin kaydı `items.key` ile kaynağına bağlıdır. Takipçi her çalıştırmada o an gördüğünü
söyler, kayıtlar buna göre eşitlenir: kaynakta işaretlenen satır `done` olur, kaybolan satır ya da
giderilen sorun `likely_done` olur, geri gelen bulgu yeniden açılır. Kullanıcının verdiği `done`,
`snoozed` ve `dismissed` kararları değişmez. Agent bu kayıtları güncelleyemez ve kapatamaz; bu
kontrol araçlardadır, prompt'ta değil.

## Reddedilen alternatifler

- **İşaretli satırları agent'a bulmak:** Deterministik bir işe token harcanır ve sonuç modelden
  modele değişir ([karar 0005](0005-deterministic-collectors.md)). Son çalıştırmada `loose_ends`,
  `Today Target` notundaki satırları 500 bin token harcayıp kaydedemedi.
- **Bütün vault'u her seferinde taramak:** Bayat notlardaki eski kutular yeniden canlanır. Kullanıcı
  bir kutuyu ancak notu değiştirerek yeniden gündeme getirebilir.
- **Agent'ın takipçi kayıtlarını kapatabilmesi:** Satır açık kaldıkça takipçi kaydı yeniden açar, iki
  taraf birbirini döngüye sokar.

## Sonuçlar

- Okuma tek yönlüdür; Obsidian'a ve proje bağlamına yazılmaz ([karar 0006](0006-sqlite-single-source.md),
  [karar 0009](0009-sources-are-read-only.md)).
- Kaydın kimliği satırın ham metnidir; başlık ve açıklama ondan türetilir, türetme kuralı
  değişince açık kayıtlar yerinde güncellenir.
- Satırın metni değişirse eski kayıt `likely_done` olur, yeni kayıt açılır.
- Taşınan ya da silinen notun açık kayıtları `likely_done` olur.
- Proje bağlamının biçimi `project-context`'in README'lerine bağlıdır; biçim değişirse
  `sources/project_context.py` değişir.
