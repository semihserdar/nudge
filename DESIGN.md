---
version: alpha
name: nudge
description: Yerel çalışan iş listesi. Sakin, sıkı ve okunaklı; gündüz ve gece paletli.
colors:
  primary: "#0f6b6b"
  light:
    bg: "#f4f6f8"
    surface: "#ffffff"
    surface-sunken: "#f0f3f6"
    surface-hover: "#f8fafb"
    sidebar: "#ffffff"
    line: "#dfe4ea"
    line-strong: "#c3ccd6"
    text: "#17212e"
    text-soft: "#46536a"
    text-faint: "#5f6b7f"
    accent: "#0f6b6b"
    accent-hover: "#0b5656"
    accent-soft: "#e0f0ef"
    on-accent: "#ffffff"
    blue: "#1f55b5"
    blue-soft: "#e6eefb"
    amber: "#8a5200"
    amber-soft: "#fdf0d9"
    rose: "#b0273f"
    rose-soft: "#fce8eb"
    green: "#1d6b3c"
    green-soft: "#e2f3e8"
  dark:
    bg: "#0f1317"
    surface: "#171c22"
    surface-sunken: "#11161b"
    surface-hover: "#1c222a"
    sidebar: "#13181d"
    line: "#29313b"
    line-strong: "#3f4a58"
    text: "#e8ecf1"
    text-soft: "#b4bfcc"
    text-faint: "#8d9aaa"
    accent: "#63c9c1"
    accent-hover: "#83d9d2"
    accent-soft: "#17302f"
    on-accent: "#0a1f1e"
    blue: "#94b8f7"
    blue-soft: "#1a2740"
    amber: "#efbd6c"
    amber-soft: "#33270f"
    rose: "#f59aa9"
    rose-soft: "#3a1c23"
    green: "#82d3a0"
    green-soft: "#17301f"
typography:
  figure:
    fontFamily: 'Inter, "Segoe UI", system-ui, sans-serif'
    fontSize: 22px
    fontWeight: 650
  page-title:
    fontFamily: 'Inter, "Segoe UI", system-ui, sans-serif'
    fontSize: 18px
    fontWeight: 650
  title:
    fontFamily: 'Inter, "Segoe UI", system-ui, sans-serif'
    fontSize: 16px
    fontWeight: 650
  item-title:
    fontFamily: 'Inter, "Segoe UI", system-ui, sans-serif'
    fontSize: 15px
    fontWeight: 550
  body:
    fontFamily: 'Inter, "Segoe UI", system-ui, sans-serif'
    fontSize: 14px
    fontWeight: 400
  button:
    fontFamily: 'Inter, "Segoe UI", system-ui, sans-serif'
    fontSize: 14px
    fontWeight: 600
  caption:
    fontFamily: 'Inter, "Segoe UI", system-ui, sans-serif'
    fontSize: 13px
    fontWeight: 400
  badge:
    fontFamily: 'Inter, "Segoe UI", system-ui, sans-serif'
    fontSize: 12px
    fontWeight: 600
  code:
    fontFamily: '"JetBrains Mono", ui-monospace, monospace'
    fontSize: 12.5px
    fontWeight: 400
rounded:
  sm: 6px
  md: 8px
  lg: 12px
spacing:
  xs: 4px
  sm: 8px
  md: 12px
  lg: 16px
  xl: 20px
  2xl: 24px
  3xl: 32px
components:
  button:
    textColor: "{colors.light.text-soft}"
    typography: "{typography.button}"
    rounded: "{rounded.md}"
    height: 38px
  button-hover:
    backgroundColor: "{colors.light.surface-sunken}"
    textColor: "{colors.light.text}"
  button-primary:
    backgroundColor: "{colors.light.accent}"
    textColor: "{colors.light.on-accent}"
  button-primary-hover:
    backgroundColor: "{colors.light.accent-hover}"
    textColor: "{colors.light.on-accent}"
  button-small:
    height: 32px
  card:
    backgroundColor: "{colors.light.surface}"
    textColor: "{colors.light.text}"
    rounded: "{rounded.lg}"
    padding: 20px
  badge:
    backgroundColor: "{colors.light.surface-sunken}"
    textColor: "{colors.light.text-soft}"
    typography: "{typography.badge}"
    rounded: "{rounded.sm}"
    height: 22px
omitted:
  - section: motion
    reason: "Özel animasyon yok; satır ve düğmeler anında değişir"
---

# nudge tasarım sistemi

Arayüze ekran ya da parça ekleyen herkes, insan ya da kodlama agent'ı, önce bu dosyayı okur. Amaç, yeni
ekranın eskisiyle aynı üründen çıkmış görünmesidir.

Değerler mevcut arayüzden çıkarıldı. Uygulanan dosya [`theme.css`](src/nudge/ui/theme.css)'tir; değer değişirse ikisi
birlikte değişir. Renkler, yazı boyları ve köşeler `tests/test_ui.py` ile karşılaştırılır. Ekranların nasıl
davrandığı [docs/features/ui.md](docs/features/ui.md)'dedir. Dosya
[DESIGN.md biçimini](https://github.com/google-labs-code/design.md) izler; bölüm adları bu yüzden İngilizcedir.

## Overview

nudge sabah açılıp "ne yapmalıyım?" sorusuna bakılan bir araçtır. Bu yüzden:

- **Liste önce gelir.** Karşılama metni, büyük başlık ya da grafik listenin önüne geçmez.
- **Sakindir.** Zemin gri ve beyazdır; renk az kullanıldığı için görüldüğü yerde bir şey anlatır.
- **Sıkıdır ama ezmez.** Satırda yalnızca karar vermek için gereken durur, gerisi istenince açılır.
- **Dürüsttür.** Agent'ın bulduğu ile kuralın bulduğu ayrı yazılır; "bitmiş olabilir" kesinlik gibi gösterilmez.

## Colors

Gündüz (`light`) ve gece (`dark`) aynı adları taşıyan iki ayrı palettir; gece, gündüzün tersi değildir.
CSS'te `var(--accent)` gibi yazılır, bileşende ham renk kullanılmaz. `primary`, gündüzün `accent` rengidir.

| Belirteç | Ne için |
|---|---|
| `bg`, `sidebar` | Sayfa ve kenar çubuğu zemini |
| `surface`, `surface-sunken`, `surface-hover` | Kart; kartın içindeki çukur alan; üzerine gelinen satır |
| `line`, `line-strong` | Ayırıcı çizgi; düğme ve alan kenarı |
| `text`, `text-soft`, `text-faint` | Ana metin; ikincil metin; kaynak ve tarih gibi yardımcı bilgi |
| `accent`, `accent-hover`, `accent-soft`, `on-accent` | Vurgu; üzerine gelince; seçili zemin; vurgu üstündeki metin |
| `blue`, `amber`, `rose`, `green` ve `-soft` eşleri | Yalnızca anlam: tür, uyarı, hata, başarı |

**Vurgu rengi (petrol yeşili) az yerdedir:** ana düğme, bulunulan sayfa, seçili öğe, bağlantı, odak çerçevesi ve
"Agent buldu". Süs için kullanılmaz; her yerde olursa ana düğme görünmez olur.

**Türlerin rengi sabittir:** Yapılacak mavi, Benden bekleniyor sarı, Repo düzeltmesi gül, Karar adayı petrol yeşili.
İş satırında renk yalnızca küçük noktadadır. Renk tek başına bilgi taşımaz, yanında adı da yazar.

## Typography

Inter; yüklü değilse sistem yazı tipi. Yazı tipi internetten indirilmez, çünkü nudge yerel çalışır.

| Düzey | Nerede |
|---|---|
| `figure` | Pano özetindeki sayılar |
| `page-title` | Üst çubuktaki sayfa adı |
| `title` | Kart ve pencere başlığı |
| `item-title` | Listedeki işin başlığı |
| `body`, `button` | Metin ve düğme |
| `caption` | Kaynak, tarih, yardım ve hata metni |
| `badge` | Etiket |
| `code` | Yol, komut ve agent adımları |

Önem, boyuttan çok kalınlık ve renkle verilir. Yeni yazı boyu eklenmez.

## Layout

- Solda 232px kenar çubuğu, üstte 64px başlık, ortada en çok 1200px genişliğinde içerik. Üst çubuk tam
  genişliktedir: sayfa adı solda, menünün yanında; bütün uygulamaya ait düğmeler sağ köşede.
- Üst çubukta sayfanın adı ve ne gösterdiğini söyleyen tek satır durur; aynı açıklama sayfada yinelenmez.
- Kenar çubuğunda günlük sayfalar iki grupta (İşler, Agent), Ayarlar en alttadır. Kısayol numarası üzerine gelince görünür.
- Sayfa bölümleri arası 24px, kart içi 20px, yan yana öğeler arası 8-12px. Yeni parça `spacing` adımlarını kullanır;
  CSS'te hizalama için birkaç ara değer de vardır.
- Aynı türden kayıtlar ayrı ayrı kart değil, tek kart içinde çizgiyle ayrılan satırlardır.
- Dar ekranda öğeler alt satıra geçer, yatay kaydırma çıkmaz. Uzun ad "…" ile kesilir, tamamı ipucundadır.

## Elevation & Depth

Gündüz kart, ince kenar ve çok hafif bir gölgeyle ayrılır. Gece gölge yoktur; katmanlar gri tonu ve çizgiyle
ayrılır. İç içe kart yapılmaz, içerideki alan için `surface-sunken` kullanılır.

## Shapes

`sm` etiket ve klasör satırı, `md` düğme, alan ve iç alan, `lg` kart ve pencere, tam yuvarlak yalnızca tür noktası. Hap
biçiminde düğme yoktur.

## Voice & Content Strategy

- Türkçe, kısa ve düz. Düğme ne yaptığını söyler: "Tara", "Kaynak ekle", "Yok say".
- Ünlem, övgü ve emoji yoktur.
- Hata mesajı neyin olmadığını ve ne yapılacağını söyler.
- Boş ekran, neden boş olduğunu ve sonraki adımı yazar.
- Para harcayan ya da notu modele gönderen işlem, bunu yapmadan önce söyler.

## Components

Yeni ekran [`layout.py`](src/nudge/ui/layout.py)'deki yardımcılarla kurulur; NiceGUI'nin varsayılan görünümü
kullanılmaz. Yukarıdaki değerler gündüz içindir, gece aynı adın `dark` değeri geçerlidir.

| Parça | Yardımcı | Kural |
|---|---|---|
| Sayfa | `frame(path)` | Her sayfa bununla açılır |
| Düğme | `button(metin, simge, işlev, tür)` | Bir alanda tek `primary`; satır içinde `small`; yalnız simgeyse `icon` ve `aria-label` |
| Etiket | `badge(metin, renk)` | Durum içindir, tıklanmaz |
| Başlık | `heading(metin, not)` | Kart ve bölüm başlığı |
| Kart | `box("n-card n-pad")` | Liste ise `n-card n-list` |
| Pencere | `dialog()` | Esc kapatır, dışarı tıklamak kapatmaz |
| Boş durum | `empty_state(simge, metin)` | Boş liste bununla gösterilir |

Logo [`logo.svg`](src/nudge/ui/logo.svg)'dir: "n" harfi ve küçük bir bildirim noktası, yani hafif bir dürtme. İki temada da aynıdır,
sekme simgesi olarak da kullanılır; rengi değiştirilmez, yanına başka simge konmaz.

Simgeler Material Icons'tandır. Menüde simge çizgilidir, bulunulan sayfada dolu. Odaklanan öğe 2px `accent` çerçeve alır; bu çerçeve kaldırılmaz.

## Do's and Don'ts

| Yap | Yapma |
|---|---|
| Değişken ve hazır sınıf kullan | Python'da renk ya da satır içi stil yazma |
| İki temada ve dar ekranda bak | Yalnızca gündüz temasında deneme |
| Metinde en az 4,5:1 kontrast sağla | `text-faint`'i önemli bilgi için kullanma |
| Her işi klavyeyle de yapılabilir kıl | Yalnızca fareyle çalışan ya da adı olmayan simge düğmesi ekleme |
| Rengi anlam için kullan | Geçişli zemin, süs resmi ya da yeni vurgu rengi ekleme |
| Ayrıntıyı satır açılınca göster | Satırı düğme ve etiketle doldurma |
