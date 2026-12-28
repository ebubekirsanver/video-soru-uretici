# Arayüz tasarımı (video merkezli)

Proje öğrencisinin 28 Aralık 2026'da kabul ettiği arayüz tasarımının kaynak dosyaları. Tasarımı Claude (sohbet) hazırladı; yönü ve ekranların kapsamını proje öğrencisi seçti.

| Ekran | Bilgisayar | Telefon |
|---|---|---|
| Ana sayfa | AnaVideo | TelAnaVideo |
| Özet ve soru üretimi | OzetVideo | TelOzetVideo |
| Öğretmen onayı | OnayVideo | TelOnayVideo |
| Öğrenci alıştırması | AlistirmaVideo | TelAlistirmaVideo |

- Dosyalar tasarım aracının biçimindedir, tarayıcıda tek başına açılmaz; ölçü, renk ve davranış için kaynak olarak okunur.
- Sorular pilot 1'in biyoloji videosundandır (RAG koşulu). Onay durumları, video listesi, özet metni ve "dk:sn" yazan zamanlar örnektir. Video karesi temsilî bir çizimdir.
- **Uygulamadaki bilinçli fark:** tasarımda alıntı video karesinin üstündedir. Uygulamada YouTube oynatıcısının üstüne içerik konmaz; alıntı oynatıcının hemen altında gösterilir.
- **Görev 41'deki bilinçli farklar (2026-12-28):**
  - "Alıştırma" menüde yok: her setin kendi öğrenci bağlantısı var. Öğrencinin sayfasında menü yok, yalnızca uygulamanın adı düz metin olarak görünür.
  - Alıştırmada cevaptan önce video karartılmaz; oynatıcı hiç yüklenmez, yerinde koyu bir alan ve açıklama cümlesi durur.
  - Kaynağı doğrulanamamış onaylı soruda alıntı yerine "Bu sorunun videodaki yeri belirlenemedi" yazar.
  - "Konu seçmeden" (taban çizgisi) seçeneği yok; bu yolun soruları saklanmıyor ve onaya gitmiyor.
  - "Altı konu" yerine "Konular"; konu açıklaması, sınıf ve ders bilgisi veride olmadığı için gösterilmiyor.
  - Eklenenler: örnek sorunun üstünde "Örnek" yazısı, destek kontrolü kutusu, "Önceki soru setleri" listesi, onay ekranında öğrenci bağlantısı bölümü.
  - Alıştırma 960 pikselin altında telefon düzenine geçer; tasarımda ara genişlik tanımlı değil.
- **Görev 42'deki bilinçli farklar (2026-12-28):** 720 pikselden dar ekranda zaman çizgisindeki işaretlere basılamaz; çizgi tek satırlık göstergedir. Altına, tasarımın telefon görünümünde olmayan, açılıp kapanan "Transkriptteki kaynaklar" listesi eklendi.
