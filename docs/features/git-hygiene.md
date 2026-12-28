# Git hijyeni

## Amaç

Yapılandırılan köklerin altındaki her git reposunda unutulmuş işi göstermek: commit'lenmemiş
değişiklikler, push'lanmamış commit'ler ve stash'ler.

## Davranış

- Kökler `max_depth` derinliğe kadar taranır; `.git` girdisi olan klasör repodur ve içine inilmez.
  `node_modules`, `.venv`, `target`, `build`, `dist` ve gizli klasörler taranmaz.
- Tüm komutlar salt okunurdur ve bir izin listesinden geçer; `--no-optional-locks`, `git status`'un
  index'i yenilemesini engeller. Bir reponun yapılandırması (`core.fsmonitor`, hook'lar, harici diff)
  git'e program çalıştıramaz. Ayrıntılar: [karar 0009](../decisions/0009-sources-are-read-only.md).
- Remote'u olmayan repoda push'lanmamış commit sayılmaz ("remote yok" olarak gösterilir).
- Commit'i olmayan repo hata değil, durumdur.

## Nerede kullanılır

- `nudge repos` komutu ve arayüzdeki "Repolar" sayfası (LLM gerekmez).
- `loose_ends` agent'ının `search_commits` aracı.

## Kabul ölçütleri

Testlerle sabittir (`tests/test_git_repos.py`, `tests/test_read_only.py`): keşif ve atlanan
klasörler, temiz repo, üç tür unutulmuş iş, remote'suz repo, boş repo, commit hash doğrulaması,
izin listesi, fsmonitor'ün çalışmaması ve tam çalıştırmada repo dosyalarının değişmemesi.
