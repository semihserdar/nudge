# Özellikler

Her agent'ın ne yaptığı, neyi yapmadığı ve "doğru çalışıyor" ölçütü burada yazar. Prompt bu tarifin
modele anlatımıdır; model değiştiğinde sonuç bu dosyalardaki kabul ölçütleriyle karşılaştırılır.

| Özellik | Agent | Durum |
|---|---|---|
| [Açık işler](loose-ends.md) | `loose_ends` | Hazır; ölçülerek iyileştirilecek |
| [İşaretli satırlar ve proje bağlamı](tracking.md) | — (deterministik) | Hazır |
| [Kaynaklar](sources.md) | — | Hazır |
| [Git hijyeni](git-hygiene.md) | — (deterministik) ve `loose_ends`'in aracı | Hazır |
| [Arayüz](ui.md) | — | Hazır |
| [Değerlendirme](evaluation.md) | `loose_ends`'i ölçer | Hazır, dört ölçüm alındı |
| [Kodlama agent'ı için hook, skill ve inceleme agent'ı](coding-agent.md) | — (Claude Code) | Hazır |
| [Haftalık ekip raporu](weekly-report.md) | `weekly_report` | Plan dışı, yalnızca tarif |
| [Claude hafıza ve kural denetimi](memory-audit.md) | `memory_audit` | Plan dışı, yalnızca tarif |
