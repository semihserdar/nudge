# 0004. Araçlar yalnızca nudge'ın kendi verisine yazar

- Durum: kabul
- Tarih: 2026-12-14

## Bağlam

Agent'lar kişisel notları, iş konuşmalarını ve repoları okuyor. Bu metinler başkalarının yazdığı
içerik barındırabilir (prompt injection). Bir agent'ın yanlış kararı geri alınamaz bir etki
yaratmamalı.

## Karar

Her araç bir `Effect` beyan eder: `READ` ya da `WRITE_STATE` (yalnızca nudge'ın SQLite veritabanı).
`ToolRegistry` izin verilmeyen etkiye sahip aracı kurulurken reddeder. Dosya silme, commit, push,
mesaj gönderme ya da ağa çıkan araç yoktur. Git komutları salt okunurdur ve
`GIT_OPTIONAL_LOCKS=0` ile çalışır. Agent bir işi en fazla `likely_done` yapar; `done` kullanıcının
kararıdır.

## Reddedilen alternatifler

- **Agent'ın commit atması, stash'i uygulaması ya da disk temizlemesi:** kolaylık sağlar, ama bir
  injection ya da yanlış karar kullanıcının işini bozabilir. Öneri üretmek yeterli.

## Sonuçlar

Başarılı bir injection'ın en kötü etkisi listeye yanlış bir kayıt eklemektir; kullanıcı onu yok sayar.
Dışarıya etki eden bir araç eklemek bu kararı değiştiren yeni bir karar gerektirir.
