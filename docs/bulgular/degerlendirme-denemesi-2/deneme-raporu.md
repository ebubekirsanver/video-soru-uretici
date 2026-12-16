# Deneme etiketlemesi raporu

**Yöntem notu:** Deneme etiketlemesi pilot sorularla yapılmıştır; sonuçlar ana deneye girmez, yönergenin netleştirilmesi için kullanılır. 69 soru kappa için küçük bir örneklemdir; güven aralıklarıyla birlikte yorumlanmalıdır.

Soru: 69. Tartışmadan önceki etiketler. Raporda koşul ve modelin istemde istediği Bloom düzeyi yer almaz (tartışma kör yapılır).

## Ölçüt bazında uyum

| Ölçüt | n | Ham uyum | %95 GA (Wilson) | Kappa | %95 GA | Ağırlıklı kappa | %95 GA (ağırlıklı) | Not | AC1 | AC1 %95 GA (bootstrap) |
|---|---|---|---|---|---|---|---|---|---|---|
| Bloom düzeyi | 69 | 0,826 | [0,720; 0,898] | 0,664 | [0,499; 0,829] | 0,708 | [0,550; 0,866] |  | 0,806 | [0,706; 0,904] |
| Kabul edilebilirlik (0-1 hata) | 69 | 0,768 | [0,656; 0,852] | 0,532 | [0,331; 0,732] | — | — |  | 0,541 | [0,342; 0,720] |
| Kaynağa dayalılık | 69 | 0,884 | [0,788; 0,940] | 0,646 | [0,426; 0,866] | — | — |  | 0,829 | [0,685; 0,941] |
| Cevaplanabilirlik | 69 | 0,594 | [0,476; 0,702] | 0,437 | [0,291; 0,582] | 0,635 | [0,507; 0,762] |  | 0,507 | [0,361; 0,652] |
| Tanıma hatası kaynaklı | 69 | 0,971 | [0,900; 0,992] | 0,892 | [0,745; 1,000] | — | — |  | 0,960 | [0,894; 1,000] |
| Anahtar yanlış (A) | 69 | 0,928 | [0,841; 0,969] | 0,669 | [0,405; 0,933] | — | — |  | 0,908 | [0,802; 0,982] |

Ham uyum: iki değerlendiricinin aynı kategoriyi verdiği soruların oranı. Ağırlıklı kappa doğrusal ağırlıklıdır (yalnızca sıralı ölçütlerde). Kappa güven aralığı büyük örneklem yaklaşımıdır.
AC1: Gwet (2008), ek ölçü (kappa birincildir); ağırlıksız, sıralı ölçütlerde de. AC1 güven aralığı yüzdelik bootstrap ile: soru çiftleri yerine koyarak, B = 2000, tohum 20261202; sınırlar alfa/2 ve 1 - alfa/2 yüzdelikleri.

## En çok ayrışılan ölçüt

| Sıra | Ölçüt | n | Ham uyum | Kappa | AC1 |
|---|---|---|---|---|---|
| 1 | Cevaplanabilirlik | 69 | 0,594 | 0,437 | 0,507 |
| 2 | Kabul edilebilirlik (0-1 hata) | 69 | 0,768 | 0,532 | 0,541 |
| 3 | Bloom düzeyi | 69 | 0,826 | 0,664 | 0,806 |
| 4 | Kaynağa dayalılık | 69 | 0,884 | 0,646 | 0,829 |
| 5 | Anahtar yanlış (A) | 69 | 0,928 | 0,669 | 0,908 |
| 6 | Tanıma hatası kaynaklı | 69 | 0,971 | 0,892 | 0,960 |

- En düşük ham uyumlu ölçüt: **Cevaplanabilirlik**.
- En düşük kappalı ölçüt: **Cevaplanabilirlik**.

Ham uyumu yüksek ama kappası düşük bir ölçütte AC1 de verilmiştir; kategoriler dengesizse AC1 kappadan yüksek çıkabilir (Gwet, 2008).

### Bloom düzeyinde ayrışmanın yönü

Satır değerlendirici A, sütun değerlendirici B.

| A \ B | Hatırlama | Anlama | Uygulama | Çözümleme | Değerlendirme | Yaratma |
|---|---|---|---|---|---|---|
| Hatırlama | 40 | 9 | 0 | 0 | 0 | 0 |
| Anlama | 1 | 10 | 0 | 0 | 0 | 0 |
| Uygulama | 0 | 1 | 7 | 0 | 0 | 0 |
| Çözümleme | 0 | 0 | 0 | 0 | 0 | 0 |
| Değerlendirme | 0 | 1 | 0 | 0 | 0 | 0 |
| Yaratma | 0 | 0 | 0 | 0 | 0 | 0 |

En sık karışan düzey çiftleri:

- Hatırlama ↔ Anlama: 10 soru (A Hatırlama / B Anlama: 9; A Anlama / B Hatırlama: 1)
- Anlama ↔ Uygulama: 1 soru (A Anlama / B Uygulama: 0; A Uygulama / B Anlama: 1)
- Anlama ↔ Değerlendirme: 1 soru (A Anlama / B Değerlendirme: 0; A Değerlendirme / B Anlama: 1)

### Cevaplanabilirlikte ayrışmanın yönü

Satır değerlendirici A, sütun değerlendirici B.

| A \ B | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| 1 | 6 | 1 | 1 | 3 | 0 |
| 2 | 0 | 3 | 4 | 2 | 0 |
| 3 | 0 | 0 | 2 | 2 | 0 |
| 4 | 0 | 0 | 2 | 5 | 3 |
| 5 | 0 | 0 | 1 | 9 | 25 |

Ayrışan soru: 28.

En sık ayrışan puan çiftleri:

- 4 ↔ 5: 12 soru (A 4 / B 5: 3; A 5 / B 4: 9)
- 2 ↔ 3: 4 soru (A 2 / B 3: 4; A 3 / B 2: 0)
- 3 ↔ 4: 4 soru (A 3 / B 4: 2; A 4 / B 3: 2)

## Hedef düzey ile uzlaşılan düzey

Bu bölüm yazılı tartışma bittikten sonra eklenmiştir; raporun başındaki, modelin istediği Bloom düzeyinin yer almadığı notu tartışmadan önceki bölümler içindir.

Satır anahtardaki hedef Bloom düzeyi, sütun uzlaşılan düzeydir. Uzlaşılan düzey: iki değerlendirici aynı düzeyi verdiyse o düzey; ayrıştıysa yazılı tartışmadaki ortak karar (12 soru). "Üretilemedi": soru üretilemeyen konu. Ortak kararlar dosyasının SHA-256 özeti: `c535cab911208c20d665b5864ab864d160f107969762a7a770198ff8d4ae6bbe`.

| Hedef \ Uzlaşılan | Hatırlama | Anlama | Uygulama | Çözümleme | Değerlendirme | Yaratma | Üretilemedi |
|---|---|---|---|---|---|---|---|
| Hatırlama | 12 | 0 | 0 | 0 | 0 | 0 | 0 |
| Anlama | 12 | 0 | 0 | 0 | 0 | 0 | 0 |
| Uygulama | 8 | 2 | 2 | 0 | 0 | 0 | 0 |
| Çözümleme | 7 | 4 | 1 | 0 | 0 | 0 | 0 |
| Değerlendirme | 8 | 4 | 0 | 0 | 0 | 0 | 0 |
| Yaratma | 3 | 2 | 4 | 0 | 0 | 0 | 3 |

Özet:

- Hedefe uyan soru, üretilen sorular içinde: 14 / 69 (0,203; %95 GA (Wilson) [0,125; 0,312]).
- Hedefe uyan soru, bütün konular içinde (üretilemeyen konu uyumsuz sayılır; AS2'deki birincil kural): 14 / 72 (0,194; %95 GA (Wilson) [0,120; 0,300]).
- Hedefi Uygulama, Çözümleme, Değerlendirme ya da Yaratma olan soru: 45; bunlardan uzlaşılan düzeyi Hatırlama ya da Anlama olan: 38.
- Uzlaşılan düzey hedeften düşük: 55, aynı: 14, yüksek: 0 (üretilen 69 soru; düzey sırası Hatırlama < Anlama < Uygulama < Çözümleme < Değerlendirme < Yaratma).
- Hedefi Hatırlama dışında olan üretilen soru: 57.
- Hedefi Hatırlama dışında olan sorulardan uzlaşılan düzeyi hedefle aynı olan: 2 / 57 (0,035; %95 GA (Wilson) [0,010; 0,119]).
- Hedefe uyan sorulardan hedefi Hatırlama olan: 12 / 14.
- Ayrışan soru: 12.
- Ortak kararın iki etiketten düşük olanı seçtiği soru: 12.
- Ortak kararın iki etiketten yüksek olanı seçtiği soru: 0.
- Ortak kararın iki etiketten farklı bir düzeyi seçtiği soru: 0.

### Duyarlılık: ayrışan sorularda başka etiket kullanılırsa

| Ayrışan sorularda kullanılan etiket | Hedefe uyan (üretilen sorular) | Hedefe uyan (bütün konular) |
|---|---|---|
| Ortak karar | 14 / 69 (0,203; %95 GA (Wilson) [0,125; 0,312]) | 14 / 72 (0,194; %95 GA (Wilson) [0,120; 0,300]) |
| Yalnız değerlendirici A | 16 / 69 (0,232; %95 GA (Wilson) [0,148; 0,344]) | 16 / 72 (0,222; %95 GA (Wilson) [0,142; 0,331]) |
| Yalnız değerlendirici B | 19 / 69 (0,275; %95 GA (Wilson) [0,184; 0,390]) | 19 / 72 (0,264; %95 GA (Wilson) [0,176; 0,376]) |
| İki etiketten yüksek olan | 21 / 69 (0,304; %95 GA (Wilson) [0,208; 0,421]) | 21 / 72 (0,292; %95 GA (Wilson) [0,199; 0,405]) |

Bu satırlar, sonucun yazılı tartışma kararlarına ne kadar bağlı olduğunu gösterir. İki değerlendiricinin aynı düzeyi verdiği sorularda her satırda o düzey kullanılır.

## Yazım maddeleri bazında ayrışma

İki değerlendiricinin de "Hatalı maddeler" hücresi geçerli olan soru: 69. A = anahtar yanlış (Moore vd. listesinin maddesi değil). Ayrışma = yalnız değerlendirici A + yalnız değerlendirici B.

| Madde | Ad | Yalnız değerlendirici A | Yalnız değerlendirici B | İkisi birlikte | Ayrışma |
|---|---|---|---|---|---|
| 1 | Belirsiz ya da anlaşılmaz bilgi | 10 | 5 | 14 | 15 |
| 2 | Akılcı olmayan çeldiriciler | 4 | 5 | 8 | 9 |
| 4 | En uzun seçenek doğru | 0 | 5 | 3 | 5 |
| 18 | Birden fazla doğru | 1 | 4 | 5 | 5 |
| A | Anahtar yanlış | 5 | 0 | 6 | 5 |
| 5 | Gereksiz bilgi | 0 | 2 | 0 | 2 |
| 7 | Ortak öğe ipucu | 0 | 2 | 0 | 2 |
| 12 | Kelime tekrarı | 1 | 1 | 3 | 2 |
| 13 | Odaksız kök | 0 | 2 | 1 | 2 |
| 8 | Mantıksal ipucu | 1 | 0 | 0 | 1 |
| 3 | "Hiçbiri" seçeneği | 0 | 0 | 0 | 0 |
| 6 | Doğru-yanlış sorusu | 0 | 0 | 0 | 0 |
| 9 | "Hepsi" seçeneği | 0 | 0 | 0 | 0 |
| 10 | Boşluk doldurma | 0 | 0 | 0 | 0 |
| 11 | Kesin ifadeler | 0 | 0 | 14 | 0 |
| 14 | Birleşik seçenekler | 0 | 0 | 0 | 0 |
| 15 | Dilbilgisi ipucu | 0 | 0 | 0 | 0 |
| 16 | Bozuk sıralama | 0 | 0 | 1 | 0 |
| 17 | Belirsiz ifadeler | 0 | 0 | 1 | 0 |
| 19 | Olumsuz kök | 0 | 0 | 6 | 0 |

**Yönerge 2. sürümünde netleştirilecek adaylar** (en çok ayrışılan maddeler):

1. Madde 1 (Belirsiz ya da anlaşılmaz bilgi): 15 soruda ayrışma
2. Madde 2 (Akılcı olmayan çeldiriciler): 9 soruda ayrışma
3. Madde 4 (En uzun seçenek doğru): 5 soruda ayrışma
4. Madde 18 (Birden fazla doğru): 5 soruda ayrışma
5. Madde A (Anahtar yanlış): 5 soruda ayrışma

## Kabul edilebilirlik

|  | A: kabul edilebilir | A oranı | B: kabul edilebilir | B oranı | Kararda uyuşan | Kararda uyuşmayan |
|---|---|---|---|---|---|---|
| Birincil (anahtar yanlış kuralıyla) | 39 / 69 | 0,565 | 37 / 69 | 0,536 | 53 | 16 |
| Ek (yalnızca 19 madde) | 47 / 69 | 0,681 | 40 / 69 | 0,580 | 52 | 17 |

Birincil: anahtar yanlış (A) işaretli soru kabul edilemez; ek: A hesaba katılmadan, yalnızca 19 maddeye göre.

## Puanlama süresi

| Değerlendirici | Oturum | Toplam dakika | Toplam soru | Soru başına dakika |
|---|---|---|---|---|
| A | 2 | 105 | 69 | 1,52 |
| B | 3 | 145 | 69 | 2,10 |

İki değerlendiricinin soru başına ortalaması: 1,81 dakika.
