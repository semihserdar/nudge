# Haftalık ekip raporu (`weekly_report`) — plan dışı

## Amaç

Ekibin bir haftalık commit'lerinden, kullanıcının her hafta verdiği birkaç cümlelik raporun
taslağını hazırlamak. Kullanıcı taslağı düzenler ve kopyalar.

## Neden agent

`git log`'u özetlemek tek başına bir iş akışıdır. Agent'ın karar verdiği yerler:

- Konusu belirsiz commit'lerde (`fix`, `wip`) diff'e bakıp bakmamak.
- Farklı repolara dağılmış aynı işi tek konu altında toplamak (aynı iş anahtarı, aynı dal adı).
- Geçen haftanın raporuyla karşılaştırıp süren ve biten işleri ayırmak.

## Kaynaklar ve araçlar (taslak)

| Araç | Görev |
|---|---|
| `list_commits(repo?, since, until)` | Tüm yazarların commit'leri, merge'ler hariç |
| `show_commit(repo, sha)` | Mesaj, diff stat ve patch'in başı |
| `previous_reports(n)` | Önceki raporlar (üslup için few-shot örnek ve süreklilik) |
| `save_draft(text)` | Taslağı kaydeder (durum yazar) |

Rapor, repoların yerelde bilinen durumunu okur. Ekibin son commit'lerinin görünmesi için repolar
güncel olmalıdır; `git fetch` repoya yazdığı (remote ref'leri) için nudge onu çalıştırmaz
([karar 0009](../decisions/0009-sources-are-read-only.md)). Arayüz, en eski fetch zamanını gösterip
kullanıcıyı uyarır; fetch'i kullanıcı yapar.

## Kabul ölçütleri (taslak)

1. Rapor 3–6 cümle, Türkçe, kişi değil iş odaklıdır.
2. Her cümle en az bir commit'e dayanır; arayüzde cümleden commit'lere gidilebilir.
3. Önceki raporlarla aynı üslupta yazar (few-shot örnekler kullanıcıdan alınır).
