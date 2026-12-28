# 0007. Agent döngüsü projede yazılır, agent framework'ü kullanılmaz

- Durum: kabul
- Tarih: 2026-12-14

## Bağlam

smolagents, LangChain/deepagents, crewAI ya da bir sağlayıcının agent SDK'sı döngüyü hazır verir.
Proje ise agent kavramlarının anlaşıldığını göstermek için değerlendirilecek.

## Karar

Döngü (`core/loop.py`), araç kaydı ve doğrulama (`core/tools.py`), iz (`core/trace.py`) projede
yazılır; toplam birkaç yüz satırdır ve standart kütüphane dışında bağımlılığı yoktur.

## Reddedilen alternatifler

- **Hazır framework:** daha az kod, ama döngü, durma koşulu, araç hatasının modele dönmesi ve
  bütçe sınırı görünmez olur; framework'ün soyutlamaları ve sürüm değişiklikleri projeye girer.

## Sonuçlar

Döngünün her davranışı testle sabitlenir (`tests/test_loop.py`). İleride bir framework'e geçmek
yalnızca `core`'u etkiler; agent'lar `Agent` ve `ToolRegistry` arayüzünü kullanmaya devam eder.
