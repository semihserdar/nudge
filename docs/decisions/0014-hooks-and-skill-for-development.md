# 0014. Hook ve skill, nudge'ın agent'ında değil geliştirme sürecinde kullanılır

- Durum: kabul
- Tarih: 2026-12-28

## Bağlam

Kurallar AGENTS.md'de yazılıydı ve uyulması kodlama agent'ına kalmıştı. İki kuralın çiğnenmesi geri alınamaz
zarar verir: herkese açık depoya anahtar göndermek ve notların salt okunurluğunu sınayan testi gevşetmek. Agent
ölçümü de üç kez yapılmış, adımları her seferinde yeniden anlatılmıştı.

## Karar

- İki `PreToolUse` hook'u: commit ve push öncesi gizli bilgi kontrolü, korunan dosyalar. Hook çalışamazsa işlem durur.
- Ölçüm için bir skill: `measure-agent`. Para harcamadan önce onay ister.
- Hook'lar yalnızca standart kütüphaneyi kullanır; anahtar biçimleri `nudge.redact`'ten gelir, ikinci bir liste tutulmaz.

## Reddedilen alternatifler

- **nudge'ın agent'ına skill:** tek görevi var ve talimatı `prompt.md`'ye sığıyor; bölmek modele fazladan bir adım
  attırır, bir şey kazandırmaz.
- **nudge'ın döngüsüne hook:** kanıt denetimi, maskeleme ve sınırlar zaten kodda ve testli; araya genel bir
  mekanizma koymak aynı işi dolaylı yapar.
- **Commit kontrolünde ad ve değer kuralları (`password = …`):** sıradan kodda da eşleşir; sürekli yanlış alarm veren
  kontrol kapatılır.
- **Git'in kendi `pre-commit` hook'u:** elle atılan commit'i de görürdü, ama depoyla gelmez; her kopyada ayrıca kurulmalıdır.

## Sonuçlar

- Hook'lar yalnızca Claude Code'da çalışır. Başka araçlar için AGENTS.md'deki kurallar geçerlidir.
- Korunan üç dosya değişecekse değişikliği kullanıcı yapar.
