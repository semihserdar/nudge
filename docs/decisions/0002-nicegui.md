# 0002. Arayüz NiceGUI ile yazılır

- Durum: kabul
- Tarih: 2026-12-14

## Bağlam

Projenin bir arayüzü olmalı, modern görünmeli ve birkaç günde yazılmalı. Agent'ın adımları
çalışırken canlı akmalı.

## Karar

NiceGUI. Arayüz Python'da yazılır, Quasar ve Tailwind bileşenleriyle görünür; canlı güncelleme
(zamanlayıcı ve olay akışı) doğal olarak desteklenir.

## Reddedilen alternatifler

- **Streamlit:** en hızlı başlangıç, ama her etkileşimde betik baştan çalışır ve yerleşim esnek
  değildir; canlı iz için zorlama gerekir.
- **FastAPI + Next.js:** en esnek ve en şık, ama iki uygulama ve iki dil demek; süreye sığmaz.

## Sonuçlar

Arayüz bir paket bağımlılığı getirir (`nicegui`); bu bağımlılık yalnızca `nudge.ui` içinde kalır.
Uzun işler `run.io_bound` ile iş parçacığında çalışır, sayfa yalnızca olay döngüsünden güncellenir.
