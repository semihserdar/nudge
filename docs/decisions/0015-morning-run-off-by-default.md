# 0015. Sabah çalışması arayüzden açılır ve varsayılan olarak kapalıdır

- Durum: kabul
- Tarih: 2026-12-28

## Bağlam

Agent'ı yalnızca kullanıcı başlatıyordu; sabah listenin hazır olması için önce düğmeye basıp beklemek
gerekiyordu. Kendiliğinden çalışan agent ise notları kullanıcı bakmadan modele gönderir ve para harcar.

## Karar

- Ayarlar sayfasında bir anahtar ve saat vardır. **Varsayılan kapalıdır.** Ayar, kaynaklar gibi veritabanında durur,
  çünkü nudge ayar dosyasına yazmaz ([0009](0009-sources-are-read-only.md)).
- Açıkken agent, nudge'ın arayüz sunucusu çalışıyorsa seçilen saatten sonra günde bir kez, sayfa açık olmadan çalışır.
- Saat geçtikten sonra açılırsa ertesi gün başlar: anahtara dokunmak hemen para harcatmaz.
- Gün, çalıştırma başlamadan işaretlenir. Başarısız çalıştırma aynı gün yinelenmez.
- Aynı anda ikinci bir çalıştırma başlamaz; aynı işi iki kez okuyup yazardı.

## Reddedilen alternatifler

- **cron ya da systemd kaydı:** nudge'ın kendi klasörü dışına yazması gerekir ve işletim sistemine bağlıdır. İsteyen
  `nudge run loose_ends` komutunu kendi zamanlayıcısına koyabilir.
- **Varsayılan açık:** kullanıcı bilmeden notlarını dışarı gönderir.
- **`nudge.toml`'da ayar:** arayüzden değiştirilemez.

## Sonuçlar

nudge kapalıyken çalışmaz; aynı gün açılınca çalışır. Kilit tek uygulama içindir: arayüz çalışırken terminalden
başlatılan çalıştırmayı görmez.
