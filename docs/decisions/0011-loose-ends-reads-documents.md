# 0011. `loose_ends` yalnızca belgeleri okur

- Durum: kabul
- Tarih: 2026-12-27

## Bağlam

`loose_ends` Obsidian notlarını, Claude Code oturumlarını ve git durumunu birlikte tarıyordu. Gerçek
modelle yapılan son çalıştırma 526 bin token harcadı ve tek kayıt açabildi. İki neden vardı:

- Listelenen 114 kaydın 112'si oturum mesajıydı. Önizlemeleri konuşmada kaldığı için her adımda
  yeniden gönderildi.
- Model `evidence_refs` argümanını `detail` metninin içine yazdı. "missing 'evidence_refs'" hatası
  bunu söylemediği için aynı çağrıyı 11 adım boyunca yineledi.

Kararlar ve ertelenen işler zaten belgelere yazılıyor; oturumlar aynı bilginin daha uzun hâlidir.

## Karar

- Agent'ın kaynakları iki tanedir: değişen Obsidian notları ve proje bağlamının belgeleri (karar,
  özellik ve iş dosyaları, takip listesi).
- Git iş kaynağı değildir. Agent yalnızca bir işin bitip bitmediğini `search_commits` ile doğrular.
  Commit'lenmemiş işleri model olmadan Repolar sayfası gösterir.
- Değişen belge yoksa model çağrılmaz.
- `record_item`'da uzun metin son argümandır; metne sızan argüman hatada adıyla söylenir.
- Üst üste üç adımda bütün araç çağrıları hata verirse çalıştırma `repeated_errors` ile durur ve
  imleçler ilerlemez.

## Reddedilen alternatifler

- **Oturumları özetleyen alt agent:** Token'ı azaltmaz, başka bir agent'a taşır.
- **Sızan argümanı metinden ayıklayıp çağrıyı onarmak:** Modele özgü bir biçimi koda bağlar ve
  modelin göndermediği bir çağrıyı çalıştırır.
- **Yalnızca token sınırını düşürmek:** Çalıştırma daha erken durur ama yine kayıt açamaz.

## Sonuçlar

- Yalnızca bir oturumda konuşulmuş, belgeye yazılmamış iş bulunmaz.
- Oturum okuyucusu (`claude_sessions.py`) ve `[claude]` ayarı önce ileride gerekebilir diye bırakıldı;
  onları kullanacak agent'lar plandan çıkınca 28 Aralık 2026'da kaldırıldı.
