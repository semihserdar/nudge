# Karar kaydı

Her karar ayrı bir dosyadır; numara değişmez. Geçersiz kalan karar silinmez, durumu `superseded`
olur ve yerine geçen karara link verir. Yeni karar `_template.md`'den başlar.

| No | Karar | Durum |
|---|---|---|
| [0001](0001-single-project-separate-agents.md) | Tek proje, ayrı agent'lar | kabul |
| [0002](0002-nicegui.md) | Arayüz NiceGUI ile yazılır | kabul |
| [0003](0003-provider-neutral-llm.md) | LLM katmanı sağlayıcıdan bağımsız, model config'ten seçilir | kabul |
| [0004](0004-tools-write-only-own-state.md) | Araçlar yalnızca nudge'ın kendi verisine yazar | kabul |
| [0005](0005-deterministic-collectors.md) | Toplama deterministik, yorum agent'ta; ham veri prompt'a gömülmez | kabul |
| [0006](0006-sqlite-single-source.md) | Durum SQLite'ta; Obsidian ile çift yönlü senkron yok | kabul |
| [0007](0007-own-agent-loop.md) | Agent döngüsü projede yazılır, agent framework'ü kullanılmaz | kabul |
| [0008](0008-teams-out-of-scope.md) | Teams mesajları kapsam dışı | kabul |
| [0009](0009-sources-are-read-only.md) | Kaynaklar salt okunur; nudge yalnızca kendi veri klasörüne yazar | kabul |
| [0010](0010-deterministic-trackers.md) | Model gerektirmeyen işler deterministik takipçilerle bulunur | kabul |
| [0011](0011-loose-ends-reads-documents.md) | `loose_ends` yalnızca belgeleri okur | kabul |
| [0012](0012-sample-data-outside-nudge.md) | Örnek veriyi nudge değil, ayrı bir betik üretir | kabul |
| [0013](0013-sources-in-the-database.md) | Kaynaklar arayüzden yönetilir ve nudge'ın veritabanında durur | kabul |
| [0014](0014-hooks-and-skill-for-development.md) | Hook ve skill, nudge'ın agent'ında değil geliştirme sürecinde kullanılır | kabul |
| [0015](0015-morning-run-off-by-default.md) | Sabah çalışması arayüzden açılır ve varsayılan olarak kapalıdır | kabul |
