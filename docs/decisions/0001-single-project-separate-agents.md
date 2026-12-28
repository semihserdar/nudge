# 0001. Tek proje, ayrı agent'lar

- Durum: kabul
- Tarih: 2026-12-14

## Bağlam

Üç iş isteniyor: açık işleri bulmak, haftalık ekip raporu hazırlamak, Claude hafıza ve kural
dosyalarını denetlemek. Üçü de aynı döngüye, LLM katmanına, depolamaya ve arayüze ihtiyaç duyuyor.

## Karar

Tek proje içinde her iş ayrı bir agent'tır: kendi prompt'u, araçları ve çalıştırıcısı olur.
Ortak altyapı (`core`, `sources`, `storage`, `ui`) bir kez yazılır.

## Reddedilen alternatifler

- **Üç ayrı proje:** döngü, LLM katmanı ve arayüz üç kez yazılır; ayrı dağıtım ya da ayrı kullanıcı
  gerektiren bir durum yok.
- **Tek agent, tek prompt:** üç alakasız işi aynı prompt'a öğretmek prompt'u uzatır, araç listesini
  büyütür ve okuma işi ile yazma işinin risk seviyelerini karıştırır. Kursun multi-agent dersindeki
  ölçüt: bir prompt iki alakasız işi öğretiyorsa böl.

## Sonuçlar

Yeni agent eklemek bir prompt, bir araç sınıfı ve bir çalıştırıcıdır. Agent'lar birbirinin aracını
çağırmaz; ortak ihtiyaç `sources` ya da `core`'a taşınır.
