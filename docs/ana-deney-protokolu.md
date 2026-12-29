# Ana deney üretim protokolü

Bu protokol 144 soru üretilmeden önce yazıldı. Yazıldıktan sonra değişirse değişiklik tarihi ve gerekçesiyle "Değişiklikler" bölümüne eklenir.

## Kapsam

- Videolar: docs/bulgular/video-secimi/secim.json içindeki 12 video (6 alan × 2).
- Koşullar: RAG (k = 5, fixed-150-30 parçalar, BGE-M3) ve tam transkript.
- İstem: questions-v3; konu çıkarma: topics-v1; model: gpt-4o-mini, sıcaklık 0,2. Bunlar git etiketi istem-v3-ana-deney ile donduruldu ve test_ana_deney_dondurma.py ile denetleniyor.
- Kaynak doğrulaması (check_support) kapalı. Yazım kuralları ve benzer soru işaretleri kayda yazılır; soru atmaz.

## Adımlar (her video için)

1. Transkript yerel önbellekten alınır (temiz transkript). Önbellekte yoksa üretim durur; YouTube'a gidilmez. Transkriptler, video seçiminde ölçüldükleri gibi yalnızca Türkçe altyazı dil listesiyle (tr) önbellekten okunur; üretim sırasında YouTube'a gidilmez.
2. Konular videoda bir kez çıkarılır (topics-v1, 6 konu). Konu çıkarma başarısız olursa (hata ya da 6'dan farklı sayıda konu) bu adım en fazla 2 kez daha denenir. Bu adımda henüz soru üretilmediği için yeniden deneme sonucu seçmek anlamına gelmez. 3 denemede de 6 konu çıkmazsa video "konu çıkarılamadı" olarak kaydedilir ve üretim durur; ne yapılacağına danışmanla karar verilir.
3. Her konuya bir hedef Bloom düzeyi, sistemin video kimliği tohumuyla yaptığı eşlemeyle (services/bloom.py) atanır. 6 konu 6 düzeye birer birer eşlenir.
4. Aynı konular ve aynı Bloom düzeyleriyle önce tam transkript, sonra RAG koşulunda sorular üretilir. İki koşulda istem, model ve ayarlar aynıdır; tek fark bağlamdır.

## Yeniden üretim kuralı

- Üretilen bir soru, kalitesine bakılarak yeniden üretilmez. Boş yanıt, yapı denetiminden geçmeyen yanıt (invalid), kesilen yanıt ve tekrar olarak atılan soru birer sonuçtur. Analizde "üretilemeyen konu" olarak sayılırlar (kabul edilemez, kaynağa dayalı değil).
- Tek bir konunun model yanıtı boş, JSON olmayan ya da yapısı bozuk gelirse yalnızca o konu 'invalid' sayılır; aynı istekteki diğer konuların sonuçları korunur.
- Yalnızca hiç yanıt alınamayan teknik hatalar yeniden denenebilir: bağlantı hatası, zaman aşımı, OpenAI'ın 429 / 5xx yanıtı. Bu durumda yalnızca o video-koşul isteği en fazla 2 kez daha denenir. Her deneme ve hatası kayda yazılır.
- OpenAI Python istemcisinin kendi içindeki otomatik yeniden denemeleri (yanıt alınmadan, bağlantı, 429 ve 5xx hatalarında, en fazla 2) kayda girmez; betik düzeyindeki denemeler kayda yazılır.
- Bir video-koşul isteği bir kez başarıyla yanıt döndürdüyse (sorular boş ya da geçersiz olsa bile) bir daha çalıştırılmaz.
- Teknik olmayan bir hata ya da üç denemede düzelmeyen teknik bir hata olursa üretim sonraki videoya geçmeden durur; kalan videolar sorun giderildikten sonra --eksik ile sürdürülür.

## Kayıt ve körleme

Her video için bir sonuç dosyası yazılır. İçeriği:

- konular ve Bloom düzeyleri
- iki koşulun yanıtı
- çalıştırma kaydı özeti
- token kullanımı
- git commit kimliği ve istem dosyalarının özet değerleri
- zaman damgaları ve deneme sayıları

Sonuç dosyası yazılmadan önce gizli bilgi için taranır: yalnızca gerçek bir API anahtarı deseni (sk-...) bulunursa dosya yazılmaz ve üretim durur; diğer desenler (yetki başlığı, parola/token, .env, e-posta, yerel yol, si=) üretimi durdurmaz, eşleşen metin yazılmadan alan ve desen adıyla sonuç dosyasına ve üretim özetine "gizli_bilgi_uyarilari" olarak kaydedilir; dosyalar depoya kopyalanmadan önce CLAUDE.md kural 5'e göre ayrıca taranır.

Sonuç dosyaları koşul bilgisi taşıdığı için puanlama bitene kadar depo dışında saklanır. Üretim bitince bütün sonuç dosyalarının SHA-256 özetlerini içeren bir liste (docs/bulgular/ana-deney/uretim-ozeti.md) depoya commit'lenir. Bu commit, değerlendirici dosyaları dağıtılmadan önce yapılır. Puanlama bittikten sonra sonuç dosyaları depoya eklenir.

Üretimden sonra hiçbir soru elle düzeltilmez.

## Puanlama ve ham veri kuralları

Değerlendirici dosyaları ana deneyin ham verisidir. Bu kurallar, analizdeki her etiketin değerlendiricinin teslim ettiği etiket olduğunu gösterebilmek içindir.

1. **Dağıtım:** Her değerlendiriciye `evaluation.export` ile üretilen kendi dosyası verilir. Dağıtılan dosyaların SHA-256 özetleri dağıtımdan önce depo dışındaki teslim kaydına yazılır.
2. **Puanlama:** Puanlama, dağıtılan Excel dosyasında doğrudan yapılır. Puanlamada, gerekçe yazımında ve anlaşmazlıkların tartışmasında yapay zekâ aracı kullanılmaz; dosya bir programla ya da yapay zekâ aracıyla yeniden oluşturulmaz, dönüştürülmez ya da doldurulmaz.
3. **Teslim:** Değerlendiricinin teslim ettiği dosya, teslim alındığı anda SHA-256 özetiyle (tarih, değerlendirici, dosya adı) teslim kaydına yazılır ve hiç değiştirilmez. Proje öğrencisi dosyayı açıp kaydetmez.
4. **Düzeltme:** Bir hücrede düzeltme gerekirse (ör. yönergeyle çelişen bir puan) proje öğrencisi düzeltmez. Değerlendirici dosyayı kendisi düzeltip yeniden teslim eder; yeni dosya yeni bir özetle kaydedilir, eski dosya silinmez.
5. **Biçim denetimi:** Teslim alınan dosya, dağıtılan dosyayla karşılaştırılır: sayfa adları ve sırası, soru kimlikleri ve sırası, değerlendiricinin doldurmadığı hücreler. Fark çıkarsa dosya analize alınmaz; değerlendiriciden dağıtılan dosyayı doldurması yeniden istenir.
6. **Analiz:** Analiz yalnızca teslim kaydındaki dosyalarla yapılır; analiz betikleri dosyanın özetini kayıtla karşılaştırır.
7. **Tartışma:** Ana deneyde bütün anlaşmazlıklar tartışılır (deneme etiketlemesindeki gibi seçim yapılmaz). Tartışma listesi de 2–6. kurallara tabidir.
8. **Yayım:** Teslim kaydı puanlama bitene kadar depo dışındadır; puanlama bitince özetler depoya eklenir.

Kurallar evaluation.intake ile uygulanır (teslim kaydı ve biçim denetimi).

## Değişiklikler

- 2026-12-12, puanlama ve ham veri kuralları: Danışmanın Hafta-7 geri bildirimi üzerine "Puanlama ve ham veri kuralları" bölümü eklendi (teslim anında SHA-256, düzeltmeyi değerlendiricinin yapması, analizde yalnızca kayıtlı dosyalar). 2. kuraldaki yapay zekâ yasağı, deneme etiketlemesinde değerlendiricilerin puanları ve tartışma listesini bir yapay zekâ aracıyla Excel'e aktarmasından sonra eklendi (bkz. docs/bulgular/degerlendirme-denemesi-2/README.md). Üretim kuralları değişmedi; değişiklik soru üretiminden ve puanlamadan önce yapıldı.
- 2026-12-29, üretim tarihinin öne alınması: Ana deney soruları Bahar dönemi 3–4. haftalar yerine 8–12 Ocak 2027'de üretilecek. Gerekçe: OpenAI, gpt-4o-mini modelini 14 Ocak 2027'de kapatıyor (OpenAI, Deprecations, https://developers.openai.com/api/docs/deprecations, erişim 28 Aralık 2026; duyuru 14 Ekim 2026). Danışman bu değişikliği 29 Aralık 2026 tarihli geri bildiriminde onayladı. Model, istem, ayarlar, videolar ve yeniden üretim kuralı değişmedi. Puanlama Bahar döneminde yapılacak. Kayda her model çağrısının döndürdüğü model sürümü (response.model) ve system_fingerprint eklendi; üretim ana-deney-uretim etiketindeki kodla yapılacak. Değişiklik soru üretiminden önce yazıldı.
- 2026-12-29, değerlendirme yönergesi v2'nin dondurulması: docs/degerlendirme-yonergesi-v2.md ana deney soruları üretilmeden önce donduruldu ve değiştirilmeyecek. Danışman 29 Aralık 2026 tarihli geri bildiriminde 19 Aralık tarihli taslağın bu hâliyle dondurulabileceğini yazdı ve dondurmanın üretimden önce, en geç 5 Ocak 2027'de yapılmasını istedi. Danışmanın incelediği depo hâli 02cf895 commit'idir; yönerge orada taslağın 20 Aralık 2026'daki son hâliyle (acc51f9) aynıdır ve dondurulan metin budur. Dondurmada yalnızca sürüm satırı ve Bölüm 7'nin ilk paragrafı değişti; kurallar değişmedi. İşaretlenecek git etiketi: yonerge-v2.
  - Yönerge dosyasının SHA-256 değeri (satır sonları LF'ye çevrilmiş içerik): `4c968c99959fcbf9c61f77dff47e671482bdde38ee8ef4cfb4d460dabc6107e7`
  - Değerlendirici Excel dosyasındaki "Yönerge" ve "Yazım maddeleri" sayfalarının SHA-256 değeri: `902ea1c10e9f97f3070372b4ee1e09ad0ab93f0ead6c9a54734ab5ffabf22b33`. Excel dosyasının kendi özeti her kayıtta değiştiği için, dışa aktarma koduyla üretilen iki sayfanın dolu hücreleri ([sayfa adı, hücre adresi, değer], sayfa sırasıyla ve satır satır) boşluksuz JSON olarak yazılıp özetlenir. Yöntem ve denetim: backend/evaluation/guide_freeze.py; değerler `python -m evaluation.guide_freeze` ile yeniden hesaplanır. Yönerge ya da bu sayfalar değişirse değerlendirici dosyası üretilmez.
  - Olumsuz köklü sorular kuralının kaynağı (Anderson ve Krathwohl, 2001): "s. 67–68" atfı dondurma tarihinde proje öğrencisi tarafından kitaptan doğrulanmamıştır; Claude ikincil kaynaklardan kontrol etmiştir. Okuma sonrasında sayfa numarası farklı çıkarsa yönerge metni değiştirilmez, düzeltme tarihli bir not olarak protokole eklenir. Kuralla çelişen bir şey bulunursa danışmana sorulur.
- 2026-12-29, üretim tarihinin 29 Aralık'a alınması: 144 soru 8–12 Ocak 2027 yerine 29 Aralık 2026'da üretilecek. Gerekçe: hazırlıklar erken tamamlandı ve bir sorun çıkarsa gpt-4o-mini kapanmadan önce daha fazla zaman kalması isteniyor. Karar proje öğrencisinindir. Danışman 8–12 Ocak tarihlerini belirlemişti; yeni tarih kendisine üretimden önce bildirilmedi ve onayı alınmadı. Model, istem, ayarlar, videolar, üretim kodu (ana-deney-uretim etiketi) ve yeniden üretim kuralı değişmedi. Değişiklik soru üretiminden önce yazıldı.
