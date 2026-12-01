# Ana deney üretimi

12 video × 2 koşul (RAG / tam transkript) × 6 Bloom düzeyi = 144 soru. Kurallar: [docs/ana-deney-protokolu.md](../../docs/ana-deney-protokolu.md). Videolar `docs/bulgular/video-secimi/secim.json` dosyasının "videos" bölümünden okunur. Gerçek üretim Bahar 3–4. haftalarda yapılacak.

## Komutlar (backend klasöründen)

Kuru çalıştırma (varsayılan): OpenAI isteği atılmaz, dosya yazılmaz. Videolar, önbellek durumu ve kelime sayısı, dondurma denetimi, `--calistir` öncesi denetimlerin sonucu ve pilot 2 / pilot 1 token kullanımına göre tahmini istek sayısı ve maliyet yazdırılır.

```
python -m experiment.ana_deney --cikti <depo-dışı-klasör>
```

Gerçek üretim:

```
python -m experiment.ana_deney --cikti <depo-dışı-klasör> --calistir
python -m experiment.ana_deney --cikti <depo-dışı-klasör> --calistir --video <video_id>   # tek video
python -m experiment.ana_deney --cikti <depo-dışı-klasör> --calistir --eksik             # yarım kalanları tamamla
```

## Başlamadan önceki denetimler (`--calistir`)

Biri geçmezse hiçbir istek atılmaz:

1. Dondurulmuş istem dosyalarının (questions-v3, topics-v1, bloom_levels.json) özetleri `app/frozen.py`'deki değerlerle aynı. Aynı sabiti `tests/test_ana_deney_dondurma.py` de kullanır.
2. Model, sıcaklık, k, parçalama sürümü, gömme modeli, çıktı token sınırı, benzerlik eşiği ve varsayılan istem sürümü dondurulmuş değerlerde. Etkin değerlere bakılır, yani `.env` ile değiştirilmiş bir model de yakalanır.
3. `backend/app` altında commit'lenmemiş değişiklik yok. Commit kimliği sonuç dosyasına yazılır.
4. `--cikti` depo dışında.
5. `SAVE_RUNS` ve `TRANSCRIPT_CACHE` açık. Her istek tek bir çalıştırma kaydı yazar; betik token sayılarını oradan okur.
6. Videoların transkriptleri önbellekte (`--video` verildiyse yalnızca onunki).

Transkript dil listesi: seçim betiği altyazıları `["tr"]` listesiyle önbelleğe aldı. Betik çalışırken `TRANSCRIPT_LANGUAGES=tr` yapar; böylece API seçimde ölçülen transkriptin aynısını okur. Betik çalışırken API'nin YouTube'a gitme yolu kapalıdır. Ana deneyin sonuç dosyaları export ile değerlendirici dosyasına çevrilirken de `TRANSCRIPT_LANGUAGES=tr` verilmelidir; yoksa export transkripti önbellekte bulamaz ve durur.

## Akış ve yeniden deneme

Her video için sırasıyla:

1. Konu çıkarma (`/api/topics`, 6 konu). Hata alınırsa ya da 6'dan az konu çıkarsa en fazla 2 kez daha denenir. Yine 6 konu çıkmazsa video "konu çıkarılamadı" diye kaydedilir ve üretim durur; ne yapılacağına danışmanla karar verilir.
2. Bloom eşlemesi: `services/bloom.py`, video kimliği tohumuyla. İstekte `bloom_levels` olarak açıkça verilir; kayıttaki eşleme bununla karşılaştırılır.
3. Tam transkript, ardından RAG (`/api/questions`).

Teknik hata yalnızca hiç yanıt alınamayan durumdur. API bunu 502 ve "OpenAI çağrısı başarısız: ..." metniyle döndürür; metinde şunlardan biri varsa teknik sayılır:

- bağlantı hatası (`Connection error.`)
- zaman aşımı (`Request timed out.`)
- OpenAI'ın 429 ya da 5xx yanıtı

Liste `TECHNICAL_HTTP_STATUS` ve `TECHNICAL_EXCEPTIONS` olarak kodda tutulur. Teknik hatada yalnızca o video-koşul isteği en fazla 2 kez daha denenir. Her deneme durum kodu, hata metni, çalıştırma kaydının adı ve token sayılarıyla `attempts` alanına yazılır.

- **Yanıt dönen istek** (sorular boş ya da geçersiz olsa bile) bir daha çalıştırılmaz. Tek bir konunun model yanıtı boş, JSON olmayan ya da yapısı bozuk gelirse yalnızca o konu `invalid` olur; kayıtta `per_topic[].content_error` alanına yazılır.
- **Teknik olmayan hata** (ör. 400, 401, gömme modeli yok) yeniden denenmez. Biten kısım ve hata dosyaya yazılır, üretim durur. Yanıt dönmemiş koşul `--eksik` ile tamamlanabilir.
- **OpenAI istemcisinin kendi iç denemeleri** (yanıt alınmadan, en fazla 2) kayda girmez.

## Çıktılar

- `<cikti>/<alan>-<video_id>.json`: export'un `--girdi` olarak okuduğu "runs" biçimi (pilot-2 dosyaları gibi; koşul etiketleri `full` ve `rag`). İçeriği:
  - konular, Bloom düzeyleri, iki koşulun yanıtı ve `topic_generation`'ı;
  - çalıştırma kaydı özeti: süreler, model çağrıları, yazım ve benzerlik işaretleri;
  - token kullanımı ve denemeler;
  - git commit kimliği, istem dosyalarının özetleri, ayarlar, zaman damgaları.

  Dosya varsa video atlanır, üzerine yazılmaz. Yazmadan önce gizli bilgi taranır:
  - gerçek API anahtarı deseni (`sk-...`) bulunursa dosya yazılmaz, üretim durur; yanıt yine de `backend/runs` altındaki çalıştırma kaydında durur;
  - diğer desenler (`OPENAI_API_KEY` adı, yetki başlığı, parola/token, `.env`, e-posta, yerel yol, `si=`) üretimi durdurmaz; dosyanın `gizli_bilgi_uyarilari` alanına JSON yolu ve desen adıyla yazılır (eşleşen metin yazılmaz).

  Sonuç dosyaları depo dışındadır; depoya kopyalanmadan önce CLAUDE.md kural 5'e göre ayrıca taranır.
- `<cikti>/uretim-ozeti.md`: 12 videonun hepsi tamamlanınca yazılır. İçeriği:
  - her dosyanın adı ve SHA-256 değeri;
  - video-koşul başına sonuç sayıları (ok / empty / invalid / duplicate);
  - toplam soru ve toplam token;
  - commit kimliği;
  - gizli bilgi uyarıları (dosya, alan, desen adı; yoksa "Yok.").

  Soru ve konu metni yoktur.

**Körleme:** sonuç dosyaları koşul bilgisi taşıdığı için puanlama bitene kadar depo dışında kalır. `uretim-ozeti.md` elle `docs/bulgular/ana-deney/` altına kopyalanıp, değerlendirici dosyaları dağıtılmadan önce commit'lenir. Puanlama bittikten sonra sonuç dosyaları depoya eklenir. Üretimden sonra hiçbir soru elle düzeltilmez.
