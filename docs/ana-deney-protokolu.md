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

## Değişiklikler

(Henüz yok.)
