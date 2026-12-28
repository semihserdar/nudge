# Arayüz

## Amaç

Kayıtları, repoları, kaynakları ve çalıştırmaları tek yerden göstermek. Arayüz NiceGUI ile yazılır
([karar 0002](../decisions/0002-nicegui.md)) ve yalnızca `Nudge` servisini kullanır.

## Tema

- Renk, yazı, boşluk ve bileşen kuralları [DESIGN.md](../../DESIGN.md)'dedir. Görünüm `src/nudge/ui/theme.css` dosyasındadır. Gündüz ve gece aynı değişken adlarının iki ayrı
  paletidir; bileşenler ham renk değil değişken kullanır.
- Seçim yapılmadıysa işletim sisteminin teması geçerlidir. Sağ üstteki düğme temayı değiştirir ve
  seçimi `nudge_theme` çerezinde tutar; sunucuda bir şey saklanmaz.
- Yeni bileşen `layout.py` içindeki `box`, `button`, `badge`, `heading` yardımcılarıyla kurulur.

## Yerleşim kuralları

- Pano listeyle başlar: üstünde yalnızca tek satırlık özet, **Tara** ve **Agent'ı çalıştır** durur.
- İş satırında yalnızca başlık, tür ve kaynak görünür. Açıklama, gerekçe ve kaynağın tam yolu satıra
  tıklayınca açılır; düğmeler kullanılan satırda belirir. Renk yalnızca türün noktasındadır.
- Agent'ın bulduğu işte **Agent buldu**, kuralla bulunanda **Tarama buldu** yazar; böylece modelin katkısı
  listede görülür.
- Üst çubuk her sayfanın ne gösterdiğini tek satırla söyler. Menüde işlerle ilgili sayfalar ile agent'ın sayfaları ayrı
  gruplardadır, Ayarlar en alttadır.
- Kart metni karttan taşmaz: tek satırlık değerler "…" ile kesilir ve tamamı ipucunda görünür,
  diğer metinler alt satıra geçer.
- Çalıştırma günlüğü yalnızca agent başlatılınca görünür.
- Ayarlar'daki **Sabah çalışması** kartı durumu ve sıradaki günü yazar; model ayarlı değilse açılamaz. Bu yolla
  yapılan çalıştırma **Çalıştırmalar**'da etiketle ayrılır, açık duran Pano bulunan işleri kendiliğinden gösterir.

## İşlerin listeleri

Pano'daki işler dört listeye ayrılır; her durum tam olarak bir listededir:

| Liste | İçinde |
|---|---|
| Açık | Açık ve "bitmiş olabilir" işler |
| Ertelenen | Geri geleceği gün yakın olan üstte; günü değiştirilebilir ya da iş hemen açılabilir |
| Tamamlanan | Kullanıcının bitirdiği ya da kaynağında işaretlenen işler; yeniden açılabilir |
| Yok sayılan | İş sayılmayanlar; yeniden açılabilir |

- **Ertele** gün sorar: yarın, 3 gün sonra, pazartesi, 30 gün sonra ya da takvimden bir gün. Bugün ya da
  geçmiş bir gün seçilemez.
- İş, günü gelince **Açık** listesinin başına döner. nudge o gün kapalıysa ilk açılışta döner; açık
  bırakılan sayfa dakikada bir bakar.
- Günü olmayan eski ertelemeler "Gün seçilmedi" diye görünür ve kendiliğinden dönmez.

## Arama ve sıra

- Arama başlığa, açıklamaya ve belge adına bakar; yazılan her sözcük geçmelidir. Büyük/küçük harf ve
  I, ı, İ, i ayrımı yapılmaz. Tür ve kimin bulduğu (agent ya da
  kurallar) süzgeçleri aramayla birlikte çalışır.
- **Açık** listesinin sırasını kullanıcı belirler: satır tutamacından sürüklenir, Alt ve ok tuşlarıyla ya
  da satırdaki ok düğmesiyle (**En üste taşı**) taşınır. Arama ya da süzgeç açıkken taşınamaz, çünkü görünmeyen işlerin
  arasındaki yeri belirsiz kalır.
- Sıra veritabanındadır; tarama onu bozmaz. Yeni bulunan, ertelemeden dönen ve yeniden açılan iş en üste
  gelir; **Geri al** işi eski yerine koyar. Agent'ın gördüğü sıra değişmez.

## Klavye

- Kısayolların listesi `?` tuşuyla açılır, ekranda düğmesi yoktur; içeriği `layout.py` içindeki `SHORTCUTS`'tır.
- Bir öğeye tuş vermek için `data-shortcut`, ok tuşlarıyla gezilen liste için `data-rows` ve `data-row`
  özellikleri yazılır; davranış `src/nudge/ui/keyboard.js` dosyasındadır.
- Metin kutusuna yazarken ve Ctrl, Alt ya da Cmd basılıyken kısayollar çalışmaz. Pencere açıkken
  yalnızca o pencerenin tuşları çalışır.
- Bir işi kapatan tuşlar (B, E, Y) ve yeniden açan tuş (A) yalnızca seçili satırda çalışır; Z son değişikliği geri alır.
- Agent'ı çalıştırmanın kısayolu yoktur: para harcar, yanlışlıkla başlamamalıdır.
- Pencereler `layout.dialog()` ile açılır: Esc kapatır, dışarı tıklamak kapatmaz.

## Kabul ölçütleri

`tests/test_ui.py` ile sabittir:

1. İki palet aynı değişkenleri tanımlar.
2. Metin ve zemin çiftleri iki modda da en az 4,5:1 kontrast verir.
3. Her kayıt türünün, durumunun ve bitiş nedeninin Türkçe etiketi vardır.
4. Kodda kullanılan her kısayol, kısayol listesinde vardır.
5. Her kayıt durumu tam olarak bir listede görünür.
6. Erteleme için önerilen günler gelecektedir ve aynı gün iki kez önerilmez.
7. Arama, Türkçe ve İngilizce i harflerini ayırmaz.
8. Agent'ın ve kuralların bulduğu işler ayrı ayrı gösterilebilir.
9. DESIGN.md'deki renkler arayüzdekilerle aynıdır; yazı boyu ve köşeler onun ölçeğindendir. Sayfalar kendi rengini
   ya da stilini yazmaz.

`tests/test_app.py` ile sabittir: kullanıcının sırası taramadan ve yeniden başlatmadan sonra korunur, yeni
iş üste gelir, geri alınan iş eski yerine döner.
