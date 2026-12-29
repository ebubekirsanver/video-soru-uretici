# Kör değerlendirme paketi

Üretilen soruları iki değerlendiriciye kör olarak verir, etiketleri okur, uyumu hesaplar ve AS1/AS2 analizini yapar. OpenAI'a ve YouTube'a istek atmaz.

**Anahtar ve değerlendirici dosyaları puanlama bitene kadar depoya girmez (depo herkese açık, körleme bozulur); analizden sonra anonimleştirilmiş etiketler ve anahtar yayımlanır.** `.gitignore` bu dosyaları dışarıda tutar.

Komutlar `backend` klasöründen çalıştırılır. Windows'ta `python` yerine `.\.venv\Scripts\python.exe` yazılır.

## 1. Dışa aktar

```
python -m evaluation.export --girdi <dosyalar> --video-bilgisi <secim.json> --tohum 42 --cikti <depo-dışı-klasör> --anahtar-cikti <depo-dışı-gizli-klasör> --istem-surumu questions-v3
```

- `--girdi`: çalıştırma kaydı (`backend/runs`) ya da pilot JSON'u. Joker karakter kullanılabilir (`"../docs/bulgular/pilot-2/pilot-2-*.json"`).
- `--tohum`: soru sırasını belirler ve anahtara yazılır.
- `--istem-surumu`: girdide birden çok sürüm varsa zorunludur.
- `--yonerge`: değerlendirme yönergesi (Markdown); varsayılan `docs/degerlendirme-yonergesi-v2.md` (2. sürüm, 29 Aralık 2026'da donduruldu; 2026-12-14'e kadar v1). Deneme dosyalarını yeniden üretmek için `--yonerge ../docs/degerlendirme-yonergesi-v1.md` verilir. Metni "Yönerge" sayfasına her satır bir hücre olacak biçimde yazılır (başlık ve kalın yazı işaretleri atılır, tablo hücreleri " · " ile ayrılır). Sayfanın en üstünde dosya adı ve SHA-256 değerinin ilk 12 karakteri durur; adı ve tam SHA-256 değeri anahtara (`guide`) da yazılır. Dosya yoksa betik hiçbir dosya yazmadan durur: değerlendiriciye yönergesiz dosya gitmez.
- **Dondurulmuş yönerge:** varsayılan yönerge ya da ondan üretilen "Yönerge" ve "Yazım maddeleri" sayfaları dondurulmuş hâlinden farklıysa betik hiçbir dosya yazmadan durur; `evaluation.subset` ile üretilen üçüncü puanlayıcı dosyası için de geçerlidir. Özetleri görmek için: `python -m evaluation.guide_freeze`. `--yonerge` ile verilen başka bir dosya denetlenmez; ana deneyde `--yonerge` kullanılmaz.
- "Yazım maddeleri" sayfası aynı yönergenin Bölüm 4 tablosundan üretilir: "Hata" sütunu Ad, "Ne zaman işaretlenir" sütunu Kısa açıklama olur; tabloda "Haladyna vd. (2002)" sütunu varsa (v2) sayfaya dördüncü sütun olarak eklenir. 19 maddenin altındaki A satırının metni tablodaki A satırından, tablo A satırı içermiyorsa (v1) sabit metinden gelir. Tabloda 1–19 sırasıyla eksiksiz yoksa betik hiçbir dosya yazmadan durur.
- `--video-bilgisi`: her video için alan, altyazı türü (elle / otomatik) ve iki dilli mi. Ana deneyde `docs/bulgular/video-secimi/secim.json`. Girdideki her video bu dosyada olmalıdır; bilgiler anahtara yazılır.
- Videoların transkripti önbellekte (`backend/transcripts`) olmalıdır; yoksa betik durur.
- Çıktıda gizli bilgi bulunursa dosyalar silinir ve betik hata verir.
- `--cikti` ve `--anahtar-cikti` depo dışında olmalıdır: anahtar dosyası koşul bilgisi taşır, değerlendirici dosyaları tam transkript içerir. Depo içindeki bir klasör verilirse betik hiçbir dosya oluşturmadan hata verir (çıkış kodu 1).

Çıktılar:

- `degerlendirici-A.xlsx`, `degerlendirici-B.xlsx`: içerik ve sıra aynı.
- `anahtar.json`: koşul, istem sürümü, hedef düzey, çift kimliği, kaynak kayıt ve üretilemeyen konular.

## 2. Değerlendiricilere gönder

- Her değerlendiriciye yalnızca kendi xlsx dosyasını gönder. **Anahtarı gönderme.**
- "Yönerge" sayfası dolu gelir; değiştirme.
- Değerlendiriciler birbirinden bağımsız çalışır, "Sorular" sayfasındaki sarı sütunları doldurur. Sorular 3. satırdan başlar; 2. satır açıklama satırıdır.
- "Hatalı maddeler": 1-19 arası madde numaraları virgülle (ör. `4, 12`). Modelin işaretlediği cevap videoya göre yanlışsa **A** da yazılır (ör. `4, A`; büyük ya da küçük harf). A, Moore vd. listesinin maddesi değildir ("Yazım maddeleri" sayfasında 19 maddenin altında). A yazım hatası sayısına 1 olarak katılır ("Yazım hatası sayısı" = numara sayısı + A); A işaretli soruda kaynağa dayalı = hayır ve cevaplanabilirlik = 1 olmalıdır, değilse çelişen hücre geçersiz sayılır ve raporda listelenir (yönerge, Bölüm 4).
- "Tanıma hatası kaynaklı mı": sorudaki hata (yanlış bilgi, anlamsız ifade, yanlış doğru cevap) transkriptteki konuşma tanıma hatasından kaynaklanıyorsa evet; sorunun hatası yoksa hayır.

## Teslim kaydı ve biçim denetimi (ana deney)

Ana deney protokolündeki "Puanlama ve ham veri kuralları" `evaluation.intake` ile uygulanır. Sıra: **dağıt → teslim → analiz**. Teslim kaydı depo dışında bir JSON dosyasıdır (puanlama bitene kadar); depo içindeki bir yol verilirse komut hata verir.

```
python -m evaluation.intake dagit  --dosya <dağıtılan.xlsx> --degerlendirici <A|B|C|AB> --tur <puanlama|tartisma|ortak> --kayit <depo-dışı/teslim-kaydi.json>
python -m evaluation.intake teslim --dosya <teslim.xlsx> --dagitilan <dağıtılan.xlsx> --degerlendirici <A|B|C|AB> --tur <puanlama|tartisma|ortak> --kayit <depo-dışı/teslim-kaydi.json>
python -m evaluation.intake goster --kayit <depo-dışı/teslim-kaydi.json>
```

- **Türler:** `puanlama` (değerlendirici dosyası; üçüncü puanlayıcı C), `tartisma` (`agreement`'ın `anlasmazliklar.xlsx` dosyası), `ortak` (tartışmadan sonraki ortak etiket dosyası; değerlendirici `AB`).
- **dagit:** dosyayı göndermeden önce SHA-256 özetini kayda ekler.
- **teslim:** dosya teslim alındığı anda çalıştırılır. Dağıtılan dosya kayıtta o tür ve değerlendirici için `dagit` olarak yoksa hata verir. Kayda tarih ve saat, tür, değerlendirici, dosya adı, SHA-256, dağıtılan dosyanın SHA-256'sı ve biçim denetiminin uyarıları yazılır. Uyarı varsa ekrana yazılır: dosya analize alınmaz, değerlendiriciden dağıtılan dosyayı doldurması istenir. Kayıt yine de yazılır; yeniden teslim yeni satırdır, eski satır silinmez.
- **Biçim denetimi:** teslim alınan dosya dağıtılan dosyayla karşılaştırılır:
  - sayfa adları ve sırası (eksik, fazla ya da adı değişmiş sayfa);
  - değerlendiricinin dolduracağı sütunlar dışındaki her hücre (başlık satırı, soru kimlikleri ve sırası, soru metni, seçenekler, Yönerge, Yazım maddeleri ve transkript sayfaları). Puanlama ve ortak dosyada doldurulan sütunlar "Sorular" sayfasındaki sarı sütunlardır; anlaşmazlık listesinde "Ortak karar", "Gerekçe A", "Gerekçe B" ve "Yönerge için not";
  - dosyayı kaydeden program: `docProps/app.xml` içindeki Application değerinde "openpyxl" ya da "LibreOffice" geçiyorsa ya da değer boşsa uyarı verilir (değer aynen gösterilir).

  Her uyarı dosyayı analiz dışında bırakır. Denetim dosyaları yalnızca okur.
- **Kayıt** yalnızca satır eklenerek büyür; bozuksa ya da okunamıyorsa komut hata verir ve üzerine yazmaz.
- **Analiz betikleri:** `agreement`, `analysis`, `trial_report` ve `validity` isteğe bağlı `--teslim-kaydi <json>` alır. Verilirse okunan her dosyanın kayıtta o tür için uyarısız bir teslim satırında bulunduğu denetlenir; bulunmazsa betik hiçbir çıktı yazmadan durur. Ana deneyde her analiz `--teslim-kaydi` ile çalıştırılır. Verilmezse betikler eskisi gibi çalışır ve ekrana tek satırlık uyarı yazar ("teslim kaydı verilmedi; dosyaların teslim edilen dosyalar olduğu denetlenmedi"). Uyarı rapora yazılmaz, çıktılar değişmez.

## 3. İçe aktar ve uyumu hesapla

```
python -m evaluation.agreement --a <A.xlsx> --b <B.xlsx> --anahtar <anahtar.json> --cikti <klasör>
```

Tartışmadan önceki etiketlerle çalıştırılır. Çıktılar:

- `uyum-raporu.md`, `uyum.json`: kappa değerleri, aralıklar, ek olarak Gwet AC1 ve bootstrap aralığı (aşağıda "Gwet AC1"), eksik ve geçersiz hücreler.
- `anlasmazliklar.xlsx`: anlaşmazlıkların tartışması (toplantı ya da yazılı) için; koşul bilgisi içermez. Değerlendiriciler "Ortak karar", "Gerekçe A", "Gerekçe B" ve "Yönerge için not" sütunlarını doldurur (gerekçe sütunları 2026-12-12'de eklendi).
- `ortak-etiket-sablonu.xlsx`: tartışmadan sonra doldurulacak boş dosya.

Rapordaki eksik ya da geçersiz hücreleri değerlendiriciye düzelttir ve komutu yeniden çalıştır.

## 4. Tartış

Değerlendiriciler `anlasmazliklar.xlsx` üzerinden tartışır ve bütün sorular için `ortak-etiket-sablonu.xlsx` dosyasını doldurur. Şablon boş gelir; anlaşılan sorular da doldurulur.

## 5. Analiz

```
python -m evaluation.analysis --ortak <ortak.xlsx> --anahtar <anahtar.json> --cikti <klasör> --alfa 0.05
```

Çıktılar: `analiz-raporu.md` ve `analiz.json`. Rapor yorum içermez.

**AS2 duyarlılık satırları (2026-12-28).** Ana deneyde iki değerlendiricinin tartışmadan önceki dosyaları ve teslim kaydı da verilir:

```
python -m evaluation.analysis --ortak <ortak.xlsx> --anahtar <anahtar.json> --cikti <klasör> --degerlendirici-a <A.xlsx> --degerlendirici-b <B.xlsx> --teslim-kaydi <json>
```

- İki dosya birlikte verilir; yalnızca biri verilirse betik çıktı yazmadan durur. İkisi de verilmezse rapor ve JSON eskisiyle aynıdır.
- Teslim kaydında iki dosya `puanlama`, ortak etiket dosyası `ortak` türünde aranır.
- AS2 bölümünün sonuna eklenenler (JSON'da `as2_label_sensitivity`):
  - hedefi Hatırlama dışında olan konularda uyum ve hedefe uyan sorulardan hedefi Hatırlama olanlar (toplam ve koşul bazında);
  - A ile B'nin ayrıştığı sorularda ortak etiketin yönü: düşük olan, yüksek olan, ikisinden farklı, eksik;
  - ortak etiket, yalnız A, yalnız B ve iki etiketten yüksek olan kullanılırsa uyum (toplam ve koşul bazında). Birincil sonuç ortak etiket satırıdır.
- Bir satırın etiketi eksik olan soru yalnızca o satırdan çıkar; sayısı tabloda yazar. Dosyaların A ve B sırası denetlenmez, doğru sırayla verilmelidir.

## Deneme raporu

Deneme etiketlemesinde (pilot sorular) iki değerlendiricinin tartışmadan önceki dosyalarıyla, uyumun ötesinde yönergenin netleştirilmesi için gerekenleri verir: en çok ayrışılan ölçüt, yazım maddeleri bazında ayrışma ve puanlama süresi. `agreement`'tan sonra, anlaşmazlıkların tartışmasından önce çalıştırılır.

```
python -m evaluation.trial_report --a <A.xlsx> --b <B.xlsx> --anahtar <anahtar.json> --cikti <depo-dışı-klasör> [--sure-a "<oturumlar>"] [--sure-b "<oturumlar>"]
```

- `--cikti` depo dışında olmalıdır (ek dosyada soru metinleri ve kimlikler var); depo içindeki bir klasör verilirse betik hiçbir dosya oluşturmadan hata verir. Özet rapor depoya sonra elle konur.
- **Süre biçimi:** oturumlar noktalı virgülle ayrılır, her oturum `SS:DD-SS:DD/soru sayısı`. Örnek: `"14:00-15:10/35; 20:30-21:25/34"`. Bitiş saati başlangıçtan küçükse oturum gece yarısını geçmiş sayılır (ör. `23:40-00:30/20` = 50 dakika). Soru sayılarının toplamı dosyadaki soru sayısını tutmuyorsa uyarı yazılır, hesap yine yapılır. Biçim anlaşılamazsa betik hiçbir dosya yazmadan durur. Verilmezse raporda "süre bilgisi girilmedi" yazar.
- Geçersiz ya da eksik hücre varsa rapor "Düzeltilmesi gereken hücreler" listesiyle başlar (değerlendirici, satır numarası, sütun, hata); analiz geçerli hücrelerle yapılır. Ekranda geçersiz hücre sayısı yazılır.

Çıktılar:

- `deneme-raporu.md` (soru metni ve kimlik içermez):
  - yöntem notu;
  - ölçüt bazında uyum: n, ham uyum (Wilson), kappa ve güven aralığı, varsa doğrusal ağırlıklı kappa; cevaplanabilirlikte ağırlıksız kappa da var; tablonun sonunda ağırlıksız Gwet AC1 ve bootstrap aralığı;
  - en çok ayrışılan ölçüt: ham uyuma göre sıralama, en düşük ham uyumlu ve en düşük (ağırlıksız) kappalı ölçüt ayrı ayrı; sıralama tablosunda AC1 de var;
  - Bloom düzeyinde 6×6 çapraz tablo (satır A, sütun B) ve en sık karışan üç düzey çifti;
  - yazım maddeleri (1-19 ve A) bazında yalnız A / yalnız B / ikisi birlikte sayıları, ayrışmaya göre sıralı; en çok ayrışılan beş madde "yönerge 2. sürümünde netleştirilecek adaylar" olarak vurgulanır. Madde adları Türkçedir ve anahtarda kayıtlı yönergenin (`guide`; deneme etiketlemesinde `docs/degerlendirme-yonergesi-v1.md`) Bölüm 4 tablosundan okunur, anahtarda yönerge yoksa varsayılan yönergeden; A için "Anahtar yanlış";
  - birincil (A kuralıyla) ve ek (yalnızca 19 madde) kabul edilebilirlik: iki değerlendiricinin oranları, kararda uyuşan ve uyuşmayan soru sayısı;
  - puanlama süresi: değerlendirici başına toplam dakika, toplam soru, soru başına dakika ve iki değerlendiricinin ortalaması.
- `deneme-raporu-ek.xlsx`: madde bazında ayrışma, Bloom çapraz tablosu, anlaşmazlıklar (soru kimliği ve metniyle) ve düzeltilmesi gereken hücreler (kimlikle).

Raporda ve ek dosyada koşul ve modelin istediği Bloom düzeyi yoktur (tartışma kör yapılır).

## Kurallar ve yöntemler

- **Kabul edilebilir:** 0-1 yazım hatası.
- **Üretilemeyen konu (empty / invalid / duplicate):** Değerlendirici dosyasına girmez. AS1'de o koşulda kabul edilemez ve kaynağa dayalı değil sayılır. Cevaplanabilirliği yoktur: çift Wilcoxon'dan çıkarılır, sayısı raporlanır.
- **AS2 paydası:** Birincil sonuç "bütün konular"dır: üretilemeyen konu hedef düzeye uyumsuz sayılır. "Yalnızca üretilen sorular" ikincil olarak verilir.
- **Kappa aralığı:** Fleiss, Cohen ve Everitt (1969) büyük örneklem varyansı.
- **Oran farkı aralığı:** Newcombe (1998) 10. yöntem.
- **McNemar:** Uyumsuz çiftlerde iki yönlü kesin binom testi.
- **Wilcoxon:** Sıfır farklar çıkarılır, bağ düzeltmeli normal yaklaşım. r = Z / √N; N sıfır olmayan fark sayısı.
- **Tanıma hatası kaynaklı sorular (duyarlılık):** AS1'de iki sorudan biri işaretli olan çift, AS2'de işaretli soru çıkarılarak yeniden hesaplanır; çıkarılan sayılar raporda yazar. İşareti eksik olanlar ayrı sayılır.
- **İki dilli videolar (alt grup):** AS1 ve AS2 iki dilli videolar hariç yeniden hesaplanır.
- **Altyazı türü:** Kabul edilebilir oranı ve hedef düzeye uyum elle / otomatik altyazıya göre betimsel verilir; test yok.
- **Birincil sonuç:** Bütün videolar ve bütün sorularla hesaplanan sonuçtur; duyarlılık ve alt grup sonuçları birincil değildir.
- **Anahtar yanlış kuralı (2026-11-25, puanlamadan önce):** AS1'in birincil kabul edilebilirliğinde A işaretli soru, başka hatası olmasa da kabul edilemez sayılır. Ek olarak aynı istatistiklerle "Kabul edilebilirlik, anahtar kuralı uygulanmadan (yalnızca 19 madde)" verilir: A hesaba katılmadan, numara sayısı ≤ 1. Raporda koşul bazında A işaretli soru sayısı vardır. Uyum raporlarında "Anahtar yanlış (A)" için de kappa hesaplanır ve anlaşmazlık listesine girer. Üretilemeyen konunun kuralı değişmedi.
- **Tanımsız değerler:** Kappa iki değerlendirici de tek kategori kullanırsa tanımsızdır; rapora "tanımsız" yazılır, oransal uyum yine verilir. Hiç uyumsuz çift yoksa McNemar p = 1. Bütün farklar sıfırsa Wilcoxon uygulanmaz.
- **Gwet AC1 (2026-12-02, danışman önerisi):** Uyum raporunda (`agreement`), deneme raporunda (`trial_report`) ve üçüncü puanlayıcı uyumunda (`validity`) kappanın yanında ek ölçü olarak Gwet (2008) AC1 katsayısı verilir. **Kappa birincil ölçüdür**; var olan hesaplar (kappa, ağırlıklı kappa, bootstrap, ham uyum, AS1/AS2) değişmedi, AC1 yalnızca tablonun sonuna eklenen sütunlardır.
  - Ne: gözlenen uyum pa, π_k = (A'nın k oranı + B'nin k oranı) / 2, beklenen uyum pe = Σ π_k (1 − π_k) / (q − 1), AC1 = (pa − pe) / (1 − pe). q, ölçütün olası kategori sayısıdır (gözlenmeyen kategoriler dahil; kategoriler `agreement.KAPPAS`'tan). Kod: `stats.gwet_ac1`.
  - Neden ek ölçü: kategoriler dengesiz dağıldığında (ör. tanıma hatasında hemen hep "hayır") kappanın beklenen uyumu yükselir ve kappa, ham uyum yüksekken bile çok düşük çıkabilir. AC1'in beklenen uyumu bu durumda küçük kalır; ikisi birlikte okunur.
  - Sıralı ölçütlerde (Bloom düzeyi, cevaplanabilirlik) yalnızca ağırlıksız AC1 verilir (ağırlıklı AC2 yok). AC1 ölçüt başına bir kez, ağırlıksız kappa satırında yazılır; ölçütün ağırlıksız satırı yoksa (uyum raporunda cevaplanabilirlik) ağırlıklı satırında, değer yine ağırlıksızdır. Öbür satırlarda "—".
  - Güven aralığı: yüzdelik bootstrap, soru çiftleri yerine koyarak, B = 2000 (`validity`'de `--bootstrap` değeri). Tohum `random.Random(20261202)`, AC1 taşıyan satırlar rapordaki sırayla. `validity`'de kappa bootstrap'inin `random.Random(20261125)` üreteci ayrı kalır; kappa aralıkları değişmez. AC1 q ≥ 2 iken her örneklemde tanımlıdır, atlanan örneklem olmaz.

Formüller `stats.py` başındadır.

## Üçüncü puanlayıcı alt kümesi

Not: Puanlayıcı 2026-12-02'den beri bölümden bir üçüncü puanlayıcıdır (Gürkan Kolaylı); kodda ve dosya adlarında 'alan öğretmeni / ogretmen' adı geçmişle uyum için korunmuştur.

Kural: [docs/alt-kume-secim-kurali.md](../../docs/alt-kume-secim-kurali.md). İki değerlendiricinin ortak etiketlerinin geçerliliğini sınamak için bir üçüncü puanlayıcı 144 sorudan 36'sını da puanlar. Üçüncü puanlayıcının etiketleri ana analize (AS1, AS2) katılmaz. Puanlayıcının alanı eğitimde ölçme ve değerlendirme olmadığından sonuç uzman doğrulaması olarak değil, projeden bağımsız bir puanlayıcıyla tutarlılık olarak yorumlanır (kural, "Değişiklikler", 2026-12-02).

Sıra: **export → subset → özet değerinin commit'lenmesi → dosyaların dağıtılması.**

1. `export` ile değerlendirici dosyaları ve anahtar üretilir (yukarıdaki 1. adım).
2. Alt küme seçilir. `--cikti` depo dışında olmalı; depo içindeki bir klasör verilirse betik hata verir:

   ```
   python -m evaluation.subset --anahtar <anahtar.json> --cikti <depo-dışı-klasör>
   ```

   Ekrana seçilen soru sayısı, öbür videodan alınan ve boş kalan hücreler (yalnızca alan ve Bloom düzeyi) ve `alt-kume.json` dosyasının SHA-256 değeri yazılır. Soru kimliği ve koşul yazılmaz. Dosya varsa ve aynıysa dokunulmaz; farklıysa üzerine yazılmaz.
3. **`alt-kume.json` depoya konmaz** (koşul bilgisi taşır, körleme bozulur). Yalnızca ekrandaki SHA-256 değeri `docs/bulgular/alt-kume-ozet.txt` dosyasına yazılıp commit'lenir. Puanlama bittikten sonra seçim dosyası depoya eklenir; özet değeri listenin sonradan değişmediğini gösterir.
4. Alan öğretmeni dosyası yazılır (önerilen ad `alan-ogretmeni.xlsx`; tam transkript içerdiği için depo dışında olmalı, depo içindeki bir yol verilirse betik `alt-kume.json` dahil hiçbir dosya yazmadan hata verir): alt kümedeki sorular, değerlendirici dosyasıyla aynı biçimde (aynı sütunlar, açılır listeler, Yönerge ve yazım maddeleri sayfaları) ve tohumla karıştırılmış sırayla. Soru metinleri anahtarda olmadığı için `export`'a verilen girdi dosyalarının aynısı `--girdi` ile verilir; kimliklerin anahtarla aynı olduğu denetlenir:

   ```
   python -m evaluation.subset --anahtar <anahtar.json> --cikti <depo-dışı-klasör> --ogretmen-dosyasi <depo-dışı-klasör>/alan-ogretmeni.xlsx --tohum <sayı> --girdi <dosyalar>
   ```

5. Değerlendirici dosyaları ve alan öğretmeni dosyası dağıtılır. Üçüncü puanlayıcıya koşul, hedef düzey ve alt kümenin nasıl seçildiği söylenmez.
6. Puanlama ve tartışma bittikten sonra uyum hesaplanır (`--ortak`: tartışmadan sonraki ortak etiket dosyası; `--a` ve `--b` isteğe bağlı, tartışma öncesi dosyalar):

   ```
   python -m evaluation.validity --ogretmen <depo-dışı-klasör>/alan-ogretmeni.xlsx --ortak <ortak.xlsx> --alt-kume <alt-kume.json> --anahtar <anahtar.json> --cikti <klasör> [--a <A.xlsx> --b <B.xlsx>] [--bootstrap 2000]
   ```

   Çıktı `alan-ogretmeni-uyumu.md` ve `.json`. Her ölçüt için ham uyum (Wilson aralığı), kappa (aralığıyla), iki tarafın kategori dağılımı ve hesaba girmeyen soru sayısı verilir; Bloom düzeyi ve cevaplanabilirlik için doğrusal ağırlıklı kappa da var. Tablonun sonunda ek olarak Gwet AC1 ve bootstrap aralığı (yukarıda "Gwet AC1"). Raporda soru kimlikleri ve koşullar listelenmez. Alt küme dosyası başka bir anahtarla üretildiyse (SHA-256 farklı) betik hata verir.

   `--bootstrap B` (varsayılan 2000): üçüncü puanlayıcı ile ortak etiketler arasındaki her kappaya (ağırlıksız ve doğrusal ağırlıklı) büyük örneklem aralığının yanında yüzdelik bootstrap aralığı eklenir. O ölçütte hesaba giren soru çiftlerinden aynı sayıda çift yerine koyarak çekilir ve kappa B kez yeniden hesaplanır; sınırlar alfa/2 ve 1 - alfa/2 yüzdelikleridir. Tohum sabittir (`random.Random(20261125)`, ölçütler rapordaki sırayla), aynı girdi aynı aralığı verir. Kappanın hesaplanamadığı örneklemler (iki taraf da aynı tek kategoriye düştüğünde) atlanır ve sayılır; B'nin %5'inden fazlaysa o ölçütte aralık yerine "hesaplanamadı (n atlanan örneklem)" yazılır. `--bootstrap 0` ile bootstrap yapılmaz ve tablo eski biçimindedir (sonda yalnızca AC1 sütunu, aralıksız). Tartışma öncesi A ve B ile kappada yalnızca büyük örneklem aralığı verilir.
