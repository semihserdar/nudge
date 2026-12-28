# Claude hafıza ve kural denetimi (`memory_audit`) — plan dışı

## Amaç

Claude Code'un her oturumda okuduğu dosyaları (`CLAUDE.md`, `AGENTS.md`, hafıza dosyaları, skill'ler)
denetlemek ve düzeltme önermek. Yanlış bir not Claude'un yanlış davranması, gereksiz bir not her
oturumda harcanan bağlam demektir.

## Ne bulur

| Bulgu | Örnek |
|---|---|
| Tekrar | Aynı kural hem `CLAUDE.md`'de hem bir hafıza notunda |
| Eskimiş iddia | Notta adı geçen dosya, dal ya da bayrak artık yok; notun söylediği komut başka sonuç veriyor |
| Çelişki | İki not aynı konuda farklı şey söylüyor |
| Gereksiz not | Bilgi zaten koddan ya da git geçmişinden okunabiliyor |

## Neden agent

Her iddia için nasıl doğrulanacağına agent karar verir: dosyanın varlığına bakmak, bir dosyada
aramak, salt okunur bir komutun çıktısını okumak ya da iki notu karşılaştırmak.

## Sınır

Dosyaları değiştirmez (karar 0004). Bulgu ve önerilen metni gösterir; düzeltmeyi kullanıcı yapar.
Komut çalıştırma aracı yalnızca izin listesindeki salt okunur komutları kabul eder.
