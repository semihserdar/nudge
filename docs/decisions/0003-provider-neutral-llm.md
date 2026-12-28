# 0003. LLM katmanı sağlayıcıdan bağımsız, model config'ten seçilir

- Durum: kabul
- Tarih: 2026-12-14

## Bağlam

Model henüz seçilmedi; seçildikten sonra da değişebilir (maliyet, kalite, gizlilik). Farklı
agent'lar farklı modellerle çalışabilmeli. Testler model çağırmamalı.

## Karar

Agent'lar yalnızca `LLMClient` arayüzünü ve `core.llm.types`'taki mesaj tiplerini kullanır.
Sağlayıcı ve model `config/nudge.toml`'daki `[llm]` bölümünden, agent başına değişiklik
`[llm.agents.<ad>]` ile seçilir. İlk gerçek adaptör OpenAI uyumlu uç noktalar içindir; bu tek
adaptör OpenRouter'daki modellerin tamamını ve yerel Ollama'yı kapsar. Testler ve çevrimdışı demo
`ScriptedLLM` kullanır.

## Reddedilen alternatifler

- **Doğrudan bir sağlayıcının SDK'sına bağlanmak:** model değişikliği kod değişikliği olur.
- **Agent başına sabit model:** maliyet/kalite dengesi agent'a göre ayarlanamaz.

## Sonuçlar

Sağlayıcıya özgü özellikler (önbellekleme, düşünme ayarları) arayüze girmeden önce bir karar
gerektirir. Model değiştiğinde davranış değişebilir; agent davranışı prompt'ta değil
`docs/features/`'ta tarif edildiği için yeni modelle sonuç bu tarife göre karşılaştırılır.
