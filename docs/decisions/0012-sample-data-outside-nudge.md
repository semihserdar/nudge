# 0012. Örnek veriyi nudge değil, ayrı bir betik üretir

- Durum: kabul
- Tarih: 2026-12-28

## Bağlam

Demo ve değerlendirme; notları, commit geçmişi olan repoları ve bugüne göre tarihleri olan bir örnek
çalışma alanı ister. nudge ise kaynaklara yazamaz ve git'te yalnızca okuyan komutları çalıştırır
([karar 0009](0009-sources-are-read-only.md)); `tests/test_read_only.py` bunu `src/nudge` için sabitler.

## Karar

- Örnek çalışma alanını `src/nudge` dışındaki `demo/workspace.py` kurar. nudge onu kullanıcının
  notları gibi salt okunur okur; 0009 ve testi değişmez.
- Betik yalnızca verilen hedef klasöre yazar. Dolu bir klasörü, içinde kendi bıraktığı işaret dosyası
  yoksa silmez.
- Demo kendi ayar dosyasını, veritabanını ve portunu (8765) kullanır.
- Örnek notlardaki tarihler göreli yazılır (`{{-3}}`) ve kurulduğu gün hesaplanır.
- Cevap anahtarı (`answers.toml`) çalışma alanına kopyalanmaz; agent onu okuyamaz.
- İki veri kümesi vardır: `kargo` agent'ı iyileştirmek için, `kutuphane` yalnızca ölçmek için.

## Reddedilen alternatifler

- **`nudge demo` komutu:** nudge'ın içine dosya ve repo yazan kod sokar.
- **Hazır repoları depoya koymak:** git, iç içe repoları sıradan dosya olarak saklamaz.
- **Sabit tarihler:** birkaç hafta sonra bütün örnek işler eskimiş görünür.

## Sonuçlar

Demo her açılışta sıfırlanır; demoda yapılan değişiklikler kalıcı değildir.
