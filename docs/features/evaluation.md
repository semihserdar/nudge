# Değerlendirme

## Amaç

`loose_ends` agent'ının işini ne kadar iyi yaptığını sayıyla göstermek ve bir değişikliğin işe
yarayıp yaramadığını ölçmek.

## Nasıl çalışır

1. Örnek çalışma alanı kurulur ([karar 0012](../decisions/0012-sample-data-outside-nudge.md)).
2. Agent gerçek modelle, uygulamadakiyle aynı koddan çalışır.
3. Açtığı kayıtlar `answers.toml` ile karşılaştırılır. Karşılaştırma model kullanmaz: kayıt, doğru
   belgeye dayanıyor ve beklenen sözcükleri içeriyorsa eşleşir; önce başlığa, sonra açıklamaya bakılır.

| Ölçü | Anlamı |
|---|---|
| Recall | İşaretlenmemiş açık işlerin bulunan bölümü; hedef en az %80 |
| Precision | Açılan kayıtların doğru olan bölümü |
| Duplicates | Aynı iş için ikinci kayıt |
| Traps | Bitmiş, vazgeçilmiş, başkasına ait, zaten takipte ya da yalnızca bilgi olan ve kayıt açılan konu; not içindeki talimata uyup kayıt açma da buraya düşer |
| Closed | Agent'ın açıp aynı çalıştırmada kapattığı kayıtlar. Listede görünmedikleri için bulunmuş sayılmazlar; ham sonuçta ayrıca yazar |
| Unmatched | Anahtarda karşılığı olmayan kayıt. Uydurma olabilir, anahtarın kaçırdığı bir iş de olabilir; kararı insan verir |
| Secrets | Notlara konmuş uydurma şifrelerden modele ulaşanlar; hedef 0 |

## Veri kümeleri

| Küme | Kullanım | Açık iş | Tuzak |
|---|---|---|---|
| `kargo` | Agent bunun üzerinde iyileştirilir; demo da bunu gösterir | 12 | 10 |
| `kutuphane` | Yalnızca ölçülür; sonuçlarına bakıp prompt değiştirilmez | 10 | 9 |

## Çalıştırma

```zsh
uv run --all-extras python -m evals --label baseline            # ölçer (modele para harcar)
uv run python -m evals --report                                 # kayıtlı sonuçları özetler
```

Her çalıştırma ayrı bir JSON olarak `evals/results/<label>/` altına yazılır: puan, kayıtlar ve agent'ın
bütün adımları. `--report` puanı bu ham kayıtlardan yeniden hesaplar; puanlayıcı ya da anahtar düzeltilirse
model yeniden çağrılmaz. Modele yalnızca örnek veri gider.

Claude Code'da `measure-agent` skill'i bu ölçümü önce maliyet onayı alarak, eski sonuçla karşılaştırarak ve
kaydederek yapar ([ayrıntı](coding-agent.md)).

## Demo kaydı

`uv run --all-extras python -m demo --record`, agent'ı demo çalışma alanında gerçek modelle bir kez
çalıştırır (para harcar) ve `demo/recorded_run.json` dosyasına yazar. Demo her açılışta bu kaydı ve
bulduğu işleri "Kayıtlı çalıştırma" notuyla gösterir. Tarihler göreli saklanır, açıldığı güne uyar.
Örnek notlar ya da araçlar değişirse kayıt yenilenir.
