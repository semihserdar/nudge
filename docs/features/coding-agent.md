# Kodlama agent'ı için hook, skill ve inceleme agent'ı

## Amaç

nudge'ı Claude Code geliştiriyor. [AGENTS.md](../../AGENTS.md) ona kuralları anlatır, ama yazılı kurala
uyulması modele bağlıdır. Buradaki araçlar en önemli iki kuralı **her seferinde çalışan bir kontrole**, sık
tekrarlanan ölçüm işini de **yazılı bir yönteme** çevirir. nudge'ın kendi agent'ında kullanılmazlar;
nedeni [karar 0014](../decisions/0014-hooks-and-skill-for-development.md)'tedir.

## Hook'lar

Hook, Claude Code bir aracı çalıştırmadan hemen önce kendiliğinden çalışan betiktir. Çıkış kodu 2 ise işlem
yapılmaz ve nedeni agent'a yazılır. Ayar: [`.claude/settings.json`](../../.claude/settings.json).

| Hook | Ne zaman | Neyi durdurur | Ne kazandırır |
|---|---|---|---|
| [`check_secrets.py`](../../.claude/hooks/check_secrets.py) | `git commit` ve `git push` öncesi | Bilinen biçimde API anahtarı, token ya da adres içinde parola taşıyan dosya; `.env`'deki anahtar, token ya da parolanın geçtiği dosya; `.env` ve `config/nudge.toml` | Herkese açık depoya anahtar gitmesi, agent kuralı unutsa da önlenir |
| [`protect_files.py`](../../.claude/hooks/protect_files.py) | Dosya düzenleme araçlarından önce | `.env`, `config/nudge.toml` ve `tests/test_read_only.py` değişikliği | Notların salt okunur kaldığını sınayan test, bir hatayı geçirmek için gevşetilemez |

- Commit öncesinde yalnızca eklenen dosyalara değil, git'in alabileceği her dosyaya bakılır; çünkü
  `git add` ile `git commit` aynı komutta verilebilir.
- Push öncesinde henüz gönderilmemiş commit'ler de okunur: sonradan silinen anahtar geçmişte durur.
- Mesajda yalnızca dosya adı yazar, bulunan değer yazılmaz.
- Hook çalışamazsa işlem yine durur (`onFailure: "block"`).
- `cd … && git commit …` gibi birleşik komutlar da durdurulur (Claude Code 2.1.346'da denendi).

**Sınırları:** hook'lar yalnızca Claude Code'un işlemlerinde çalışır; terminalden elle atılan commit'i
görmez. Biçimi tanınmayan bir şifre (düz bir sözcük gibi) ancak `.env`'de de varsa yakalanır. Korunan bir dosya
kabuk komutuyla yine değiştirilebilir. Son bir gözle kontrolün yerini tutmazlar.

## Skill: `measure-agent`

Skill, Claude Code'un gerektiğinde açıp uyguladığı iş tarifidir:
[`SKILL.md`](../../.claude/skills/measure-agent/SKILL.md). "Agent'ı ölç" demek ya da `/measure-agent` yazmak yeter.

Ölçümün kendisi [değerlendirme](evaluation.md) aracıdır; skill onun doğru sırayla yapılmasını sağlar:

1. Neyin değiştiğini ve hangi eski ölçümle karşılaştırılacağını belirler.
2. Veri kümesini, modeli ve tahmini maliyeti söyler, **onay bekler**.
3. Ölçer; eski ve yeni puanı yan yana koyar, küçük farkı iyileşme saymaz.
4. Sonucu README ve PROGRESS.md'ye yazar; işe yaramayan değişikliği geri almayı önerir.

**Ne kazandırır:** her oturumda yöntemi yeniden anlatmak gerekmez. Onaysız para harcamak, eski sonucun üzerine
yazmak ya da yalnızca ölçüm için ayrılan `kutuphane` kümesine göre prompt değiştirmek gibi hatalara karşı uyarır.
Bunlar talimattır, hook gibi zorlayıcı değildir.

## İnceleme agent'ı: `code-reviewer`

Subagent, kendi talimatı ve kendi bağlamı olan ayrı bir agent'tır:
[`code-reviewer.md`](../../.claude/agents/code-reviewer.md). "Kodu code-reviewer ile incele" demek yeter; yayından önce ve
büyük değişikliklerden sonra kullanılır. Arayüzsüz de çalışır:

```zsh
claude -p --agent code-reviewer "src/nudge/storage klasörünü incele"
```

- Kodu yazan oturumun konuşmasını görmez; ölçütü AGENTS.md ve dokümanlardır.
- Yalnızca okuma araçları vardır (`Read`, `Glob`, `Grep`): düzeltme yapamaz, komut çalıştıramaz.
- Her bulguda yeri, çiğnenen kuralı ve hatanın nasıl oluştuğunu yazar.

Bulgu, düzeltilmeden önce kodda doğrulanır; yanlış çıkan da kayda geçer. Sonuç `docs/reviews/` altına yazılır
([ilk inceleme](../reviews/2026-12-28.md)).

**Sınırları:** inceleyen de bir modeldir, yanılabilir ve hata kaçırabilir. Kendiliğinden çalışmaz, çağrılması gerekir.

## Kabul ölçütleri

`tests/test_hooks.py` ile sabittir; hook'lar geçici bir depoda, Claude Code'un verdiği girdiyle çalıştırılır:

1. Temiz depoda commit ve push engellenmez.
2. Anahtar taşıyan dosya, zorla eklenen `.env` ve `.env`'deki değer commit'i durdurur; değer mesajda görünmez.
3. Dosyadan silinmiş ama git'e eklenmiş ya da eski commit'te kalmış anahtar da bulunur.
4. Korunan dosyalar düzenlenemez, diğerleri düzenlenebilir.
5. Uzak depoya gönderilmiş commit'ler push'ta yeniden denetlenmez.
6. Bu deponun kendisinde bilinen biçimde bir anahtar yoktur.
