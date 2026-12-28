# Kaynaklar

## Amaç

nudge'ın hangi klasörleri okuyacağını arayüzden belirlemek. Tasarım:
[karar 0013](../decisions/0013-sources-in-the-database.md).

## Türler

| Tür | Ne okunur | Koşul |
|---|---|---|
| Not klasörü | Obsidian vault'unda `.md`; başka klasörde `.md` ve `.txt` | En az bir okunabilir dosya |
| Proje belgeleri | `decisions/`, `work/`, `features/` ve takip listesi | `decisions/` ya da `work/` klasörü |
| Git | Klasörün kendisi ya da altındaki repolar | En az bir repo |

Vault, içindeki `.obsidian` klasöründen tanınır. Notun hangi programla yazıldığı önemli değildir;
kaydedilmemiş sekmeler okunamaz. UTF-8, UTF-16 ve eski Windows Türkçe kodlaması (Windows-1254) okunur.
Gizli dosya ve klasörler, 2 MB'tan büyük dosyalar ve klasörün dışına çıkan bağlantılar atlanır.

## Davranış

- **Gözat**, bilgisayardaki klasörleri gösterir; Obsidian vault'u, proje belgeleri ve git repoları
  işaretlidir. Tarayıcı seçilen klasörün tam yolunu sayfaya vermediği için listeyi nudge'ın kendisi okur.
- **Kontrol et**, kaç dosya okunacağını ve örneklerini gösterir; form değişirse yeniden kontrol gerekir.
- **Yalnızca seçtiklerim** ile alt klasör ya da tek not seçilir. Hiçbir şey seçilmezse kaydedilmez.
- **İlk okumada** not klasöründe ne kadar geriye gidileceğini belirler (varsayılan 7 gün). Sonraki
  okumalar yalnızca değişen notları kapsar; sonradan açılan bir alt klasörün eski notları da değişince okunur.
- **Takip listesi**, proje belgelerinde açık `- [ ]` satırı olan `.md` dosyalarından seçilir.
  `followups.md` varsa seçili gelir, yoksa "Takip listesi yok" seçilidir. Kontrol, listedeki açık
  satırları sayar.
- İç içe klasörler kaydedilebilir, ama aynı dosyayı iki kaynak okuyacaksa uyarı çıkar.
- **Kapatılan** ya da **çıkarılan** kaynak okunmaz; dosyalara dokunulmaz, bulunmuş işler listede kalır.
  Çıkarılan klasör yeniden eklenirse işleri kaldığı yerden izlenir.
- Klasör bulunamazsa hiçbir iş kapatılmaz, kullanıcıya bildirilir. Proje belgelerinden biri okunamazsa da o klasör
  için aynısı olur. Okunamayan not sonraki taramada yeniden denenir.
- Bir not eski değişme tarihiyle eşitlenirse değişmiş sayılmaz; bu bilinen bir sınırdır.

## Kabul ölçütleri

`tests/test_sources.py` ile sabittir.
