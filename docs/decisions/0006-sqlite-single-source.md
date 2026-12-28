# 0006. Durum SQLite'ta; Obsidian ile çift yönlü senkron yok

- Durum: kabul
- Tarih: 2026-12-14

## Bağlam

Bulunan işlerin durumu (açık, bitti, ertelendi) bir yerde tutulmalı. İlk fikir Obsidian'da bir notu
arayüz olarak kullanmaktı; projeye kendi arayüzü eklendi.

## Karar

Durumun tek kaynağı `data/nudge.sqlite3`'tür. Şema `PRAGMA user_version` ile sürümlenir; uygulanmış
bir migration düzenlenmez. Kanıt metni veritabanına kopyalanmaz, `ref` ile kaynağa işaret edilir.

## Reddedilen alternatifler

- **Obsidian notunu durum kaynağı yapmak:** kullanıcının elle yaptığı düzenlemeler ile agent'ın
  yazdıkları çakışır; çift yönlü senkron birkaç günlük kapsamı aşar.

## Sonuçlar

Obsidian'a tek yönlü günlük özet yazmak ileride eklenebilir; okuma yönü değişmez.
