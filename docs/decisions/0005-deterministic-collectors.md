# 0005. Toplama deterministik, yorum agent'ta; ham veri prompt'a gömülmez

- Durum: kabul
- Tarih: 2026-12-14

## Bağlam

Bir haftalık Claude Code oturumu yüzlerce mesaj, vault yüzlerce not içerir. Hepsini prompt'a koymak
pahalıdır ve uzun bağlamda modelin performansı düşer (context rot).

## Karar

Toplayıcılar (`sources`) model çağırmadan, imleçten bu yana yazılanları okur, gereksiz bölümleri
(düşünme blokları, araç çıktıları, alt agent mesajları, sistem hatırlatmaları) atar, gizli
bilgileri maskeler ve uzun metinleri kırpar. Agent'a önce yalnızca sayılar verilir; agent
`list_evidence` ile kısa önizlemeleri sayfa sayfa görür, `read_evidence` ile yalnızca ilgili
olanın tamamını okur (progressive disclosure). Araç çıktıları da üst sınırla kırpılır.

## Reddedilen alternatifler

- **Tüm metni prompt'a koymak:** maliyet ve context rot.
- **Toplamayı da modele yaptırmak:** deterministik olarak yapılabilen işe token harcanır,
  tekrarlanabilirlik ve test edilebilirlik kaybolur.

## Sonuçlar

Toplayıcılar ağ ve model olmadan test edilir. Agent'ın okuma kararları izde görünür; hangi kaydı
okuduğu ve hangisini atladığı değerlendirilebilir.
