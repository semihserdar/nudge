# 0008. Teams mesajları kapsam dışı

- Durum: kabul
- Tarih: 2026-12-14

## Bağlam

"Benden beklenen" işlerin önemli bir kısmı Teams'te. Ancak Teams mesajları iş arkadaşlarının
kişisel verisini ve iş bilgisini içerir; bunları yurt dışındaki bir LLM sağlayıcısına göndermek şirket
politikasına ve KVKK'ya tabidir. Okumak için Graph API izni (genellikle BT onayı) gerekir.

## Karar

İlk sürüm yalnızca Obsidian notlarını, Claude Code oturumlarını ve git'i okur. Teams, kurumdan izin
ve uygun bir okuma yolu (bildirim e-postaları, Power Automate ya da Graph API) netleşince yeni bir
kaynak olarak eklenir.

## Reddedilen alternatifler

- **Tarayıcı önbelleğinden okumak:** kırılgan, ve aynı yerde oturum token'ları durur.

## Sonuçlar

`waiting_on_me` türü şimdilik notlarda ve oturumlarda geçen beklentilerle sınırlıdır.
