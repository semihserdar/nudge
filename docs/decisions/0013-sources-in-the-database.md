# 0013. Kaynaklar arayüzden yönetilir ve nudge'ın veritabanında durur

- Durum: kabul
- Tarih: 2026-12-28

## Bağlam

Kaynak eklemek için `config/nudge.toml` elle düzenleniyor ve uygulama yeniden başlatılıyordu. Tek vault
ve tek proje belgeleri klasörü tanımlanabiliyordu. Projeyi deneyen birinin Obsidian kullanması da
gerekmez; notlar sıradan bir klasörde `.txt` olarak durabilir.

## Karar

- Kaynaklar `sources` tablosunda durur ve Ayarlar sayfasından eklenir, düzenlenir, kapatılır, çıkarılır.
  nudge yalnızca `data_dir`'e yazdığı için ([0009](0009-sources-are-read-only.md)) yer burasıdır.
- Ayar dosyasındaki kaynaklar bir kez, veritabanında hiç kaynak yokken aktarılır. Sonra tek kaynak
  listesi veritabanıdır. Model, sınırlar ve `data_dir` dosyada kalır.
- Üç tür vardır: not klasörü, proje belgeleri, git. Not klasörü Obsidian vault'uysa `.md`, değilse
  `.md` ve `.txt` okunur.
- Aktarılan kaynağın ref'leri numarasızdır (`obsidian:a.md`); sonradan eklenenler numara taşır
  (`obsidian@3:a.txt`). Böylece eski kayıtlar ve ölçümler geçerli kalır. `obsidian` adı bu yüzden bütün
  not klasörleri için kullanılır.
- Çıkarılan kaynağın satırı silinmez, gizlenir. Aynı klasör yeniden eklenince eski numarasını alır ve
  işleri ikinci kez eklenmez.
- Kaydetmeden önce klasör denetlenir ve ne okunacağı gösterilir. `data_dir`'i içeren klasör reddedilir.

## Reddedilen alternatifler

- **`nudge.toml`'a yazmak:** `data_dir` dışına yazmak demektir, kullanıcının yorumlarını da bozar.
- **Dosya ile veritabanını birleştirmek:** aynı kaynak iki yerde farklı tanımlanabilir; hangisinin
  geçerli olduğu anlaşılmaz.
- **Ref'lere kaynağın adını yazmak:** ad değişince kayıtların kaynağı kaybolur.

## Sonuçlar

Aktarımdan sonra dosyadaki kaynak satırlarını değiştirmenin etkisi yoktur; örnek ayar dosyası bunu
yazar. Arayüzü açabilen kişi okunacak klasörü seçebilir; arayüz bu yüzden varsayılan olarak yalnızca
yerel makineye açıktır.
