# 0009. Kaynaklar salt okunur; nudge yalnızca kendi veri klasörüne yazar

- Durum: kabul
- Tarih: 2026-12-14

## Bağlam

nudge kullanıcının Obsidian vault'unu, Claude Code oturum dosyalarını ve git repolarını okur.
Kullanıcının şartı: nudge bunlarda hiçbir şeyi değiştirmemeli. [0004](0004-tools-write-only-own-state.md)
agent araçlarını sınırlıyordu; bu karar kuralı tüm uygulamaya genişletir ve kodla zorunlu kılar.

## Karar

nudge'ın yazdığı tek yer `data_dir`'dir (varsayılan `~/.local/share/nudge`). Bu kural yorumla değil,
şu mekanizmalarla sağlanır:

| Kaynak | Mekanizma |
|---|---|
| Hepsi | `data_dir` bir kaynağın içindeyse yapılandırma yüklenmez (`ConfigError`) |
| Obsidian, Claude | Dosyalar yalnızca okuma kipinde açılır; klasörün dışına çıkan bağlantı okunmaz |
| Git | Yalnızca izin listesindeki alt komutlar çalışır: `status`, `log`, `stash list`, `remote` (argümansız), `rev-parse`, `show`; `--output` reddedilir |
| Git | `--no-optional-locks`: `status` index'i yenilemez |
| Git | `-c core.fsmonitor=false -c core.hooksPath=/dev/null`, `show --no-ext-diff --no-textconv`: bir reponun yapılandırması git'e program çalıştıramaz |
| Kod | Statik test: `storage` dışındaki modüllerde dosya yazan, silen ya da taşıyan çağrı bulunamaz |
| Davranış | Uçtan uca test: tam bir agent çalıştırmasından sonra her kaynağın her dosyasının (`.git` dahil) içerik özeti ve değişme zamanı aynıdır |

`git fetch` de repoya yazdığı (remote ref'leri) için nudge tarafından çalıştırılmaz. Ekibin güncel
commit'lerini görmek isteyen kullanıcı fetch'i kendisi yapar.

## Reddedilen alternatifler

- **Yalnızca kurala ve prompt'a güvenmek:** yeni bir araç ya da toplayıcı eklenince kural sessizce
  bozulabilir. Testler bunu yakalar.
- **Global git yapılandırmasını tamamen yok saymak:** program çalıştırma riskini kapatır, ama global
  `core.excludesFile` da devre dışı kalır ve kullanıcının yok saydığı dosyalar "değişmiş" görünür.
  Bunun yerine yalnızca program çalıştırabilen ayarlar komut satırından ezilir.

## Sonuçlar

Bilinen sınır: bir reponun ayarında `filter.<ad>.clean` programı tanımlıysa `git status` onu çalıştırabilir. Filtre adları
önceden bilinmediği için komut satırından ezilemez; bu yüzden yalnızca güvenilen repolar eklenir.

Yeni bir kaynak eklemek, bu tablodaki mekanizmalardan birine ve uçtan uca testin kapsamına girmeyi
gerektirir. Kaynağa yazan bir özellik bu kararı değiştiren yeni bir karar olmadan eklenmez.
