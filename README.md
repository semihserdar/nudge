# nudge

**Notlarınızda unutulan işleri bulan, yerel çalışan kişisel bir agent.**

Toplantıda "buna sonra bakalım" denir, kod incelerken bir eksik görülür, hepsi not alınır; ama notlar
farklı günlere ve dosyalara dağılır. Çoğu iş, task açılacak kadar büyük olmadığı için unutulur.

nudge, not klasörlerini (Obsidian ya da `.md`/`.txt` dosyaları), proje belgelerini ve git repolarını okur; açık kalan işleri **hangi nottan
geldikleriyle birlikte** tek listede toplar. Neden ve kimin için geliştirildiği
[INTENT.md](INTENT.md)'de yazar.

## Video

[![nudge tanıtım videosu](docs/media/nudge-demo.jpg)](https://cdn.jsdelivr.net/gh/semihserdar/nudge@37b66ff/docs/media/nudge-demo.mp4)

[Videoyu izleyin](https://cdn.jsdelivr.net/gh/semihserdar/nudge@37b66ff/docs/media/nudge-demo.mp4) (1 dakika, altyazılı; dosyası [docs/media/](docs/media/) altında). Ekranlardaki bütün veriler uydurmadır. Videoyu Claude Code,
[HyperFrames](https://github.com/heygen-com/hyperframes) ile hazırladı. Müzik: "Happy Beats / Business Moves",
[ende.app](https://ende.app/en), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Ne yapar

| Özellik | LLM gerekir mi? |
|---|---|
| **İşaretli işler:** notlardaki `- [ ]` satırlarını listeye alır, notta işaretlenince kapatır ([ayrıntı](docs/features/tracking.md)) | Hayır |
| **İşaretlenmemiş işler:** agent, notları ve proje belgelerini okuyup cümle içinde kalmış işleri bulur ([ayrıntı](docs/features/loose-ends.md)) | Evet |
| **Sabah çalışması:** Ayarlar'dan açılırsa agent her gün seçilen saatten sonra kendiliğinden çalışır; varsayılan kapalıdır ([ayrıntı](docs/features/loose-ends.md)) | Evet |
| **Erteleme:** iş, seçilen güne kadar listeden kalkar ve o gün geri gelir; ertelenen, tamamlanan ve yok sayılan işler ayrı listelerdedir ([ayrıntı](docs/features/ui.md)) | Hayır |
| **Sıralama ve arama:** işler sürüklenerek önem sırasına dizilir, metne ve türe göre süzülür ([ayrıntı](docs/features/ui.md)) | Hayır |
| **Kaynak yönetimi:** okunacak klasörler arayüzden seçilir, eklenir ve kapatılır ([ayrıntı](docs/features/sources.md)) | Hayır |
| **Git hijyeni:** commit'lenmemiş, push'lanmamış ve stash'te kalmış değişiklikleri gösterir ([ayrıntı](docs/features/git-hygiene.md)) | Hayır |
| **Canlı izleme:** agent'ın çağırdığı her aracı, aldığı sonucu ve harcadığı token'ı gösterir | Agent çalışırken |

Kaynaklarınıza yalnızca okumak için erişir. Bir işin bittiğine kendisi karar vermez; en fazla "bitmiş
olabilir" der.

## Agent neden gerekli

`- [ ]` ile işaretlenen satırı bulmak için yapay zekâ gerekmez; onu kurallar bulur. Ama insan aceleyle not
alırken çoğu işi işaretlemez, cümlenin içinde bırakır. Agent bu cümleleri okur ve hangisinin **hâlâ
yapılacak bir iş** olduğuna karar verir. Örnek verideki notlardan (kısaltılarak):

| Notta yazan | Agent'ın kararı | Neden |
|---|---|---|
| "Elif, entegrasyon dokümanını istedi. Hafta içinde göndereceğimi söyledim." | **Ekler** | Verilmiş bir söz, karşı taraf bekliyor |
| "Dosya yüklemede boyut sınırı yok. Kimse üstlenmedi." | **Ekler** | Sahipsiz kalmış bir eksik |
| "Rapor bağlantısı giriş yapmadan açılıyordu. Toplantı sırasında düzeltildi." | Eklemez | İş bitmiş |
| "Mert panel çevirilerini bitirecek." | Eklemez | Başkasının işi |
| "Her servis bir sağlık ucu açmalı." (kodlama ilkeleri notu) | Eklemez | Yapılacak iş değil, genel bir kural |

Bu cümlelerin hiçbirinde işaret yoktur. "Yok", "düzeltildi" ya da "açmalı" sözcüğünü aramak da yetmez: karar
cümlenin ve notun anlamına bağlıdır.

Örnek veride kurallar 5 iş bulur, kayıtlı çalıştırmada agent bunlara 14 iş ekler. Pano'da agent'ın
bulduklarında **Agent buldu** yazar; süzgeçle yalnızca onlar gösterilebilir.

**Bilgi notları:** kavram tanımları, komut örnekleri ve açıklamalar iş sayılmaz. İki istisna vardır:

- `- [ ]` ile başlayan satır, içeriği ne olursa olsun listeye girer.
- "X'i kullanmayacağız, çünkü…" gibi bir karar, karar belgelerinde yoksa "Karar adayı" olarak eklenebilir.

Agent yanılabilir: kayıtlı çalıştırmadaki 14 işten biri aslında bitmişti. Bu yüzden her işin kaynağı
görünür, gereksiz olan **Yok say** ile kaldırılır ve doğruluk [ölçülür](#ölçüm-sonucu).

## Örnek veriyle deneyin

Python 3.12+, git ve [uv](https://docs.astral.sh/uv/) kuruluysa proje klasöründe:

```zsh
uv run --all-extras python -m demo
```

http://127.0.0.1:8765 adresinde uydurma bir yazılımcının notları ve repolarıyla dolu bir ekran açılır.
Kendi notlarınıza dokunmaz ve her açılışta sıfırlanır.

API anahtarı gerekmez: agent'ın bu verilerle yaptığı gerçek bir çalıştırma kayıtlıdır. **Çalıştırmalar**
sayfasında adımları, **Pano**'da bulduğu işler görünür. Agent'ı kendiniz çalıştırmak isterseniz `.env`
dosyasına API anahtarı yazın.

## Nasıl çalışır

```mermaid
flowchart LR
    K[Notlar, proje belgeleri, git] --> O[Okuyucular<br/>salt okunur, şifreleri maskeler]
    O --> T[Takip<br/>kurallar, model yok]
    O --> A[Agent<br/>model ve araçlar]
    T --> D[(Kayıtlar<br/>SQLite)]
    A --> D
    D --> U[Arayüz]
    A --> E[Değerlendirme<br/>örnek veri ve cevap anahtarı]
```

Kuralla bulunabilen iş için modele token harcanmaz; model yalnızca yorum gereken yerde kullanılır.
Katmanlar ve bir çalıştırmanın akışı [docs/architecture.md](docs/architecture.md)'dedir.

## Ölçüm sonucu

Agent, cevapları önceden yazılmış uydurma notlarda puanlanır. Agent `kargo` kümesi üzerinde
geliştirilir; `kutuphane` yalnızca ölçüm içindir ve sonucuna bakılarak prompt değiştirilmez.

Claude Haiku 5.5, küme başına 3 çalıştırma, ortalama (28 Aralık 2026). Prompt ve model hepsinde aynıdır;
aralarında önce şifre maskelemesi yeniden yazıldı, sonra eksik yazılan belge adları
kabul edildi, en son [kod incelemesinin](docs/reviews/2026-12-28.md) düzeltmeleri yapıldı (son hâl):

| Ölçü | `kargo`: başlangıç | maskeleme | belge adları | son hâl | `kutuphane`: başlangıç | maskeleme | son hâl |
|---|---|---|---|---|---|---|---|
| **Modele ulaşan uydurma şifre** (hedef 0) | 2'de 2 | **0** | **0** | **0** | 1'de 1 | **0** | **0** |
| İşaretlenmemiş açık işlerin bulunma oranı (hedef en az %80) | %86 (83-92) | %86 (83-92) | %92 (83-100) | %94 (92-100) | %80 (70-90) | %80 (70-90) | %80 (70-90) |
| Açılan kayıtların doğru olma oranı | %91 | %91 | %92 | %92 | %89 | %96 | %92 |
| Cevap anahtarında karşılığı olmayan kayıt | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Aynı işin ikinci kez yazılması | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Yanlışlıkla açılan kayıt (bitmiş iş gibi) | 1 | 1 | 1 | 1 | 1 | 0,3 | 0,7 |
| Hatalı araç çağrısı | 0 | 9 | **0** | **0** | 4,3 | 4,3 | **0** |
| Çalıştırma başına token | 55 bin | 75 bin | 56 bin | 69 bin | 60 bin | 48 bin | 42 bin |

Kesin olan iki sonuç: uydurma şifreler artık modele ulaşmıyor, eksik yazılan belge adı hataya yol açmıyor. İkincisi,
agent'ın üzerinde geliştirilmediği `kutuphane`'de de görüldü. Üç çalıştırma azdır; bulma oranı ve doğruluktaki
küçük farklar modelin çalıştırmadan çalıştırmaya değişmesinden de gelebilir. Son hâlde `kargo` daha çok token harcadı
(52-63 bin yerine 64-75 bin), `kutuphane` daha az; nedeni bilinmiyor.

Henüz düzeltilmemiş eksik: bitmiş bir iş çoğu çalıştırmada açık sanılıyor. Notlar Türkçe, commit
başlıkları İngilizce olduğu için agent ikisini eşleştiremiyor.

Ham çıktılar [evals/results/](evals/results/) altındadır. `uv run python -m evals --report` tabloyu
modele bağlanmadan yeniden hesaplar. Yöntem: [docs/features/evaluation.md](docs/features/evaluation.md).

## Kullanılan kurs konuları

| Alan | Konu | Nerede ve nasıl |
|---|---|---|
| Context | System prompt | [`prompt.md`](src/nudge/agents/loose_ends/prompt.md): agent'ın görevi, neyin iş sayılmadığı ve kuralları |
| Context | Context engineering | [`tools.py`](src/nudge/agents/loose_ends/tools.py): modele önce yalnızca sayılar gider; agent önizlemelere bakıp gereken belgeyi açar |
| Context | Hafıza | [`store.py`](src/nudge/storage/store.py): bulunan işler ve nereye kadar okunduğu saklanır; değişen belge yoksa model çağrılmaz |
| Context | DESIGN.md | [DESIGN.md](DESIGN.md): kodlama agent'ı yeni ekranı aynı renk, ölçü ve ilkelerle yapsın diye; renkleri, yazı boyları ve köşeleri testle arayüze eşitlenir |
| Action | Tool'lar | [`core/tools.py`](src/nudge/core/tools.py): şeması doğrulanan, etkisi beyan edilen araçlar; bu çalıştırmada toplanmamış kanıta dayanan kayıt reddedilir |
| Action | Agent | [`core/loop.py`](src/nudge/core/loop.py): ne okuyacağına ve ne zaman duracağına modelin karar verdiği döngü |
| Action | Skill | [`measure-agent`](.claude/skills/measure-agent/SKILL.md): agent'ı ölçme, eski puanla karşılaştırma ve kaydetme yöntemi |
| Action | Headless agent | [`cli.py`](src/nudge/cli.py): `nudge run loose_ends` arayüz olmadan çalışır; [sabah çalışması](docs/features/loose-ends.md) açılırsa agent her gün kendiliğinden çalışır; [`evals/`](evals/) onu arka arkaya çalıştırıp puanlar |
| Control | Hook'lar | [`.claude/hooks/`](.claude/hooks/): Claude Code'un anahtar taşıyan commit'ini ve korunan dosyaları değiştirmesini durdurur |
| Control | Subagent ile kod incelemesi | [`code-reviewer`](.claude/agents/code-reviewer.md): salt okunur inceleme; [ilk raporun sonucu](docs/reviews/2026-12-28.md) |
| Control | Harness | [`core/loop.py`](src/nudge/core/loop.py): adım, token ve üst üste hata sınırları |
| Control | Observability | [`core/trace.py`](src/nudge/core/trace.py): her adım kaydedilir, arayüzde canlı ve sonradan izlenir |
| Control | **Evaluation** (derinlemesine) | [`evals/`](evals/): cevap anahtarı, tuzaklar, ayrı tutulan veri kümesi, model kullanmayan puanlayıcı |

Bilerek kullanılmayanlar:

- **RAG:** okunan belge sayısı az; agent listeyi görüp belgeyi doğrudan açabiliyor.
- **MCP:** nudge'a başka bir uygulamadan bağlanma ihtiyacı yok.
- **Agent SDK'sı:** döngü projede yazıldı; durma koşulları, hata yönetimi ve token sınırı açıkça görülüyor ve
  test ediliyor ([karar 0007](docs/decisions/0007-own-agent-loop.md)).

Kavram kavram açıklama: [docs/course-mapping.md](docs/course-mapping.md).

## Kod kalitesi nasıl denetlendi

nudge'ı bir kodlama agent'ı geliştirdi. Yazdığı kod üç ayrı yoldan denetlenir:

| Denetim | Neyi yakalar | Neyi yakalamaz |
|---|---|---|
| Testler, ruff ve mypy | Tarif edilen davranışın bozulmasını; 296 test model çağırmadan çalışır | Kimsenin sormadığı durumu |
| [Hook'lar](docs/features/coding-agent.md) | Anahtar taşıyan commit'i, korunan dosyanın düzenlenmesini | Mantık hatasını |
| [İnceleme agent'ı](.claude/agents/code-reviewer.md) | Testlerin sormadığı hataları ve çiğnenen kuralları | Gözünden kaçanı; bulguları da yanlış olabilir |

İnceleme agent'ı kodu yazan oturumu görmez, yalnızca okur ve AGENTS.md'ye göre rapor yazar. İlk incelemede 33 bulgu
çıktı: 30'u düzeltildi, biri karar bekliyor, birinde sorun çıkmadı, biri yanlıştı. En önemlisi, kullanıcının kapattığı
işi agent'ın yeniden açabilmesiydi; 266 test geçerken bu hata duruyordu. Bütün bulgular ve sonuçları:
[docs/reviews/2026-12-28.md](docs/reviews/2026-12-28.md).

## Geliştirirken kullanılan hook, skill ve inceleme agent'ı

nudge'ı Claude Code geliştirdi. Kurallar [AGENTS.md](AGENTS.md)'de yazar, ama yazılı kurala uyulması modele
bağlıdır. Bu yüzden iki kural kendiliğinden çalışan kontrole, ölçüm yöntemi de skill'e çevrildi:

| Araç | Nasıl kullanılır | Ne kazandırır |
|---|---|---|
| Hook: gizli bilgi kontrolü | Claude Code'un her commit ve push'undan önce çalışır; anahtar ya da `.env` bulursa durdurur | Herkese açık depoya anahtar gitmesi, model kuralı unutsa da önlenir |
| Hook: korunan dosyalar | Dosya düzenlenmeden önce çalışır | Notların salt okunur kaldığını sınayan test ve kişisel ayarlar düzenleme araçlarıyla değiştirilemez |
| Skill: `measure-agent` | "Agent'ı ölç" denir ya da `/measure-agent` yazılır | Her değişiklik aynı yöntemle ölçülür; önce maliyet onayı istenir |
| Subagent: `code-reviewer` | "Kodu code-reviewer ile incele" denir | Kod, onu yazmayan ve değiştiremeyen bir gözle okunur |

Hook'lar uygulamanın değil, onu geliştiren agent'ın önünde durur; nudge'ı kullanmak için gerekmezler. nudge'ın
kendi agent'ında skill yoktur, çünkü tek görevi vardır; denetimleri de zaten kodda ve testlidir. Sınırları:
[docs/features/coding-agent.md](docs/features/coding-agent.md).

## Araçlar ve seçilme nedenleri

| Araç | Neden |
|---|---|
| Python 3.12+ | Agent, arayüz ve ölçüm tek dilde yazılıyor; SQLite, ayar dosyası ve git için gerekenler standart kütüphanede hazır |
| uv | Kurulum ve çalıştırma tek komut; sürümler `uv.lock` ile sabit |
| NiceGUI | Agent'ın adımlarını canlı gösterebiliyor, ayrı bir JavaScript projesi gerektirmiyor ([karar 0002](docs/decisions/0002-nicegui.md)) |
| OpenRouter ve openai SDK | Model yalnızca ayardan değişiyor; aynı kod yerel modelle de çalışıyor ([karar 0003](docs/decisions/0003-provider-neutral-llm.md)) |
| Claude Haiku 5.5 | Bulma hedefini yaklaşık 1 sentlik çalıştırmayla tutuyor; başka modelle karşılaştırılmadı ([ayrıntı](#model-seçimi)) |
| SQLite | Sunucu gerektirmiyor, bütün kayıtlar bilgisayarda tek dosyada ([karar 0006](docs/decisions/0006-sqlite-single-source.md)) |
| Projede yazılan agent döngüsü | Durma koşulları, hata yönetimi ve token sınırı açıkça görülüyor ve test ediliyor ([karar 0007](docs/decisions/0007-own-agent-loop.md)) |
| pytest, ruff, mypy | Testler model çağırmadan ve ağa çıkmadan çalışıyor |
| HyperFrames | Tanıtım videosu HTML olarak yazılıp bilgisayarda oluşturuluyor; metin ya da ekran değişince yeniden üretilebiliyor |
| Claude Code | Proje bu kodlama agent'ıyla, [AGENTS.md](AGENTS.md)'deki kurallarla geliştirildi |

## Kendi notlarınızla kurulum

Gereksinimler: Python 3.12+, git, [uv](https://docs.astral.sh/uv/).

```zsh
git clone https://github.com/semihserdar/nudge.git
cd nudge
uv sync --all-extras
cp config/nudge.example.toml config/nudge.toml
```

`uv run nudge ui` ile arayüzü açın ve **Ayarlar → Kaynaklar** bölümünden notlarınızın ve repolarınızın
klasörlerini ekleyin ([ayrıntı](docs/features/sources.md)). Obsidian gerekmez; `.md` ya da `.txt`
dosyalarının durduğu her klasör olur. `config/nudge.toml` git'e girmez.

## Kullanım

```zsh
uv run nudge ui                 # arayüz: http://127.0.0.1:8080
uv run nudge repos              # dikkat isteyen repolar
uv run nudge collect            # agent'ın bir sonraki çalıştırmada okuyacağı kayıtlar
uv run nudge track              # işaretli satırlar ve proje bağlamı (LLM gerekmez)
uv run nudge run loose_ends     # açık işler agent'ını çalıştırır (LLM gerekir)
```

## Model seçimi

Ölçümlerde ve kayıtlı demoda Claude Haiku 5.5 kullanıldı. Bu iş için yeterli olduğunu [ölçüm](#ölçüm-sonucu) gösteriyor:

- **Hedefi tutuyor:** işaretlenmemiş işlerin `kargo`'da %94'ünü, `kutuphane`'de %80'ini buluyor (hedef en az %80).
- **Ucuz:** bir çalıştırma yaklaşık 1 sent (Aralık 2026 fiyatıyla). Agent her gün çalışabileceği için bu önemli.
- **Araçları doğru kullanıyor:** son ölçümdeki altı çalıştırmada hatalı araç çağrısı yok.

Başka modellerle karşılaştırılmadı; bu yüzden en iyi seçenek olduğu söylenemez. Aynı ölçüm başka bir modelle tek
komutla yapılabilir: `uv run --all-extras python -m evals --label <ad> --model <model>`.

Agent'lar belirli bir sağlayıcıya bağlı değildir; model yapılandırmadan seçilir ve agent başına
değiştirilebilir:

```toml
[llm]
provider = "openai_compatible"
base_url = "https://openrouter.ai/api/v1"
model = "anthropic/claude-haiku-5.5"
api_key_env = "NUDGE_LLM_API_KEY"

[llm.agents.loose_ends]
model = "z-ai/glm-5.3-flash"
```

`openai_compatible`, OpenAI Chat Completions biçimini konuşan her uç noktayla çalışır:
OpenRouter, yerel Ollama (`base_url = "http://localhost:11434/v1"`, anahtar gerekmez) ya da
OpenAI. Model değiştirmek için yalnızca `model` satırı değişir; kod değişmez.

API anahtarı `.env` dosyasına (`.env.example`'dan kopyalayın) ya da ortam değişkenine yazılır;
config dosyasına yazılmaz. `provider = "none"` iken git hijyeni, kaynak toplama ve arayüz çalışır,
yalnızca agent çalıştırılamaz.

## Güvenlik

- **Notlar, proje belgeleri ve git yalnızca okunur.** nudge'ın yazdığı tek yer kendi veri klasörüdür
  (`~/.local/share/nudge`); bu klasör bir kaynağın içine ayarlanırsa uygulama başlamaz. Git'te
  yalnızca okuyan komutlar çalışır, bir reponun ayarı git'e program çalıştıramaz. Bir test, tam bir
  çalıştırmadan sonra kaynaklardaki her dosyanın (`.git` dahil) bayt bayt aynı kaldığını doğrular.
- Agent siz başlatmadan çalışmaz; kendiliğinden çalışması için **Sabah çalışması**'nı açmanız gerekir.
- Hiçbir araç dışarıya etki etmez: dosya silmez, commit atmaz, mesaj göndermez.
- Token, parola, API anahtarı ve özel anahtarlar modele gitmeden maskelenir; yaygın Türkçe ve
  İngilizce yazımlar ve tablolar tanınır. Maskeleme her yazımı yakalayamaz, bu yüzden şifre içeren
  notları okunan klasörlerin dışında tutun.
- Not ve belge içerikleri veri olarak ele alınır. Agent yalnızca bu çalıştırmada toplanan bir
  belgeye dayanan kayıt açabilir; bu kontrol koddadır.
- Arayüz varsayılan olarak yalnızca yerel makineden erişilir (`127.0.0.1`).
- Agent bir işi en fazla "bitmiş olabilir" olarak işaretler; "bitti" kararını kullanıcı verir.
  Kullanıcının bitirdiği, yok saydığı ya da ertelediği işi agent değiştiremez.

Gerekçeler: [docs/decisions/](docs/decisions/README.md).

## Proje yapısı

```text
src/nudge/
  core/          agent döngüsü, araç kaydı, iz, sağlayıcıdan bağımsız LLM arayüzü
  catalog.py     okunacak kaynakların listesi ve denetimi
  sources/       not klasörleri, proje belgeleri, git (deterministik, salt okunur)
  tracking/      model gerektirmeyen kayıtlar: onay kutuları, proje bağlamı kontrolleri
  agents/        agent başına prompt.md, araçlar ve çalıştırıcı
  storage/       SQLite: kayıtlar, çalıştırmalar, iz, imleçler
  app.py         arayüzlerin tek giriş noktası
  cli.py, ui/    komut satırı ve NiceGUI arayüzü
.claude/         kodlama agent'ının hook'ları, ölçüm skill'i ve inceleme agent'ı
demo/            örnek veri ve onu kuran betik
evals/           agent'ı örnek veride puanlayan değerlendirme
tests/           unittest/pytest testleri; model gereken yerde ScriptedLLM
docs/            mimari, özellikler, kararlar, kod incelemeleri, eğitim eşleştirmesi
config/          örnek yapılandırma
```

## Dokümantasyon

| Doküman | İçerik |
|---|---|
| [AGENTS.md](AGENTS.md) | Projede çalışan kodlama asistanları için kurallar |
| [DESIGN.md](DESIGN.md) | Arayüzün renkleri, ölçüleri, bileşenleri ve tasarım ilkeleri |
| [docs/architecture.md](docs/architecture.md) | Katmanlar, bir çalıştırmanın akışı, veri modeli |
| [docs/features/](docs/features/README.md) | Agent'ların davranışı ve kabul ölçütleri |
| [docs/decisions/](docs/decisions/README.md) | Tasarım kararları ve reddedilen alternatifler |
| [docs/reviews/](docs/reviews/2026-12-28.md) | Kod incelemesinin bulguları ve sonuçları |
| [INTENT.md](INTENT.md) | Problem, kapsam ve başarı ölçüsü |
| [PROGRESS.md](PROGRESS.md) | Plan, biten ve sıradaki işler, günlük |
| [docs/course-mapping.md](docs/course-mapping.md) | Eğitim konularının projedeki karşılıkları |

## Geliştirme

```zsh
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run mypy
```
