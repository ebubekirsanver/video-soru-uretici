# Değerlendirme yönergesi 2. sürüm için notlar

Taslak sürüm 2: docs/degerlendirme-yonergesi-v2.md (2026-12-14; güncelleme: 2026-12-19). Notların hepsi v2'de ele alındı; ayrıntı v2, Bölüm 7.

Bu dosya, yönergenin (docs/degerlendirme-yonergesi-v1.md) 2. sürümünde ele alınacak belirsizlikleri toplar. Yönerge v2, 17–25 Aralık 2026'da yazılacak ve ana puanlamadan önce dondurulacak. Her değişiklik gerekçesiyle yazılacak.

## A. Proje öğrencisinin okuması (2026-12-12)

Proje öğrencisi yönergeyi puanlayıcı gözüyle baştan sona okudu; okurken belirsiz bir yer fark etmedi, ardından deneme sorularıyla puanlama alıştırması yaptı (soruları Claude denemeden seçti; kararları ve gerekçeleri proje öğrencisi verdi). Bulunan belirsizlikler:

1. **Madde 4 (en uzun seçenek doğru):** "Belirgin biçimde uzun" ifadesinin bir ölçüsü yok. Doğru seçenek en uzun olduğu hâlde öbür seçeneklerden biri ona çok yakın uzunlukta olduğunda karar verilemiyor. Örnek: S006 (değerlendiricilerden biri işaretledi, öbürü işaretlemedi).
2. **Tanıma hatasıyla bozulmuş kökler:** Seçilen cevap videoya göre doğru olsa bile kök bir tanıma hatası yüzünden anlamsızsa (ör. "used to" yerine "yüz kalıbı"), anahtar yanlış (A) mı işaretlenecek, yoksa yalnızca cevaplanabilirlik mi düşürülecek, belirtilmemiş. Örnek: S017 (bir değerlendirici A ve cevaplanabilirlik 1, öbürü A yok ve cevaplanabilirlik 4).
3. **Cevaplanabilirlik tanımı:** "Videoyu izlemiş öğrenci" ile "yalnızca soruda verilenlerle" ifadeleri, videodaki bir şekle ya da tahtaya dayanan sorularda çelişiyor. Bu tür sorularda videoyu hatırlamanın yeterli olup olmadığı yazılmalı. Örnek: S060 (harfler soruda tanımlanmamış; puanlar 2 ve 4).
4. **Olumsuz köklü sorularda Bloom düzeyi:** Doğru cevap videoda geçmediği için "doğru seçenek videodaki bir cümlenin neredeyse aynısı" kuralı uygulanamıyor. Yazılı tartışmada beş sorunun hepsi Hatırlama olarak karara bağlandı. Öneri: öğrenci videodaki listeyi hatırlayarak cevaplayabiliyorsa Hatırlama. Örnekler: S003, S010, S011, S031, S049.

## B. Deneme etiketlemesinden çıkanlar

5. **Cevaplanabilirlikte 4 ile 5:** 28 ayrışmanın 12'si bu iki puan arasında (deneme raporu, "Cevaplanabilirlikte ayrışmanın yönü" tablosu). İki puanı ayıran "küçük bir belirsizlik ya da üslup sorunu" ifadesi için örnekler eklenecek; 3–4 sınırı için de.
6. **Madde 1 ve 2:** Yazım maddelerinde en çok ayrışma bu ikisinde (deneme raporu, yazım maddeleri tablosu). İkisi için örnek eklenecek.
7. **Değerlendirme dosyasındaki madde adları** Türkçe olacak.
8. **Dayanak:** 19 yazım maddesi Haladyna, Downing ve Rodriguez (2002) kurallarıyla eşleştirilecek.

## C. Yazılı tartışmadan gelen öneriler (2026-12-12)

Her biri öneridir; yönerge v2 yazılırken gerekçesiyle kabul ya da ret edilecek.

9. Madde 4 için ölçü: doğru seçenek en uzun çeldiriciden en az %25 uzunsa işaretlenir (S006, S013, S020, S041, S042 bu ölçüyle ayrıldı).
10. Tanıma hatasıyla bozulmuş kökler: sorulan nokta videoyla uyuşuyorsa anahtar yanlış sayılmaz, cevaplanabilirlik 3, madde 1, tanıma hatası "evet" (S017, S023, S061); kökün istediği yapı hiçbir seçenekte yoksa anahtar yanlıştır (S032).
11. Videodaki şekle ya da harflere dayanan sorularda cevaplanabilirlik 3 (S008, S018, S060).
12. Anahtar doğru ama başka bir seçenek de doğruysa A yazılmaz, yalnızca madde 18 işaretlenir (S066).
13. Hazır cümleler arasından kurala uyanı seçmek Anlama mı, Uygulama mı: Bloom tablosuna örnek eklenecek (S005).
14. "İki kişinin iddiası" biçimindeki sorular: iddia videodaki listeyle karşılaştırılarak sınanıyorsa Anlama, kanıtları tartmak gerekiyorsa Değerlendirme (S043).
15. Sorudaki belirsizlik (birden fazla doğru) Bloom düzeyini yükseltmez; Bölüm 4 ve 5.2'de puanlanır (S068).

Not: Bu öneriler, değerlendiricilerin tartışma listesine yapay zekâ aracıyla yazıya döktüğü yönerge notlarından alınmıştır (bkz. deneme README'si).

## D. Üçüncü puanlayıcı okuması (2026-12-19)

Hafta-8 kontrol listesinin 9. maddesi: yönerge v2 üçüncü puanlayıcıyla okunup dondurulmaya hazır hâle getirilecek.

**Okuma nasıl yapıldı:**

- 18 Aralık 2026'da üçüncü puanlayıcıya beş deneme sorusu ve yönerge v2 verildi; doldurulmuş dosya 19 Aralık 2026'da döndü.
- Dosyalar depo dışında. SHA-256 özetleri:
  - dağıtılan: `0ac253a683248abaf22593b051602923a098c87b36186541ed3ecf1b009ba406`
  - dönen: `3da2ae5b1d63d902c9932023feba1c9f9fc936f1e43e294eeec2e31b96bb9692`
- Dönen dosya `intake.check_format` ile dağıtılan dosyaya karşı denetlendi, uyarı çıkmadı. Dosya Microsoft Excel'de kaydedilmiş. Denetimi sohbetteki Claude yaptı.

**Okumada görülenler** (uzlaşılan etiketlerle karşılaştırma):

- Bloom düzeyi: beş sorunun 1'inde uyum var. Ayrışılan 4 sorunun 4'ünde de daha yüksek düzey seçilmiş; bunlardan 3'ünde kökteki fiil ya da kalıp düzeyi yükseltmiş görünüyor.
- Madde 11: kesin ifade ("sadece", "yalnızca") geçen 2 soruda işaretlenmemiş.
- Madde 8 ve 12: 1 soruda kökteki kelimelerin yalnızca doğru seçenekte tekrar etmesi (madde 12) madde 8 olarak işaretlenmiş.
- Olumsuz kök, şekle dayanan sorularda en çok 3, 4–5 sınırındaki "adını koyabildiğin kusur" kuralı ve madde 4 kuralları beklendiği gibi uygulanmış.

**Sınırlılık:** Beş soru, zor kuralları sınamak için bilerek seçildi, rastgele değil. Sonuç, üçüncü puanlayıcının genel eğilimi hakkında bir şey söylemez. Okuma ana deneye girmez.

**Yapılan değişiklikler** (yönerge v2, Bölüm 7 tablosunda da var):

1. Bölüm 3: "Kökteki fiil ya da kalıp düzeyi yükseltmez" karar kuralı ve iki örnek (Hatırlama, Anlama); "iki kişinin iddiası" kuralının sonuna "Kökte 'hangi değerlendirme doğrudur' denmesi tek başına Değerlendirme düzeyi demek değildir."
2. Bölüm 4.5: Madde 11 (kesin ifadeler) için sınama sorusu, işaretle / işaretleme listeleri.
3. Bölüm 4.6: Madde 8 ile madde 12'nin ayrımı, karar kuralı ve iki örnek.

Bölüm 4'teki madde tablosu değişmedi; "Yazım maddeleri" sayfası aynı kaldı.

**Proje öğrencisinin değerlendirmesi:**

(proje öğrencisi kendi yazacak)
