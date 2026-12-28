# nudge: niyet

> Durum: onaylandı, 28 Aralık 2026. Amaç, kapsam ya da başarı ölçüsü değişirse yeniden onaylanır.

## Problem

Gün içinde yapmam gereken pek çok şey, asıl işimin arasında ortaya çıkıyor. Bir toplantıda "buna
sonra bakalım" diyoruz. Kod incelerken o an düzeltemeyeceğim bir eksik görüyorum. Claude Code ile
çalışırken kapsam dışı bıraktığımız bir konu oluyor. Hepsini not alıyorum, ama notlar farklı
günlere ve dosyalara dağılıyor.

Bunların çoğu Jira'da task açmayı hak edecek kadar büyük ya da net değil; her biri için task açmak
istemiyorum. Açmayınca da takip edecek bir yer kalmıyor. Not geçmişte kalıyor, iş ancak biri
sorduğunda ya da sorun yeniden çıktığında aklıma geliyor. Not almak kolay, notu geri bulmak zor.

Dağınık ve eskide kalan bu notları derli toplu görmek, unuttuklarımın bana hatırlatılmasını
istiyorum.

## Kimin için

Kendim için: işlerini Obsidian'da not alan, birkaç repoda birden çalışan bir yazılım mühendisi.

Projeyi değerlendiren ya da merak eden biri de benim notlarıma ihtiyaç duymadan, örnek verilerle
deneyebilmeli.

## Nasıl kullanacağım

Sabah açıp o gün neye bakmam gerektiğini göreceğim. Gün içinde açık duracak; biten işi kapatacağım,
yeni aldığım notlar listeye eklenecek.

## Ne yapmalı

Tek cümleyle: **Sabah açtığımda, notlarımda açık kalan işleri nereden geldikleriyle birlikte tek
listede göstermeli ve unutmak üzere olduklarımı öne çıkarmalı.**

Bunun için:

1. Notlarımda `- [ ]` ile işaretlediğim işleri kendiliğinden listeye almalı; notta işaretlediğimde
   kapatmalı.
2. İşaretlemeyi unuttuğum işleri de bulmalı. Yapay zekâ burada gerekli: bir cümlenin açık bir iş mi,
   bilgi mi, yoksa bitmiş bir konu mu olduğunu anlamak yorum ister.
3. Her işin hangi nottan geldiğini göstermeli. Kaynağını gösteremediği bir işi listeye eklememeli.
4. Aynı işi iki kez yazmamalı.
5. Uzun süredir bekleyen işleri hatırlatmalı; ertelediğim iş, seçtiğim gün geri gelmeli.
6. Bir işin bittiğine kendisi karar vermemeli. En fazla "bitmiş olabilir" demeli, kararı ben
   vermeliyim.
7. Yapay zekânın ne okuduğunu, ne yaptığını ve ne kadar token harcadığını görebilmeliyim.

## Veri ve gizlilik

- Notlarıma yalnızca okumak için erişmeli, hiçbirini değiştirmemeli.
- Hangi klasörlerin okunacağını ben belirlemeliyim; gerisine bakmamalı.
- Teslim edilen projede gerçek notlarım, şirket ya da müşteri bilgisi bulunmamalı. Proje, uydurma
  bir yazılımcının uydurma notları ve repolarıyla gelmeli; demo, ölçüm ve video bu verileri
  kullanmalı.
- Demo, benim gerçek kayıtlarımdan tamamen ayrı çalışmalı.

## Kapsam dışı

- Jira, Teams, e-posta ya da takvime bağlanmak.
- Notları düzenlemek, commit atmak, birine mesaj göndermek gibi benim adıma iş yapmak.
- Jira'nın yerine geçmek: atama, sprint, tahmin ya da ekip takibi.
- Birden fazla kullanıcı, kullanıcı girişi ve mobil uygulama.
- Claude Code konuşmalarının kendisini okumak. Oradan aldığım notları okuması yeterli.

## İşe yaradığını nasıl ölçeceğiz

Örnek verinin içine hangi işlerin açık, hangilerinin bitmiş ya da yalnızca bilgi olduğu önceden
yazılır. Yapay zekâ bu cevapları görmeden çalışır, sonucu cevaplarla karşılaştırılır.

| Ölçü | Hedef |
|---|---|
| İşaretlenmemiş açık işlerin bulunma oranı | En az %80 |
| Uydurma kayıt (hiçbir notta karşılığı olmayan iş) | 0 |
| Bitmiş iş, bilgi notu ya da tekrar olduğu hâlde eklenen kayıt | Sayılır ve raporlanır |
| Harcanan token | Her çalıştırmada ölçülür; iyileştirme öncesi ve sonrası karşılaştırılır |
| Projeyi ilk kez gören birinin demoyu açması | README'deki tek komutla |
