# Değerlendirme denemesi 2

Deneme etiketlemesi için üretilen değerlendirici dosyaları. Pilot 2'nin `questions-v3` sonuçlarından (6 video × 2 koşul) "anahtar yanlış" (A) kuralıyla ve değerlendirme yönergesinin metniyle yeniden üretildi (2026-11-25).

Dosyalar ve yönerge 30 Kasım 2026'da, açılış görüşmesiyle birlikte WhatsApp üzerinden değerlendiricilere ayrı ayrı iletildi; teslim en geç 10 Aralık 2026; anlaşmazlıkların tartışması yazılı olarak yapıldı: en öğretici 24 anlaşmazlık, iki değerlendiricinin gerekçelerini ve ortak kararlarını yazacağı bir listeyle 3 Aralık 2026'da kendilerine iletildi ve 12 Aralık 2026'da teslim edildi; ortak kararı değerlendiriciler verir, proje öğrencisi puan vermez. Değerlendiriciler puanlamayı 1–2 Aralık 2026'da tamamlayıp dosyalarını teslim etti.

### Teslim edilen dosyaların kaynağı

İki değerlendirici puanlamayı kendi bilgisayarlarında bir metin dosyasında yaptı. Puanlarını ve notlarını Excel'e aktarmak için bir yapay zekâ aracı kullandılar (bildirdiklerine göre ChatGPT ya da Claude; hangisi olduğunu kesin belirtmediler). Gerekçeleri işi kolaylaştırmaktı. İkisi de aracı yalnızca aktarma için kullandığını, puanları ve notları kendisinin verdiğini proje öğrencisine yazılı olarak bildirdi (9 Aralık 2026). Puanlamanın yapıldığı metin dosyaları saklanmadığından aktarmanın doğruluğu bağımsız olarak doğrulanamıyor; bu deneme etiketlemesinin bir sınırlılığıdır. Deneme sonuçları ana deneye girmez.

- Değerlendirici A: Teslim edilen dosya dağıtılan dosya değil. Araçla 2 Aralık 2026 16:26'da (Türkiye saati) sıfırdan oluşturulmuş; bu yüzden Yönerge ve transkript sayfaları yok ve "Yazım maddeleri" sayfasının adı "Yazım Hataları". SHA-256: `b55d8d4a1997d3aedea9593e7af576417f46a57d9df98055b4d1eb341855a808`.
- Değerlendirici B: Teslim edilen dosya dağıtılan dosyanın kendisi; araçla 2 Aralık 2026 14:11'de yeniden kaydedilmiş. SHA-256 (teslim edildiği hâliyle): `e9132ea50a1c2b4883ccbddc81c818ccdd37080aff18296ee783b9d3363977cd`. S005'teki cevaplanabilirlik puanı (2), "anahtar yanlış" işaretiyle çeliştiği için değerlendiricinin talimatıyla proje öğrencisi tarafından yönergeye uygun olarak 1'e düzeltildi; başka hiçbir hücre değiştirilmedi (iki dosya hücre hücre karşılaştırıldı; tek fark Sorular sayfası N7); analizde kullanılan dosyanın SHA-256 özeti: `7150827b614894a17c54ea46475c28cfbe3954359b1dce6e30dfd637fe29d3e8`. Hafta-7'de danışmanla Drive üzerinden paylaşılan B dosyası bu dosyanın bayt bayt aynısı değildir; SHA-256 özeti: `4c7d6fe64e77130f6d200e5910fb0e17a57e36b7974dd81cd631e5e39ccd2edf`. Paylaşılan kopyayı Google E-Tablolar yeniden kaydetmiş: dosya yapısı bu programın dışa aktarımına özgü, dosyanın içindeki tarih 8 Aralık 2026. 16 Aralık 2026'da yapılan karşılaştırmada hücre değerleri analizde kullanılan dosyayla (`7150827b…`) birebir aynı çıktı. Bu kopya analizde kullanılmadı. Bundan sonra danışmanla yalnızca kayıtlı dosyalar paylaşılacak ve paylaşılan dosyalar Drive'da açılıp düzenlenmeyecek.

Ana deneyde bu durum tekrarlanmayacak: değerlendiriciler puanlamayı dağıtılan Excel dosyasında yapacak, dosya teslim anında SHA-256 özetiyle kaydedilecek ve bir düzeltme gerekirse değerlendiricinin kendisi yapacak (kurallar 12 Aralık 2026'da [ana deney protokolüne](../../ana-deney-protokolu.md) eklendi).

### Yazılı tartışmaya giden 24 anlaşmazlığın seçimi

Listeye şu sorular alındı (bir soru birden çok ölçütten gelebilir): Bloom düzeyinde ayrışan 12 sorunun tamamı, "anahtar yanlış" işaretinde ayrışan 5 sorunun tamamı, cevaplanabilirlikte en az 2 puan fark olan 7 soru ve madde 4'te (en uzun seçenek doğru) ayrışan 5 soru. Bir puanlık cevaplanabilirlik farkları ile madde 1 ve 2'deki ayrışmalar listeye alınmadı; bunlar yönergenin 2. sürümünde örneklerle ele alınacak. Deneme ana deneye girmediği için seçim yapıldı; ana deneyde bütün anlaşmazlıklar tartışılacak.

### Yazılı tartışmanın sonuçları (2026-12-12)

24 anlaşmazlığın hepsinde ortak karar verildi; "anlaşılamadı" yok.

- Bloom düzeyi (12 soru): 10 Hatırlama, 2 Anlama (S005, S043). Olumsuz köklü beş sorunun (S003, S010, S011, S031, S049) hepsi Hatırlama.
- Anahtar yanlış (5 soru): yalnız S032'de anahtar yanlış. S017, S023, S061'de anahtar doğru, cevaplanabilirlik 3 (kökte tanıma hatası, sorulan nokta videoyla uyuşuyor). S066'da anahtar doğru, madde 18 var.
- Madde 4 (5 soru): S020 ve S042'de var; S006, S013, S041'de yok.
- Cevaplanabilirlik: S011 → 4; S056, S060 → 3.

Değerlendiriciler tartışma listesini doldururken bir yapay zekâ aracı kullanmıştır. Gerekçeler değerlendiricilerin kendi cümleleriyle yazılmış; ortak kararlar ve yönerge notları araçla yazıya dökülmüştür. Değerlendiriciler kararların kendilerine ait olduğunu bildirmiştir. Bu nedenle ortak kararlar ve değerlendiricilerin yönerge notları yönergenin 2. sürümüne doğrudan değil, öneri olarak alınacaktır.

Teslim alınan tartışma listesi dosyaları (SHA-256, depo dışında saklanıyor):

- `bfdc7419604cbcbc4991244831abc95e89584d3562c1018520b327560deddcb3`
- `16ce9a802a52251811802e58dc123831d8bd49e295e242e0589f88125d01e7e8`
- `eabbe41708396cc7fb7fae08dc0d0a638717ab821e5d428f6ed616074257b001` (analizde kullanılan)

### Dosya bilgileri

- Soru: 69. Üretilemeyen konu: 3. Eksik çift: 0. 6 video × 2 koşul × 6 konu = 72 konunun 3'ünde soru üretilemedi.
- Tohum: 20261125.
- İstem sürümü: questions-v3.
- Yönerge: `docs/degerlendirme-yonergesi-v1.md`, SHA-256 `5dad86252b148682840cbfce7e93240655c07c266ac39df0f571c4bb3c8eff74`. Bu değer değerlendirici dosyalarının "Yönerge" sayfasının başında (ilk 12 karakter) ve anahtarda (`guide`) yazılıdır.
- Video bilgisi: `docs/bulgular/degerlendirme-denemesi-1/video-bilgisi.json` (altısı otomatik altyazı, İngilizce iki dilli).

Kullanılan komut (`backend` klasöründen):

```
python -m evaluation.export --girdi "../docs/bulgular/pilot-2/pilot-2-*.json" --video-bilgisi ../docs/bulgular/degerlendirme-denemesi-1/video-bilgisi.json --tohum 20261125 --istem-surumu questions-v3 --yonerge ../docs/degerlendirme-yonergesi-v1.md --cikti <depo-dışı-klasör>/degerlendirme-denemesi-2 --anahtar-cikti <depo-dışı-klasör>/degerlendirme-denemesi-2/anahtar
```

Transkriptler yerel önbellekten okundu; YouTube'a istek atılmadı. `--yonerge` 2026-12-14'te eklendi (varsayılan yönerge v2 oldu); bu komutla üretilen dosya, "Yazım maddeleri" sayfası dışında dağıtılan dosyayla aynıdır. O sayfadaki madde adları ve açıklamaları artık İngilizce değil, v1 yönergesinin Bölüm 4 tablosundan Türkçe gelir.

Çıktılar: `degerlendirici-A.xlsx`, `degerlendirici-B.xlsx` (içerik ve sıra aynı) ve `anahtar/anahtar.json`. **Değerlendirici dosyaları ve anahtar depoya girmez:** anahtar koşul bilgisi taşır, değerlendirici dosyaları tam transkript içerir. Dosyalar depo dışındaki bir klasördedir; export depo içine yazmayı reddeder. Kullanım adımları: [backend/evaluation/README.md](../../../backend/evaluation/README.md).

## Deneme raporu

[deneme-raporu.md](deneme-raporu.md): tartışmadan önceki etiketlerle `evaluation/trial_report.py` çıktısı (ölçüt bazında uyum, kappa ve AC1, en çok ayrışılan ölçüt, yazım maddeleri bazında ayrışma, kabul edilebilirlik, puanlama süresi). Soru metni, soru kimliği ve koşul bilgisi içermez; hedef Bloom düzeyi yalnızca "Hedef düzey ile uzlaşılan düzey" bölümünde, koşul ayrımı olmadan yer alır. Depoya kopyalanmadan önce gizli bilgi için tarandı. Soru kimliği ve metni içeren ek dosya (`deneme-raporu-ek.xlsx`) depo dışında kalır.

2026-12-12'de rapora, yazılı tartışma bittikten sonra "Hedef düzey ile uzlaşılan düzey" bölümü eklendi (`--ortak-bloom`). Uzlaşılan düzey, iki değerlendirici aynı düzeyi verdiyse o düzey, Bloom'da ayrışan 12 soruda ise yazılı tartışmanın ortak kararıdır (`ortak-bloom.json`, depo dışında; SHA-256 `c535cab911208c20d665b5864ab864d160f107969762a7a770198ff8d4ae6bbe`).

Raporu üreten komut (`backend` klasöründen; dosyalar depo dışında olduğu için yalnızca adları yazıldı):

```
python -m evaluation.trial_report --a degerlendirici-A.xlsx --b degerlendirici-B.xlsx --anahtar anahtar.json --cikti <depo-dışı-klasör> --sure-a "13:15-14:13/35; 14:40-15:27/34" --sure-b "19:40-20:35/25; 21:05-21:55/24; 11:15-11:55/20" --ortak-bloom ortak-bloom.json
```

`degerlendirici-A.xlsx` ve `degerlendirici-B.xlsx` teslim edilen dosyalardır (B, S005 düzeltmesinden sonraki hâli); özetleri "Teslim edilen dosyaların kaynağı" bölümündedir. Anahtar dosyasının (`anahtar.json`) SHA-256 özeti: `833fbc900671e2bcbd2687ea25f298997c9d35ebfd8c44c806eb7d194a8d99f5` (2026-12-16'da hesaplandı).
