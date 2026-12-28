# Mimari

## Bir bakışta

```mermaid
flowchart LR
    subgraph Arayüz
        UI[ui · NiceGUI]
        CLI[cli]
    end
    APP[app · Nudge servisi]
    subgraph Agent'lar
        LE[loose_ends]
    end
    subgraph Çekirdek
        LOOP[loop · Agent]
        TOOLS[tools · ToolRegistry]
        TRACE[trace]
        LLM[llm · LLMClient]
    end
    subgraph Kaynaklar
        OBS[obsidian]
        GIT[git_repos]
    end
    CAT[catalog · kaynak listesi]
    subgraph Takip
        TR[tracking · deterministik]
    end
    CTX[project_context]
    DB[(storage · SQLite)]
    PROV[[LLM sağlayıcı]]

    UI --> APP
    CLI --> APP
    APP --> LE
    APP --> TR
    TR & LE --> CAT
    CAT --> OBS & CTX & GIT
    CAT --> DB
    TR --> DB
    LE --> LOOP
    LOOP --> TOOLS & TRACE & LLM
    LLM -.-> PROV
    LE --> DB
    TRACE --> DB
```

## Katmanlar

| Paket | Sorumluluk | Bağımlılık |
|---|---|---|
| `domain`, `config`, `redact` | Ortak tipler, ayarların okunması ve doğrulanması, gizli bilgi maskeleme | Yalnızca standart kütüphane |
| `core.llm` | Sağlayıcıdan bağımsız mesaj tipleri ve `LLMClient` arayüzü; `ScriptedLLM` | `config` |
| `core.tools` | Araç tanımı, argüman doğrulama, etki (`Effect`) denetimi, çıktı kırpma | `core.llm.types` |
| `core.loop` | Agent döngüsü; adım, token ve üst üste hata sınırları | `core.llm`, `core.tools`, `core.trace` |
| `core.trace` | Her kararı görünür yapan olaylar | — |
| `sources` | Deterministik toplayıcılar: not klasörleri, proje bağlamı, git | `domain`, `config`, `redact` |
| `catalog` | Okunacak kaynakların listesi, denetimi ve ayar dosyasından aktarımı ([karar 0013](decisions/0013-sources-in-the-database.md)) | `sources`, `storage`, `config` |
| `tracking` | Model gerektirmeyen kayıtlar: onay kutuları, proje bağlamı kontrolleri ([karar 0010](decisions/0010-deterministic-trackers.md)) | `catalog`, `sources`, `storage` |
| `storage` | SQLite: kayıtlar (item), çalıştırmalar, iz olayları, imleçler (cursor) | `domain`, `core.trace` |
| `agents` | Agent başına prompt, araçlar ve çalıştırıcı | `core`, `catalog`, `sources`, `storage` |
| `app` | Arayüzlerin tek giriş noktası | `agents`, `tracking`, `catalog`, `sources`, `storage` |
| `ui`, `cli` | Sunum | `app` |
| `demo` (`src` dışında) | Uydurma örnek veri ve onu kuran betik ([karar 0012](decisions/0012-sample-data-outside-nudge.md)) | `app`, `ui`, `agents`, `core`, `config`, `domain` |
| `evals` (`src` dışında) | Agent'ı örnek veride puanlar ([tarif](features/evaluation.md)) | `app`, `agents`, `core`, `config`, `demo` |
| `.claude` (`src` dışında) | Kodlama agent'ının hook'ları, skill'i ve inceleme agent'ı; uygulama bunları kullanmaz ([tarif](features/coding-agent.md)) | `redact` |

Bağımlılık yönü tersine çevrilmez: `core` bir agent'ı, `sources` bir modeli, `agents` arayüzü bilmez.

## Bir çalıştırma nasıl ilerler

0. **Takip (deterministik).** `Nudge.run_agent` önce takipçileri çalıştırır: değişen ya da açık kaydı olan notlardaki
   onay kutuları ve proje bağlamı kontrolleri kayıtlara yansır. Agent bu kayıtları `auto` olarak
   görür ve değiştiremez. Ayrıntılar: [features/tracking.md](features/tracking.md).
1. **Toplama (deterministik).** Çalıştırıcı her kaynağın imlecinden (`cursor`) bu yana yazılanları
   toplar. İlk çalıştırmada imleç yoktur; notlarda kaynak için seçilen süre, proje bağlamında bütün belgeler okunur.
   Değişen belge yoksa model çağrılmaz. Metinler `redact()`'ten geçer, bellek
   içi bir `EvidenceIndex`'e konur.
2. **Görev mesajı.** Modele içerik değil **sayılar** gider: "obsidian: 4 belge, context: 2 belge,
   12 açık iş". Model neyi okuyacağına kendisi karar verir.
3. **Döngü.** `Agent.run()` modeli çağırır. Yanıtta araç çağrısı varsa `ToolRegistry` argümanları
   doğrular, aracı çalıştırır, sonucu konuşmaya ekler ve modeli yeniden çağırır. Araç çağrısı yoksa
   yanıt sonuçtur ve döngü biter. Ev sahibinin (host) tek müdahalesi sınırlardır: `max_steps`,
   `max_total_tokens` ve `max_failed_steps` (üst üste hatalı adım).
4. **Hatalar modele döner.** Bilinmeyen araç, eksik argüman ya da aracın hatası çalıştırmayı
   bitirmez; hata metni araç sonucu olarak modele gider ve model düzeltebilir. Üst üste üç adımda
   bütün çağrılar hata verirse çalıştırma `repeated_errors` ile durur.
5. **İz.** Her model yanıtı, araç çağrısı ve sonucu bir `TraceEvent`'tir. Olaylar veritabanına
   yazılır ve arayüzde canlı akar.
6. **Kapanış.** Çalıştırma tamamlandıysa imleçler toplama anına ilerler. Yarıda kalan çalıştırma
   imleçleri ilerletmez; bir sonraki çalıştırma aynı yerden başlar.

## LLM katmanı

Agent'lar yalnızca `LLMClient.complete(system, messages, tools) -> LLMResponse` arayüzünü bilir.
Sağlayıcı `config/nudge.toml` içindeki `[llm]` bölümünden seçilir; agent başına model
`[llm.agents.<ad>]` ile değiştirilebilir. Yeni bir sağlayıcı eklemek:

1. `core/llm/<sağlayıcı>.py` içinde `LLMClient`'ı uygula; `Message`/`ToolCall` tiplerini
   sağlayıcının biçimine çevir.
2. `config.LLM_PROVIDERS`'a adını ekle, `core/llm/factory.py`'de oluştur.
3. Sağlayıcıya çağrı yapmayan bir dönüşüm testi yaz (mesaj ve araç çağrısı biçimi).

Agent kodu, prompt'lar ve testler değişmez.

Mevcut sağlayıcı `openai_compatible`dır (`core/llm/openai_compatible.py`). Chat Completions
biçimini konuşan her uç noktayı (OpenRouter, Ollama, OpenAI) kapsar. Davranışları:

- SDK hataları (ağ, 401, 429, 5xx) `LLMError` olur; döngü çalıştırmayı `llm_error` ile bitirir.
  SDK geçici hataları kendisi iki kez dener.
- Ayrıştırılamayan araç argümanları çalıştırmayı düşürmez: araç kaydı bunları reddeder, model
  hatayı görür ve çağrıyı düzeltebilir.
- Yerel bir adres (`localhost`) anahtarsız çalışır; uzak bir adres anahtar ister.
- Testler gerçek SDK'yı bellek içi bir HTTP taşıyıcısıyla çalıştırır, ağa çıkmaz.

## Veri

| Tablo | İçerik |
|---|---|
| `items` | Agent'ların ve takipçilerin bulduğu açık işler: tür, başlık, açıklama, durum, kanıt ref'leri; takipçinin kaydında kaynağı gösteren `key`; ertelenen kaydın döneceği gün; kullanıcının verdiği sıra |
| `runs` | Her çalıştırma: agent, model, durma nedeni, adım ve token sayısı, sonuç metni; sabah çalışması mı |
| `morning_run` | Tek satır: sabah çalışması açık mı, saati, sıradaki günü, en son çalıştığı gün ([karar 0015](decisions/0015-morning-run-off-by-default.md)) |
| `trace_events` | Bir çalıştırmanın olayları, sırasıyla |
| `sources` | Okunacak klasörler: tür, ad, yol, seçilen alt klasörler, açık mı |
| `cursors` | Agent ve kaynak başına "en son nereye kadar okundu" |

Veritabanı `data_dir`'dedir (varsayılan `~/.local/share/nudge`); nudge'ın yazdığı tek yer burasıdır
ve bir kaynağın içinde olamaz ([karar 0009](decisions/0009-sources-are-read-only.md)).

Kanıt (`Evidence`) veritabanına yazılmaz; kaynakta durur ve `ref` ile gösterilir
(`obsidian:Daily/2026-12-10.md`, `context:work/active/x.md`; arayüzden eklenen kaynakta `obsidian@3:a.txt`). Böylece kişisel metinler nudge'ın
veritabanında kopyalanmaz.

## Durum geçişleri

```mermaid
stateDiagram-v2
    [*] --> open: agent record_item
    open --> likely_done: agent resolve_item (kanıtla)
    open --> dismissed: agent resolve_item / kullanıcı
    likely_done --> done: kullanıcı onaylar
    likely_done --> open: agent yeni kanıt bulur
    open --> done: kullanıcı
    open --> snoozed: kullanıcı, gün seçerek
    snoozed --> open: günü gelince / kullanıcı
    done --> open: kullanıcı
    dismissed --> open: kullanıcı
```

Bir kaydı `done` yapan yalnızca kullanıcıdır; agent en fazla `likely_done` önerir. Takipçinin
kaydında kullanıcı kaynaktaki satırı işaretleyerek de `done` yapabilir; satır kaybolursa kayıt
`likely_done` olur, geri gelirse yeniden açılır. Takipçi `done`, `snoozed` ve `dismissed`
kayıtlara dokunmaz, agent'ın araçları da bunları reddeder; günü gelen ertelenmiş kayıt önce açılır, sonra kaynağıyla karşılaştırılır.
