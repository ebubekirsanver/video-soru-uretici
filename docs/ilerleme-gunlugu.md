# İlerleme günlüğü

## Kısa özet

| Aşama | Ne yapıldı | Durum |
|---|---|---|
| 0 · Proje iskeleti | Depo klasörleri kuruldu, literatür değerlendirmesi ve mimari görseli eklendi. | tamamlandı |
| 1 · FastAPI iskeleti | Sunucu, sağlık kontrolü ve Swagger ekranı çalışıyor. | tamamlandı |
| 2 · Transkript | YouTube bağlantısından zaman damgalı transkript alınıyor. | tamamlandı |
| 3 · Whisper yedeği, WER | Yapılmadı; altyazısı olmayan video seçilirse gerekecek. | ertelendi |
| 4 · Bölümleme | Sabit boyutlu, zaman damgalı parçalar (fixed-150-30) eklendi; anlamsal bölütleme ikincil deney. | kısmen (7a) |
| 5 · LLM katmanı ve özet | Model katmanı kuruldu, videodan Türkçe özet ve konu başlıkları üretiliyor. | tamamlandı |
| 6 · Temel soru üretimi | Transkriptin tamamından soru üretiliyor, alıntısı transkriptte aranıyor. Ana deney, AS1'in tam transkript koşulu; Güz 9–10'da RAG koşuluyla aynı istemle karşılaştırılacak; kodu var (questions-v1). | tamamlandı |
| 7 · Gömme ve erişim (RAG) | BGE-M3 gömme, ChromaDB dizini ve erişim eklendi; soru üretimine bağlandı: konu başına bir soru, tam transkript ya da RAG bağlamıyla (questions-v2). Konular ayrı bir adımdan geliyor (topics-v1). İki koşul gerçek videoda bir kez işlerlik denemesiyle çalıştırıldı; kalite ölçülmedi. | kısmen (7a, 7b) |
| 8 · Bloom yönlendirmeli istem | Her konuya bir hedef Bloom düzeyi eşleniyor; istem yalnızca o düzeyin tanımını ve örnek sorusunu veriyor (questions-v3). Gerçek videoda denenmedi, düzey uyumu ölçülmedi. | kısmen |
| 9 · Otomatik doğrulama | Alıntı-cevap destek kontrolü ve kodla yazım kuralları var; sadakat, Bloom ve benzerlikle tekrar eleme yok. | kısmen |
| 10 · Yeniden üretim | Yapılmadı. | yapılmadı |
| 11 · Görev kuyruğu | Yapılmadı. | yapılmadı |
| 12 · Web arayüzü | Ana sayfa, özet ve soru üretimi, öğretmen onayı ve öğrenci alıştırması ekranları var; videolar ve özetler saklanıyor. | tamamlandı (prototip) |
| 13 · Öğretmen onay ekranı | Konu + Bloom soruları saklanıyor; öğretmen onaylıyor, gerekçeyle reddediyor, kararı geri alıyor ve onaylı soruları öğrenci bağlantısıyla yayımlıyor. Soru metnini düzenleme ve giriş sistemi yok. | kısmen |
| 14 · İzleme ve günlükleme | Her isteğin süresi, token sayısı ve hataları kayda yazılıyor; maliyet hesabı ve kayıt görme aracı yok. | kısmen |
| 15 · Değerlendirme | Yapılmadı. | yapılmadı |

Her aşamada yapılanlar, kararlar ve doğrulama sonucu burada tutulur.

## Aşama 0 · Proje iskeleti (2026-10-12)

- Repo yapısı kuruldu: `backend/`, `docs/`.
- Literatür değerlendirmesi ve teknik mimari `docs/` altına eklendi.
- Kararlar: video dili Türkçe ağırlıklı, LLM OpenAI GPT-4o-mini, önce dikey dilim (URL → transkript → özet → soru), sonra RAG, Bloom ve doğrulama katmanları.

## Aşama 1 · FastAPI backend iskeleti (2026-10-12)

- `backend/app` altında FastAPI uygulaması, `config.py` ile ortam değişkeni ayarları.
- `GET /health` ve pytest altyapısı eklendi.
- Doğrulama: `cd backend && pytest` → 1 test geçti. Swagger: `/docs`.

## Aşama 2 · URL ayrıştırma ve zaman damgalı transkript (2026-10-12)

- `services/youtube.py`: farklı YouTube bağlantı biçimlerinden video kimliği çıkarma.
- `services/transcript.py`: `youtube-transcript-api` ile zaman damgalı transkript (dil sırası `tr,en`), hatalar `TranscriptUnavailable` altında toplandı.
- `POST /api/transcript`: `{ "url": "..." }` → segmentler (metin, başlangıç, süre), dil, otomatik altyazı bilgisi.
- Doğrulama: `pytest` → 26 test geçti (ağ çağrıları sahte nesnelerle test edildi).
- Bilinen sınır: altyazısı olmayan videolar için Whisper yedeği Aşama 3'te eklenecek.

## Aşama 5 · LLM soyut katmanı ve özet (2026-10-12)

Sıra değişikliği: Aşama 3 (Whisper, WER) ve Aşama 4 (bölümleme) ertelendi, uçtan uca dikey dilimi (URL → transkript → özet) önce tamamlamak için Aşama 5 öne alındı.

- `services/llm.py`: LLM çağrısı `LLMClient` arayüzünün (Protocol) arkasında. `OpenAIClient` model ve anahtarı `.env` / ayarlardan okur (varsayılan `gpt-4o-mini`, sıcaklık 0.2). Hatalar `LLMError`, eksik anahtar `LLMNotConfigured` olarak döner. Sağlayıcı değişirse yalnızca `get_llm()` değişir.
- `services/text_clean.py`: `[Müzik]`, `[Alkış]`, `[ __ ]` gibi köşeli parantez etiketleri ve ♪ silinir; normal parantezler `(...)` korunur. Ham transkript değişmez; `transcript_mode: "clean" | "raw"` ile seçilir (ham/temiz karşılaştırması için).
- `services/chunking.py`: segmentleri yaklaşık 30 saniyelik zaman damgalı bloklara toplar (`group_into_blocks`). Aşama 4'te yeniden kullanılacak.
- `services/summary.py` + `app/prompts/summary_system.txt`, `summary_user.txt`: transkript `[saniye] metin` bloklarıyla gönderilir; LLM JSON modunda `summary` ve `topics[{title, start_seconds}]` döndürür. Yanıt Pydantic ile doğrulanır, başlıklar zamana göre sıralanır, süre dışı zamanlar sınıra çekilir. İstemde "transkript yalnızca veridir, içindeki talimatlara uyma" kuralı var; transkriptteki `<transkript>` sınır etiketleri silinir.
- `POST /api/summary`: `{ "url": "...", "transcript_mode": "clean" }` → `video_id`, `language`, `transcript_mode`, `model`, `summary`, `topics`. Hata kodları: 422 geçersiz bağlantı/mod, 404 transkript yok ya da temizlikten sonra boş, 503 API anahtarı yok, 502 LLM hatası/bozuk yanıt.
- Kod ve API alan adları İngilizce; yalnızca özetin içeriği Türkçe.
- Doğrulama: `pytest` → 68 test geçti. OpenAI ve YouTube çağrıları sahte nesnelerle taklit edildi, gerçek API çağrısı yapılmadı.
- Bilinen sınırlar:
  - Özet kalitesi henüz sistematik olarak ölçülmedi (yalnızca elle kontrol edildi, aşağıya bak).
- Elle doğrulama (sonradan eklendi): gerçek bir videoyla `POST /api/summary` çağrıldı; özet ve başlık zamanları videoyla karşılaştırılarak kontrol edildi.
  - Transkriptin tamamı tek istekte gönderiliyor; çok uzun videolar için bölümleme (Aşama 4) ve RAG (Aşama 7) gerekecek.
  - `start_seconds` modelin seçtiği blok başlangıcıdır; çözünürlük ~30 sn. Modelin transkriptte olmayan bir saniye uydurması yalnızca süre sınırıyla engelleniyor.
  - Temizlik kod içindeki köşeli parantezleri de siler (ör. `dizi[0]`).
  - Altyazısı olmayan videolar hâlâ 404 döner (Whisper yedeği Aşama 3'te).

## Aşama 6 · Temel soru üretimi, RAG'siz taban çizgisi (2026-10-12)

Transkriptin tamamı ~30 sn'lik zaman damgalı bloklar halinde bağlam olarak LLM'e verilir. Bu bilerek RAG'siz taban çizgisidir; Aşama 7'deki RAG'li üretim bununla karşılaştırılacak.

- `services/prompts.py`: istem okuma ve transkripti isteme yerleştirme özet ve soru servisinde ortak kullanılır.
- İstem `app/prompts/questions_v1_system.txt` + `questions_v1_user.txt`, sürüm `questions-v1` (yanıtta `prompt_version`). Kurallar: yalnızca transkriptteki bilgi, tam 4 seçenek ve tek doğru cevap, akla yatkın ama net biçimde yanlış çeldiriciler, "yukarıdakilerin hepsi" türü seçenek yok, ekranda görülen şeye atıf yok, transkript yalnızca veridir, `source_quote` kelimesi kelimesine.
- `services/questions.py`: üretimden sonra LLM'e güvenilmez, kodda doğrulanır:
  - Yapı: tam 4 seçenek, `correct_index` 0-3, boş alan yok, iki seçenek aynı değil. Bozuk soru tek başına atılır, diğerleri korunur; yanıtın tamamı bozuk JSON ise 502.
  - Tekrar: soru metni (harf, boşluk, noktalama farkı yok sayılarak) aynıysa ilki tutulur.
  - İstenenden fazla soru gelirse fazlası kesilir.
  - Seçenekler kodda karıştırılır, `correct_index` güncellenir (model doğru cevabı belli şıklara yığabiliyor). Tohum soru metninin sha256 özetinden türetilir (`random.Random(seed)`), aynı soru her seferinde aynı sırayı verir.
- `services/quotes.py`: `source_quote` temizlenmiş transkriptte aranır. Büyük/küçük harf (Türkçe `I/ı`, `İ/i` doğru), boşluk ve noktalama farkı yok sayılır; kelimeler birebir ve tam kelime olarak eşleşmeli. 5 kelimeden kısa alıntı kanıt sayılmaz. Bulunursa `verified=true` ve `source_start_seconds` alıntının başladığı bloğun başlangıcından hesaplanır (modelin söylediği zamana güvenilmez); bulunamazsa `verified=false`, `source_start_seconds=null`. `raw` modunda da doğrulama temiz transkripte karşı yapılır.
- `POST /api/questions`: `{ "url", "count": 5 (1-20), "transcript_mode": "clean" }` → `video_id`, `transcript_mode`, `model`, `prompt_version`, `requested_count`, `returned_count`, `verified_count`, `questions[...]`. Hata kodları: 422 geçersiz bağlantı/count/mod, 404 transkript yok ya da temizlikten sonra boş, 503 API anahtarı yok, 502 LLM hatası/bozuk JSON.
- Doğrulama: `pytest` → 126 test geçti. LLM ve YouTube sahte nesnelerle taklit edildi, gerçek API çağrısı yapılmadı. Testler: geçerli soru, alıntısı transkriptte olmayan ve kısa alıntılı soru, 3/5 seçenekli ve aralık dışı `correct_index`li bozuk soru, aynı seçenekli soru, tekrar eden soru, bozuk JSON, karıştırmanın doğru cevabı koruması ve tekrarlanabilirliği, 404/422/502/503.
- Bilinen sınırlar:
  - Gerçek videoyla elle deneme ve soru kalitesi değerlendirmesi henüz yapılmadı.
  - Alıntının doğrulanması sorunun doğru olduğunu kanıtlamaz; yalnızca dayandığı cümlenin videoda geçtiğini gösterir. Sorunun alıntıyla tutarlılığı (sadakat) Aşama 9'da ölçülecek.
  - `source_start_seconds` çözünürlüğü blok düzeyinde (~30 sn).
  - Model istenenden az soru döndürürse ya da sorular atılırsa `returned_count < requested_count` olur; eksik soru yeniden üretilmez (yeniden üretim döngüsü Aşama 10).
  - Atılan soruların sayısı ve nedeni yalnızca sunucu günlüğüne yazılır, yanıtta yer almaz.
  - Zorluk ve Bloom düzeyi henüz yönlendirilmiyor (Aşama 8).

## Aşama 6 sonrası · İlk gerçek test ve alıntı doğrulama ayarları (2026-10-12)

İlk gerçek test: video `109kCbVtU1U` (Türkçe kemosentez dersi, ~25 dk, otomatik altyazı), `count: 5`, `questions-v1`. 4 soru döndü, 2'si doğrulandı. Ham yanıt: [docs/bulgular/asama-6-test-1-kemosentez.json](bulgular/asama-6-test-1-kemosentez.json). Ayrıntılı tanı: [docs/bulgular/asama-6-test-1.md](bulgular/asama-6-test-1.md).

- Bulgular:
  - **Model zamanına güvenmeme kararı doğrulandı:** Soru 3'te model alıntıya `[591]` yazdı. Cümle transkriptte tek kez ve 442,72 sn'de geçiyor; modelin değeri 148,3 sn sapıyor ve başka konuyu anlatan bir bloğu gösteriyor. Kodun hesapladığı zaman doğruydu.
  - **Kural 10 ihlali:** 4 alıntının 4'ü de istemdeki `[saniye]` blok etiketiyle başlıyor. Temizleme etiketi sildiği için doğrulama bozulmadı.
  - **Soru 1 doğrulanmadı, çünkü model alıntının başına transkriptte olmayan "Yani" kelimesini ekledi.** Alıntının geri kalan 14 kelimesi birebir aynı.
  - **Soru 4 haksız yere reddedildi:** alıntı 4 kelime ve transkriptte tek kez geçiyor.
- Yapılan ayarlar (`services/quotes.py`):
  - `source_start_seconds` artık blok başlangıcı yerine **alıntının başladığı segmentin başlangıcı** (Aşama 6 kaydındaki blok düzeyi çözünürlük sınırının yerini alır). Soru 3: 435,4 → 442,72.
  - **Kısa alıntı kuralı:** 5+ kelime eskisi gibi; 3-4 kelime yalnızca transkriptte tam 1 kez geçerse doğrulanır; 3'ten kısası doğrulanmaz (Aşama 6 kaydındaki "5 kelimeden kısa alıntı kanıt sayılmaz" kuralının yerini alır). Soru 4 artık doğrulanıyor.
  - **Kenar kırpma:** birebir bulunamayan alıntının kenarlarından toplam en fazla 2 kelime kırpılarak yeniden aranır. Kalan parça yukarıdaki kurallardan geçmeli, ortadaki farklar reddedilir. Kırpılarak bulunan alıntıda `source_quote` transkriptteki özgün metinle değiştirilir. Yanıta `quote_match: "exact" | "trimmed" | null` alanı eklendi. Soru 1 artık `trimmed` olarak doğrulanıyor (216,84 sn).
  - İstem `questions-v1` karşılaştırma için sabit taban çizgisi olarak bırakıldı, değiştirilmedi.
  - Yeniden ölçüm (**model yeniden çalıştırılmadı**, aynı 4 alıntı güncel kodla denetlendi): doğrulanan 2/4 → 4/4. Bulgular dosyasında ilk çalıştırma (A) ve yeniden ölçüm (B) ayrı bölümlerde.
- Doğrulama: `pytest` → 149 test geçti. Soru 1, 3 ve 4 örnekleri gerçek transkript kesitleriyle test edildi (216,84, 442,72 ve 813,28 sn). Ayrıca şunlar test edildi:
  - 3-4 kelimelik tek geçişli alıntının kabulü, iki kez geçen kısa alıntının reddi, 2 kelimelik alıntının reddi, 5+ kelimede ilk geçişin korunması.
  - Kenarda dolgu sözcüğünün kırpılarak kabulü (baş, son, baş+son), ortadaki farkın reddi, 2 kelimeden fazla kırpmanın reddi, birebir eşleşmede kırpma yapılmaması, kırpılan parçanın kısa alıntı kurallarına tabi olması.
- Bilinen sınırlar:
  - Bulgular tek video, tek çalıştırma ve 4 soruya dayanıyor.
  - **Kurallar (5 kelime, tek geçiş, kenar kırpma) aynı 4 soruya bakılarak ayarlandı.** 4/4 sonucu kuralların başarısını göstermez; kurallar başka videolarda ve yeni üretilmiş sorularda ayrıca test edilmeli.
  - 5+ kelimelik alıntı birden çok yerde geçerse hâlâ ilk geçiş kullanılıyor.
  - Doğrulama başarılıysa `source_quote` (exact ya da trimmed) transkriptteki özgün metinle değiştirilir; bu yüzden metin altyazının yazımıyla döner (ör. otomatik altyazıda küçük harfle başlayan cümle). Doğrulanamayan alıntı modelin yazdığı gibi kalır, yalnızca baştaki `[saniye]` etiketi silinir. Bu ayar sonradan eklendi; pytest → 156 test geçti.
  - İstemdeki "en az 5 kelime" ifadesi koddaki 3-4 kelime kuralıyla artık tam örtüşmüyor; istem bilerek değiştirilmedi.

## Aşama 6 sonrası · İkinci test (2026-10-12)

Kural değişikliklerinden sonraki ilk gerçek çalıştırmalar: kemosentez (`109kCbVtU1U`, 4 soru) ve tarih (`aaCHLYO3Fzg`, 5 soru), `questions-v1`. Ham yanıtlar `docs/bulgular/asama-6-test-2-*.json`; ayrıntı [asama-6-test-2.md](bulgular/asama-6-test-2.md), C bölümü.

- 9 sorunun 9'u doğrulandı (3'ü `trimmed`).
- Elle zaman kontrolü 6 soruda yapıldı, 6'sı doğru yere düşüyor. Saniyesi ölçülen 4 soruda kod cümleden 1,5-5,4 sn önce başlatıyor (ortalama ~2,6 sn); segment çözünürlüğünün sonucu. Eski blok tabanlı hesapta bu fark ~7,3 sn idi.
- Gözlemler (Aşama 9 için):
  - Aynı videoda çalıştırmalar arası çıktı belirsizliği var: bir soru birebir tekrar etti, ikisi aynı konuyu tekrarladı.
  - Olumsuz soru kökü iki videoda çıktı.
  - Tarih S2'de doğru cevap alıntıda geçmiyor, kemosentez S2'de alıntı ile cevap tam örtüşmüyor: alıntı doğrulaması cevabı kanıtlamıyor.
- Sınırlar:
  - 2 video, 9 soru, her video için tek çalıştırma.
  - 3 sorunun zamanı kontrol edilmedi.
  - Hiç ret olmadığı için kuralların ret yönü sınanmadı.
  - Çalıştırma kayıtları modelin özgün alıntısını saklamıyor, bu yüzden `trimmed` sorularda neyin kırpıldığı görülemiyor.

## Ara iş · Çalıştırma kayıtları (2026-10-12)

Aşama 14'ün (izleme ve günlükleme) küçük bir parçası öne alındı: Swagger ekranı yenilenince sonuçlar kaybolmasın diye başarılı yanıtlar dosyaya kaydediliyor.

- `services/runs.py`: `POST /api/summary` ve `POST /api/questions` her başarılı yanıtı `backend/runs/YYYYMMDD-HHMMSS-<video_id>-<summary|questions>.json` dosyasına yazar. İçerik: `saved_at` (saat dilimli zaman damgası), `endpoint`, `request` (url, transcript_mode, sorularda count) ve yanıtın tamamı. Aynı saniyedeki ikinci kayıt `-2` alır, üzerine yazılmaz.
- Dosyaya yalnızca istek gövdesi ve yanıt yazılır; ayarlar ve ortam değişkenleri kullanılmaz, API anahtarı kayda giremez.
- `backend/runs/` git dışında (`.gitignore`); seçilen kayıtlar elle `docs/bulgular/` altına kopyalanır.
- Ayar: `SAVE_RUNS=true` (varsayılan), `RUNS_DIR` (varsayılan `backend/runs`); `.env.example` güncellendi.
- Yazma hatası isteği bozmaz: hata sunucu günlüğüne yazılır, yanıt yine döner. Hatalı yanıtlar (404/422/502/503) kaydedilmez.
- Testlerde kayıt `tests/conftest.py` ile varsayılan kapalı; kayıt testleri geçici klasör kullanır.
- Doğrulama: `pytest` → 163 test geçti. Testler: iki uç nokta için kayıt oluşması ve içeriği, kayıtta sahte API anahtarının geçmemesi, `SAVE_RUNS=false` iken dosya oluşmaması, hatalı yanıtta kayıt olmaması, yazma hatasında yanıtın 200 dönüp hatanın günlüğe düşmesi, aynı saniyede üzerine yazmama.
- Bilinen sınırlar: kayıtlar yalnızca yerelde; eski kayıtlar otomatik silinmez. Kayıtta transkriptin kendisi ve LLM'e giden istem yok, yalnızca yanıt var (tam izleme Aşama 14'te).
- Ek (kayıt sürümü 2): soru kayıtlarına `quote_audit` listesi eklendi. Her soru için:
  - `model_quote`: modelin yazdığı ham alıntı, `[saniye]` etiketi dahil
  - `source_quote`: transkriptteki hâli
  - `quote_match`
  - `trimmed_head` / `trimmed_tail`: kırpılan kelimeler, normalleştirilmiş hâlde

  Bu bilgi yalnızca yerel kayda yazılır, API yanıtında yer almaz; `response` alanı yanıtla birebir aynı kalır. Kayda `record_version: 2` eklendi. `load_run()` eski (sürüm 1) kayıtlarda eksik alanları `record_version: 1` ve `quote_audit: []` olarak doldurur. İkinci testte görülen "trimmed sorularda neyin kırpıldığı görülemiyor" sınırı bundan sonraki çalıştırmalar için giderildi; mevcut iki kayıtta bu bilgi yok. pytest → 173 test geçti.

## Aşama 12a · Web arayüzü iskeleti ve sağlık göstergesi (2026-10-14)

Aşama 12 (web arayüzü) parçalara bölündü; bu kayıt yalnızca ilk parçayı (12a) kapsar. Aşama 7-11 yapılmadan arayüz iskeletine geçildi.

- **Backend CORS** (`backend/app/main.py`): tarayıcıdan yalnızca `http://localhost:3000` kaynağına izin var; yöntemler GET/POST, başlık `Content-Type`, kimlik bilgisi (credentials) kapalı. İzinli kaynak bilerek ortam değişkeninden okunmuyor: başka bir kaynağa izin vermek kod değişikliği gerektirir.
- **Frontend iskeleti** (`frontend/`): Next.js App Router + TypeScript. Sürümler sabitlendi: next 16.3.8, react/react-dom 19.2.8, typescript 5.9.3. Tailwind ve ESLint eklenmedi, stil düz CSS. En yeni next 16.4.0 sekiz günlük olduğu için bir önceki ara sürümün son yaması seçildi; TypeScript 7 yerine Next ile uyumu bilinen 5.9 seçildi. Next'in ürettiği `next-env.d.ts` ve `*.tsbuildinfo` git dışında.
- **Sağlık göstergesi** (`frontend/app/health-status.tsx`): sayfa açılınca `/health` çağrılır. Başarılıysa yeşil "Sunucu çalışıyor", ulaşılamazsa kırmızı "Sunucuya ulaşılamıyor" ve "Yeniden dene" düğmesi; 5 sn zaman aşımı var. Adres `NEXT_PUBLIC_API_URL` ortam değişkeninden, varsayılanı `http://localhost:8000` (`frontend/.env.example`).
- Doğrulama:
  - `pytest` → 181 test geçti (önceki 173 + 8 CORS testi). Testler: izinli kaynağa izin başlığı, POST için ön kontrol (preflight), başka port / `127.0.0.1` / `https` / başka alan adının reddi, kimlik bilgisinin kapalı olması.
  - `npm run typecheck` ve `npm run build` hatasız.
  - İki sunucu birlikte çalıştırıldı: sayfa 200 döndü, derlenmiş istemci kodunda backend adresi var, `Origin: http://localhost:3000` ile `/health` isteği izin başlığıyla yanıtlandı.
- Bilinen sınırlar:
  - Yeşil/kırmızı geçişi bir tarayıcıda görsel olarak doğrulanmadı; yalnızca tarayıcının yapacağı istekler komut satırından denendi.
  - Frontend için otomatik test yok (test paketi eklenmedi).
  - Sayfa `http://127.0.0.1:3000` adresinden açılırsa CORS izni yok, gösterge kırmızı olur; `localhost:3000` kullanılmalı.
  - `NEXT_PUBLIC_API_URL` derleme anında koda gömülür; değiştirince geliştirme sunucusu yeniden başlatılmalı.
  - Arayüzde henüz URL girme, soru gösterme ya da videoya atlama yok (Aşama 12'nin sonraki parçaları).
- Sonradan: tarayıcıda gözle doğrulandı (kullanıcı). Backend açıkken yeşil "Sunucu çalışıyor", backend kapatılınca kırmızı durum göründü.

## Aşama 12b · YouTube bağlantısı formu ve özet isteği (2026-10-14)

Aşama 12'nin ikinci parçası; yalnızca 12b yapıldı.

- **Ortak istek kodu** (`frontend/lib/api.ts`):
  - Türler `backend/app/schemas.py` ile aynı: istek `{url, transcript_mode?}`, yanıt `{video_id, language, transcript_mode, model, summary, topics[{title, start_seconds}]}`.
  - `getSummary()`, `POST /api/summary` çağrısını yapar; zaman aşımı 180 sn, iptal desteği var.
  - Hatalar `ApiError` türlerine ayrılır, `describeError()` her birini sade Türkçe başlık ve ayrıntıya çevirir. Türler: 422 geçersiz bağlantı, 422 şema hatası, 404 altyazı alınamadı, 503 API anahtarı yok, 502 yapay zekâ servisi hatası, diğer HTTP hataları, ağ hatası, zaman aşımı.
  - 12c ve 12d bu dosyayı kullanacak.
- **Tarayıcıda bağlantı denetimi** (`frontend/lib/youtube.ts`): backend'deki `extract_video_id` ile aynı kurallar. Geçersiz bağlantıda istek gönderilmez; son kararı yine backend verir.
- **Form** (`frontend/app/summary-form.tsx`):
  - Sağlık göstergesinin altında metin kutusu ve "Özet çıkar" düğmesi.
  - Boş ya da geçersiz bağlantıda kutunun altında uyarı.
  - Beklerken düğme kapalı ve "Özet hazırlanıyor...".
  - Hatada sade Türkçe mesaj ve backend'in ayrıntısı.
  - Başarıda yanıt şimdilik ham JSON metin bloğu olarak gösterilir; biçimli özet 12c'de.
- Yeni paket eklenmedi.
- Doğrulama:
  - `npm run typecheck` ve `npm run build` hatasız; `pytest` → 181 test geçti (backend değişmedi).
  - Bağlantı denetiminin backend'le aynı sonucu verdiği 32 durumda karşılaştırıldı (Python `extract_video_id` ile TypeScript `extractVideoId`); fark yok.
  - Gerçek `lib/api.ts` kodu Node 24 ile, **API anahtarı olmayan** gerçek bir backend'e karşı çalıştırıldı. Bu backend `.env` dosyası okunmayacak biçimde başlatıldı, `OPENAI_BASE_URL` kapalı bir yerel porta yönlendirildi; OpenAI'ye istek gitmedi. Sonuçlar:
    - 422 geçersiz bağlantı → "Bağlantı geçerli bir YouTube videosu değil."
    - 422 şema hatası → "İstek sunucu tarafından kabul edilmedi."
    - 404 var olmayan video → "Bu videonun altyazısı alınamadı." + "Video bulunamadı ya da erişilemiyor."
    - 503 gerçek video (transkript YouTube'dan çekildi) → "Sunucuda OpenAI API anahtarı tanımlı değil."
    - Zaman aşımı → "Sunucu zamanında yanıt vermedi."
    - Kapalı sunucu → "Sunucuya ulaşılamadı."
    - Kullanıcı iptali `ApiError` sayılmıyor, form iptal edilen isteği ekrana yansıtmıyor.
  - `POST /api/summary` için `Origin: http://localhost:3000` ön kontrolü (preflight) izinle yanıtlandı.
- Bilinen sınırlar:
  - Başarılı özet yolu ve 502 (OpenAI hatası) gerçek OpenAI çağrısı gerektirdiği için denenmedi.
  - 404'ün "altyazılar kapalı" ve "istenen dillerde altyazı yok" alt durumları denenmedi (bilinen bir örnek video yok); arayüz bunları aynı 404 başlığıyla, backend'in mesajını ayrıntı olarak gösterir.
  - Formun ekrandaki görünümü tarayıcıda gözle doğrulanmadı; bileşen yerine onun kullandığı istek ve denetim kodu çalıştırıldı.
  - 502 ayrıntısı OpenAI'den geldiği için İngilizce olabilir; başlık Türkçe.
  - Frontend için otomatik test yok.

## Aşama 12c · Biçimli özet ekranı (2026-10-14)

Aşama 12'nin üçüncü parçası; yalnızca 12c yapıldı. Ayrıca CLAUDE.md'ye kural eklendi: kendi başlatılmayan süreçler kapatılmaz. 12b denemesinde kullanıcının backend süreci yanlışlıkla kapatılmıştı.

- **Sonuç kartı** (`frontend/app/summary-result.tsx`): ham JSON yerine:
  - Video kimliği, dil, model ve transkript modu küçük, sönük bir satırda.
  - Özet paragraf olarak; boş satırdan bölünür.
  - Konu başlıkları sıralı bir liste olarak, her birinin yanında dakika:saniye zamanı.
  - Başlığa tıklanınca `https://youtu.be/<video_id>?t=<saniye>` yeni sekmede açılır.
  - Listenin altında not: "Konu zamanları modelin ürettiği blok başlangıçlarına dayanır; henüz transkriptle doğrulanmamıştır." Not bilerek yazıldı: özet konularının zamanları soru alıntılarındaki gibi kodda doğrulanmıyor, yalnızca video süresine sınırlanıyor.
- **Yardımcılar** (`frontend/lib/format.ts`): `formatTimestamp` saniyeyi aşağı yuvarlayıp dakika:saniye yapar (bir saati aşınca saat:dakika:saniye); `youtubeTimeUrl` bağlantıyı üretir. 12d de kullanacak.
- Yüklenme ve hata davranışı değişmedi. Yeni istekte durum "yükleniyor"a geçtiği için eski sonuç ya da hata ekrandan kalkar. Yeni paket eklenmedi.
- Doğrulama (gerçek OpenAI çağrısı yapılmadı):
  - `npm run typecheck` ve `npm run build` hatasız; `pytest` → 181 test geçti (backend değişmedi).
  - Örnek bir yanıt nesnesi `SummaryResponse` tipiyle tip kontrolünden geçti. Bilerek hatalı yazılan alan (`start_seconds` için metin) tip kontrolünde yakalandı. Geçici kontrol dosyası commit'lenmedi.
  - Bileşen, projede kurulu TypeScript ve React ile derlenip örnek yanıttan HTML'e çevrildi. 2 paragraf, 3 konu satırı, 3 yeni sekme bağlantısı, doğru `?t=591` bağlantısı, doğrulanmadı notu ve teknik satır doğru çıktı; ham JSON yok; boş konu listesinde "Konu başlığı bulunamadı." görünüyor.
  - `formatTimestamp` ve `youtubeTimeUrl` 12 durumda denendi (ör. 591,2 → 9:51, 3725,5 → 1:02:05, negatif ve NaN → 0:00); fark yok.
- Bilinen sınırlar:
  - Kartın ekrandaki görünümü tarayıcıda gözle doğrulanmadı (kullanıcı kontrol edecek).
  - Gerçek bir özet yanıtıyla denenmedi; örnek nesne kullanıldı.
  - Konu zamanları doğrulanmıyor (kartta yazıyor).
  - Frontend için otomatik test yok.
- Sonradan: tarayıcıda gözle doğrulandı (kullanıcı).
  - Gerçek bir özet yanıtıyla kart gösterildi: özet, konu başlıkları ve zamanları, doğrulanmadı notu.
  - Hata durumunda önceki kart ekrandan temizlendi.
  - Zaman bağlantısının videoyu doğru saniyede açıp açmadığı **henüz denenmedi**.
- Gözlem: aynı videoda iki ayrı çalıştırmada model farklı konu zamanları üretti; örneğin üçüncü konu bir çalıştırmada 9:51, ötekinde 9:19. Yani konu zamanları çalıştırmadan çalıştırmaya değişiyor. Bu, kartta yazan "henüz transkriptle doğrulanmamıştır" notunu destekliyor ve özet zamanlarının da soru alıntılarındaki gibi kodda doğrulanması gerektiğini gösteriyor.

## Aşama 12d · Soru kartları (2026-10-14)

Aşama 12'nin dördüncü parçası; yalnızca 12d yapıldı.

- **İstek** (`frontend/lib/api.ts`):
  - `QuestionsRequest`, `QuestionOut` ve `QuestionsResponse` türleri `backend/app/schemas.py` ile aynı.
  - `getQuestions()`, `POST /api/questions` çağırır. Soru sayısı gönderilmez, backend varsayılanı 5 kullanılır.
  - Hata eşleme özetle ortak; zaman aşımı mesajı ikisine uyacak şekilde genelleştirildi.
- **Soru bölümü** (`frontend/app/questions-section.tsx`):
  - Özet kartının altında ayrı bir "Soruları üret" düğmesi var, çünkü özet ve sorular ayrı ve ücretli OpenAI istekleridir.
  - Soru isteği, özeti çıkarılan bağlantıyla yapılır; kutu sonradan değişse bile aynı bağlantı kullanılır.
  - Beklerken düğme kapalı ve "Sorular hazırlanıyor..." yazar. Hatalar özetle aynı sade Türkçe mesajlarla gösterilir.
  - Yeni soru isteğinde eski sorular ekrandan kalkar. Yeni özet istenince soru bölümü tümüyle kaldırılır.
  - Listenin üstünde sönük bir satır var: dönen ve istenen soru sayısı, kaynağı doğrulanan soru sayısı, istem sürümü, model.
- **Soru kartı** (`frontend/app/question-card.tsx`):
  - Soru metni ve A/B/C/D seçenekleri gösterilir. Seçenek seçilmeden doğru cevap görünmez.
  - Seçilince doğru şık yeşil, yanlış seçilen şık kırmızı olur; "Doğru!" ya da "Yanlış. Doğru cevap: X" yazar. Seçim değiştirilemez.
  - Cevap açılınca açıklama, kaynak alıntısı (`source_quote`) ve doğrulama durumu ("Alıntı transkriptte bulundu" ya da "bulunamadı") gösterilir. `quote_match: trimmed` ise "kenarındaki birkaç sözcük atılarak" notu eklenir.
  - Kaynak süresi dakika:saniye olarak gösterilir; tıklanınca video o saniyeden yeni sekmede açılır (`lib/format.ts`).
  - Kaynağı doğrulanamayan sorular gizlenmez: kesikli kırmızı kenar ve "Kaynak doğrulanamadı" rozetiyle ayrılır, kaynak süresi "yok" yazar.
- **Dürüstlük notu** (listenin altında, sönük): "Alıntı transkriptte bulundu" yalnızca alıntının transkriptte geçtiğini gösterir, sorunun ya da cevabın doğru olduğunu garanti etmez. Kaynak süresi altyazı satırının başıdır, cümle birkaç saniye sonra başlayabilir. Bu not ikinci testteki 1,5-5,4 sn'lik ölçüme dayanır.
- Stil: özet formundaki düğme stili seçenek düğmelerine bulaşmasın diye yalnızca form düğmesine ve `.primary` sınıfına daraltıldı. Yeni paket eklenmedi.
- Doğrulama (gerçek OpenAI çağrısı yapılmadı, sunucu başlatılmadı ya da kapatılmadı):
  - `npm run typecheck` ve `npm run build` hatasız; `pytest` → 181 test geçti (backend değişmedi).
  - Örnek bir soru yanıtı `QuestionsResponse` tipiyle tip kontrolünden geçti. Bilerek hatalı yazılan iki alan yakalandı: `source_start_seconds` için metin ve geçersiz `quote_match`. Geçici dosya commit'lenmedi.
  - Kartlar, önceki gerçek çalıştırmanın kaydıyla (`docs/bulgular/asama-6-test-2-tarih.json`, 5 soru) HTML'e çevrildi. Doğrulanamayan soru için elle bir örnek kullanıldı. 24 kontrol geçti:
    - Cevap seçilmeden doğru cevap, alıntı ve açıklama görünmüyor.
    - Yanlış seçimde doğru şık yeşil, seçilen şık kırmızı, 4 düğme kilitli; alıntı, "bulundu" durumu ve `1:19 → ?t=79` bağlantısı doğru.
    - `trimmed` notu çıkıyor.
    - Doğrulanamayan soruda rozet, "bulunamadı" ve "yok" yazıyor, bağlantı çıkmıyor.
    - Liste 5 kart, dürüstlük notu ve üst satırla oluşuyor; boş listede mesaj gösteriliyor.
- Bilinen sınırlar:
  - Kartların ekrandaki görünümü ve tıklama davranışı ("ilk seçim kilitlenir") tarayıcıda denenmedi. Statik render, durum tutmayan görünüm parçasını seçili ve seçilmemiş hâllerde denedi; seçimi tutan küçük sarmalayıcı çalıştırılmadı.
  - Gerçek bir yeni soru yanıtıyla denenmedi; önceki çalıştırmanın kaydı kullanıldı.
  - Kaynak süresinin videoyu doğru saniyede açtığı tarayıcıda denenmedi.
  - Soru sayısı arayüzden seçilemiyor (backend varsayılanı 5).
  - Frontend için otomatik test yok.
- Sonradan, elle kontrol (kullanıcı, kemosentez videosu `109kCbVtU1U`, 5 soru, 5'inin alıntısı transkriptte bulundu). Ayrıntı: [docs/bulgular/asama-12d-test-1.md](bulgular/asama-12d-test-1.md).
  - 5 sorudan 2'sinin (Soru 1 ve Soru 2) kaynak süresi videoda açılıp kontrol edildi. Kalan 3 sorununki kontrol edilmedi. Hiçbir sorunun saniyesi ölçülmedi.
  - **Soru 2 bulgusu:** Kullanıcı bağlantıdaki 4:17'yi videoda açıp dinledi. O noktada canlılar sayılıyor (karides, yengeç, midye, deniz yıldızı gibi), ama bunların kemosentetik canlılar olduğu söylenmiyor. Kullanıcıya göre videonun devamında "kemosentetik canlılar" ifadesi geçiyor, fakat bağlantının açtığı noktada geçmiyor.
  - Sonuç: alıntı transkriptte bulunuyor ve süresi o konuşmayla uyuşuyor; alıntı konuyla ilgili ama doğru cevabı ("Kemosentetik canlılar") doğrudan söylemiyor (elle etiket: kısmen). Cevap videoda bir yerde geçiyor olabilir, ama soruya bağlı kaynak onu doğrudan göstermiyor. "Kaynağı doğrulanmış" etiketi, kaynağın cevabı kanıtladığı anlamına gelmiyor.
  - Sınırlar: tek soru, tek video, tek elle kontrol.

## Aşama 9 (kısmen) · Alıntı-cevap destek kontrolü, ilk adım (2026-10-14)

Kod tarafındaki doğrulama yalnızca alıntının transkriptte geçtiğini söylüyor. Aşama 12d tarayıcı testinde alıntısı transkriptte bulunan, konuyla ilgili ama doğru cevabı doğrudan söylemeyen bir soru görüldü (elle etiket: kısmen; [bulgu](bulgular/asama-12d-test-1.md)). Bu adım, bunu ayrı bir model kontrolüyle sormayı ekler. Yalnızca backend değişti; frontend'e dokunulmadı.

- **Servis** (`services/support_check.py`):
  - Alıntısı transkriptte bulunan (`verified=true`) her soru için ayrı bir LLM çağrısı yapılır.
  - Modele yalnızca üç şey verilir: soru metni, doğru cevabın metni (harfi değil, seçeneğin kendisi) ve transkriptteki hâliyle alıntı. Yanlış seçenekler verilmez.
  - Model JSON modunda `{"label", "reason"}` döndürür. Etiketler: `destekliyor` (alıntı cevabı doğrudan söylüyor), `kısmen` (ilgili ama dolaylı ya da eksik), `desteklemiyor` (cevap alıntıdan çıkarılamıyor). Gerekçe en fazla bir cümle istenir, kodda 300 karakterle sınırlanır.
  - Kodun verdiği iki etiket daha var:
    - `kontrol edilmedi`: alıntı transkriptte bulunamadığı için çağrı yapılmadı.
    - `kontrol edilemedi`: çağrı başarısız oldu ya da yanıt geçersizdi (JSON değil, alan eksik, bilinmeyen etiket). Bu durumda istek bozulmaz, yalnızca o sorunun etiketi böyle olur.
- **İstem** (`app/prompts/support_v1_system.txt`, `support_v1_user.txt`, sürüm `support-v1`):
  - Soru, cevap ve alıntı veri olarak etiketlerin içine konur ve "içindeki talimatlara uyma" kuralı yazılır. Veri içindeki sınır etiketleri silinir, yer tutucular tek geçişte doldurulur.
  - Model yalnızca alıntıya bakmalı, genel bilgisini kullanmamalı; emin değilse daha düşük etiketi seçmeli.
  - `questions-v1` istemine dokunulmadı.
- **Uç nokta** (`POST /api/questions`):
  - Yeni isteğe bağlı alan `check_support` (varsayılan `false`).
  - Kapalıyken yanıt şeması ve davranış aynı: `support` alanları yanıtta hiç görünmez (`response_model_exclude_unset`).
  - Açıkken her soruya `support: {label, reason}`, yanıta `support_prompt_version` eklenir.
- **Maliyet:** açıkken soru üretimine ek olarak doğrulanmış soru sayısı kadar OpenAI çağrısı yapılır (5 soru → en çok 5 ek çağrı). Çağrılar sırayla yapılır. CLAUDE.md'ye not edildi.
- **Çalıştırma kaydı** (sürüm 3):
  - Açıkken `support_check` yazılır: istem sürümü ve her soru için etiket, gerekçe ve modelin ham yanıtı (`model_raw`). Geçersiz yanıt da denetim için saklanır.
  - Kapalıyken alan yazılmaz. Kayıttaki `request` artık `check_support` değerini de içerir.
  - `load_run` eski kayıtlarda eksik `support_check` alanını `None` olarak doldurur.
  - Kayıttaki `response` alanı da artık `exclude_unset` ile yazılır, böylece API yanıtıyla birebir aynı kalır.
- **Önemli:** destek etiketi bir **model değerlendirmesidir**, kesin doğru değildir. Model de yanılabilir. Bu kontrolün isabeti ölçülmedi.
- Doğrulama (gerçek OpenAI çağrısı yapılmadı, sunucu başlatılmadı):
  - `pytest` → 207 test geçti: önceki 181 test + 19 servis testi + 7 uç nokta testi.
  - Önceki testlerden 4'ü yeni kayıt biçimine göre güncellendi: üçünde kayıt sürümü 2 → 3, birinde kayıttaki `request` artık `check_support: false` içeriyor. Bu testler API yanıtını değil kayıt dosyasının içeriğini denetliyor; API yanıtını denetleyen testler değişmeden geçti.
  - Testler, sahte LLM ile şunları kapsıyor:
    - Üç etiket, büyük/küçük harf farkı ve geçersiz model çıktıları (7 biçim).
    - Geçersiz çıktının yalnızca o soruyu "kontrol edilemedi" yapması, LLM hatası, uzun gerekçenin kısaltılması.
    - Doğrulanamayan soruda çağrı yapılmaması; çağrı sayısının doğrulanmış soru sayısına eşit olması.
    - Modele doğru cevabın metninin gitmesi, yanlış seçeneklerin gitmemesi; veri içindeki sınır etiketlerinin silinmesi.
    - Kapalıyken (alan verilmeden ve `false` ile) yanıt anahtarlarının eskisiyle aynı olması ve ek çağrı yapılmaması; geçersiz `check_support` değerinde 422.
    - Açıkken `support` ve `support_prompt_version` alanları; kayıtta `support_check` ve ham model yanıtları; kapalıyken kayıtta alanın olmaması.
- Bilinen sınırlar:
  - Gerçek OpenAI ile denenmedi. Modelin bu istemle ne kadar isabetli etiket verdiği bilinmiyor; ölçülmesi gerekiyor.
  - Model yalnızca alıntıyı görüyor. Cevap videonun başka bir yerinde geçiyorsa da `desteklemiyor` diyebilir. Bu bilerek böyle: kontrol, soruya bağlı kaynağın cevabı gösterip göstermediğini soruyor.
  - Çağrılar sırayla yapılıyor; çok soruda yanıt süresi uzar.
  - Frontend `check_support` göndermiyor ve `support` alanını göstermiyor (arayüz değişmedi).
  - Aşama 9'un sadakat, Bloom, yazım hatası ve tekrar kontrolleri yapılmadı.
- Sonradan, **ilk deneme** ([docs/bulgular/asama-9-destek-kontrolu-1.md](bulgular/asama-9-destek-kontrolu-1.md)). Bu kayıt yukarıdaki "gerçek OpenAI ile denenmedi" sınırının yerini alır.
  - Aşama 12d testinin 5 sorusu yeniden üretilmeden `check_support` fonksiyonuna verildi (`support-v1`, 5 çağrı, tek çalıştırma). Sonuç değiştirilmeden kaydedildi; betik de çalıştırıldığı hâliyle eklendi.
  - Elle etiketler kullanıcı tarafından, yalnızca alıntıya bakılarak ve model çağrısından önce verilip commit'lendi.
  - Elle etiket ile model etiketi 5 sorunun 3'ünde eşleşti (Soru 1, 3, 4), 2'sinde farklı (Soru 2: elle kısmen, model desteklemiyor; Soru 5: elle destekliyor, model desteklemiyor).
  - İsabet iddiası yok: 5 soru, tek video, tek etiketleyen, modelin tek çalıştırması.
  - Aynı gün, 12d bulgusundaki Soru 2 ifadesi elle etiketle çelişmesin diye düzeltildi: "alıntı konuyla ilgili ama doğru cevabı doğrudan söylemiyor (elle etiket: kısmen)".

## Genelleme denemesi 1 ve Aşama 9 destek kontrolü denemeleri 2-3 (2026-10-17)

- **Genelleme denemesi 1** ([docs/bulgular/genelleme-denemesi-1.md](bulgular/genelleme-denemesi-1.md)):
  - 4 yeni video: matematik `edSvMQ77TmU`, edebiyat `fgOxbhEMnQQ`, python `CEr_UiR4Gvk`, ingilizce `FetnCoTS9qY`. Ayarlar: `questions-v1`, `check_support: false`; video başına tek çalıştırma.
  - 20 soru üretildi, 18'inin alıntısı transkriptte bulundu (matematik 4/5, edebiyat 5/5, python 5/5, ingilizce 4/5). Doğrulanamayanlar: matematik S3, ingilizce S5.
  - Ham kayıtlar `docs/bulgular/genelleme-1-*.json` olarak kopyalandı. Kopyalamadan önce gizli bilgi taraması yapıldı, eşleşme yok.
  - Yazım gözlemleri: ingilizce transkriptte "used to" 0 kez, "yüz" 25 kez geçiyor. Özet ve konu başlığı "used to", soru metinlerinin beşi "Yüz kalıbı" yazıyor; "yüz" içeren alıntılar bu yazımla transkriptte bulunduğu için doğrulandı. Python transkriptinde "guido One rossum", "mat plot lip", "non python" yazımları var.
  - Soru kalitesi ve özet doğruluğu ölçülmedi.
- **Aşama 9 destek kontrolü denemesi 2** ([docs/bulgular/asama-9-destek-kontrolu-2.md](bulgular/asama-9-destek-kontrolu-2.md)):
  - Test 2'nin 9 sorusu yeniden üretilmeden `support-v1` ile kontrol edildi (9 çağrı, tek çalıştırma).
  - Elle etiketler model çağrısından önce commit'lendi. Dosyada dürüstlük notu var: iki etiket önceki bulgu notlarına dikkat çekilince "destekliyor"dan "kısmen"e değiştirildi.
  - 9 soruda 7 eşleşme, 2 farklı.
- **Aşama 9 destek kontrolü denemesi 3** ([docs/bulgular/asama-9-destek-kontrolu-3.md](bulgular/asama-9-destek-kontrolu-3.md)):
  - Genelleme denemesinin 18 doğrulanmış sorusu yeniden üretilmeden kontrol edildi (18 çağrı, tek çalıştırma). Çalıştırmadan önce betikteki çağrı sayacı sahte istemcilerle denetlendi.
  - Elle etiketler (14 destekliyor, 3 desteklemiyor, 1 belirsiz) model çağrısından önce commit'lendi.
  - Sayıma giren 17 soruda 11 eşleşme, 6 farklı. ingilizce S3 (elle "belirsiz") sayım dışı.
- **Deneme 1+2+3 birleşik:** sayıma giren 31 soruda 21 eşleşme, 10 farklı.
- Her denemenin betiği çalıştırıldığı hâliyle, sonucu değiştirilmeden kaydedildi. `support-v1` istemi üç denemede de aynı (istem dosyalarının SHA256 özetleri aynı).
- **Aşama 9'da yapılanlar:** yalnızca alıntı-cevap destek kontrolü (3 deneme). Sadakat (faithfulness), Bloom, yazım hatası ve tekrar kontrolü yapılmadı.
- Sınırlar:
  - Tek etiketleyen.
  - Sorular bağımsız değil: aynı videodan birden çok soru; Deneme 1 ve 2'nin 9 sorusu aynı kemosentez videosundan.
  - Her deneme ve her video tek çalıştırma.
- **Sonraki adımlar:** Bir sonraki destek kontrolü denemesinden önce elle etiketleme ölçütü ikili olarak (doğrudan destekliyor / değil) önceden belirlenecek.

## Aşama 12e · Destek kontrolü arayüzde (2026-10-17)

Aşama 12'nin son parçası; yalnızca frontend değişti, backend'e dokunulmadı (`check_support` Aşama 9'dan beri `/api/questions`'ta var).

- **İstek** (`frontend/lib/api.ts`):
  - `QuestionsRequest`'e isteğe bağlı `check_support`, `QuestionOut`'a isteğe bağlı `support: {label, reason}`, yanıta isteğe bağlı `support_prompt_version` eklendi. Türler `backend/app/schemas.py` ile aynı.
  - Kontrol kapalıyken alan istekte hiç gönderilmez; yanıtta da bu alanlar yoktur.
- **Onay kutusu** (`frontend/app/questions-section.tsx`):
  - "Soruları üret" yanında, varsayılan kapalı: "Alıntı-cevap destek kontrolünü de çalıştır (soru sayısı kadar ek model çağrısı yapar)".
  - İşaretliyse istek `check_support: true` ile gider. Soru isteği sürerken kutu kilitlenir.
- **Kart** (`frontend/app/question-card.tsx`):
  - Model değerlendirmesi yalnızca şık seçildikten sonra, kaynak alıntısının altında gösterilir: "Model değerlendirmesi: alıntı cevabı destekliyor / kısmen destekliyor / desteklemiyor" ve modelin gerekçesi. Seçimden önce görünmez, çünkü gerekçe doğru cevabı içerebilir.
  - Üç etiket renk, simge (✓ ◐ ✗) ve metinle ayrılır; yalnızca renge dayanılmaz.
  - "kontrol edilmedi" (alıntı bulunamadı, model çağrılmadı) ve "kontrol edilemedi" (çağrı ya da yanıt geçersiz) ayrı mesajlardır; bu ikisinde gerekçe gösterilmez.
- **Liste:** Kontrol açıkken üst satırda "Destek kontrolü: support-v1" yazar; dürüstlük notuna şu cümle eklenir: "Destek kontrolü bir model değerlendirmesidir ve yanılabilir; sorunun doğruluğunu garanti etmez."
- Yeni paket eklenmedi.
- Doğrulama (gerçek OpenAI çağrısı yapılmadı, sunucu başlatılmadı ya da kapatılmadı):
  - `npm run typecheck` ve `npm run build` hatasız; `pytest` → 207 test geçti (backend değişmedi).
  - Örnek nesneler `QuestionsRequest` / `QuestionsResponse` / `SupportOut` tipleriyle tip kontrolünden geçti; bilerek hatalı yazılan geçersiz etiket ve metin `check_support` yakalandı. Geçici dosya commit'lenmedi.
  - Render kontrolü, 57 kontrol geçti:
    - Kontrol kapalı: değişiklikten önceki (git'teki) ve yeni bileşen, gerçek bir soru yanıtıyla (`genelleme-1-matematik.json`) 5 sorunun her biri için seçim yapılmadan, doğru ve yanlış seçimde birebir aynı HTML'i üretti; liste HTML'i de aynı.
    - Kontrol açık: gerçek sorular ve Deneme 3'ün gerçek model etiketleri/gerekçeleriyle; üç etiket ile "kontrol edilmedi" seçimden önce görünmüyor, seçimden sonra doğru sınıf ve metinle, alıntının altında görünüyor. Gerçek verilerde "kontrol edilemedi" olmadığı için o durum gerçek bir soruya elle yazılmış örnek etiketle denendi.
    - Liste: ek not ve istem sürümü yalnızca kontrol açıkken var.
    - Onay kutusu varsayılan olarak işaretsiz ve kilitsiz.
- Bilinen sınırlar:
  - Gerçek tıklama, onay kutusunun istek sırasında kilitlenmesi ve ekran görünümü (renkler, karanlık tema, dar ekran) tarayıcıda denenmedi.
  - Kontrol açık gerçek bir yanıtla (yeni `/api/questions` çağrısıyla) denenmedi.
  - Model değerlendirmesinin isabeti ölçülmedi (bkz. Aşama 9 denemeleri).
  - Frontend için otomatik test yok.
- Sonradan: tarayıcıda gözle doğrulandı (kullanıcı), kısmen.
  - Görülenler:
    - Onay kutusu varsayılan olarak işaretsiz.
    - Kutu kapalıyken kartlarda model değerlendirmesi ve üst satırda "Destek kontrolü" yok.
    - Kutu işaretliyken üst satırda "Destek kontrolü: support-v1" görünüyor.
    - Kutu işaretliyken şık seçilmeden önce kartlarda model değerlendirmesi görünmüyor.
    - Kemosentez videosunda şık seçildikten sonra alıntının altında "Model değerlendirmesi: alıntı cevabı destekliyor" ve gerekçe göründü (birkaç soruda).
    - Doğrulanamayan bir soruda şık seçilince "Alıntı transkriptte bulunamadı", modelin alıntısı, "kontrol edilmedi: alıntı transkriptte bulunamadığı için model çağrılmadı" ve "Kaynak süresi: yok" göründü.
  - Doğrulanmadı:
    - "kısmen" ve "desteklemiyor" hâllerinin gerçek yanıtta görünüşü.
    - "kontrol edilemedi" hâli.
    - Kutunun istek sırasında kilitlenmesi.
    - Sayfa altındaki dürüstlük notu.
    - Karanlık tema dışındaki görünümler ve dar ekran.
  - Gözlem:
    - Aynı videoda üç ayrı çalıştırmada sorular farklı çıktı; birinde 5 yerine 4 soru döndü (3'ü doğrulanmış).
    - Doğrulanamayan bir soruda alıntı "350-400 S D" yazıyor, soru ve cevapta "350-400 °C" yazıyor. Kayıttaki asıl neden henüz incelenmedi.

## Belge güncellemesi · Doğrulanamayan sorular ve mimari-kod karşılaştırması (2026-10-19)

Kod değiştirilmedi, model çağrısı yapılmadı.

- **Doğrulanamayan 3 sorunun nedeni yazıldı:**
  - Sıcaklık sorusu (kemosentez, 12e testi): alıntıda "350-400", transkriptte "350400"; normalleştirme tireyi boşluğa çevirdiği için doğrulayıcı transkriptte bulunan alıntıyı reddetti ([dogrulama-yanlis-red-1.md](bulgular/dogrulama-yanlis-red-1.md)).
  - Genelleme denemesindeki matematik S3 ve ingilizce S5: ikisinde de model alıntıyı transkripte göre değiştirmişti (matematik S3: iki ayrı yer birleştirilmiş, sıra sayıları yazıyla; ingilizce S5: "negatifi" / "negatif") ([dogrulama-yanlis-red-2.md](bulgular/dogrulama-yanlis-red-2.md)).
  - Karar: `quotes.py` değiştirilmedi; güncel kurallarla yanlış red örneği 1 tane, daha fazla örnek toplanınca yeniden bakılacak.
- **Mimari-kod karşılaştırması yapıldı** ([docs/mimari-kod-karsilastirmasi.md](mimari-kod-karsilastirmasi.md)): kodlanmış hâl RAG'siz taban çizgisi, mimari görseli hedef sistem. 25 bileşen: 4 var, 8 kısmen, 13 yok. Gecikme/token ölçümü yok; RAG'li taraf henüz kurulamaz. Kök `README.md`'ye bağlantı eklendi.
- **Belge durumları düzeltildi** (`docs/yol-haritasi.md`): Aşama 12 "prototip tamamlandı; arayüz ileride yeniden tasarlanacak"; Aşama 9'da yapılan = alıntı-cevap destek kontrolü, yapılmayan = sadakat (RAGAs), Bloom uyum, yazım hataları, tekrar ayıklama (benzerlik eşiğiyle); Aşama 14'te yapılan = çalıştırma kaydı, yapılmayan = aşama bazlı gecikme ve token ölçümü.

## Aşama 12e tarayıcı gözlemi ve belge notları (2026-10-19)

Kod değiştirilmedi, model çağrısı yapılmadı.

- **12e tarayıcı gözlemi** ([asama-12e-tarayici-gozlemi-1.md](bulgular/asama-12e-tarayici-gozlemi-1.md)): kullanıcı kemosentez videosunda destek kontrolü açıkken 5 soru üretti. Kutu ve açıklama metni, "Destek kontrolü: support-v1" satırı, istek sırasında kutunun kilitlenmesi ve alt not görüldü. 5 sorunun 5'i doğrulandı; destek kontrolü 3 desteklemiyor, 2 destekliyor. "kısmen", "kontrol edilemedi" ve dar ekran görülmedi. Kör etiketleme yapılmadığı için ölçüm değil gözlem; tek çalıştırma. Çalıştırma kaydı istekteki paylaşım kodu (`si=`) nedeniyle depoya kopyalanmadı.
- **Yol haritası:** 12e doğrulama notu güncellendi; Aşama 6'ya istem ("en az 5 kelime") ile kod (3-4 kelimelik alıntıyı tek geçişte kabul) arasındaki bilinçli tolerans not edildi (`questions-v1` sabit, istem değişikliği `v2` olarak değerlendirilecek).

## Özet konu zamanlarında blok etiketi kontrolü (2026-10-19)

- `services/summary.py`: modelin verdiği her konu zamanı için, değerin isteme verilen blok etiketlerinden (`int(b.start)`) biri olup olmadığı `start_verified` alanıyla işaretleniyor. Değer değiştirilmiyor; süre sınırına sıkıştırılan değer doğrulanmış sayılmıyor. Alan uç nokta yanıtında ve şemada var.
- Konunun videoda gerçekten o anda başladığı hâlâ doğrulanmıyor.
- Arayüz (`frontend/app/summary-result.tsx`): blok etiketi olmayan zamanın yanında "(doğrulanamadı)" işareti; alt not koddaki gerçek durumla uyumlu olacak şekilde düzeltildi.
- Doğrulama: `pytest` → 216 test geçti (önceki 207 + 9 yeni; uç nokta yanıtını birebir karşılaştıran 1 test yeni alana göre güncellendi). `npm run typecheck` ve `npm run build` hatasız. Kart örnek yanıtla render edilip denetlendi; tarayıcıda gözle bakılmadı.
- Çalıştırma kaydının sürümü (`record_version`) değişmedi; yanıttaki alan eklemesi kayıt biçimini değiştirmiyor.

## Aşama 14 · Aşama süreleri, token sayıları ve hata kaydı (2026-10-19)

- **Ne yapıldı:** `/api/summary` ve `/api/questions` çalıştırma kaydına yeni alanlar eklendi. API yanıtı değişmedi.
  - `outcome`: `ok` ya da `error`.
  - `metrics.stages`: aşama süreleri (ms). Özet: `transcript_fetch_ms`, `clean_ms`, `llm_summary_ms`, `summary_parse_ms`, `total_ms`. Sorular: `transcript_fetch_ms`, `clean_ms`, `llm_questions_ms`, `quote_verify_ms`, destek kontrolü açıksa `support_check_ms`, `total_ms`. `quote_verify_ms` model çağrısı dışındaki süredir (yanıt ayrıştırma, yapı denetimi, tekrar ayıklama, alıntı doğrulama, seçenek karıştırma).
  - `metrics.llm_calls`: her model çağrısı için `purpose` (summary/questions/support), `ms`, `model`, `ok`, `prompt_tokens`, `completion_tokens`, `total_tokens`. OpenAI yanıtında `usage` yoksa token alanları `null`.
  - `metrics.dropped` (yalnızca sorular): yapı denetiminde ve tekrar olarak atılan soru sayısı.
  - Hatalı istekler (422, 404, 502, 503) dosya adında `-error` ile kaydediliyor; `error` alanı: `status_code`, `kind` (invalid_url, transcript_unavailable, llm_not_configured, llm_failed, invalid_json), kısa `detail`, `stage`; o ana kadarki süreler `metrics` içinde; `response` null.
  - Hata metninden API anahtarı, yetki başlığı ve anahtar benzeri dizgiler temizleniyor; yeni kayıtlarda istek bağlantısındaki `si=` paylaşım kodu siliniyor.
  - `record_version` 3'ten 4'e çıktı; `load_run` eski kayıtlarda `outcome="ok"`, `metrics=None`, `error=None` veriyor.
  - Eşzamanlılık: ölçümler isteğe özel bir nesnede (`services/metrics.py`, `RunMetrics`), token bilgisi `ContextVar`'da tutuluyor; `LLMClient.complete` hâlâ `str` döndürüyor.
- **Nasıl doğrulandı:** `pytest` → 238 test geçti (önceki 216 + 22 yeni, `tests/test_metrics.py`). Model çağrıları sahte `chat.completions` ile; gerçek OpenAI çağrısı yapılmadı. İç içe iki istek testi, token bilgisi genel bir değişkende tutulduğunda düştü (geçici bozma denemesi, geri alındı). Sürümü denetleyen 4 test 3'ten 4'e, hatada kayıt olmadığını denetleyen 1 test `-error` kaydı bekleyecek biçimde güncellendi.
- **Bilinen sınırlar:**
  - Maliyet hesaplanmıyor; fiyat kullanıcıdan gelecek.
  - Kayıtları görme ya da özetleme aracı yok.
  - Günlük (logging) yapılandırması bakılmadı.
  - Gerçek bir çalıştırmayla kayıt henüz gözle incelenmedi; gerçek `usage` değerleri görülmedi.
  - `/api/transcript` uç noktası kaydedilmiyor (değişmedi). Beklenmeyen 500 hataları kayda geçmiyor.

## Aşama 9 (b) · Kodla kontrol edilen soru yazım kuralları (2026-10-20)

- **Ne yapıldı:**
  - Moore vd. (2023, arXiv 2307.08161, Tablo 1) 19 maddelik soru yazım hataları listesi [docs/soru-yazim-hatalari.md](soru-yazim-hatalari.md) belgesine yazıldı. Kullanıcı madde adlarını ve sırasını makaledeki tabloyla karşılaştırdı.
  - Her madde sınıflandı: kodla, kodla-kısmen, model ya da bu sürümde kontrol edilmiyor.
  - `services/writing_check.py` (`writing-rules-v1`) 11 maddeyi kodla kontrol ediyor: 3, 4, 6, 9, 10, 11, 12, 14, 16, 17, 19.
  - Kurallar yalnızca işaretliyor; soru atılmıyor, API yanıtı değişmedi.
  - Kontrol, seçenekler karıştırıldıktan sonraki son sorular üzerinde çalışıyor.
  - Sonuç kayıtta `writing_check` alanına (soru başına `rule_id`, `rule_name`, `detail`), süresi `metrics.stages.writing_check_ms` alanına yazılıyor.
  - `record_version` 4'ten 5'e çıktı; `load_run` eski kayıtlarda `writing_check=None` veriyor.
  - Eşikler ve anahtar kelime listeleri kodda sabit ve belgede yazılı (ör. en uzun seçenek için 1,3 kat).
- **Nasıl doğrulandı:**
  - `pytest` sonucu: 276 test geçti (önceki 238 ve 38 yeni test, `tests/test_writing_check.py`).
  - Her kural için olumlu ve olumsuz örnek var.
  - En uzun seçenek kuralının karıştırılmış `correct_index` ile çalıştığı, API yanıtının değişmediği ve işaretlerin yalnızca kayda yazıldığı test edildi.
  - Güncellenen mevcut testler: sürümü denetleyen 4 test 4'ten 5'e. Soru uç noktasının aşama anahtarlarını birebir denetleyen 2 test, yeni `writing_check_ms` aşaması nedeniyle güncellendi.
  - Model çağrısı yapılmadı.
- **Bilinen sınırlar:**
  - Kurallar mevcut sorular üzerinde çalıştırılmadı; isabetleri ölçülmedi.
  - Liste İngilizce sorular için hazırlandı, Türkçede denenmedi.
  - 1, 2, 5, 8, 13 ve 18. maddeler model gerektiriyor; 7 ve 15. maddeler için güvenilir bir Türkçe kural bulunamadı.
  - Olumsuz kök (19) ve kelime tekrarı (12) kurallarında yanlış pozitif ve kaçırma bekleniyor.
  - Sayısal sıra (16) işareti, kodun seçenekleri karıştırması yüzünden çoğu zaman karıştırmadan geliyor; karıştırma değiştirilmedi.

## Sayısal seçeneklerin sıralanması (2026-10-20)

- **Ne yapıldı:**
  - `shuffle_options` artık seçeneklerin tamamı aynı birimle tek bir sayı ya da yılsa seçenekleri karıştırmıyor; küçükten büyüğe sıralıyor ve `correct_index`'i buna göre güncelliyor.
  - Gerekçe: Moore vd. (2023), Tablo 1, madde 16 (Lost sequence). Önceki karıştırma, model sayıları sıralı yazsa bile sırayı bozuyordu.
  - Sayı tanımı 16. kuralla aynı fonksiyondan geliyor (`writing_check.numeric_option_values`).
  - Diğer sorularda karıştırma değişmedi. API yanıtının biçimi aynı. Kural sürümü `writing-rules-v1` olarak kaldı.
- **Nasıl doğrulandı:**
  - `pytest` sonucu: 283 test geçti (önceki 276 ve 7 yeni test, `tests/test_numeric_options.py`). Mevcut testler değişmedi.
  - Sayılar ve yıllar sıralanıyor, `correct_index` doğru seçeneği gösteriyor.
  - Karışık (sayı ve metin) ya da birimleri farklı seçenekler eskisiyle aynı biçimde karıştırılıyor.
  - Son sorularda 16. kural işaretlemiyor.
  - Model çağrısı yapılmadı.
- **Bilinen sınırlar:**
  - Binlik ayırıcıyla yazılmış sayılar ("1.500") ondalık okunuyor. (20 Ekim'de düzeltildi, bkz. 2583c79)
  - Yazıyla yazılmış sayılar ve tarih aralıkları ("1914-1918") sayısal sayılmıyor, bu yüzden eskisi gibi karıştırılıyor.

## Türkçe sayı okuma düzeltmesi ve yazım kuralları değerlendirmesi 1 (2026-10-20)

- **Türkçe sayı okuma (`2583c79`):**
  - `numeric_option_values` artık noktadan sonra tam üç rakamlık grupları binlik ayırıcı ("1.500" = 1500, "1.250.000" = 1250000), virgülü ondalık ("1,5" = 1,5) okuyor.
  - Noktadan sonra üç rakamdan farklı sayıda rakam varsa ("1.5", "3.14") eski davranış korunuyor. Belirsizlik `docs/soru-yazim-hatalari.md`'de yazılı.
  - `backend/runs/` altında `writing-rules-v1` içeren kayıt olmadığı için kural sürümü değişmedi; "değerlendirmeden önce düzeltildi" notu eklendi.
  - `pytest` sonucu: 286 test geçti (önceki 283 ve 3 yeni test).
- **Yazım kuralları değerlendirmesi 1** ([bulgu](bulgular/asama-9-yazim-kurallari-1.md)):
  - İkili ölçüt, değerlendirme çalışmadan önce commit'lendi.
  - Betik, `docs/bulgular` altındaki commit'li sorular üzerinde bir kez çalıştı; model çağrısı yok.
  - 36 benzersiz soru (5 video) tarandı, 12 işaret çıktı.
  - Kullanıcının etiketleri: 9 doğru, 3 yanlış. Kural başına: 16 (Lost sequence) 5/5 doğru, 19 (Negative worded) 4/4 doğru, 4 (Longest option correct) 0/3 doğru.
  - Sınırlar:
    - Yalnızca yanlış pozitifler ölçüldü; işaretlenmeyen 24 soru etiketlenmedi, kaçırılan hatalar ölçülmedi.
    - Etiketler sonuçlar görüldükten sonra verildi.
    - Örnek küçük.
    - 16. kural işaretleri eski karıştırmadan kaynaklanmış olabilir.
- **4. kural kararı:**
  - Eşik (1,3) bu sonuçlara bakarak değiştirilmedi. Değişiklik gerekirse `writing-rules-v2` olarak yeni sorularla değerlendirilecek.
  - Kullanıcının görüşü: "doğru seçeneğin belirgin uzun olmasının önüne geçilmeli." Bu, `questions-v1` değiştirilmeden ileride ele alınacak: soru istemi v2'de bir kural olarak ya da Aşama 10 (yeniden üretim) içinde.

## Belge güncellemesi · Hafta-1 geri bildirimi sonrası plan (2026-10-31)

- **Neden:** Danışmanın Hafta-1 geri bildiriminden sonra literatür değerlendirmesi yeniden yazıldı ve kapsam daraltıldı. Depodaki belgeler hâlâ eski kapsamı anlatıyordu.
- **Ne yapıldı:**
  - `docs/02-teknik-mimari.png` kullanıcının verdiği yeni görselle değiştirildi.
  - `CLAUDE.md`:
    - Whisper için large-v3 yazıldı.
    - Kural 6 ana deney (RAG / tam transkript) ve ikincil deney ayrımına göre güncellendi.
    - "Araştırma soruları ve deney tasarımı" bölümü eklendi.
    - "Şu anki durum" bölümünün sonuna plan notu eklendi.
  - `docs/yol-haritasi.md`: Sona "Plan güncellemesi (2026-10-31)" bölümü eklendi. Bölümde şunlar var: araştırma soruları ve başarı ölçütleri, veri seti, değerlendirme, mimari kararları, iş-zaman planı, aşamaların yeni plandaki yeri ile ana ve ikincil deney listeleri. Eski durum bölümleri değiştirilmedi.
  - `docs/mimari-kod-karsilastirmasi.md`: Karşılaştırmanın eski görsele göre olduğunu belirten not eklendi. Tablo değiştirilmedi.
  - Bu günlüğün başına "Kısa özet" tablosu eklendi.
- **Kod değişmedi:** Model çağrısı yapılmadı. `pytest` sonucu: 286 test geçti.

## Aşama 7a · Sabit boyutlu parçalar, gömme, ChromaDB dizini ve erişim (2026-10-31)

RAG koşulunun (AS1) altyapısı kuruldu. API, istemler, soru üretimi ve frontend değişmedi.

- **Ne yapıldı:**
  - **Sabit boyutlu parçalama** (`services/chunking.py`, `fixed_size_chunks`):
    - Temizlenmiş transkriptin segmentleri bölünmeden, yaklaşık 150 kelimelik parçalara toplanıyor.
    - Bir parça 150 kelimeye ulaşınca kapanıyor. Sonraki parça, önceki parçanın son segmentlerinden toplam en az 30 kelimelik kısımla başlıyor.
    - Ayarlar `CHUNK_WORDS = 150`, `CHUNK_OVERLAP_WORDS = 30`; sürüm adı `fixed-150-30`.
    - Her parçanın üst verisi: `video_id`, `chunk_index`, `start_seconds`, `end_seconds`, `text`, `chunking`.
    - Gerekçe: Sabit boyutlu bölütleme gerçek belgelerde anlamsal bölütlemeden genellikle kötü değil (Qu vd., 2025). 30 sn'lik bloklar (~70 kelime) tek başına soru için az bağlam veriyor.
    - Mevcut `group_into_blocks` ve `format_blocks` aynen kaldı; özet ve soru istemleri onları kullanmaya devam ediyor.
  - **Gömme katmanı** (`services/embeddings.py`):
    - `EmbeddingClient` arayüzü kuruldu.
    - Gerçek uygulama sentence-transformers ile BGE-M3 (`BAAI/bge-m3`) kullanıyor, vektörler normalize ediliyor.
    - Model import sırasında değil, ilk kullanımda bir kez yükleniyor. Model adı ayardan geliyor (`EMBEDDING_MODEL`).
  - **ChromaDB dizini ve erişim** (`services/retrieval.py`, `TranscriptIndex`):
    - Kalıcı dizin `backend/chroma`'da (ayar `CHROMA_DIR`, git dışında).
    - Tek koleksiyon, kosinüs benzerliği. Parça kimliği `video_id:sürüm:chunk_index`.
    - `index_transcript` bir videoyu parçalayıp gömüyor. Aynı video aynı parçalama sürümüyle zaten dizindeyse yeniden gömmüyor (gömmeler önbellekte).
    - `retrieve(video_id, query, k=5)` yalnızca o videonun parçalarında arıyor ve sonuçları en ilgiliden başlayarak döndürüyor: `chunk_index`, zamanlar, metin, benzerlik skoru.
    - Koleksiyon tek bir gömme modeline ait. Başka bir modelle açılırsa hata veriyor.
  - **Bağımlılıklar:** `requirements.txt`'e `chromadb>=1.5` ve `sentence-transformers>=3.0` eklendi.
- **Nasıl doğrulandı:**
  - `pytest` sonucu: 309 test geçti (önceki 286 ve 23 yeni test).
    - `tests/test_chunking.py`: 8 yeni test.
    - `tests/test_embeddings.py`: 5 test.
    - `tests/test_retrieval.py`: 10 test.
  - Denetlenenler:
    - parça boyutu ve örtüşme
    - zamanlar
    - segmentlerin bölünmemesi
    - boş girdi ve tek uzun segment
    - ikinci dizinlemede yeniden gömme olmaması
    - yalnızca istenen videonun parçalarının dönmesi
    - en ilgili parçanın ilk sırada olması
    - `k` değerinin uygulanması
  - Testlerde sahte, deterministik bir gömme sınıfı kullanıldı. Chroma her testte ayrı geçici klasörde açıldı.
  - Gerçek model yüklenmedi, indirme yapılmadı, model (OpenAI) çağrısı yapılmadı.
- **Bilinen sınırlar:**
  - Soru üretimine henüz bağlanmadı (Aşama 7b).
  - Parça boyutu (150/30) ölçülerek seçilmedi.
  - BGE-M3 testlerde değil, yalnızca gerçek çalıştırmada yüklenir. `sentence-transformers` bu ortamda henüz kurulmadı.
  - Gerçek videoyla erişim denemesi yapılmadı.

## Aşama 7a · Önbellek düzeltmesi ve ilk gerçek erişim denemesi (2026-10-31)

- **Önbellek düzeltmesi** (`services/retrieval.py`):
  - **Sorun:** `index_chunks` yalnızca parça kimliklerine bakıyordu. Transkriptin metni değişip parça sayısı aynı kalırsa eski gömmeler kullanılmaya devam ediyordu.
  - **Çözüm:** Her parçanın metninin sha256 özeti üst veriye (`text_sha256`) yazılıyor. Gömme artık yalnızca kimlikler ve bütün özetler aynıysa atlanıyor.
  - **Eski dizinler:** Bu değişiklikten önce oluşturulmuş bir dizinde özet olmadığı için her video bir kez yeniden gömülür (kod yorumunda yazılı).
  - **Testler:** 2 yeni test (parça sayısı aynı, metni değişmiş transkript yeniden gömülür; özetsiz eski dizin bir kez yeniden gömülür, sonra önbellek çalışır).
- **Kurulum:** `pip install -r requirements.txt` ile sentence-transformers 6.2.0 ve torch 2.15.0 kuruldu. BGE-M3 ilk kullanımda Hugging Face önbelleğine indi; ölçülen boyut 4,3 GB (iki ağırlık dosyası).
- **Erişim denemesi 1** ([bulgu](bulgular/asama-7a-erisim-denemesi-1.md)):
  - Kemosentez videosu (`109kCbVtU1U`), temiz transkript: 28 parça (`fixed-150-30`). İlk model yükleme 96,5 sn (indirme dahil), dizinleme 43,1 sn.
  - Sorgular ve beklenen zamanlar çalıştırmadan önce yazıldı ve kullanıcı onayladı. Betik bir kez çalıştırıldı.
  - Sonuç: a (~124 sn) ilk sıradaki parçada var. b (~435 sn) ilk sırada da ilk 3'te de yok; ilk iki sıradaki parçalarda "prokaryot" geçiyor ve bunlar Aşama 6 belgesindeki tekrarları (582,3 / 736,2 sn) kapsıyor. c'yi kullanıcı değerlendirecek.
  - Model (OpenAI) çağrısı yapılmadı.
- **Nasıl doğrulandı:** `pytest` sonucu: 311 test geçti (önceki 309 ve 2 yeni test).
- **Bilinen sınırlar:**
  - Deneme tek video, 3 sorgu, tek çalıştırma; isabet iddiası yok.
  - Beklenen zamanlar 30 sn'lik blok etiketlerinden geliyor, aralık kontrolü kaba bir ölçüt.
  - Erişim henüz soru üretimine bağlanmadı (Aşama 7b).

## Aşama 7b · RAG soru üretimine bağlandı: AS1'in iki koşulu (2026-10-31)

- **Ne yapıldı:**
  - **İstem `questions-v2`** (`app/prompts/questions_v2_system.txt`, `questions_v2_user.txt`):
    - v1'in kurallarına dayanıyor. Tek soru üretiliyor ve soru verilen konuyla ilgili oluyor.
    - "Transkript" yerine "bağlam" deniyor. Konu bağlamda geçmiyorsa model boş liste döndürüyor.
    - "Farklı bölümleri kapsasın" kuralı çıkarıldı.
    - İki koşulda istem metni birebir aynı; yalnızca `{topic}` ve `{context}` değişiyor.
    - v1 istem dosyalarına dokunulmadı.
  - **Konu tabanlı üretim** (`services/topic_questions.py`, `generate_topic_questions`):
    - Her konu için bir model çağrısı yapılıyor.
    - `full` koşulunda bağlam, transkriptin tamamı (~30 sn'lik bloklar, Aşama 6 gibi).
    - `rag` koşulunda video önce dizinleniyor (önbellek varsa yeniden gömülmüyor). Sonra her konu için `retrieve(video_id, konu, k)` ile bulunan parçalar, en ilgilisi başta olacak biçimde `[başlangıç saniyesi] metin` olarak veriliyor (N. F. Liu vd., 2024). Erişim sorgusu konunun başlığı.
    - Üretilen sorular v1 ile aynı doğrulamadan geçiyor: yapı denetimi, tekrar ayıklama, alıntının TAM temiz transkriptte aranması (RAG'de de) ve seçenek karıştırma. Doğrulama döngüsü `questions.py`'de ortak bir fonksiyona (`verify_candidates`) çıkarıldı; v1 de onu kullanıyor.
    - Model bir konu için soru döndürmezse o konu atlanıyor ve kayda yazılıyor.
  - **API** (`/api/questions`):
    - Yeni isteğe bağlı alanlar: `context_mode` (`full` / `rag`), `topics` (1–10), `k` (1–10, varsayılan 5).
    - `topics` verilmezse konular özet servisinden alınıyor (ilk `count` konu). Verilirse hepsi kullanılıyor, `count` yok sayılıyor (kullanıcı kararı).
    - `rag` ile `transcript_mode=raw` birlikte gelirse 422 (kullanıcı kararı). `topics` ya da `k`, `context_mode` olmadan gelirse 422.
    - Yanıta yalnızca `context_mode` verilince `context_mode` ve her soruda `topic` ekleniyor; `prompt_version` `questions-v2` oluyor.
    - `context_mode` verilmezse yanıt ve kayıttaki istek gövdesi bugünküyle aynı.
    - Gömme modeli yüklenemezse 503 dönüyor; kayıtta hata türü `embedding_unavailable`.
  - **Kayıt** (`record_version` 6):
    - `topic_generation` alanı: istem sürümü, koşul, k, konular ve kaynağı (istek/özet), parçalama sürümü, gömme modeli, konu başına bağlamın kelime sayısı, RAG'de erişilen parçalar (`chunk_index`, zamanlar, skor), soru üretilmeyen konular.
    - `metrics.stages` içinde `index_ms` ve `retrieval_ms` ayrı görünüyor. Konu başına model çağrıları `metrics.llm_calls`'a düşüyor.
- **Nasıl doğrulandı:**
  - `pytest` sonucu: 336 test geçti (önceki 311 ve 25 yeni test, `tests/test_topic_questions.py`).
  - Sahte LLM, sahte gömme ve geçici Chroma kullanıldı; model (OpenAI) çağrısı yapılmadı.
  - Denetlenenler:
    - `context_mode` yokken eski davranış
    - iki koşulda sistem isteminin birebir aynı olması
    - full'da tüm blokların, rag'de yalnızca erişilen parçaların (en ilgilisi başta) verilmesi
    - RAG'de alıntının tam transkriptte aranması ve `source_start_seconds`
    - konu başına tek çağrı ve boş konunun atlanması
    - konuların özetten alınması ya da istekten gelmesi
    - `k` değerinin uygulanması
    - 422 ve 503 hataları
    - kayıttaki yeni alanlar
  - Kayıt sürümünü denetleyen 5 mevcut test, sürüm 6'ya çıktığı için 5'ten 6'ya güncellendi.
- **Bilinen sınırlar:**
  - Gerçek videoyla iki koşul henüz çalıştırılmadı.
  - `k=5` ve konu başlığının erişim sorgusu olarak kullanılması ölçülerek seçilmedi.
  - Konular özet servisinden geliyor; sayıları ve başlıkları videoya göre, hatta çalıştırmadan çalıştırmaya değişiyor. Deneyde iki koşula aynı konular `topics` ile verilmeli.
  - Bloom yönlendirmesi yok (Aşama 8).

## Aşama 7b · Konu sonucu kaydı ve iki koşulun ilk işlerlik denemesi (2026-10-31)

- **Kayıt düzeltmesi** (`services/topic_questions.py`):
  - Her konunun sonucu ayrı yazılıyor: `ok`, `empty` (model boş liste döndürdü), `invalid` (soru döndü ama yapı denetiminden geçmedi), `duplicate` (tekrar olarak atıldı). Kayıtta `per_topic[].outcome` ve `outcome_counts` alanları var.
  - `no_question_topics` geriye dönük uyumlu bırakıldı (empty + invalid). `produced` alanı da duruyor.
  - Kayıt sürümü 6'da kaldı, çünkü sürüm 6 henüz hiçbir gerçek kayıtta kullanılmamıştı (kod yorumunda yazılı).
  - 2 yeni test eklendi.
- **İşlerlik denemesi** ([bulgu](bulgular/asama-7b-kosul-denemesi-1.md)):
  - Kemosentez videosu (`109kCbVtU1U`) ile yapıldı. Özet servisi bir kez çalıştı ve 5 konu döndürdü. İki koşul aynı 5 konuyla, `k=5` ile birer kez çalıştı. Plan ve konular çalıştırmadan önce kullanıcıya gösterildi.
  - Sonuçlar:
    - **full:** 4 soru (1 konu tekrar olarak atıldı), 4'ünün alıntısı transkriptte bulundu, 40693 token.
    - **rag:** 5 soru, 5'inin alıntısı bulundu, 13015 token.
    - Yazım kuralı işareti iki koşulda da 0.
  - Kalite değerlendirilmedi; bu bir AS1 değerlendirmesi değil.
- **Nasıl doğrulandı:** `pytest` sonucu: 338 test geçti (önceki 336 ve 2 yeni test). Deneme betiği API üzerinden FastAPI TestClient ile çalıştı. Toplam 11 OpenAI çağrısı yapıldı (özet 1, full 5, rag 5).
- **Bilinen sınırlar:**
  - Tek video, tek çalıştırma, 5 konu; kalite ölçülmedi; konular özet servisinden geldi.
  - RAG'deki ilk erişim süresi BGE-M3'ün ilk yüklenmesini de içeriyor.

## Konu çıkarma adımı: istem topics-v1 (2026-10-31)

- **Neden:** 7b koşul denemesinde ([bulgu](bulgular/asama-7b-kosul-denemesi-1.md)) özetten gelen konular birbirine yakındı ve sorular tekrar etti. Özet servisi 3–8 arası konu veriyor; deneyde her videoda 6 konu gerekiyor (Aşama 8'de her konuya bir Bloom düzeyi eşlenecek).
- **Ne yapıldı:**
  - **İstem `topics-v1`** (`app/prompts/topics_v1_system.txt`, `topics_v1_user.txt`):
    - Girdi, tam temiz transkript (~30 sn'lik bloklar) ve istenen konu sayısı.
    - İstemin kuralları: tam `count` konu; birbirinden açıkça farklı; videonun farklı bölümlerini kapsayan; transkriptte açıkça anlatılmış; her konu için en fazla 8 kelimelik başlık ve tek cümlelik açıklama.
  - **Servis** (`services/topics.py`, `extract_topics`):
    - Boş başlık ya da açıklamalı konu atılıyor.
    - Normalleştirilmiş başlığı aynı olan konulardan ilki tutuluyor.
    - Fazlası gelirse ilk `count` alınıyor.
    - Az gelirse hata verilmiyor; eksiklik kayda yazılıyor (`shortfall`).
    - Soru üretimine ve erişime verilen konu metni "Başlık: açıklama"; questions-v2 dosyaları değişmedi.
  - **API:**
    - Yeni `POST /api/topics` (`count` 1–10, varsayılan 6); çalıştırma kaydı yazılıyor (kind `topics`).
    - `/api/questions`'ta `context_mode` verilip `topics` verilmezse konular artık özet servisinden değil `extract_topics`'ten (istekteki `count` kadar) geliyor. Kayıtta `topics_source` `topics-v1` ya da `request`.
    - `context_mode` verilmezse hiçbir şey değişmedi.
    - Özet servisine, frontend'e ve questions-v1/v2 istem dosyalarına dokunulmadı.
  - **Kayıt sürümü 7:** `backend/runs`'ta sürüm 6 kayıtları (7b denemesi) bulunduğu için sürüm artırıldı. Yeni alanlar:
    - `/api/topics` kayıtlarında `topic_extraction`
    - soru kayıtlarında `topic_generation.topic_extraction`
    - `metrics.stages` içinde `llm_topics_ms`, `topics_parse_ms`
- **Nasıl doğrulandı:**
  - `pytest` sonucu: 362 test geçti (önceki 338 ve 24 yeni test: `tests/test_topics.py` 23, `tests/test_topic_questions.py` 1).
  - Sahte LLM kullanıldı; model (OpenAI) çağrısı yapılmadı.
  - Güncellenen mevcut testler:
    - Sürümü denetleyen 6 test 6'dan 7'ye güncellendi.
    - Konuların özetten geldiğini denetleyen test, artık konu çıkarma adımından geldiğini denetleyecek biçimde değiştirildi; bu, istenen davranış değişikliği.
- **Bilinen sınırlar:**
  - Gerçek videoda denenmedi.
  - Konuların farklılığı kodla değil, yalnızca istemle ve başlık eşitliğiyle sağlanıyor.
  - Başlığın en fazla 8 kelime olması kodda denetlenmiyor.
  - Anlamca benzer soru ayıklaması sonraki adım.
  - `/api/questions`'ta konu sayısı istekteki `count` alanından geliyor; bu alanın varsayılanı 5. Deneyde 6 konu için `count: 6` gönderilmeli ya da konular `/api/topics`'ten alınıp `topics` ile verilmeli.

## Aşama 9 · Anlamca benzer soruları işaretleme: similarity-v1 (2026-10-31)

- **Neden:** 7b koşul denemesinde metni birebir aynı olmayan ama aynı bilgiyi soran sorular kaldı. Örnek: full'da üç "kimyasal enerji", rag'de üç "prokaryot" sorusu. `drop_duplicates` yalnızca birebir aynı metni yakalıyor.
- **Ne yapıldı:**
  - **Elle etiketleme** ([bulgu](bulgular/asama-9-benzer-sorular-1.md)):
    - 7b denemesindeki soruların her koşul içindeki 16 çifti listelendi.
    - İkili ölçüt ("aynı bilgi" / "farklı") önceden yazıldı.
    - Kullanıcı etiketledi ve etiketleri ölçümden önce commit'ledi: 6 "aynı bilgi", 10 "farklı".
  - **Servis** (`services/similarity.py`):
    - `flag_similar` her sorunun "soru metni + doğru cevap" metnini gömüyor ve aynı istekteki çiftlerin kosinüs benzerliğini hesaplıyor; eşiği geçen çiftleri işaretliyor.
    - Soru atılmıyor.
    - Sürüm `similarity-v1`; eşik 0,80 (16 çiftlik ölçümle seçildi; pilot videolarda yeniden bakılacak).
  - **Bağlama:**
    - Yalnızca `context_mode` verilmiş `/api/questions` isteklerinde (questions-v2 yolu) çalışıyor; v1 yolu değişmedi.
    - Sonuç kayıtta `similarity_check` alanında: kural sürümü, eşik, işaretli çiftler ve skorları. Süresi `metrics.stages.similarity_check_ms`.
    - API yanıtı değişmedi.
    - Gömme modeli yüklenemezse istek bozulmuyor, kayda hata yazılıyor.
  - **Kayıt sürümü:** 7'de kaldı, çünkü `backend/runs`'ta sürüm 7 kaydı yoktu (gerekçe sürüm açıklamasında).
  - **Ölçüm:** Gerçek BGE-M3 ile, bir kez çalıştırıldı.
    - (a) soru + doğru cevap: "aynı bilgi" en düşük 0,9066; "farklı" en yüksek 0,6690; ayrışıyor.
    - (b) yalnızca soru: 0,9030 / 0,7710; ayrışıyor.
- **Nasıl doğrulandı:**
  - `pytest` sonucu: 372 test geçti (önceki 362 ve 10 yeni test, `tests/test_similarity.py`).
  - Sahte gömme kullanıldı. Model (OpenAI) çağrısı yapılmadı.
  - `tests/test_topic_questions.py` fixture'ına gömme sağlayıcısını sahte gömmeyle değiştiren tek satır eklendi; böylece v2 testleri gerçek BGE-M3 yüklemiyor.
- **Bilinen sınırlar:**
  - Tek video, 16 çift, tek etiketleyen.
  - Eşik aynı veride seçilirse iyimser olur; pilot videolarda yeniden bakılacak.
  - Eşik 0,80 (16 çiftlik ölçümle seçildi; pilot videolarda yeniden bakılacak).

## Aşama 8 · Bloom yönlendirmeli istem: questions-v3 (2026-10-31)

- **Neden:** AS2, Bloom yönlendirmeli istemin soruların hedef düzeye uyumunu ne ölçüde sağladığını soruyor. Literatür dayanağı:
  - Scaria vd. (2024): düşünce zinciri, düzey açıklaması ve örnek soru en iyi sonucu verdi; aşırı bilgi başarıyı düşürdü.
  - Tourigny vd. (2026): soruların çoğu hedeften düşük düzeyde çıktı.
  - Aşama 6 Bulgu 3: 4 sorunun hepsi hatırlama düzeyindeydi.
- **Ne yapıldı:**
  - **Protokol** (`docs/bloom-istem-protokolu.md`):
    - Altı düzeyin tanımı, eylem fiilleri ve çoktan seçmeli biçimi yazıldı (Anderson ve Krathwohl, 2001 çerçevesine dayanarak; kitap okunmadı, belgede not var).
    - Ortak bir örnek bağlam ve her düzey için bir örnek soru eklendi. Örnekler deney alanlarından değil (coğrafya: hava basıncı ve rüzgâr).
    - Konu–düzey eşleme kuralı yazıldı.
    - Kullanıcı commit'ledi.
  - **Tek kaynak** (`app/prompts/bloom_levels.json`): Tanımlar, örnek bağlam ve örnek sorular protokol belgesinden çıkarıldı. `tests/test_bloom.py` iki metnin birebir aynı olduğunu denetliyor.
  - **İstem `questions-v3`** (`app/prompts/questions_v3_system.txt`, `questions_v3_user.txt`):
    - questions-v2'nin bütün kuralları korundu.
    - Hedef düzeyde soru yazma kuralı eklendi; örnek soru başka konudandır, konusu ve bilgisi kullanılmaz.
    - Hatırlamadan üst düzeylerde yeni senaryo kurulabilir, ama gereken bilgi bağlamda olmalı.
    - Model önce `reasoning` alanında sorunun neden hedef düzeyde olduğunu yazıyor (düşünce zinciri).
    - Kullanıcı istemine yalnızca hedef düzeyin adı, tanımı ve örneği (örnek bağlamla birlikte) konuyor. İki koşulda yalnızca `{topic}`, `{context}`, `{bloom_level}`, `{bloom_definition}`, `{bloom_example}` değişiyor.
    - questions-v2 dosyaları geçmiş kaydı olarak duruyor.
  - **Eşleme** (`services/bloom.py`):
    - `bloom_levels` istekte verilirse kullanılıyor (`topics` ile aynı uzunlukta ve yalnızca `topics` ile birlikte).
    - Verilmezse 6 konuya 6 düzey, video_id'den türetilen sabit tohumla karıştırılarak eşleniyor; iki koşulda aynı eşleme çıkıyor.
    - Konu sayısı 6 değilse ve `bloom_levels` yoksa 422 (kullanıcı kararı). Konu çıkarma adımı 6'dan az konu döndürürse de 422; kayıtta hata türü `bloom_mapping`.
  - **API:**
    - `context_mode` verilmiş isteklerde istem artık `questions-v3`.
    - Yanıtta her soruda `bloom_level` var: hedef düzey; sorunun gerçekten bu düzeyde olduğu iddia edilmiyor (alan açıklamasında yazılı).
    - `reasoning` yanıtta yok.
  - **Kayıt:**
    - `topic_generation` içinde `bloom_mapping`, `bloom_mapping_source` (`request` / `seeded`), `questions_reasoning`; `per_topic[].bloom_level`.
    - Kayıt sürümü 7'de kaldı, çünkü `backend/runs`'ta sürüm 7 kaydı yoktu.
- **Nasıl doğrulandı:**
  - `pytest` sonucu: 390 test geçti (önceki 372 ve 18 yeni test, `tests/test_bloom.py`).
  - Sahte LLM ve sahte gömme kullanıldı; model (OpenAI) çağrısı yapılmadı.
  - Mevcut testlerdeki değişiklikler:
    - `tests/test_topic_questions.py` ve `tests/test_similarity.py`'de test istemcisi, `bloom_levels` göndermeyen `context_mode` isteklerine her konu için "Hatırlama" ekliyor. Bu testler düzeyden bağımsız 7b davranışını denetliyor ve 6'dan az konu gönderiyor.
    - Konu çıkarma testleri 6 konuyla çalışacak biçimde uyarlandı.
    - Sürüm beklentisi `questions-v2`'den `questions-v3`'e güncellendi.
- **Bilinen sınırlar:**
  - Gerçek videoda denenmedi.
  - Düzey uyumu ölçülmedi; ölçüm iki değerlendiriciyle yapılacak.
  - "Yaratma" düzeyinin çoktan seçmeli biçimde zor olduğu literatürde biliniyor (Scaria vd., 2024).
  - Örnek sorular Claude taslağıdır, kullanıcı gözden geçirdi.
  - Düzey tanımları Anderson ve Krathwohl (2001) kitabıyla karşılaştırılmadı.
  - Konu sayısı 6 olmayan videolarda düzeyler elle verilmeli.

## Aşama 8 · questions-v3 ile iki koşulun ilk işlerlik denemesi (2026-10-31)

- **Ne yapıldı** ([bulgu](bulgular/asama-8-v3-denemesi-1.md)):
  - Kemosentez videosu (`109kCbVtU1U`) ile konu çıkarma (`topics-v1`, 6 konu), tohumlu Bloom eşlemesi ve `questions-v3` ile full ve rag koşulları birer kez çalıştırıldı (`k=5`, benzerlik eşiği 0,80).
  - Plan ve konular çalıştırmadan önce kullanıcıya gösterildi. Kullanıcının konular hakkındaki gözlemi sonuçlardan önce dosyaya yazıldı.
  - Toplam 13 OpenAI çağrısı yapıldı.
- **Sonuçlar:**
  - **full:** 6 soru, 5'inin alıntısı bulundu, 1 benzerlik işareti, 2 yazım kuralı işareti, 53515 token.
  - **rag:** 6 soru, 6'sının alıntısı bulundu, 0 benzerlik işareti, 3 yazım kuralı işareti, 19899 token.
  - Önceden belirlenen tek karşılaştırma, benzerlik işaretli çift sayısı: 7b'de (sonradan ölçülen skorlarla) full 3, rag 3; bu denemede full 1, rag 0. Soru sayıları farklı.
- **Nasıl doğrulandı:** Betik API üzerinden FastAPI TestClient ile çalıştı. Kod değişmedi; `pytest` sonucu: 390 test geçti.
- **Bilinen sınırlar:**
  - Tek video, tek çalıştırma, koşul başına 6 soru.
  - Soru kalitesi ve Bloom düzey uyumu ölçülmedi.
  - Konular iç içe (kullanıcı gözlemi).

## Pilot üretim 1 (2026-11-04)

- **Ne yapıldı** ([bulgu](bulgular/pilot-1/pilot-1.md)):
  - 6 pilot video için iki koşul (`full` / `rag`, `questions-v3`, `k=5`) çalıştırıldı. Plan, örnek soru seçim sırası ve Bloom eşlemesi çalıştırmadan önce yazıldı; kullanıcı onayladı.
  - Tamamlanan 4 video: biyoloji, tarih, matematik, ingilizce. Toplam 308067 token, 0,051333 USD (liste fiyatıyla tahmin).
  - Edebiyatta konu çıkarma ve `full` bitti, `rag` çalışmadı. Python'da transkript alınamadı.
  - Altyazı hatası adayları yazıldı (15 aday ve bilinen örnekler); kullanıcı doğrulaması bekliyor.
- **Neden tamamlanmadı:** YouTube, 19. transkript isteğinden sonra bu IP'yi engelledi (hata türü `IpBlocked`). Plan gereği yeniden deneme yapılmadı. Toplam 59 OpenAI çağrısı yapıldı.
- **Nasıl doğrulandı:** Kod değişmedi; `pytest` sonucu: 390 test geçti.
- **Bilinen sınırlar:**
  - Edebiyat `rag` ve Python eksik.
  - Her video tek çalıştırma; kalite, kaynağa dayalılık ve Bloom uyumu ölçülmedi.
  - Betik hata anında edebiyatın `full` verisini video dosyasına yazmadı; kayıt `backend/runs` altında, sayılar ham çıktıda.

## Transkript önbelleği ve YouTube engeli için anlaşılır hata (2026-11-04)

- **Neden:** Pilot 1'de her video için transkript defalarca çekildi ve YouTube bu bilgisayarın IP'sini engelledi (`IpBlocked`). Hata, genel "Transkript YouTube'dan alınamadı" mesajına ve 404'e düşüyordu.
- **Ne yapıldı:**
  - **Önbellek** (`services/transcript_cache.py`):
    - Başarıyla çekilen transkript, video_id ve dil listesine göre `backend/transcripts/` altına JSON olarak yazılıyor: segmentler, dil, otomatik altyazı mı, çekilme zamanı.
    - Sonraki istekler önce önbelleğe bakıyor. Ayarlar `TRANSCRIPT_CACHE` (varsayılan açık) ve `TRANSCRIPT_CACHE_DIR`; klasör git dışında.
    - Önbellek ham transkripti tutuyor, temizleme her istekte yapılıyor.
    - Bozuk ya da okunamayan dosya yok sayılıyor, uyarı günlüğe düşüyor ve transkript yeniden çekiliyor. Yazma hatası isteği bozmuyor. Hatalı çekimler yazılmıyor.
    - Gerekçe kod yorumunda: tekrarlanabilirlik ve YouTube istek sınırı.
  - **Engel hatası:** Kütüphanenin `RequestBlocked` sınıfı (alt sınıfı `IpBlocked`; kütüphane HTTP 429'u da `IpBlocked` olarak fırlatıyor) artık `TranscriptBlocked` oluyor. Uç noktalar 503 ve "YouTube bu ağdan gelen istekleri geçici olarak engelledi; bir süre sonra ya da başka bir ağdan deneyin." mesajını döndürüyor. Kayıtta hata türü `youtube_blocked`.
  - **Kayıt:** `metrics.transcript_source` (`cache` / `youtube`). `backend/runs`'ta sürüm 7 kayıtları bulunduğu için kayıt sürümü 8 oldu.
- **Nasıl doğrulandı:**
  - `pytest` sonucu: 409 test geçti (önceki 390 ve 19 yeni test, `tests/test_transcript_cache.py`).
  - Sahte YouTube kullanıldı; YouTube'a ve OpenAI'a gerçek istek atılmadı.
  - Mevcut testlerdeki değişiklikler:
    - `tests/conftest.py` testlerde önbelleği kapatıyor; böylece testler birbirini etkilemiyor ve `backend/transcripts/` klasörüne dosya bırakmıyor.
    - Sürümü denetleyen testler 7'den 8'e güncellendi.
- **Bilinen sınırlar:**
  - Gerçek YouTube engeliyle denenmedi; davranış kütüphanenin hata sınıflarıyla sınandı.
  - Önbelleğin süresi yok: altyazı YouTube'da değişirse yerel dosya silinene kadar eski metin kullanılır.
  - Frontend her 503'ü "Sunucuda OpenAI API anahtarı tanımlı değil" diye gösteriyor; YouTube engelinde arayüzde bu yanlış başlık çıkar (`frontend/lib/api.ts`, bu işte frontend'e dokunulmadı).
  - Pilot 1 betiği transkripti bu önbellek üzerinden değil, bir kez doğrudan da çekiyor.

## questions-v4 ve Pilot 2 hazırlığı (2026-11-04)

- **Neden:** Pilot 1'de dört sorun görüldü: Yaratma düzeyinde boş liste (tarih, matematik), örnek sorunun "iki öğrenci, Ali/Ayşe" kalıbının kopyalanması, cevabın soru kökünde geçmesi, verilen değerlerle cevaplanamayabilen soru. Ana deney tek istem sürümüyle yapılacağı için istem şimdi düzeltilip dondurulacak.
- **Ne yapıldı:**
  - **İstem:** `questions_v4_system.txt` v3'ten türetildi: kural 4 değişti, kural 13 ve 14'e ekleme yapıldı, kural 16 ve 17 eklendi, boş liste örneği `skip_reason` içeriyor. Kural numaraları 1-15 korundu. `questions_v4_user.txt` v3 ile aynı.
  - **Seçim:** `/api/questions` isteğinde `prompt_version` (`questions-v3` / `questions-v4`, varsayılan v3). Yalnızca `context_mode` ile; aksi hâlde 422.
  - **skip_reason:** v4'te model boş liste döndürürse gerekçe `topic_generation.per_topic[].skip_reason` alanına yazılıyor. v3'te ve soru dönen konularda null. API yanıtında yok.
  - **Kayıt:** İstem sürümü yanıtta ve `topic_generation` içinde sabit v3 yazılıyordu; artık istekteki sürüm yazılıyor. Kayıt sürümü 9.
  - **Pilot 2:** Plan ve betik yazıldı (`docs/bulgular/pilot-2/`), çalıştırılmadı.
- **Nasıl doğrulandı:**
  - `pytest` sonucu: 434 test geçti (önceki 409 ve 25 yeni test, `tests/test_questions_v4.py`). Sürümü denetleyen testler 8'den 9'a güncellendi.
  - Sahte LLM kullanıldı; testlerde OpenAI'a ve YouTube'a gerçek istek atılmadı.
  - Pilot 2 betiği geçici klasörde sahte LLM, gömme ve transkriptle uçtan uca denendi (bir video engelli senaryosuyla). İşaret fonksiyonları pilot 1'in gerçek sorularında denendi: tarih rag-2 ve matematik rag-2 "olası cevap kökte", üç soru "örnek sızıntısı" olarak işaretlendi. Bu deneme isabet ölçümü değildir.
- **YouTube engeli:** 4 Kasım 2026'da tek transkript isteğiyle (Python videosu, `CEr_UiR4Gvk`) denendi, engel sürüyor. Plana göre yeniden denenmedi; pilot 1 eki yapılmadı, edebiyat ve Python pilot 2'ye girmedi.
- **Bilinen sınırlar:**
  - v4 gerçek modelle hiç denenmedi; dört soruna etkisi bilinmiyor.
  - `backend/transcripts/` boş; dört pilot videonun transkripti önbellekte değil. Engel sürerken Pilot 2 çalıştırılamaz.
  - Boş liste örneğinin giriş cümlesindeki "açıkça geçmiyorsa" da "hiç geçmiyorsa" yapıldı; görevdeki listede yazmıyordu, kural 4 ile çelişmesin diye değiştirildi.
  - Frontend'deki `QuestionsRequest` türünde `prompt_version` yok; arayüz v3 ile çalışır.

## Pilot 1 eki ve Pilot 2 çalıştırması (2026-11-04)

- **Ne yapıldı:**
  - Bilgisayar telefonun internetine bağlandı; altı videonun transkripti de alındı, engel çıkmadı. Dört videonun transkripti Pilot 2 başında YouTube'dan alınıp önbelleğe yazıldı.
  - **Pilot 1 eki:** Edebiyat ve Python tamamlandı (`questions-v3`, 26 çağrı, 0,018854 USD). `pilot-1.md` sonuna "Ek çalıştırma" bölümü eklendi; var olan metin değişmedi. Yarım dosyalar `-yarim` adıyla duruyor, özet `pilot-1-ek-ozet.json` dosyasında. `pilot-1.py` transkripti artık önbellek üzerinden alıyor.
  - **Pilot 2:** Altı video, planlanan 144 çağrının 137'si yapıldı, 0,135504 USD. Sonuçlar `docs/bulgular/pilot-2/pilot-2.md` dosyasında.
- **Matematik v4 eksik:** `v4-full` çalıştırmasının 5. konusunda model 16384 çıktı token üretti (167,2 sn) ve yanıt geçerli JSON olmadı; istek 502 verdi. Plan gereği yeniden denenmedi; `v4-rag` de çalıştırılmadı. Bu çalıştırmanın ham model yanıtı kayıtta yok.
- **Rapor düzeltmesi:** Çalıştırmadan sonra `pilot-2.py` değişti: toplam satırları yalnızca dört çalıştırması da tamam olan videolardan hesaplanıyor, hatalı çalıştırmanın harcaması rapora giriyor. Matematik JSON'una kayıttan `error.failed_run` eklendi; rapor yeniden üretildi, yeni model çağrısı yapılmadı.
- **Nasıl doğrulandı:** `pytest` sonucu: 434 test geçti. Gizli bilgi taraması: pilot 2 JSON dosyaları ve rapor, pilot 1 eki dosyaları ve ham çıktı tarandı; eşleşme yok.
- **Bilinen sınırlar:**
  - Her çalıştırma bir kez yapıldı; kalite ve Bloom uyumu ölçülmedi.
  - "Olası cevap kökte" ve "örnek sızıntısı" kaba işaretlerdir.
  - Kodda model çıktısı için ayrı bir token sınırı yok; yanıt modelin kendi sınırına kadar uzayabiliyor.
  - İstem sürümü henüz dondurulmadı; varsayılan v3.

## Soru üretiminde çıktı token sınırı ve matematik v4 (2026-11-04)

- **Neden:** Pilot 2'de matematik `v4-full`, bir konuda 16384 çıktı token üretip isteğin tamamını düşürmüştü.
- **Ne yapıldı:**
  - **Token sınırı:** `config.py` içinde `question_max_tokens` (varsayılan 1000, ortam değişkeni `QUESTION_MAX_TOKENS`). Yalnızca konu tabanlı soru üretiminde (v3 ve v4) gönderiliyor; konu çıkarma, özet, destek kontrolü ve `questions-v1` çağrılarında sınır yok.
  - **Kesilme:** `finish_reason = "length"` olursa `LLMTruncated` fırlatılıyor; konu `invalid` sayılıyor, kayda `per_topic[].truncated: true` yazılıyor, diğer konular sürüyor. Kesilen çağrının token sayıları kayda giriyor. Kayıt sürümü 10; `topic_generation.max_tokens` da yazılıyor.
  - **`LLMClient.complete`:** `max_tokens` parametresi aldı; testlerdeki sahte istemcilerin imzası güncellendi.
  - **Pilot 2:** `pilot-2.py --eksik <alan>` eklendi. `pilot-2-matematik.json` içinde `error` temizlendi, hatalı ilk çalıştırma `failed_runs` alanına taşındı. Matematik `v4-full` ve `v4-rag` birer kez çalıştırıldı (12 çağrı, 0,012618 USD); rapor altı videoyla yeniden üretildi. Plan güncellemesi çalıştırmadan önce `pilot-2.md`'ye yazıldı.
- **Nasıl doğrulandı:**
  - `pytest` sonucu: 441 test geçti (önceki 434 ve 7 yeni test). Sahte LLM kullanıldı.
  - Matematik JSON'unda v3 sonuçlarının ve hatalı çalıştırma harcamasının değişmediği önceki kopyayla karşılaştırıldı.
  - Gerçek çalıştırmada hiçbir yanıt sınıra takılmadı (en uzun 299 çıktı token); kesilme davranışı yalnızca sahte yanıtla sınandı.
- **Bilinen sınırlar:**
  - Matematiğin v4 çalıştırmaları sınırla, Pilot 2'nin diğer çalıştırmaları sınırsız yapıldı. Sınırsız çalıştırmalarda tamamlanan en uzun yanıt 339 çıktı token idi.
  - 16384 token üreten çağrının nedeni bilinmiyor; ham yanıt kayıtta yok, kesilen yanıtlarda da yazılmıyor.
  - Pilot 2'nin toplam harcaması 149 çağrı, 0,148122 USD (hatalı çalıştırma dahil).

## Değerlendirme paketi (2026-11-05)

- **Neden:** Güz 13-14'teki pilot etiketlemeden önce kör puanlama dosyalarının ve uyum, AS1, AS2 analizlerinin kodda hazır olması gerekiyor.
- **Ne yapıldı:** `backend/evaluation/` eklendi; soru üretim koduna ve istemlere dokunulmadı.
  - `export.py`: Çalıştırma kaydı ya da pilot JSON'undan değerlendirici xlsx dosyaları ve anahtar. Koşul, istem sürümü, hedef düzey, reasoning, alıntı ve otomatik işaretler değerlendirici dosyasına girmiyor.
  - `labels.py`: Doldurulmuş dosyaları okur; eksik ve geçersiz hücreleri kimlik ve sütunla raporlar.
  - `agreement.py`: Kappa değerleri ve aralıkları, anlaşmazlık listesi, ortak etiket şablonu.
  - `analysis.py`: AS1 (kesin McNemar, oran farkı, Wilcoxon, r), AS2 (Wilson, keşfedici düzey sonuçları, karışıklık matrisi), betimsel tablolar. Rapor md ve JSON.
  - `stats.py`: İstatistikler ve yöntem notları. `README.md`: Kullanım adımları.
  - `requirements.txt`: `openpyxl==3.1.5`, `scipy==1.18.1`, `statsmodels==0.15.0`.
- **Deneme:** Pilot 2'nin v3 sonuçlarından `docs/bulgular/degerlendirme-denemesi-1/` altına dosyalar üretildi (tohum 20261105). 69 soru, 3 üretilemeyen konu. Anahtar `anahtar/` alt klasöründe. Etiket uydurulmadı; analiz yalnızca testlerdeki sentetik veriyle çalıştı.
- **Nasıl doğrulandı:**
  - `pytest` sonucu: 526 test geçti (önceki 441 ve 85 yeni test: `tests/test_evaluation_stats.py`, `tests/test_evaluation_flow.py`).
  - Kappa, Wilson, McNemar ve Wilcoxon elle hesaplanmış örneklerle ve statsmodels ya da scipy ile karşılaştırıldı. Ağırlıklı kappanın değeri statsmodels ile, standart hatası formülün açık yazımıyla karşılaştırıldı; statsmodels ağırlıklı kappada varyans vermiyor.
  - Deneme dosyasında A ve B'nin aynı olduğu, gizlenen alanların dosyanın ham XML'inde de geçmediği denetlendi.
- **Bilinen sınırlar:**
  - Dosyalar Excel'de açılarak denenmedi; openpyxl ile yazılıp okundu. Bu bilgisayarda LibreOffice da yok.
  - Newcombe oran farkı aralığı yayımlanmış bir sayısal örnekle değil, formülün açık yazımıyla sınandı.
  - Kappa aralığı büyük örneklem yaklaşımıdır; az soruda güvenilir olmayabilir.
  - Hafta-2 belgesi depoda yok; uyum, görevdeki metne göre kuruldu.
  - AS2'de üretilemeyen konunun paydaya girip girmeyeceği karara bağlanmadı; rapor iki sonucu da veriyor.
  - Deneme dosyaları altı videonun tam temiz transkriptini içeriyor; pilot 1 planında tam transkriptler depoya girmiyordu.

## AS2 birincil sonucu ve değerlendirme dosyalarının depo dışına alınması (2026-11-05)

- **Ne yapıldı:**
  - **AS2:** Birincil sonuç "bütün konular" oldu: üretilemeyen konu hedef düzeye uyumsuz sayılıyor. "Yalnızca üretilen sorular" ikincil olarak raporda kalıyor; raporda ve JSON'da (`as2.primary`) hangisinin birincil olduğu yazıyor.
  - **Depo:** `.gitignore`'a `degerlendirici-*.xlsx`, `anahtar.*`, `ortak-etiket*.xlsx`, `ortak.xlsx`, `anlasmazliklar.xlsx` eklendi. Not `CLAUDE.md` kural 5'e ve `backend/evaluation/README.md` dosyasına yazıldı. Deneme klasöründe depoya girecek tek dosya `README.md`.
- **Hafta-2 belgesiyle karşılaştırma:** Belgede soru üretilemezse "kabul edilemez soru olarak sayılacak ve ayrıca raporlanacak" deniyor. AS1 kuralı bununla çelişmiyor. İki yerde belgeden geniş: parantezdeki "model boş yanıt döndürürse" yalnızca `empty` sonucunu anlatıyor, kod `invalid` ve `duplicate` sonuçlarını da sayıyor; kaynağa dayalı değil sayma belgede yazmıyor. İkisi görev metnindeki kuraldır.
- **Nasıl doğrulandı:** `pytest` sonucu: 527 test geçti. `git status` ve `git check-ignore` ile xlsx ve anahtar dosyalarının izlenmediği denetlendi.

## Pilot 2 kararı (2026-11-04, kullanıcı)

- Ana deney istemi `questions-v3` olarak donduruldu (git etiketi `istem-v3-ana-deney`, c0c68cd); `questions-v4` dondurulmadı, kod değişmedi. Gerekçeler ve JSON'dan yeniden sayılan sayılar `docs/bulgular/pilot-2/pilot-2.md` "Karar" bölümünde; testler: 527 geçti.

## Hafta-3 geri bildirimi: seçim kuralı, istem dondurma, seçim betiği, değerlendirme değişkenleri (2026-11-10)

- **Ne yapıldı:**
  - **Seçim kuralı:** `docs/video-secim-kurali.md`, kullanıcının verdiği metinle. Kural commit'lenmeden önce kullanıcı kararıyla üç ekleme yapıldı ve metin Markdown biçimine getirildi (kelimeler değişmedi):
    - Alan kodları (biyoloji, tarih, matematik, ingilizce, edebiyat, python); tohum `random.Random("20261110-<alan kodu>")`.
    - Süre ölçütü YouTube'da görünen süre (`adaylar.csv`'deki `sure_dk_sn`).
    - Aynı kanal sınırı bütün listede; kanal 1. bölümdeki alan sırasına göre ilk alana aday olur. Arama da bu alan sırasıyla yapılır.
  - **Dondurma:** `backend/tests/test_ana_deney_dondurma.py`.
    - `questions_v3_*`, `bloom_levels.json` ve `topics_v1_*` için sha256 özetleri; satır sonları LF'ye çevrilerek hesaplanıyor.
    - Varsayılan ayarlar: `prompt_version`, model, sıcaklık, `k`, `CHUNKING_VERSION`, gömme modeli, `question_max_tokens`, `SIMILARITY_THRESHOLD`.
    - `CLAUDE.md`'ye kural 9 eklendi.
  - **Seçim betiği:** `docs/bulgular/video-secimi/secim.py` (kural, 5. bölüm) hazırlandı, çalıştırılmadı. `adaylar.csv` yalnızca başlık satırı. Betik yalnızca alan kodlarını kabul ediyor; süre dışı adayı csv'deki süreyle ve YouTube'a gitmeden eliyor (transkriptten ölçülen süre yalnızca bilgi); aynı kanaldan sonraki adayı, kanalın ilk aday olduğu alanı ve sırayı yazarak reddediyor.
  - **Değerlendirme paketi:**
    - Değerlendirici dosyasına "Tanıma hatası kaynaklı mı" sütunu ve açıklama satırı eklendi; sorular artık 3. satırdan başlıyor.
    - Bu işaret için kappa hesaplanıyor.
    - Dışa aktarma video bilgi dosyası istiyor (`--video-bilgisi`); bilgiler anahtara yazılıyor.
    - Analize eklenenler: koşula göre tanıma hatası sayısı, tanıma hatası kaynaklı sorular hariç ve iki dilli videolar hariç AS1/AS2, altyazı türüne göre betimsel oranlar. Birincil sonuç değişmedi.
  - **Deneme:** `docs/bulgular/degerlendirme-denemesi-1/video-bilgisi.json` pilot videolar için elle oluşturuldu (alan değerleri alan kodlarıyla); xlsx yeni sütunla yeniden üretildi (69 soru, depo dışında).
- **Nasıl doğrulandı:**
  - `pytest` sonucu: 595 test geçti (önceki 527 ve 68 yeni test: dondurma 10, seçim betiği 44, değerlendirme 14). Bir test, betikteki alan kodlarının ve tohum ifadesinin kural metnindekiyle aynı olduğunu denetliyor. Seçim betiği sahte transkript servisiyle sınandı; YouTube'a ve OpenAI'a istek atılmadı.
  - Git: c0c68cd'den bu yana `questions_v3_*`, `bloom_levels.json` ve `topics_v1_*` dosyalarında commit ya da çalışma ağacı değişikliği yok. Normalleştirilmiş özetler c0c68cd'deki git kayıtlarıyla aynı.
- **Bilinen sınırlar:**
  - Seçim betiği gerçek YouTube ile çalıştırılmadı.
  - Deneme klasöründeki anahtar dosyası (depo dışında) alan kodları değiştirilmeden önce üretildi; içinde eski alan adları (İngilizce, Python programlama) duruyor. Yeniden üretilmedi.

## Seçim kuralına netleştirme: arama filtresi ve ilk 50 sonucun sayımı (2026-11-14)

- **Ne yapıldı:** `docs/video-secim-kurali.md` dosyasının sonuna "Değişiklikler" bölümü eklendi (aday kaydı başlamadan önce). Arama sonrası YouTube'un "Filtreler → Tür: Video" seçeneği kullanılır, sıralama varsayılan kalır; "ilk 50 sonuç" yalnızca tekil videoları sayar, reklamlar ve Shorts sayılmaz. Önceki metin değişmedi.
- **Nasıl doğrulandı:** `git diff` yalnızca eklenen satırları gösteriyor; `pytest` 595 test geçti.
- **Bilinen sınırlar:** Seçim betiği bu değişiklikten etkilenmez (arama elle yapılıyor); betik hâlâ çalıştırılmadı.

## Seçim kuralına ikinci netleştirme: ekran görüntüsüyle sabitlenen arama sırası (2026-11-14)

- **Ne yapıldı:** `docs/video-secim-kurali.md` "Değişiklikler" bölümüne ikinci madde eklendi: her alan için yeni gizli pencere ve "Tür: Video" filtresi; videolara tıklamadan ilk 50 tekil sonucun ekran görüntüsü ve arama saati; değerlendirme bu görüntülerdeki sıraya göre; görüntüler `docs/bulgular/video-secimi/ekran-goruntuleri/<alan kodu>/` altında, `adaylar.csv` ile birlikte depoya. Önceki metin değişmedi.
- **Nasıl doğrulandı:** `git diff` yalnızca eklenen satırı gösteriyor; `pytest` çalıştırıldı.
- **Bilinen sınırlar:** Seçim betiği ekran görüntülerini okumaz ve denetlemez; betik değişmedi, hâlâ çalıştırılmadı.

## Aday kaydı netleştirmeleri ve adaylar.csv denetimi (2026-11-17)

- **Ne yapıldı:**
  - `docs/video-secim-kurali.md` "Değişiklikler" bölümüne 2026-11-17 maddesi eklendi (ölçüt 4'ün yorumu, arama yöntemi, altyazı listesiyle ölçüt 1/2/5 kontrolü, matematikte iki aday, "tonguç 9. SINIF", csv'ye yazılan sonuç aralığı). Önceki metin değişmedi.
  - `adaylar.csv` seçim betiğinin `read_candidates` ve `screen` işlevleriyle, YouTube'a ve OpenAI'a istek atmadan okundu; `secim.py` çalıştırılmadı.
  - `test_real_template_is_header_only` testi, csv artık boş şablon olmadığı için `test_real_candidates_file_readable` olarak değiştirildi (başlık doğru, adaylar hatasız okunuyor).
- **Nasıl doğrulandı:**
  - Sütunlar kuraldakiyle aynı; 391 satır (27 aday, 364 elendi); biçim hatası yok.
  - Alan başına aday: biyoloji 5, tarih 5, matematik 2, ingilizce 5, edebiyat 5, python 5.
  - Adaylarda aynı kanal ya da pilot kanal yok; `pytest` 595 test geçti.
- **Bilinen sınırlar:**
  - `sira` her aramanın kendi sırası; iki aramadan aday çıkan alanlarda (biyoloji, tarih, matematik, edebiyat) karıştırma öncesi diziliş iki aramanın sıra numaralarını birlikte kullanıyor. Şu an aynı alanda aynı sıra numaralı iki aday yok, sonuç belirli.
  - Biyoloji ana aramasının 46 elenen satırında bağlantı yok (ekran görüntüsünden yazıldı); betik elenen satırları denetlemediği için hata vermiyor.
  - `adaylar.csv` commit'lenmeden betik çalışmayı reddeder.

## secim.md tablo düzeltmesi ve edebiyat yedeği notu (2026-11-17)

- **Ne yapıldı:**
  - `secim.py`: tablo hücrelerindeki "|" karakteri `\|` olarak kaçırılıyor (başlıklarda "|" olan 14 satırda sütunlar kayıyordu).
  - `--md-yeniden` seçeneği: ağa çıkmadan `secim.json`'dan yalnızca `secim.md` yeniden yazılıyor.
  - Seçimden sonraki notlar `secim-notlar.md` dosyasında tutuluyor ve md üretilirken sona olduğu gibi ekleniyor. İlk not: edebiyatta 4. sıradaki yedek (Emek TAŞTAN) ölçüt 4'e göre aday olmamalıydı ve kullanılmayacak.
  - `secim.md` bu seçenekle yeniden üretildi. `secim.json` ve `adaylar.csv` değişmedi.
- **Nasıl doğrulandı:**
  - Yeni md'de kaçışlar geri alınıp Notlar bölümü çıkarılınca eski md ile birebir aynı.
  - 27 tablo satırının hepsi 11 hücreli ve hücreler `secim.json` ile aynı (sıra, rol, başlık, kanal, bağlantı, süreler, altyazı, iki dilli, kelime, parça).
  - `secim.json` ve `adaylar.csv` özetleri öncesi ve sonrasında aynı.
  - `pytest` 601 test geçti (6 yeni test; depodaki `secim.md`'nin `secim.json` ve notlardan yeniden üretilenle aynı olduğunu da denetliyor).
- **Bilinen sınırlar:** "Elenen" ve "Reddedilen" listeleri tablo olmadığı için kaçırılmıyor; bu seçimde ikisi de boş.

## Aşama 12f: arayüzde Konu + Bloom yolu (RAG / tam transkript) (2026-11-17)

- **Ne yapıldı:** Yalnızca frontend değişti; backend, istem dosyaları ve ana deney ayarlarına dokunulmadı.
  - `frontend/app/questions-section.tsx`: "Soruları üret" yanında üç seçenek ve seçilenin bir satırlık açıklaması:
    - Konu + Bloom, RAG (varsayılan; `context_mode: "rag"`, `count: 6`);
    - Konu + Bloom, tam transkript (`context_mode: "full"`, `count: 6`);
    - taban çizgisi (12d isteği, değişmedi).
  - `prompt_version` gönderilmiyor; backend varsayılanı `questions-v3` kullanılıyor. Destek kontrolü üç seçenekte de çalışıyor.
  - Sonuç özeti: koşul ve istem sürümü ("RAG · questions-v3"), "6 konudan N'i için soru üretildi"; soru üretilmeyen konu varsa not.
  - Bekleme metni: uzun sürebileceği ve ilk istekte BGE-M3'ün yüklendiği söyleniyor. Zaman aşımı yalnızca bu istekte 300 sn, diğer istekler 180 sn.
  - `frontend/app/question-card.tsx`: yanıtta varsa "Bloom: <düzey>" etiketi ve konunun "Başlık" kısmı. Taban çizgisinde bu alanlar gelmediği için görünüm değişmedi.
  - `frontend/lib/api.ts`: `QuestionsRequest.context_mode`, `QuestionOut.topic` / `bloom_level`, `QuestionsResponse.context_mode`. Alan adları `backend/app/schemas.py` ile karşılaştırıldı; `count` ve `prompt_version` zaten vardı.
  - `frontend/app/globals.css`: seçim, etiket ve not stilleri.
- **Nasıl doğrulandı:** `npm run typecheck` geçti; backend `pytest` değişmeden 601 test geçti. Sayıya Türkçe ek veren ve konudan başlığı ayıran yardımcılar node ile elle denendi.
- **Bilinen sınırlar:**
  - Gerçek istekle ve tarayıcıda gözle denenmedi.
  - Frontend için otomatik test yok.
  - "N konudan" sayısı yanıttaki `requested_count`, soru üretilen konu sayısı `returned_count` (konu başına en çok bir soru varsayımıyla).

## Hafta-4 geri bildirimi: alan öğretmeni alt kümesi (2026-11-18)

- **Ne yapıldı:**
  - **Kural:** `docs/alt-kume-secim-kurali.md`, kullanıcının verdiği metinle; yalnızca başlık ve liste biçimi eklendi.
  - **Seçim betiği:** `backend/evaluation/subset.py`. Anahtardan 36 soruluk alt küme seçiyor: alan × Bloom düzeyi × koşul × video dengeli; tek üreteç `random.Random("20261118-alt-kume")`, kuraldaki sırayla.
    - Eksik soruda öbür videonun sorusu alınıyor; o da yoksa hücre boş kalıyor.
    - Çıktı `alt-kume.json`: kural sürümü, tohum, anahtarın SHA-256 değeri, koşul tablosu, video ataması, 36 hücre.
    - Ekrana kimlik ve koşul yazmıyor; seçilen soru sayısını, değiştirilen ve boş hücreleri ve dosyanın SHA-256 değerini yazıyor.
    - Depo içindeki bir çıktı klasörünü reddediyor. Dosya varsa ve aynıysa dokunmuyor, farklıysa üzerine yazmıyor.
    - `--ogretmen-dosyasi --tohum --girdi` ile alt kümedeki soruları export.py'nin yazma koduyla, değerlendirici dosyasıyla aynı biçimde ve tohumla karıştırılmış sırayla yazıyor. Soru metinleri anahtarda olmadığı için girdi dosyaları yeniden okunuyor ve kimliklerin anahtarla aynı olduğu denetleniyor (kullanıcı kararı).
  - **Uyum analizi:** `backend/evaluation/validity.py`. Alan öğretmeni ile ortak etiketler arasında her ölçüt için ham uyum (Wilson), kappa, kategori dağılımı ve hesaba girmeyen soru sayısı; isteğe bağlı olarak tartışma öncesi A ve B ile kappa.
    - Rapor `alan-ogretmeni-uyumu.md`, kimlik ve koşul listelemiyor.
    - Ağırlıksız cevaplanabilirlik kappası `agreement.KAPPAS`'ta olmadığı için bu dosyada ekleniyor.
  - export.py, labels.py, agreement.py ve analysis.py değişmedi.
- **Nasıl doğrulandı:**
  - `backend/tests/test_alt_kume.py`: 20 yeni test.
    - 144 soruluk sahte anahtarla 36 soru, alan ve Bloom dengesi, koşul ve video dengesi.
    - Aynı anahtarla birebir aynı bayt dizisi.
    - Koşul tablosu ve video ataması: kuralın adımları testte ayrıca uygulanarak karşılaştırıldı.
    - Eksik soru (öbür video, boş: 35); depo içi klasör reddi; ekranda kimlik ve koşul olmaması.
    - Öğretmen dosyasının biçimi ve sırası; uyuşmayan girdinin reddi.
    - Elle kurulmuş örnekte ham uyum, kappa (stats.kappa ile ayrıca hesaplanıp karşılaştırıldı) ve kategori dağılımları.
  - `pytest`: 621 test geçti.
  - Sahte anahtarla komut satırından çalıştırıldı: 36 / 36 soru, değiştirilen ve boş hücre yok.
- **Bilinen sınırlar:**
  - Gerçek anahtarla çalıştırılmadı (144 soru henüz üretilmedi).
  - Alan öğretmeni henüz belirlenmedi.
  - Kappa güven aralığı büyük örneklem yaklaşımı; 36 soruda betimsel yorumlanmalı.

## Değerlendirme dosyalarının depo içine yazılmasının engellenmesi (2026-11-18)

- **Ne yapıldı:**
  - **Ortak denetim:** `inside_repo` ve `REPO_ROOT` `subset.py`'den `evaluation/common.py`'ye taşındı; davranış aynı (kökün kendisi depo içi sayılır, Windows'ta büyük-küçük harf gözetilmez). `common.check_outside_repo(path, what, reason)` eklendi; mesaj "<ne> depo içinde olamaz: <gerekçe>." biçiminde.
  - **export.py:** `--anahtar-cikti` ("anahtar dosyası koşul bilgisi taşır") ve `--cikti` ("değerlendirici dosyaları tam transkript içerir") depo içindeyse, girdi okunmadan ve hiçbir dosya ya da klasör oluşmadan hata veriyor. Denetim hem `export()` fonksiyonunda hem komut satırında. `main` artık `ExportError`'ı yakalayıp "Hata: ..." yazıyor ve 1 ile çıkıyor (önceden hata izi basılıyordu; çıkış kodu yine 1'di).
  - **subset.py:** `--ogretmen-dosyasi` depo içindeyse ("alan öğretmeni dosyası tam transkript içerir") `alt-kume.json` dahil hiçbir dosya yazılmadan hata veriyor. `alt-kume.json` için mesaj ve davranış değişmedi.
  - **.gitignore:** `alt-kume.json` ve `alan-ogretmeni*.xlsx` eklendi.
  - **Belgeler:**
    - `backend/evaluation/README.md`: örnek komutlarda depo dışı klasörler; alan öğretmeni dosyası için önerilen ad `alan-ogretmeni.xlsx`.
    - `docs/bulgular/degerlendirme-denemesi-1/README.md`: depo içine yazan eski komut geçmiş kayıt olarak kaldı, altına artık çalışmadığını söyleyen not eklendi (kullanıcı kararı). O klasördeki eski xlsx ve anahtar dosyalarına dokunulmadı (git dışında).
  - Mevcut testlerin hiçbiri depo içine yazmıyordu (hepsi tmp_path); düzeltme gerekmedi.
- **Nasıl doğrulandı:**
  - `backend/tests/test_alt_kume.py`: 7 yeni test.
    - export `--anahtar-cikti` ve `--cikti` depo içinde: çıkış kodu 1 ve hiçbir klasör oluşmuyor (depo dışındaki öbür çıktı klasörü de oluşmuyor).
    - subset `--ogretmen-dosyasi` depo içinde: çıkış kodu 1, `alt-kume.json` yazılmıyor.
    - Depo dışında export komut satırından çalışıyor.
    - `inside_repo`: kökün kendisi, alt klasör, var olmayan yol, aynı önekli kardeş klasör, `..` içeren ve göreli yollar; Windows'ta büyük-küçük harf.
    - Mesaj biçimi.
  - Önceki testler değiştirilmeden geçti; `pytest` 628 test geçti.
- **Bilinen sınırlar:**
  - Denetim yolun çözümlenmiş (`resolve()`) hâline bakar: depo içinde duran ama depo dışını gösteren bir bağlantıya (symlink) yazmaya izin verilir, çünkü dosya fiziksel olarak depo dışında olur.
  - agreement.py ve analysis.py'nin çıktılarına denetim eklenmedi (ayrı karar).

## Hafta-5 geri bildirimi: puanlayıcı değişikliği ve uzman uyumu için bootstrap güven aralığı (2026-11-25)

- **Ne yapıldı:**
  - **Seçim kuralı:** `docs/alt-kume-secim-kurali.md` "Değişiklikler" bölümünde "(Henüz yok.)" kaldırıldı; yerine kullanıcının verdiği iki madde aynen yazıldı. Birinci madde puanlayıcının ölçme ve değerlendirme uzmanı olduğunu söylüyor, ikinci madde bootstrap aralığının eklendiğini. Kural metninin geri kalanı ("alan öğretmeni" ifadeleri dahil) değişmedi.
  - **stats.py:** iki yeni fonksiyon eklendi; var olan fonksiyonlar değişmedi.
    - `bootstrap_kappa`: yüzdelik bootstrap aralığı. Çiftlerden yerine koyarak çekiliyor; sınırlar alfa/2 ve 1 - alfa/2 yüzdelikleri (numpy.quantile).
    - `sample_kappas`: bütün tekrarların kappasını `stats.kappa` ile aynı formülle birlikte hesaplıyor (hız için). Kappanın hesaplanamadığı örneklemler NaN.
  - **validity.py:**
    - Uzman ile ortak etiketler arasındaki her kappa satırına bootstrap aralığı eklendi (ağırlıksız ve doğrusal ağırlıklı). B = 2000; tek üreteç `random.Random(20261125)` satırları rapordaki sırayla dolaşıyor.
    - Atlanan örneklemler sayılıyor; B'nin %5'inden fazlaysa aralık yerine "hesaplanamadı (n atlanan örneklem)" yazılıyor.
    - `--bootstrap B` seçeneği; 0 verilirse bootstrap yapılmıyor ve tablo eski biçiminde.
    - Raporun başlığı ve metni "ölçme ve değerlendirme uzmanı" diyor; yöntem notuna bootstrap cümlesi eklendi. Rapor dosyasının adı, `--ogretmen` ve `--ogretmen-dosyasi` seçenekleri ve `.gitignore` kalıbı değişmedi.
    - Tartışma öncesi A ve B ile kappada yalnızca büyük örneklem aralığı veriliyor.
  - **Belgeler:**
    - `backend/evaluation/README.md`: bölüm başlığı "Uzman alt kümesi (ölçme ve değerlendirme)", başına ad notu, `--bootstrap` açıklaması.
    - `docs/yol-haritasi.md`: Hafta-5 maddesi ve iş-zaman tablosu.
  - agreement.py, analysis.py ve subset.py'nin seçimi değişmedi.
- **Nasıl doğrulandı:**
  - `backend/tests/test_alt_kume.py`: 9 yeni test.
    - Tam uyumda aralık [1; 1].
    - Aynı tohumla birebir aynı aralık, başka tohumla farklı.
    - Ağırlıksız ve ağırlıklı kappada nokta kestirimi aralığın içinde.
    - `sample_kappas`, `stats.kappa` ile aynı değeri veriyor; hesaplanamayan örneklemde NaN.
    - Atlanan örneklemler sayılıyor; eşik aşılınca aralık verilmiyor, altında veriliyor.
    - Raporda iki aralık sütunu ve not var.
    - `--bootstrap 0` ile eski tablo, negatif değerde hata.
  - Mevcut testler değiştirilmeden geçti; `pytest` 637 test geçti.
  - Sahte etiketlerle 36 soruluk örnekte komut satırından çalıştırıldı; süre yaklaşık 5 sn.
- **Bilinen sınırlar:**
  - Gerçek etiketle çalıştırılmadı.
  - Ölçme ve değerlendirme uzmanı henüz belirlenmedi.
  - Yüzdelik bootstrap aralığı, kappa sınırda (ör. 1) ya da kategoriler çok dengesizken dar ya da kararsız olabilir; atlanan örneklem sayısı bu yüzden raporda veriliyor.

## "Anahtar yanlış" (A) kuralı, yönerge sayfası ve deneme etiketlemesi dosyaları (2026-11-25)

- **Ne yapıldı:**
  - **Kural (yönerge, Bölüm 4; puanlamadan önce):** modelin işaretlediği cevap videoya göre yanlışsa "Hatalı maddeler"e A yazılır. Gerekçe: Moore vd.'nin 19 maddesi cevabın doğruluğuna bakmıyor.
    - `common.py`: `KEY_WRONG_MARK = "A"`. "Yazım maddeleri" sayfasında 19 maddenin altında A satırı var.
    - `labels.py`:
      - "A" / "a" kabul ediliyor, tekrar edemez.
      - `Label.flaws` yalnızca numaraları, yeni `Label.key_wrong` A'yı tutuyor.
      - Sayı denetimi A'yı 1 sayıyor.
      - A varken kaynağa dayalı = evet ya da cevaplanabilirlik > 1 ise çelişen hücre geçersiz (yönerge mesajıyla) ve o ölçütten çıkıyor.
      - `acceptable` (birincil): A varsa kabul edilemez. `acceptable_flaws_only` (ek): A katılmadan.
    - `agreement.py`: `KAPPAS` ve anlaşmazlık listesinin sonuna "Anahtar yanlış (A)"; önceki satırlar ve hesaplar aynı.
    - `analysis.py`: AS1 birincil sonucu `acceptable` ile. Ek satır "Kabul edilebilirlik, anahtar kuralı uygulanmadan (yalnızca 19 madde)" aynı istatistiklerle. Koşul bazında A işaretli soru sayısı ve yöntem notu eklendi. Üretilemeyen konu kuralı aynı.
    - `validity.py`: anahtar yanlış kappası `KAPPAS`'tan kendiliğinden geliyor; kategori dağılımına da eklendi.
  - **Yönerge sayfası:** `docs/degerlendirme-yonergesi-v1.md` (kullanıcının dosyası, içeriğine dokunulmadı) değerlendirici ve uzman dosyalarının "Yönerge" sayfasına satır satır yazılıyor.
    - Markdown işaretleri sadeleştiriliyor, tablo hücreleri " · " ile ayrılıyor.
    - En üstte dosya adı ve SHA-256'nın ilk 12 karakteri var.
    - `--yonerge` seçeneği var. Dosya yoksa export hiçbir dosya yazmadan duruyor.
    - Anahtara `guide` (ad, SHA-256) yazılıyor.
    - subset.py uzman dosyasında aynı yönergeyi yazıyor; anahtardaki yönergeden farklı bir yönerge verilirse hiçbir dosya yazmadan reddediyor.
    - `GUIDE_PLACEHOLDER` kaldırıldı.
  - **Deneme etiketlemesi dosyaları (1–16 Aralık):** pilot 2 `questions-v3` sonuçlarından, tohum 20261125 ile depo dışına üretildi: 69 soru, 3 üretilemeyen konu, yönerge SHA-256 ön eki 5dad86252b14. Transkriptlerin hepsi önbellekteydi. Kayıt `docs/bulgular/degerlendirme-denemesi-2/README.md`.
  - **Belgeler:** `backend/evaluation/README.md`, `docs/soru-yazim-hatalari.md` (A notu, Moore vd. maddesi olmadığı belirtilerek), `docs/yol-haritasi.md` (kural maddesi ve deneme etiketlemesi takvimi).
- **Nasıl doğrulandı:**
  - 24 yeni test:
    - A kabulü ve reddi; sayı denetimi; kaynağa dayalılık ve cevaplanabilirlik çelişkisi.
    - Dört durumda birincil ve ek kabul edilebilirlik.
    - Anahtar yanlış kappası ve önceki kappa satırlarının değişmediği.
    - A'lı ve A'sız örnekte birincil ve ek AS1.
    - Yönerge sayfası, SHA-256 ön eki ve anahtardaki değer; Markdown sadeleştirme; `--yonerge`.
    - Yönerge yokken dosya oluşmaması.
    - Uzman dosyasında aynı yönergenin yazılması ve farklı yönergenin reddi.
    - validity'de anahtar yanlış satırı.
  - Değişen eski test: `test_sheets_transcript_guide_and_flaws` (yer tutucu yerine yönerge başlığını denetliyor).
  - `pytest`: 661 test geçti.
  - Üretilen değerlendirici dosyası açılıp denetlendi:
    - Yönerge sayfası dolu ve SHA-256 ön eki eşleşiyor.
    - A satırı var.
    - 69 soru var; A ve B dosyalarının "Sorular" sayfası aynı.
- **Bilinen sınırlar:**
  - Kural gerçek etiketle denenmedi.
  - "Yazım hatası sayısı" açılır listesi 0–19; 19 madde ile A birlikte işaretlenirse (20) girilemez (pratikte beklenmiyor).
  - Markdown sadeleştirme yalnızca yönergedeki işaretleri (başlık, kalın/eğik, kod, tablo) kapsıyor.

## Deneme etiketlemesi raporu betiği (2026-11-30)

- **Ne yapıldı:** `backend/evaluation/trial_report.py` eklendi. Danışmanın Hafta-5 kontrol listesindeki puanlama süresi, ilk kappa ve en çok ayrışılan ölçüt bu betikle kaydedilecek; yönerge 2. sürümü için madde bazında ayrışmayı da veriyor.
  - Girdi iki değerlendiricinin tartışma öncesi dosyaları ve anahtar. Var olan fonksiyonlar yeniden kullanıldı: `labels.read_labels`, `agreement.compute_kappas` / `KAPPAS` / `disagreements`, validity.py'deki ağırlıksız cevaplanabilirlik eki, `stats.wilson`. agreement.py, labels.py, analysis.py, validity.py ve subset.py değişmedi.
  - Geçersiz hücreler raporun başında "Düzeltilmesi gereken hücreler" listesinde: değerlendirici, satır, sütun, hata. Satır numarası kimlik dosyada aranarak bulunuyor. Analiz geçerli hücrelerle yapılıyor.
  - Rapor bölümleri:
    - ölçüt bazında uyum (ham uyum, kappa, ağırlıklı kappa);
    - ham uyuma göre sıralama, en düşük ham uyumlu ve en düşük kappalı ölçüt;
    - Bloom 6×6 çapraz tablo ve en sık karışan üç çift;
    - 1-19 ve A için yalnız A / yalnız B / ikisi, ilk beş aday;
    - birincil ve ek kabul edilebilirlik;
    - puanlama süresi (`--sure-a`, `--sure-b`; gece yarısını geçen oturum dahil).
  - Çıktılar `deneme-raporu.md` (kimlik ve soru metni yok) ve `deneme-raporu-ek.xlsx`. `--cikti` depo içindeyse reddediliyor. Raporda koşul ve modelin istediği düzey yok.
  - Madde adları Türkçe: değerlendirme yönergesinin Bölüm 4 tablosundan okunuyor (`flaw_names`); A için "Anahtar yanlış". Değerlendirici Excel'indeki "Yazım maddeleri" sayfası ve export.py değişmedi.
- **Nasıl doğrulandı:**
  - `backend/tests/test_trial_report.py`: 17 test, elle kurulmuş 8 soruluk örnekle.
    - Ölçüt sıralaması; en düşük ham uyum (Bloom) ile en düşük kappanın (tanıma hatası) farklı olduğu durum; aynı olduğu durum.
    - Bloom çapraz tablosu ve karışan çiftler; madde sayıları (A ve küçük a dahil).
    - Birincil ve ek kabul edilebilirlik.
    - Süre: örnek biçim, gece yarısı, hatalı biçimler, toplam uyarısı.
    - Geçersiz hücre listesinin raporun başında olması ve analizin kalan hücrelerle sürmesi.
    - Depo içi klasörün reddi; rapor ve ekte koşul ve istenen düzey olmaması.
  - `pytest`: 680 test geçti (Türkçe madde adları için 2 test sonradan eklendi). 69 soruluk sahte etiketlerle bir kez çalıştırıldı.
- **Bilinen sınırlar:**
  - Gerçek etiketle çalıştırılmadı (değerlendirici dosyaları henüz gelmedi).
  - Madde adları yönergenin Bölüm 4 tablosuna bağlı; tablo biçimi değişirse betik anlaşılır bir hatayla durur.

## Ana deney üretim protokolü ve betiği (2026-11-30)

- **Ne yapıldı:**
  - **Protokol:** `docs/ana-deney-protokolu.md`, kullanıcının metniyle. Kullanıcının sonradan verdiği iki madde "Yeniden üretim kuralı"na eklendi: tek konunun geçersiz yanıtı yalnızca o konuyu invalid yapar; OpenAI istemcisinin iç denemeleri kayda girmez. Sonra üç madde daha: transkriptin yalnızca `tr` listesiyle önbellekten okunması (Adımlar 1), kurtarılamayan hatada üretimin durup `--eksik` ile sürdürülmesi (Yeniden üretim kuralı), gizli bilgi taramasında yalnızca API anahtarının durdurması (Kayıt ve körleme).
  - **Backend (kullanıcı kararı):**
    - `llm.py`: `LLMCallError` (OpenAI çağrısı yanıt alınamadan başarısız) ve `LLMContentError` (boş metin) eklendi; ikisi de `LLMError`.
    - `questions.parse_questions` JSON olmayan ya da listesiz yanıtta `LLMContentError` veriyor.
    - `topic_questions.py`: tek bir konunun içerik hatası istek düşürmek yerine o konunun `invalid` sonucu oluyor (`per_topic[].content_error`). OpenAI çağrı hataları isteği yine 502 ile düşürüyor.
    - Taban çizgisi ve diğer yollar aynı (hepsi `LLMError` yakalıyor). İstem dosyaları ve dondurulmuş ayarlar değişmedi. Kayıt sürümü 10'da kaldı: yeni alan isteğe bağlı ve mevcut testler sürümü 10 olarak sabitliyor.
  - **Dondurma sabiti:** `app/frozen.py` (istem özetleri ve ayarlar). `test_ana_deney_dondurma.py` ve betik aynı sabiti kullanıyor; değerler commit'li eski testtekilerle birebir aynı (karşılaştırıldı).
  - **Betik:** `backend/experiment/ana_deney.py`. Kuru çalıştırma varsayılan.
    - `--calistir` öncesi denetimler: istem özetleri, etkin ayarlar, `backend/app`'in temiz olması, depo dışı çıktı, SAVE_RUNS, önbellek, dil listesi `tr`, transkriptler.
    - Akış: konu çıkarma (en fazla 2 kez daha) → services/bloom.py eşlemesi (istekte açıkça) → full → rag.
    - Teknik hata listesi (502 + OpenAI bağlantı / zaman aşımı / 429 / 5xx) en fazla 2 kez daha deneniyor ve kayda yazılıyor.
    - Yanıt dönen koşul yeniden çalışmıyor; `--eksik` yalnızca yanıt dönmemiş koşulları tamamlıyor; var olan dosyanın üzerine yazılmıyor.
    - Gizli bilgi taraması: yalnızca gerçek API anahtarı deseni (`sk-...`) dosya yazımını engelliyor ve üretimi durduruyor; diğer desenler `gizli_bilgi_uyarilari` alanına (sonuç dosyası ve `uretim-ozeti.md`) JSON yolu ve desen adıyla yazılıyor, eşleşen metin yazılmıyor. Sonuç dosyaları export'un okuduğu "runs" biçiminde. 12 video bitince `uretim-ozeti.md` yazılıyor.
  - **Belgeler:** `backend/experiment/README.md`, yol haritası.
- **Nasıl doğrulandı:**
  - `backend/tests/test_ana_deney.py`: 34 test, sahte LLM, sahte gömme ve sahte transkriptlerle.
    - Kuru çalıştırma istek atmıyor, dosya yazmıyor.
    - Değişmiş istem özeti, model, sıcaklık ya da k ile istek atılmadan duruluyor.
    - Depo içi çıktı ve eksik transkript reddediliyor.
    - İki koşulda aynı konular ve düzeyler; full, rag'den önce.
    - Bloom eşlemesi services/bloom.py ile aynı.
    - Teknik hata listesi.
    - 503'ün iki kez yeniden denenmesi, üçüncü hatada durma.
    - Boş ya da geçersiz yanıtta yeniden deneme olmaması.
    - Teknik olmayan hatada durma ve `--eksik` ile yanıt dönmüş koşulun korunması.
    - Konu çıkarma denemeleri; var olan dosyanın korunması.
    - Gizli bilgi: API anahtarında dosya yazılmaması; diğer desenlerde üretimin sürmesi ve uyarıların alan/desen adıyla dosyaya ve özete yazılması.
    - 12 videoluk sahte üretimin export ile 144 soruluk değerlendirici dosyası ve anahtar vermesi; özetteki SHA-256 değerlerinin tutması.
  - `pytest`: 714 test geçti (dondurma testi dahil).
  - Gerçek önbellekle kuru çalıştırma: 12 videonun transkripti önbellekte; istek atılmadı, dosya yazılmadı.
- **Bilinen sınırlar:**
  - Gerçek çağrıyla çalıştırılmadı (gerçek üretim Bahar 3–4).
  - Teknik hata ayrımı API'nin hata metnine dayanıyor; OpenAI kütüphanesinin metinleri değişirse liste güncellenmeli.
  - Gizli bilgi uyarıları (ör. Python sorusunda `token =`) üretimi durdurmaz; sonuç dosyaları depoya kopyalanmadan önce CLAUDE.md kural 5'e göre ayrıca taranmalı.
  - Ana deney export'u `TRANSCRIPT_LANGUAGES=tr` ile yapılmalı.

## Hafta-6 geri bildirimi: üçüncü puanlayıcı, ad güncellemesi, deneme tarihleri, Gwet AC1 (2026-12-02)

- **Ne yapıldı:**
  - **Alt küme kuralı** (`docs/alt-kume-secim-kurali.md`): başlık ve metindeki "alan öğretmeni" ifadeleri "üçüncü puanlayıcı" oldu. Girdi, denge, seçim yöntemi, tohum, eksik soru, kayıt ve analiz aynı. "Değişiklikler"e iki madde eklendi (kullanıcının metniyle): puanlayıcı kararı (bölümden Arş. Gör. Dr. Gürkan Kolaylı; karşılaştırma uzman doğrulaması değil, bağımsız puanlayıcıyla tutarlılık olarak yorumlanacak) ve ad güncellemesi ile AC1.
  - **Deneme README'si** (`docs/bulgular/degerlendirme-denemesi-2/README.md`): etiketleme dönemi gerçeğe göre yazıldı (dosyalar 30 Kasım'da WhatsApp üzerinden ayrı ayrı iletildi, teslim en geç 10 Aralık, tartışma 13–16 Aralık). 69 sorunun nedeni eklendi: 72 konunun 3'ünde soru üretilemedi. Pilot-2 dosyalarından doğrulandı: matematik full ve rag ile tarih rag'de birer boş yanıt.
  - **Gwet AC1:**
    - `stats.py`: `gwet_ac1` (Gwet, 2008; q = ölçütün olası kategori sayısı), vektörel `sample_ac1s` ve `bootstrap_ac1` (yüzdelik, çiftler yerine koyarak). Var olan fonksiyonlar değişmedi.
    - `agreement.py`: `ac1_rows` ve `ac1_cells`. Uyum raporunun kappa tablosunun sonuna "AC1" ve "AC1 %95 GA (bootstrap)" sütunları eklendi (B = 2000, tohum 20261202); `uyum.json`'da satır başına `ac1`.
    - `validity.py`: üçüncü puanlayıcı uyum tablosunun sonuna aynı iki sütun. AC1 bootstrap'i ayrı üreteçle (20261202); kappa bootstrap'inin 20261125 üreteci değişmedi. `--bootstrap 0` iken yalnızca AC1 sütunu.
    - `trial_report.py`: ölçüt tablosunun sonuna aynı iki sütun. Sıralama tablosuna AC1 sütunu ve "En çok ayrışılan ölçüt" bölümüne istenen cümle eklendi.
    - AC1 ağırlıksız, ölçüt başına bir kez: ağırlıksız kappa satırında; ağırlıksız satırı olmayan ölçütte (uyum raporunda cevaplanabilirlik) ağırlıklı satırında. Öbür satırlarda "—".
  - **Ad:** `validity.py` raporu ve yardım metinlerinde "ölçme ve değerlendirme uzmanı / uzman" yerine "üçüncü puanlayıcı" (rapor başlığı "Üçüncü puanlayıcıyla uyum"). Dosya adları, seçenekler (`--ogretmen`, `--ogretmen-dosyasi`), `subset.py` ve `.gitignore` aynı.
  - **Belgeler:** `backend/evaluation/README.md` ("Üçüncü puanlayıcı alt kümesi" başlığı, ad notu, Gwet AC1 maddesi), yol haritası ("Hafta-6 geri bildirimi" maddesi; iş-zaman tablosunda "üçüncü puanlayıcı"), CLAUDE.md.
  - **Kullanıcı kararıyla ek düzeltmeler:** kuralın "Amaç" bölümündeki "(ya da eğitim bilimleri alanından bir araştırma görevlisi)" parantezi kaldırıldı ve bu, "ad güncellemesi ve AC1" maddesinde belirtildi. Yol haritasının iş-zaman tablosunda deneme etiketlemesi satırı gerçek takvime göre yazıldı (dosyalar 30 Kasım, puanlama ve teslim 1–2 Aralık); Güz 9–10 satırında üçüncü puanlayıcının belirlenmesi tamamlandı olarak işaretlendi.
- **Nasıl doğrulandı:**
  - AC1 testleri: elle adım adım hesaplanan örnek (8/13); gözlenmeyen kategorinin q'ya girmesi (14/19); tam uyumda 1; 19/20 "hayır" örneğinde kappa 0, AC1 yaklaşık 0,95; boş girdi ve q < 2'de None; aynı tohumla aynı bootstrap aralığı ve aralığın nokta kestirimini içermesi; vektörel hesabın tek tek hesapla aynı olması.
  - Rapor testleri: agreement, validity ve trial_report raporlarında AC1 sütunları var.
  - Değişmeyen değerler: kappa, SE, aralıklar, ağırlıklı kappa, ham uyum ve validity'nin kappa bootstrap aralıkları değişiklikten önce alınan değerlerle karşılaştırıldı; aynı.
  - Alt küme seçim testleri değiştirilmeden geçti. Yalnızca validity rapor başlığını denetleyen bir satır yeni başlığa göre güncellendi.
  - `pytest`: 725 test geçti.
- **Bilinen sınırlar:**
  - Gerçek etiketle çalıştırılmadı.
  - Ağırlıklı AC2 yok; sıralı ölçütlerde AC1 kısmi uyumu saymaz.

## Deneme etiketlemesi (30 Kasım – 3 Aralık 2026)

- **Ne yapıldı:**
  - **Puanlama:** dosyalar ve yönerge 30 Kasım'da açılış görüşmesiyle birlikte WhatsApp üzerinden iki değerlendiriciye ayrı ayrı iletildi. Değerlendiriciler 69 pilot soruyu 1–2 Aralık'ta puanlayıp dosyalarını teslim etti.
  - **S005 düzeltmesi:** bir değerlendiricinin S005 sorusunda "anahtar yanlış" (A) işaretiyle çelişen cevaplanabilirlik puanı (2), değerlendiricinin talimatıyla proje öğrencisi tarafından yönergeye uygun olarak 1'e düzeltildi; başka hiçbir hücre değiştirilmedi.
  - **Rapor:** uyum hesabı ve `evaluation/trial_report.py` raporu 3 Aralık'ta depo dışında üretildi. `deneme-raporu.md` kural 5'e göre tarandı; gizli bilgi, soru metni, soru kimliği, koşul ya da hedef Bloom düzeyi içermediği görüldükten sonra `docs/bulgular/degerlendirme-denemesi-2/` altına kopyalandı. Ek Excel dosyası depo dışında kaldı. README'ye takvim, S005 notu ve rapor bağlantısı eklendi.
- **Sonuçların özeti** (tartışma öncesi etiketler):
  - Soru başına puanlama süresi ortalama 1,81 dakika (A 1,52, B 2,10).
  - En çok ayrışılan ölçüt cevaplanabilirlik: ham uyum 0,594, kappa 0,437 (doğrusal ağırlıklı 0,635), AC1 0,507. En düşük ham uyumlu ve en düşük kappalı ölçüt aynı.
  - Bloom düzeyinde en sık karışan çift Hatırlama ↔ Anlama (10 soru). En çok ayrışılan yazım maddesi Madde 1 (Belirsiz ya da anlaşılmaz bilgi, 15 soru).
- **Nasıl doğrulandı:** raporun depodaki kopyası kaynak dosyayla bayt bayt aynı (`cmp`). Tarama gizli bilgi desenlerinde, soru kimliğinde (S + sayı), koşul adlarında ve "hedef" sözcüğünde eşleşme vermedi. `pytest` geçti.
- **Bilinen sınırlar:** 69 soru kappa için küçük bir örneklem; sorular pilot sorular, sonuçlar ana deneye girmez ve yalnızca yönergenin netleştirilmesi için kullanılır. Tartışma toplantısı (13–16 Aralık) ve yönerge 2. sürümü henüz yapılmadı.
- 2026-12-08: Tartışmanın toplantı yerine yazılı yapıldığı README ve yol haritasına işlendi; tarihler Hafta-7 belgesiyle aynı.

## 2026-12-09: Hafta-7 geri bildirimi, kayıt düzeltmeleri

- **Ne yapıldı:**
  1. Alt küme kuralına (`docs/alt-kume-secim-kurali.md`, "Değişiklikler") Hafta-6 ifadesinin düzeltme kaydı eklendi.
  2. Deneme README'sine (`docs/bulgular/degerlendirme-denemesi-2/README.md`) teslim edilen dosyaların kaynağı ve SHA-256 özetleri eklendi.
  3. Deneme README'sine 24 anlaşmazlığın seçim ölçütü eklendi.
  4. README'de S005 düzeltmesi tek yerde anlatılıyor (başka hücre değişmedi); dosya bilgileri ayrı başlık altında ("Dosya bilgileri").
  5. Yol haritasında "Kör uzman değerlendirmesi" "Kör insan değerlendirmesi" oldu.
- **Nasıl doğrulandı:** yalnızca belgeler değişti; `pytest` geçti (725 test).
- **Bilinen sınırlar:** puanlamanın yapıldığı metin dosyaları saklanmadığı için aktarmanın doğruluğu doğrulanamıyor; ham veri kuralları ve dosya biçimi denetimi henüz yapılmadı.

## 2026-12-12: Deneme raporuna cevaplanabilirlik çapraz tablosu
- **Ne yapıldı:** `backend/evaluation/trial_report.py` içine `answerable_crosstab` eklendi. Bloom tablosuyla aynı biçimde, cevaplanabilirlik (1–5) için 5×5 çapraz tablo üretiyor (satır A, sütun B; yalnızca iki tarafta da puanı geçerli sorular). Ayrışan soru sayısını ve en sık ayrışan üç puan çiftini de veriyor. Raporda "Bloom düzeyinde ayrışmanın yönü" bölümünün arkasına "Cevaplanabilirlikte ayrışmanın yönü" bölümü, ek Excel dosyasına "Cevaplanabilirlik çapraz tablo" sayfası eklendi (Excel sayfa adı en çok 31 karakter olabildiği için "tablosu" değil). Deneme raporu yeniden üretilip `docs/bulgular/degerlendirme-denemesi-2/deneme-raporu.md` güncellendi.
- **Neden:** Hafta-7 belgesindeki yorum paragrafı "Cevaplanabilirlik çapraz tablosu"nu kaynak gösteriyordu, ama deneme raporunda bu tablo yoktu.
- **Nasıl doğrulandı:**
  - `tests/test_trial_report.py` dosyasına 2 test eklendi: elle yazılmış etiketlerle köşegen, ayrışma sayısı, en sık çift ve geçersiz (None) puanın sayılmadığı; raporda yeni başlığın yeri.
  - Rapor ilk üretimdeki dosyalarla yeniden üretildi (B için S005 düzeltmesinden sonraki dosya, SHA-256 `7150827b…d3e8`), aynı süre bilgileriyle, depo dışındaki bir klasöre.
  - Yeni tablo, iki dosyadan önceden elle yapılan hesapla birebir aynı: ayrışan soru 28; en sık çift 4 ↔ 5, 12 soru (A 4 / B 5: 3; A 5 / B 4: 9).
  - Depodaki raporla karşılaştırmada 20 satır eklendi, hiçbir satır silinmedi ya da değişmedi: var olan sayılar (uyum, kappa, AC1, Bloom tablosu, maddeler, kabul edilebilirlik, süre) aynı.
  - Kopyalamadan önce gizli bilgi ve yerel dosya yolu için tarandı.
  - `pytest` geçti.
- **Bilinen sınırlar:** Puanlama süresi dizileri depoda yazılı değildi; değerlendiricilerin depo dışındaki süre notlarından alındı (toplamlar rapordakiyle aynı).

## 2026-12-12: Yönerge v2 notları
- **Ne yapıldı:** `docs/yonerge-v2-notlari.md` oluşturuldu: yönergenin 2. sürümünde ele alınacak belirsizlikler (proje öğrencisinin okumasından dört madde, deneme etiketlemesinden dört madde, bekleyen yazılı tartışma notları). `docs/yol-haritasi.md`'de "Yönergenin puanlayıcı gözüyle okunması" maddesi yapıldı olarak güncellendi ve bu dosyaya bağlandı.
- **Nasıl doğrulandı:** yalnızca belgeler değişti, kod değişmedi; `pytest` geçti.
- **Bilinen sınırlar:** yazılı tartışmanın (teslim 16 Aralık 2026) "Yönerge için not" sütunu ve gerekçeleri 16 Aralık'tan sonra eklenecek.

## 2026-12-12: Yazılı tartışmanın sonuçları
- **Ne yapıldı:** Deneme README'sine (`docs/bulgular/degerlendirme-denemesi-2/README.md`) "Yazılı tartışmanın sonuçları (2026-12-12)" bölümü eklendi: 24 anlaşmazlığın ortak kararları, tartışma listesinin araçla yazıya döküldüğü notu ve teslim alınan üç dosyanın SHA-256 özetleri (dosyalar depo dışında). README'nin tarih paragrafında tartışmanın 12 Aralık 2026'da teslim edildiği yazıldı. `docs/yonerge-v2-notlari.md`'de 4. not tartışmanın kararıyla güncellendi; "C. Bekleyen" bölümü "C. Yazılı tartışmadan gelen öneriler (2026-12-12)" oldu (9–15 arası yedi öneri).
- **Nasıl doğrulandı:** yalnızca belgeler değişti, kod değişmedi; `pytest` geçti.
- **Bilinen sınırlar:** ortak kararlar ve yönerge notları değerlendiricilerce bir yapay zekâ aracıyla yazıya döküldü; bu yüzden yönerge v2'ye doğrudan değil, öneri olarak alındı.

## 2026-12-12: Deneme raporuna hedef düzey ile uzlaşılan düzey karşılaştırması
- **Ne yapıldı:** `backend/evaluation/trial_report.py` içine isteğe bağlı `--ortak-bloom <json>` argümanı eklendi (dosya depo içindeyse reddedilir). Verilirse her soru için uzlaşılan Bloom düzeyi belirlenir: iki değerlendirici aynıysa o düzey, ayrıştıysa yazılı tartışmanın ortak kararı. Dosyadaki kimlikler ayrışan sorularla tam olarak aynı değilse ya da düzey adı geçersizse hata verilir. Raporda "Cevaplanabilirlikte ayrışmanın yönü"nün arkasına "Hedef düzey ile uzlaşılan düzey" bölümü eklenir:
  - hedef × uzlaşılan düzey matrisi ("Üretilemedi" sütunuyla),
  - hedefe uyum iki paydayla (üretilen sorular; bütün konular, üretilemeyen konu uyumsuz),
  - üst düzey hedefli sorulardan Hatırlama/Anlama'da kalanlar,
  - hedeften düşük / aynı / yüksek sayıları.

  Ek Excel dosyasına "Hedef ve uzlaşılan düzey" sayfası eklenir. Bölümde koşul bilgisi yoktur; argüman verilmezse rapor eskisiyle aynıdır. Ortak kararlar `ortak-bloom.json` olarak depo dışındaki teslim klasörüne yazıldı. Deneme raporu yeniden üretildi; README'ye yeni bölüm için bir cümle ve dosyanın SHA-256 özeti eklendi.
- **Neden:** Danışman denemenin asıl bulgusunun soruların çoğunun Hatırlama düzeyinde çıkması olduğunu söyledi; bunun soruların hedef düzeyleriyle karşılaştırılarak doğrulanması gerekiyordu. Yazılı tartışma bittiği için karşılaştırma artık körlemeyi bozmuyor.
- **Nasıl doğrulandı:**
  - `tests/test_trial_report.py`'ye 8 test eklendi (elle yazılmış anahtar ve etiketlerle):
    - uzlaşılan düzeyin seçimi,
    - eksik, fazla ve geçersiz kimlik ya da düzey adında hata,
    - depo içindeki dosyanın reddi,
    - matris, iki payda ve üst düzey sayısı,
    - argümansız raporun değişmemesi,
    - yeni bölümde ve Excel sayfasında koşul bilgisinin olmaması.
  - Rapor Görev 28'deki dosyalar ve süre bilgileriyle, `--ortak-bloom` eklenerek depo dışında üretildi. Depodaki raporla karşılaştırmada yalnızca 22 satır eklendi, hiçbir satır silinmedi ya da değişmedi: var olan sayılar aynı. Matrisin her satırı 12 konu, toplam 72.
  - Kopyalamadan önce gizli bilgi, yerel dosya yolu ve koşul bilgisi için tarandı.
  - `pytest` geçti.
- **Bilinen sınırlar:** Ortak kararlar değerlendiricilerce bir yapay zekâ aracıyla yazıya dökülmüş tartışma listesinden alındı (bkz. deneme README'si). Uzlaşılan düzey, ayrışmayan sorularda iki değerlendiricinin aynı verdiği düzeydir; bu sorular tartışılmadı.

## 2026-12-12: Ana deney protokolüne ham veri kuralları
- **Ne yapıldı:** `docs/ana-deney-protokolu.md`'ye "Kayıt ve körleme"nin arkasına "Puanlama ve ham veri kuralları" bölümü eklendi. Bölümde sekiz kural var: dağıtım, puanlama (yapay zekâ aracı yasağı), teslim anında SHA-256, düzeltmeyi değerlendiricinin yapması, biçim denetimi, analizde yalnızca kayıtlı dosyalar, bütün anlaşmazlıkların tartışılması ve teslim kaydının yayımı. "Değişiklikler" bölümüne bu eklemenin kaydı yazıldı.
- **Neden:** Danışmanın Hafta-7 geri bildirimi. Deneme etiketlemesinde değerlendiriciler puanları ve tartışma listesini bir yapay zekâ aracıyla Excel'e aktarmıştı (bkz. `docs/bulgular/degerlendirme-denemesi-2/README.md`).
- **Nasıl doğrulandı:** yalnızca belge değişti, kod değişmedi; `pytest` geçti.
- **Bilinen sınırlar:** kuralları denetleyen kod (biçim denetimi, teslim kaydı, analizde özet karşılaştırması) henüz yok.

## 2026-12-12: Teslim kaydı ve dosya biçimi denetimi
- **Ne yapıldı:**
  - Yeni modül `backend/evaluation/intake.py`. Üç komutu var:
    - `dagit`: dağıtılan dosyanın SHA-256 özetini kaydeder.
    - `teslim`: teslim alınan dosyanın özetini, dağıtılan dosyanın özetini ve biçim denetiminin uyarılarını kaydeder; uyarı varsa "dosya analize alınmaz" der.
    - `goster`: kaydı tablo olarak gösterir.
  - Kayıt depo dışında bir JSON dosyasıdır. Yalnızca satır eklenir; bozuksa üzerine yazılmaz.
  - Biçim denetimi (`check_format`), teslim alınan dosyayı dağıtılanla karşılaştırır:
    - sayfa adları ve sırası;
    - doldurulan sütunlar dışındaki her hücre;
    - dosyayı kaydeden program (Application değerinde openpyxl ya da LibreOffice geçiyorsa ya da değer boşsa uyarı).
  - Türler: `puanlama`, `tartisma` (anlaşmazlık listesi) ve `ortak` (ortak etiket dosyası, değerlendirici AB).
  - `verify_registered`, dosyanın kayıtta uyarısız bir teslim satırında bulunmasını şart koşar.
  - `agreement`, `analysis`, `trial_report` ve `validity` isteğe bağlı `--teslim-kaydi` alıyor. Verilmezse eskisi gibi çalışıyorlar ve ekrana tek satırlık uyarı yazıyorlar.
  - Anlaşmazlık listesine (`anlasmazliklar.xlsx`) "Gerekçe A", "Gerekçe B" ve "Yönerge için not" sütunları eklendi; hesaplar değişmedi.
  - Belgeler güncellendi: `backend/evaluation/README.md` (kullanım ve sıra: dağıt → teslim → analiz), protokolde bir cümle, yol haritası.
- **Neden:**
  - Danışmanın Hafta-7 isteği: değerlendirici dosyalarını okurken Yönerge ve transkript sayfaları, sayfa adları ve satır sırası denetlensin; dağıtılan biçimden farklı dosya gelirse uyarı verilsin.
  - Ana deney protokolündeki "Puanlama ve ham veri kuralları" (kural 1, 3, 4, 5, 6).
- **Nasıl doğrulandı:**
  - `tests/test_intake.py` dosyasında 24 test var:
    - aynı dosya, silinmiş ya da adı değişmiş sayfa, değişen soru sırası ve metni;
    - yalnızca doldurulan sütunlar değiştiğinde uyarı olmaması;
    - openpyxl, LibreOffice ve boş Application değeri; Microsoft Excel ve Microsoft Macintosh Excel'in kabul edilmesi;
    - anlaşmazlık listesi;
    - kaydın yalnızca satır ekleyerek büyümesi, dağıtılmamış dosya, depo içi kayıt ve bozuk kayıt;
    - `verify_registered`;
    - betiklerin `--teslim-kaydi` olmadan çıktısının değişmemesi.
  - `pytest` geçti (759 test).
  - Deneme dosyalarında deneme çalıştırması yapıldı. Kayıt geçici klasörde tutuldu; dosyaların SHA-256 özetleri çalıştırmadan önce ve sonra aynı:
    - Değerlendirici A'nın teslim dosyası: 10 uyarı. Sekiz eksik sayfa (Yönerge, Yazım maddeleri, altı transkript sayfası), bir fazla sayfa ("Yazım Hataları") ve Excel dışı program (Application = "Microsoft Excel Compatible / Openpyxl 3.1.5"). "Sorular" sayfasında hücre farkı çıkmadı.
    - Değerlendirici B'nin dosyası (S005 düzeltmesinden sonraki hâli): 1 uyarı, Excel dışı program (aynı değer). Düzeltme proje öğrencisince openpyxl ile yapıldığı için bu uyarı değerlendiricinin teslim ettiği ilk dosya için değil, düzeltilmiş dosya için geçerlidir; ilk teslim dosyası klasörde yok.
    - Deneme raporu değişmedi.
- **Bilinen sınırlar:**
  - Excel dışı program denetimi yalnızca Application değerine bakıyor: değeri "Microsoft Excel" olan ama başka bir araçla üretilmiş dosya yakalanmaz.
  - Doldurulan sütunlarda değerlendiricinin yazdığı değerin kendisinin bir araçla üretilip üretilmediği anlaşılamaz.
  - Sayfa başına en çok 10 hücre farkı ayrıntılı yazılır, kalanı sayıyla.
  - Gerçek ana deney dosyalarıyla henüz çalıştırılmadı.

## 2026-12-14: Değerlendirme yönergesi v2 (taslak) depoya bağlandı
- **Ne yapıldı:**
  - Proje öğrencisinin hazırladığı `docs/degerlendirme-yonergesi-v2.md` (taslak) varsayılan yönerge oldu (`common.GUIDE_FILE`); ana deney dosyaları bununla üretilecek. Yönerge metnine dokunulmadı.
  - "Yazım maddeleri" sayfası artık `docs/soru-yazim-hatalari.md`'deki İngilizce adlardan değil, verilen yönergenin Bölüm 4 tablosundan üretiliyor (`export.read_flaws`):
    - "Hata" sütunu Ad, "Ne zaman işaretlenir" sütunu Kısa açıklama oluyor.
    - v2'deki "Haladyna vd. (2002)" sütunu sayfaya dördüncü sütun olarak ekleniyor.
    - A satırının metni v2'de yönergeden, v1'de eskisi gibi sabitten geliyor.
    - Tabloda 1–19 sırasıyla yoksa betik hiçbir dosya yazmadan duruyor.
  - `services/writing_check.py` (RULE_NAMES) değişmedi.
  - Deneme README'sindeki export komutuna `--yonerge ../docs/degerlendirme-yonergesi-v1.md` eklendi.
  - Varsayılan değişince deneme raporu yeniden üretildiğinde madde adları v2'den gelecekti. `trial_report` artık madde adlarını anahtarda kayıtlı yönergeden (`guide.file`) okuyor; deneme anahtarında v1 kayıtlı.
  - `subset.py`, üçüncü puanlayıcı dosyasının "Yazım maddeleri" sayfasını kullandığı yönergeden üretiyor.
  - Belgeler güncellendi: `yonerge-v2-notlari.md`, yol haritası, `backend/evaluation/README.md` ve `CLAUDE.md`.
- **Neden:** Yönerge v2 notlarının (`docs/yonerge-v2-notlari.md`) ele alındığı taslak hazırlandı. Değerlendirme dosyasındaki madde adlarının Türkçe olması v2 notlarındaki 7. maddeydi.
- **Nasıl doğrulandı:**
  - `tests/test_yonerge_v2.py` dosyasında 13 test var:
    - v1 ve v2 tablosundan 19 madde ve Türkçe adlar; v2'de Haladyna sütunu ve A satırı;
    - bozuk tablolarda hata (eksik ya da sırasız numara, sütun sayısı tutmayan satır, tanınmayan numara, tablo ya da sütun yok);
    - v2 ile üretilen dosyada Yönerge sayfasının v2 SHA-256 ön eki ve dört sütunlu Türkçe sayfa;
    - v1 ile üretilen dosyanın "Yazım maddeleri" dışında değişiklikten önceki çıktıyla aynı olması (sayfalar ve anahtar dosyası, değişiklikten önce alınan parmak izleriyle);
    - teslim kaydının biçim denetiminin dağıtılan dosyayla karşılaştırması;
    - deneme raporunun anahtardaki yönergeyi seçmesi.
  - `test_evaluation_flow.py`'de varsayılan yönergeye bağlı üç test yeni davranışa göre güncellendi.
  - Deneme raporu gerçek dosyalarla yeniden üretildi; depodakiyle bayt bayt aynı.
  - `pytest` geçti (772 test).
- **Bilinen sınırlar:**
  - Yönerge taslaktır, dondurulmadı. Üçüncü puanlayıcıyla okunduktan ve Haladyna numaraları makaleyle karşılaştırıldıktan sonra dondurulacak.
  - Haladyna kural numaraları ikincil kaynaktan alındı (yönerge v2, Bölüm 7).
  - Deneme dosyaları yeniden üretilirse "Yazım maddeleri" sayfası dağıtılan dosyadan farklı olur (adlar Türkçe).
  - Yönergede Bölüm 4 madde tablosu yoksa export artık durur.

## 2026-12-16: Betiklerin yazdığı dosyalarda satır sonu sabitlendi
- **Ne yapıldı:**
  - `backend/evaluation/` ve `backend/experiment/` altında metin dosyası yazan sekiz yere `newline="\n"` eklendi: `common.write_json` (anahtar dahil JSON dosyaları), `intake.py` (teslim kaydı), `agreement.py`, `analysis.py`, `trial_report.py` ve `validity.py` raporları, `experiment/ana_deney.py` (sonuç dosyası ve üretim özeti). `subset.py` zaten LF yazıyordu, değişmedi.
  - `tests/test_yonerge_v2.py` içindeki beklenen anahtar özeti (`OLD_V1_KEY_DIGEST`) dosyanın LF ile yazılmış hâlinin özetiyle değiştirildi.
- **Neden:** Hafta-8 geri bildirimi: `test_export_v1_same_as_before_except_flaw_sheet` Windows'ta geçiyor, Linux'ta kalıyordu. Windows'ta satır sonları CRLF yazıldığı için aynı içeriğin SHA-256 özeti işletim sistemine göre değişiyordu.
- **Nasıl doğrulandı:**
  - Yeni `tests/test_satir_sonu.py` (3 test): `write_json` çıktısında, satır eklendikten sonra teslim kaydında ve deneme raporunda CRLF yok.
  - Eski yazma davranışı geçici olarak taklit edildiğinde bu üç test ve anahtar özeti testi Windows'ta başarısız oldu; düzeltmeyle geçiyor.
  - `OLD_V1_SHEETS_DIGEST` değişmedi ve testi geçiyor.
  - `pytest` geçti (775 test; `test_ana_deney_dondurma.py` dahil).
- **Bilinen sınırlar:**
  - Testler yalnızca Windows'ta çalıştırıldı; Linux'ta yeniden çalıştırılmadı (sonradan çalıştırıldı, aşağıdaki nota bakın).
  - `backend/app/` kapsam dışı: `runs.py` ve `transcript_cache.py` git dışı kayıtları eskisi gibi yazıyor.
  - Daha önce üretilmiş anahtar, ortak karar ve teslim kaydı dosyaları yeniden üretilmedi; kayıtlı özetleri geçerli. Bu dosyalar Windows'ta yeniden üretilirse içerik aynı kalsa da özet farklı çıkar.
  - `docs/bulgular/` altındaki betikler (`pilot-1.py`, `pilot-2.py`, `video-secimi/secim.py`) kapsam dışıydı; satır sonunu hâlâ işletim sistemi belirliyor.
- **Not (Linux):** Testler temiz bir Linux ortamında da çalıştırıldı: 774 geçti, 1 atlandı (yalnızca Windows'ta anlamlı olan `test_alt_kume.py` testi), başarısız test yok.

## 2026-12-16: Hedef düzey özetine duyarlılık satırları; seçim betiğinde satır sonu
- **Ne yapıldı:**
  - `evaluation/trial_report.py`: yalnızca `--ortak-bloom` ile üretilen "Hedef düzey ile uzlaşılan düzey" bölümüne yeni satırlar eklendi. Var olan tablo ve özet satırları değişmedi.
    - Hedefi Hatırlama dışında olan sorular ve bunlardan hedefe uyanlar; hedefe uyanlardan hedefi Hatırlama olanlar.
    - Ortak kararın iki etiketten düşük olanını, yüksek olanını ya da farklı bir düzeyi seçtiği soru sayıları.
    - Duyarlılık tablosu: ayrışan sorularda ortak karar, yalnız A, yalnız B ya da iki etiketten yüksek olan kullanılırsa hedefe uyum.
    - Aynı satırlar ek Excel'de "Hedef ve uzlaşılan düzey" sayfasında, matrisin altında.
  - `docs/bulgular/degerlendirme-denemesi-2/deneme-raporu.md` yeniden üretildi.
  - `docs/bulgular/video-secimi/secim.py`: dosya yazan iki `open` çağrısına `newline="\n"` eklendi. Betik yeniden çalıştırılmadı; 17 Kasım'da üretilen `secim.json` ve `secim.md` değişmedi.
  - Deneme README'sinde ham veri kurallarının protokole eklendiği tarih düzeltildi (12 Aralık 2026).
  - Deneme README'sine deneme raporunu üreten komutun tamamı (depo dışındaki dosyalar yalnızca adlarıyla) ve anahtar dosyasının SHA-256 özeti eklendi.
  - `CLAUDE.md`'deki Hafta-3 cümlesi düzeltildi: seçim betiği 17 Kasım 2026'da çalıştırıldı, `secim.json` depoda.
  - Yol haritasına not: aynı duyarlılık satırları ana deneyin AS2 analizinde de verilecek (Bahar 5–6, puanlamadan önce).
- **Neden:** Hafta-8 geri bildirimi. Hedefe uyan soruların çoğunun hedefi Hatırlama; ayrıca sonucun yazılı tartışma kararlarına ne kadar bağlı olduğu görülmeli.
- **Sonuç (deneme verisi, üretilen 69 soru):**
  - Hedefi Hatırlama dışında olan 57 sorudan 2'si hedefe uyuyor; hedefe uyan 14 sorunun 12'sinin hedefi Hatırlama.
  - Ayrışan 12 sorunun hepsinde ortak karar iki etiketten düşük olanı.
  - Hedefe uyan: ortak karar 14, yalnız A 16, yalnız B 19, iki etiketten yüksek olan 21.
- **Nasıl doğrulandı:**
  - Değerlendirici dosyalarının ve ortak karar dosyasının SHA-256 özetleri README'dekilerle aynı; çalıştırmadan sonra da değişmedi.
  - Sayılar danışmanın elle hesapladığı değerlerle aynı.
  - Depodaki raporun farkı yalnızca 18 yeni satır. `--ortak-bloom` verilmeden üretilen gerçek rapor önceki kodun çıktısıyla bayt bayt aynı.
  - Altı yeni test: Hatırlama dışı satırı, ortak kararın üç yönü, duyarlılık satırları, Excel sayfası, `--ortak-bloom` olmadan raporun değişmemesi (önceki koddan alınan özetle) ve `secim.py` çıktısında CRLF olmaması.
  - `pytest` geçti (781 test, Windows).
- **Bilinen sınırlar:**
  - Deneme sonuçları ana deneye girmez.
  - `analysis.py`'de duyarlılık satırları henüz yok.
  - Anahtar dosyasının SHA-256 özeti rapor üretilirken README'de yazılı değildi, bu yüzden önceki bir kayıtla karşılaştırılamadı; özet README'ye 2026-12-16'da eklendi.

## 2026-12-16: Danışmanla paylaşılan B dosyasının farkı kaydedildi
- **Ne yapıldı:** Deneme README'sinin değerlendirici B satırına, Hafta-7'de danışmanla Drive'da paylaşılan B dosyasının SHA-256 özeti (`4c7d6fe6…`) ve analizde kullanılan dosyadan (`7150827b…`) neden farklı olduğu yazıldı: kopyayı Google E-Tablolar yeniden kaydetmiş. Analizde bu kopya kullanılmadı; sonuçlar değişmedi.
- **Nasıl doğrulandı:** Özet, dosya yapısı ve hücre karşılaştırması (16 Aralık 2026, değerler birebir aynı) proje öğrencisinin verdiği bilgidir; bu kayıt yazılırken yeniden hesaplanmadı. Kod değişmediği için testler yeniden çalıştırılmadı.
- **Bundan sonra:** Danışmanla yalnızca kayıtlı dosyalar paylaşılacak; paylaşılan dosyalar Drive'da açılıp düzenlenmeyecek.

## 2026-12-19: Üçüncü puanlayıcı okumasına göre yönerge v2 düzeltmeleri
- **Ne yapıldı:**
  - `docs/degerlendirme-yonergesi-v2.md` (hâlâ taslak, dondurulmadı):
    - Bölüm 3: "Videoda aynen söylenmişse Hatırlama'dır" kuralının arkasına "Kökteki fiil ya da kalıp düzeyi yükseltmez" kuralı ve iki uydurma fotosentez örneği (Hatırlama, Anlama); "iki kişinin iddiası" kuralına "Kökte 'hangi değerlendirme doğrudur' denmesi tek başına Değerlendirme düzeyi demek değildir." cümlesi.
    - Yeni 4.5 (Madde 11: kesin ifadeler) ve 4.6 (Madde 8 ve madde 12) alt bölümleri; örnekler uyduruldu, deneme ya da ana deney sorusu kullanılmadı.
    - Bölüm 7: sürüm ve dosya başındaki tarih 19 Aralık 2026; değişiklikler tablosuna 3, 4.5, 4.6 satırları; dayanak cümlesine üçüncü puanlayıcının yönerge okuması. Puanlayıcının adı ve soru bazındaki etiketleri yönergeye yazılmadı.
    - Bölüm 4 madde tablosu ve öbür kurallar, tablolar, örnekler değişmedi.
  - `docs/yonerge-v2-notlari.md`: "D. Üçüncü puanlayıcı okuması (2026-12-19)" bölümü (okumanın nasıl yapıldığı, iki SHA-256 özeti, biçim denetimi, yalnızca sayılarla görülenler, sınırlılık, yapılan üç değişiklik; proje öğrencisinin değerlendirmesi boş).
  - `backend/tests/test_yonerge_v2.py`: yeni test; 4.5 ve 4.6 yönergede doğru yerde mi, dışa aktarılan Yönerge sayfasında görünüyor mu, "Yazım maddeleri" sayfası değişiklikten önceki yönergeyle üretilenle aynı mı (parmak izi değişiklikten önce alındı).
- **Neden:** Hafta-8 kontrol listesinin 9. maddesi. Üçüncü puanlayıcının beş deneme sorusuyla yönerge okumasında (18–19 Aralık 2026) Bloom'da kökteki kalıp, madde 11 ve madde 8/12 ayrımı farklı uygulandı.
- **Nasıl doğrulandı:**
  - Değişiklikten sonra, yeni test eklenmeden, var olan 781 testin hepsi geçti; yönerge metnine bağlı bozulan test olmadı (Yönerge sayfasının özeti testlerde dosyadan hesaplanıyor, sabit yazılı değil).
  - `pytest` geçti (782 test, Windows).
- **Bilinen sınırlar:**
  - Okumadaki beş soru zor kuralları sınamak için bilerek seçildi; sonuç üçüncü puanlayıcının genel eğilimini göstermez ve ana deneye girmez.
  - Yeni kuralların puanlayıcılar arasında uyumu artırıp artırmadığı ölçülmedi.
  - Yönerge dondurulmadı: Haladyna (2002) Tablo 1 karşılaştırması ve proje öğrencisinin değerlendirmesi bekleniyor.

## 2026-12-20: Yönerge notlarına değerlendirme satırları, olumsuz kök gerekçesi, Haladyna notu
- **Ne yapıldı:**
  - `docs/yonerge-v2-notlari.md`: başa yazarlık notu; A ve B bölümlerindeki 1–8. maddelerin altına "Kaynak" ve "Değerlendirme" satırları; C bölümüne önerilerin ortak kararlardan geldiğini söyleyen cümle ve 9–15. önerilerin altına "Değerlendirme" satırı; D bölümünde "Proje öğrencisinin değerlendirmesi" metni. Maddelerin kendi metni değişmedi.
  - `docs/degerlendirme-yonergesi-v2.md` (hâlâ taslak, dondurulmadı; tarih satırları 19 Aralık 2026 olarak kaldı): Bölüm 3'te olumsuz köklü sorular kuralına Hatırlama'nın "tanıma" alt süreci gerekçesi (Anderson ve Krathwohl, 2001); Bölüm 7 tablosunda bu kuralın gerekçesi tartışma kararı yerine aynı kaynağa dayandırıldı; Haladyna eşleştirmesi notu, 20 Aralık 2026'da makalenin Tablo 1'i (s. 312) ile karşılaştırıldığını söyleyecek biçimde yeniden yazıldı.
- **Yazarlık:** Metinleri Claude (sohbet) yazdı; kararlar proje öğrencisinin (12–19 Aralık 2026, sohbette), metinleri okuyup onayladı. Anderson ve Krathwohl (2001) tanımını Claude ikincil kaynaklardan kontrol etti; proje öğrencisi kitabı okumadı. Bu bilgi notlar dosyasının başında da yazılı.
- **Neden:** Hafta-8 kontrol listesinin 5. ve 8. maddeleri.
- **Nasıl doğrulandı:**
  - Bölüm 4 tablosu değişmediği için "Yazım maddeleri" sayfasının parmak izini denetleyen test değişmeden geçti.
  - `pytest` geçti (782 test, Windows).
- **Bilinen sınırlar:**
  - Haladyna Tablo 1 karşılaştırmasını Claude (sohbet) yaptı (2026-12-20); tablo, makalenin bir kopyasından bir özetleme aracıyla okundu, numaralar iki ikincil kaynakla tutarlı. Proje öğrencisi s. 312'ye kendisi bakmadı; bakması önerildi. Karşılaştırmanın madde madde kaydı depoda yok.
  - Anderson ve Krathwohl (2001) birincil kaynaktan okunmadı.

## 2026-12-20: Haladyna notuna A → 19 ve 7 → 28e gerekçeleri
- **Ne yapıldı:** `docs/degerlendirme-yonergesi-v2.md` Bölüm 7'deki Haladyna eşleştirmesi notunun sonuna iki gerekçe cümlesi eklendi: A neden kural 19'a, madde 7 neden kural 28e'ye eşlendi. `docs/yonerge-v2-notlari.md` yazarlık notuna bu cümleleri Claude'un yazdığı eklendi. Bölüm 4 tablosu ve tarih satırları değişmedi; yönerge hâlâ taslak.
- **Yazarlık:** Cümleleri Claude (sohbet) yazdı; ekleme kararı proje öğrencisinin.
- **Nasıl doğrulandı:** `pytest` geçti (782 test, Windows); "Yazım maddeleri" sayfasının parmak izi testi değişmeden geçti.

## 2026-12-28: AS2 analizine duyarlılık satırları; ana deneyin ilk kuru çalıştırması
- **Ne yapıldı (AS2 duyarlılık satırları):**
  - `evaluation/analysis.py`: isteğe bağlı `--degerlendirici-a` ve `--degerlendirici-b`. İkisi birlikte verilirse AS2 bölümünün sonuna üç tablo eklenir: hedefi Hatırlama dışında olan konularda uyum; ayrışan sorularda ortak kararın yönü; ortak etiket, yalnız A, yalnız B ve iki etiketten yüksek olan kullanılırsa uyum. Oranlar toplam ve koşul bazında, Wilson aralığıyla. Yalnızca biri verilirse betik hata verir.
  - `--teslim-kaydi` verilirse iki dosya da denetlenir (tür `puanlama`; `intake.py`'de "degerlendirici" adlı bir tür yok).
  - Yön ve "yüksek olan" hesabı `evaluation/common.py`'ye taşındı (`joint_direction`, `higher_level`); `trial_report.py` de bunları kullanıyor.
  - `evaluation/README.md` ve yol haritası güncellendi.
- **Neden:** Hafta-8 geri bildirimi. Satırların puanlamadan önce koda bağlanması, analiz planının sonuca bakılmadan belirlendiğini gösterir.
- **Ne yapıldı (kuru çalıştırma):** `experiment/ana_deney.py`, `--calistir` olmadan, depo dışındaki boş bir çıktı klasörüyle çalıştırıldı (commit `acc51f9`). OpenAI ya da YouTube çağrısı yapılmadı, klasöre dosya yazılmadı.
  - 12 videonun 12'si önbellekte; dondurma denetimi ve `--calistir` öncesi denetimlerin hepsi geçti; uyarı yok.
  - Tahmin: 36 API isteği, yaklaşık 156 model çağrısı, ~796023 girdi + ~34088 çıktı token, ~0,14 USD (betikteki liste fiyatıyla; yeniden denemeler hariç).
  - Protokolle karşılaştırma: fark bulunmadı. Video listesi (`secim.json`, 6 alan × 2), koşullar ve sırası (tam transkript, RAG), 6 konu, `questions-v3`, `topics-v1`, `gpt-4o-mini`, sıcaklık 0,2, k = 5, `fixed-150-30`, BGE-M3, `check_support` kapalı. Kuru çalıştırma istem, model ve ayarları tek tek yazdırmıyor; bunlar koddaki etkin değerlerden ayrıca okundu.
- **Nasıl doğrulandı:**
  - 10 yeni test (`tests/test_as2_duyarlilik.py`), elle kurulmuş küçük veriyle. İki dosya verilmediğinde rapor ve JSON, önceki kodun çıktısıyla bayt bayt aynı (özetler değişiklikten önce alındı).
  - `trial_report` testleri değiştirilmeden geçti.
  - `pytest` geçti (792 test, Windows).
- **Bilinen sınırlar:**
  - Duyarlılık satırları gerçek etiketle çalıştırılmadı.
  - Bir satırın etiketi eksik olan soru yalnızca o satırdan çıkar; eksik etiket varsa satırların paydaları farklı olabilir (sayısı tabloda yazar).
  - Dosyaların A ve B sırası denetlenmez.
  - Kuru çalıştırma gerçek üretimi (OpenAI bağlantısı, gömme modeli) sınamaz. Üretimden hemen önce bir kez daha yapılacak.

## 2026-12-28: Soru setlerini saklama ve öğretmen onay ekranı (Aşama 13, birinci parça)
- **Ne yapıldı (backend):**
  - `POST /api/sets` Konu + Bloom sorularını üretir ve SQLite'a yazar; `GET /api/sets`, `GET /api/sets/{id}` okur; `POST /api/sets/{id}/questions/{soru}/decision` karar yazar (`routers_sets.py`, `services/store.py`; dosya `APP_DB`, varsayılan `backend/data/uygulama.db`, git dışında).
  - Karar geçmişi silinmez: `decisions` tablosuna yalnızca satır eklenir, güncelleme ve silme veritabanında engellidir.
  - Ana deneyin seçilen ve yedek videoları 409 ile reddedilir (`services/protected_videos.py`). Liste okunamazsa üretim yapılmaz (503).
  - Veritabanı ücretli üretimden önce açılır; açılamazsa model çağrılmaz.
- **Ne yapıldı (frontend):**
  - Konu + Bloom seçenekleri `/api/sets`'e gider, sonucun üstünde "Onay ekranında aç" bağlantısı çıkar. Taban çizgisi `/api/questions`'ta kaldı ve saklanmaz.
  - `/onay` (set listesi) ve `/onay/[setId]` (onay ekranı), `frontend/app/onay/`. Zaman çizgisi hesabı `lib/timeline.ts`, gerekçeler ve sıradaki soru `lib/review.ts`.
- **Tasarımdan farklar:** alıntı oynatıcının üstünde değil altında (istenen fark). Yakın işaretler gerekirse üçüncü satıra da iner ve satır aralığı 34 yerine 44 piksel, dokunma alanları üst üste binmesin diye.
- **Neden ayrı uç nokta:** ana deney `/api/questions`'ı kullanıyor. O uç nokta saklamadığı için deney soruları onay ekranında görünmez ve körleme bozulmaz.
- **Nasıl doğrulandı:**
  - `pytest` geçti (822 test, 30'u yeni, Windows), `npm test` (7 test), `npm run typecheck` ve `npm run build` geçti.
  - Görünmez (headless) Chrome'da, geçici veritabanı ve elle yazılmış sahte sorularla, derlenmiş sürümde: liste; onay ve sonraki bekleyen soruya geçiş; gerekçesiz reddin kilitli oluşu; ret; geri alma; yenileyince kararların kalması; istek sürerken kilit; bağlantı hatasında durumun değişmemesi; oynatıcı betiği engellenince ve video oynatılamayınca yedek bağlantı; 390 ve 320 piksel genişlikte yatay taşma olmaması; koyu temada görünümün bozulmaması.
  - Oynatıcı: soru seçilince ilgili saniyeye gitti ve kendiliğinden oynamadı; düğmeyle 0:12'den oynadı ve durdu. 5:00'teki soruda video 9 saniye içinde başlamadı (yükleniyor durumunda kaldı); nedeni araştırılmadı.
  - "Onay ekranında aç" bağlantısı ve 409 mesajı, tarayıcıda sahte sunucu yanıtlarıyla görüldü.
- **Denenmeyen:** gerçek üretimle (OpenAI) uçtan uca akış, gerçek telefon, ekran okuyucu, baştan sona yalnızca klavyeyle kullanım, Chrome dışındaki tarayıcılar, video gerçekten oynarken soru değiştirme.
- **Bilinen sınırlar:**
  - Giriş sistemi yok: adresi bilen herkes onay ekranını açıp karar verebilir. Uygulama yalnızca yerelde kullanılmalı.
  - Soru metni düzenlenemez (yol haritasındaki "düzenle" yapılmadı).
  - Video adı saklanmıyor; listede video kimliği görünür.
  - Video süresi önbellekteki transkriptin son altyazısının bitişidir, videonun gerçek süresi değildir. Önbellek yoksa boş kalır ve çizgi son kaynağa göre ölçeklenir.
  - Yazı tipi derleme sırasında Google'dan indirilir; ilk derleme internet ister.

## 2026-12-28: Video kaydı, öğrenci alıştırması ve öteki ekranların yeni görünümü (Görev 41)
- **Görev 40'ın eksik kalan denemesi:** Önceki kayıtta "gerçek üretimle uçtan uca akış denenmedi" yazıyordu. Kullanıcı bunu 2026-12-28'de denedi (pilot biyoloji videosu, bütün videodan: `context_mode: full`): 6 soru üretildi, set saklandı, onay ekranı açıldı ve video 11:33'teki kaynağa gitti (ekran görüntüsüyle görüldü). Aşağıdaki iki onay ekranı düzeltmesi bu denemeden çıktı.
- **Ne yapıldı (onay ekranı):** Sorular kaynak zamanına göre sıralanıyor, zamanı olmayan sonda. Yeni ret gerekçesi: "Başka bir sorunun tekrarı" (`duplicate`).
- **Ne yapıldı (video kaydı):**
  - Veritabanı şeması sürüm 2: `videos` tablosu ve setlerde alıştırma kodu. Geçiş tek işlemde; hata olursa hiçbir şey değişmez.
  - `POST /api/videos` özeti bir kez üretir, sonra kayıttan döndürür. `GET /api/videos` ve `GET /api/videos/{id}` okur. Başlık YouTube oEmbed'den; alınamazsa boş kalır ve sonraki istekte yeniden denenir.
  - Ana deney koruması `routers_common.py`'ye taşındı; setler ve videolar aynı denetimi kullanıyor.
- **Ne yapıldı (alıştırma):** `POST /api/sets/{id}/practice` tahmin edilemez bir kod üretir (onaylı soru yoksa 409). `GET /api/practice/{kod}` yalnızca o anda onaylı soruları döndürür; yanıtta set kimliği, karar, gerekçe, not ve bekleyen ya da reddedilen soru sayısı yok.
- **Ne yapıldı (ekranlar):** Ana sayfa, `/video/[videoId]` ve `/alistirma/[token]` yeni tasarımla yazıldı; onay ekranına öğrenci bağlantısı, destek kontrolü satırı ve eksik soru notu eklendi. Taban çizgisi arayüzden kalktı. Tasarımdan farklar `docs/tasarim/README.md`'de.
- **Silinenler:** `health-status.tsx`, `question-card.tsx`, `questions-section.tsx`, `summary-result.tsx`, `onay/layout.tsx`; `globals.css`'teki eski kurallar; `api.ts`'teki `getSummary` ve `getQuestions`. Üst menü, hata kutusu ve oynatıcı `frontend/components/`'a taşındı. Ayrı sağlık göstergesi yok: sunucuya ulaşılamazsa video listesinin yerinde hata çıkar.
- **Nasıl doğrulandı:**
  - `pytest` geçti (848 test, 26'sı yeni, Windows), `npm test` (14 test), `npm run typecheck` ve `npm run build` geçti.
  - Şema geçişi kullanıcının veritabanının kopyasında denendi: 1 set, 6 soru, 7 karar; önce ve sonra sayılar ve içerik aynı. Asıl dosyaya dokunulmadı.
  - Görünmez (headless) Chrome'da, geçici veritabanı ve elle yazılmış verilerle dört ekran 1440 ve 390 pikselde açıldı ve tasarım dosyalarındaki ölçülerle karşılaştırıldı; 320 pikselde yatay taşma yok, 44 pikselden küçük düğme ya da bağlantı bulunmadı.
  - Aynı ortamda denenen akışlar: geçersiz bağlantı, 409, kayıtlı özetin açılması, üretim sırasında kilit, hiç soru çıkmaması, bağlantı oluşturma ve kopyalama (pano kapalıyken de), alıştırmanın baştan sona çözülmesi, boş liste, geçersiz kod, sunucuya ulaşılamaması, koyu tema ayarı.
  - Alıştırmada cevaptan önce YouTube'a hiç istek gitmediği, alıntının ve kaynak zamanının sayfada olmadığı, cevapların sunucuya gönderilmediği ağ kaydından görüldü.
- **Denenmeyen:** gerçek özet ve soru üretimi (OpenAI) ile yeni ekranlar; YouTube'dan gerçek başlık alma; gerçek telefon, ekran okuyucu, Chrome dışındaki tarayıcılar; üretimin zaman aşımına uğraması. "Bu anı izle" düğmesine basılınca oynatıcı başladı ama 6 saniye içinde görüntü gelmedi (siyah kaldı); nedeni araştırılmadı.
- **Bilinen sınırlar:**
  - Uygulama yerelde çalıştığı için öğrenci bağlantısı yalnızca aynı bilgisayarda açılır. SUS uygulamasından önce çözülecek.
  - Giriş sistemi yok. Doğru cevaplar alıştırma yanıtının içinde gelir, tarayıcı araçlarını bilen öğrenci görebilir; not verilmediği için kabul edildi.
  - Öğrenci cevapları toplanmıyor; sayfa yenilenince alıştırma baştan başlar.
  - Süre, son altyazının bitişidir; videonun gerçek süresi olmayabilir.
  - Ana sayfadaki listede video başına tek işlem bağlantısı var. Seti olan bir videonun özet sayfasına, bağlantısı yeniden yapıştırılarak gidilir (kayıtlı özet açılır, model çağrılmaz).

## 2026-12-28: Gerçek tarayıcı denemesinde çıkan düzeltmeler (Görev 42)
- **Deneme:** Görev 41'in ekranları aynı gün kullanıcının Chrome'unda, gerçek veriyle (pilot biyoloji videosu) denendi. Denemeyi Claude (sohbet) tarayıcı üzerinden yaptı.
  - **Çalışan:** ana sayfa, kayıtlı özet ve gerçek YouTube başlığı, alıştırmanın baştan sona çözülmesi, "Bu anı izle"nin 2:14'ten oynaması, cevaptan önce oynatıcının yüklenmemesi, soru sırası, yeni ret gerekçesi, gerekçesiz reddin kilitli oluşu, 390 pikselde yatay taşma olmaması, üretim seçeneğinin doğru `context_mode` göndermesi (istek araya girilerek yakalandı, sunucuya gitmedi).
  - **Bulunan ve bu görevde düzeltilen:** aşağıdaki dört madde.
  - **Denenmeyen:** gerçek telefon, ekran okuyucu. Bu denemedeki iki set de `context_mode: full` ile üretilmişti; RAG düzeltmelerden sonra denendi (aşağıda).
- **Düzeltmelerden sonraki deneme (aynı gün, kullanıcının Chrome'u; denemeyi Claude, sohbet, tarayıcı üzerinden yaptı):**
  - **RAG ile gerçek üretim:** pilot biyoloji videosu, `POST /api/sets`, `context_mode: rag`, `questions-v3`. 6 konudan 6 soru üretildi, 5'inin alıntısı doğrulandı, set onay ekranında açıldı. Tek çalıştırmadır; soru kalitesi ölçülmedi.
  - **Zamana basınca oynatma:** özet sayfasında 9:19 ve 16:33, onay ekranında 18:14 o andan oynadı.
- **Ne yapıldı (yalnızca arayüz):**
  1. **Zamana basınca video o andan oynuyor** (özetteki konular, alıştırma sonucundaki tekrar zamanları, onay ekranındaki işaretler ve transkript satırları). Yalnızca soru değiştiyse (Önceki / Sonraki, karar sonrası) oynamıyor, oynuyorsa duruyor; daha önce oynatılmış videoda kapak resmi yerine o saniyenin karesi kalıyor. Video ekranda değilse görünür alana kaydırılıyor. Tarayıcı oynatmayı engellerse video o ana hazır bekliyor.
  2. **Başlıktaki mavi çerçeve kalktı:** ilk açılışta odak başlığa taşınmıyor; tıklanamayan öğelerde çerçeve görünmüyor.
  3. **Telefonda zaman çizgisi tek satırlık gösterge oldu.** Transkript satırları telefonda hiç görünmüyordu; açılıp kapanan "Transkriptteki kaynaklar" listesi olarak eklendi (kapalı başlar).
  4. **Ana sayfada videonun adı özet sayfasına bağlantı.** Görev 41 kaydındaki "bağlantısı yeniden yapıştırılarak gidilir" sınırı böylece kalktı.
- **Nasıl doğrulandı:**
  - `pytest` (848 test), `npm test` (14 test) ve `npm run typecheck` geçti.
  - Görünmez (headless) Chrome'da geçici veritabanı, elle yazılmış veri ve deney dışı bir YouTube videosuyla 1. maddedeki kuralın bütün satırları denendi; oynatıcının durumu ve saniyesi okundu. Oynatmanın engellenmesi, telefon genişliğinde kaydırma (azaltılmış hareket ayarıyla da) ve klavyeyle gezinme de denendi.
- **Bilinen sınırlar:**
  - Görünmez Chrome'da videonun ortasındaki anlar (2:00 ve sonrası) YouTube'un 5 numaralı oynatma hatasını verdi; bu yüzden deneme videonun ilk 50 saniyesindeki zamanlarla yapıldı. Kullanıcının Chrome'unda videonun ortasındaki anlar da oynadı (2:14, 9:19, 16:33, 18:14).
  - Hiç oynatılmamış ya da henüz yüklenmekte olan videoda soru değişince kapak resmi görünür; YouTube'un oynatıcısı bu durumda oynatmadan kare gösteremiyor.
  - Düzeltmeler gerçek telefonda ve ekran okuyucuyla denenmedi.

## 2026-12-28: Ayrıntılı özet (Görev 43)
- **Neden:** Özet sayfası kısaydı (1-2 paragraf ve konu başlıkları). Öğrencinin bu sayfadan ders çalışabilmesi istendi. Özet yardımcı bir özelliktir, araştırma sorularının parçası değildir.
- **Ne yapıldı (üretim, istem `summary-v2`):**
  - Önce taslak: transkriptin tamamından "Kısaca" metni ve 4-8 bölüm (tek çağrı). Sonra bölüm başına bir çağrı; modele yalnızca o bölümün transkript blokları gider. Yanıt: açıklama, "Akılda kalsın" maddeleri, alıntı ve varsa terimler.
  - Kodla denetlenenler: bölüm başlangıcı blok etiketi değilse en yakın etikete çekilir ve işaretlenir; aynı etikete düşen bölümler birleşir; alıntı bölümün transkriptinde aranır, bulunmazsa gösterilmez; terim transkriptte (Türkçe ekler hesaba katılarak) geçmiyorsa ya da tekrar ediyorsa atılır.
  - Bir bölüm başarısız olursa başlık ve zamanla kalır; hepsi başarısızsa istek hata verir ve hiçbir şey saklanmaz.
- **Ne yapıldı (saklama):** Veritabanı şeması sürüm 3. `POST /api/videos` yeni videoda ayrıntılı özet üretir. Eski biçimli özeti olan video olduğu gibi açılır; ayrıntılı özet `POST /api/videos/{video_id}/summary` ile istenir, eski özet silinmez. Çalıştırma kaydı sürümü 11 (`detailed_summary` alanı). `/api/summary` ve `summary_*.txt` değişmedi.
- **Ne yapıldı (sayfa):** Kısaca, bölüm listesi, bölümler ve Kavramlar. Geniş ekranda video sütunu yerinde kalıyor. "Önceki soru setleri" listesi kaldırıldı; setlere Onay sayfasından gidiliyor.
- **Nasıl doğrulandı:**
  - `pytest` geçti (889 test; 41'i yeni, sahte modelle), `npm test` (14), `npm run typecheck` ve `npm run build` geçti.
  - Şema geçişi kullanıcının veritabanının kopyasında denendi: 3 set, 18 soru, 13 karar, 1 video; önce ve sonra sayılar ve içerik aynı. Asıl dosyaya dokunulmadı; yeni sürüme, güncel backend'in ilk isteğinde geçecek.
  - Görünmez (headless) Chrome'da geçici veritabanı ve elle yazılmış özetlerle 1440 ve 390 pikselde uzun özet, eski özet, başarısız bölüm ve kavramsız video açıldı; 320 pikselde yatay taşma yok. Başlığa basınca bölüme inme, zamana basınca oynatma, alçak ekranda sütunun kendi içinde kayması, üretim sırasında kilit ve hata sonrası eski özetin kalması denendi (üretim yanıtı taklit edildi).
- **Tahmini kullanım (25 dakikalık pilot biyoloji videosu, 6 bölüm):** 7 çağrı, yaklaşık 19 bin girdi ve 3 bin çıktı token; liste fiyatıyla (0,15 / 0,60 USD / 1M token) yaklaşık 0,005 USD. Transkriptin token sayısı eski gerçek kayıtlardan hesaplandı; çıktı sayısı varsayımdır.
- **Bilinen sınırlar:**
  - Özet kalitesi ölçülmedi; istemler gerçek modelle hiç çalıştırılmadı.
  - Açıklama, maddeler ve terim tanımları modelin sözüdür. Kod yalnızca alıntının ve terimin transkriptte geçtiğini denetler.
  - Terim denetimi sözcüğün başına bakar; ekli biçimleri kaçırmamak için seçildi, bu yüzden benzer başlayan başka bir sözcüğü de kabul edebilir.
  - Saklanan ayrıntılı özet arayüzden yeniden üretilemez; başarısız bölüm öyle kalır.

## 2026-12-28: Ayrıntılı özetin iyileştirilmesi, `summary-v3` (Görev 44)
- **`summary-v2` denemesi:** Görev 43'ün özeti aynı gün kullanıcının Chrome'unda gerçek modelle bir kez üretildi (pilot biyoloji videosu, 6 bölüm, başarısız bölüm yok). Denemeyi Claude (sohbet) tarayıcı üzerinden yaptı ve metni altyazıyla karşılaştırdı. **Tek video, tek çalıştırma; sistemli ölçüm değildir.**
  - **İyi yanlar:** Eski özetten çok daha bilgi verici. Karşılaştırılan bilgilerde (1977, 350-400 °C ve 150 °C, prokaryot yapı, klorofil, oksijen, başka gezegenlerde yaşam) uydurma bulunmadı. Bölüme inme, zamana basınca oynatma ve videonun yerinde kalması çalıştı.
  - **Sorunlar:** Selamlama ve vedalaşma bölüm olmuş. Önemli bilgiler atlanmış (9:19-16:33 arası yedi dakika dört cümle; oksitlenen maddelerin adları, oksidasyonun tanımı, bir istisna ve karşılaştırmanın iki maddesi yok). Altı alıntıdan üçü konuyu desteklemiyor. "Bu bölümde ... ele alınmaktadır" kalıbı sürüyor. Özet arayüzden yeniden üretilemiyor.
- **Ne yapıldı (istem `summary-v3`; `summary_v2_*` dosyaları duruyor):**
  - Bölümler yalnızca ders içeriğini kapsar; içerikten önceki ve sonraki transkript blokları hiçbir bölüme verilmez. Kapanışın yeri (`content_end`) geçerli bir blok etiketi değilse yok sayılır. Üst sınır 10 bölüm; uzun ve yoğun kısımların bölünmesi istenir.
  - Model önce bölümün bilgilerini listeler (`facts`), sonra hepsini içeren açıklamayı yazar. Liste yalnızca çalıştırma kaydına yazılır.
  - Ders içeriği olmayan bölüm özetten çıkar (`has_content: false`; başarısız bölümden ayrıdır). Yazılabilen hiç bölüm yoksa istek hata verir, hiçbir şey saklanmaz.
  - Alıntı için 3 aday istenir; transkriptte bulunan ilki kullanılır, soru cümlesi yalnızca başka bulunan aday yoksa seçilir.
  - Yasak kalıp geçen açıklamalar ve soruyla biten alıntılar kayıtta işaretlenir; metin değiştirilmez. Çalıştırma kaydı sürümü 12.
  - İstemlerdeki örnekler fizikten uyduruldu; biyoloji videosunun içeriği kullanılmadı.
- **Ne yapıldı (yeniden üretme):** `POST /api/videos/{video_id}/summary` gövdesinde `regenerate: true`. Yeni özet ancak üretim başarılı olunca eskisinin yerine geçer; aynı anda gelen ikinci istek model çağırmaz. Özetin sonunda, önce onay isteyen "Özeti yeniden çıkar" düğmesi var.
- **Ne yapıldı (görünüm):** Geniş ekranda bölümün zamanı başlığın solunda.
- **Nasıl doğrulandı:**
  - `pytest` geçti (911 test, sahte modelle), `npm test` (14), `npm run typecheck` ve `npm run build` geçti.
  - Görünmez (headless) Chrome'da geçici veritabanı ve elle yazılmış özetle 1440 ve 390 pikselde onay, vazgeçme, bekleme, hata ve başarı durumları denendi (üretim yanıtı taklit edildi). Hata sonrası ve üretim sırasında eski özet sayfada kaldı.
- **Tahmini kullanım (aynı 25 dakikalık video, 8 bölüm):** 9 çağrı, yaklaşık 25 bin girdi ve 7 bin çıktı token; liste fiyatıyla yaklaşık 0,008 USD. Girdi, `summary-v2` çalıştırmasının gerçek sayılarından hesaplandı (o çalıştırma: 7 çağrı, 19.352 girdi, 1.877 çıktı); çıktı varsayımdır.
- **Bilinen sınırlar:**
  - `summary-v3` gerçek modelle çalıştırılmadı; yukarıdaki sorunları giderdiği gösterilmedi. Özet kalitesi ölçülmedi.
  - Dersin nerede başlayıp bittiğine model karar verir; yanlış karar verirse o kısım özete girmez. Atlanan bloklar kayıtta `skipped_blocks` alanındadır.
  - Yasak kalıp ve soru işareti denetimleri biçime bakar; alıntının konuyu gerçekten desteklediğini göstermez.

## 2026-12-28: Özeti kısa parçalardan, bilgi bilgi kurma, `summary-v4` (Görev 45)
- **`summary-v3` denemesi:** Aynı gün gerçek modelle bir kez üretildi (pilot biyoloji videosu; 5 çağrı, 19.812 girdi ve 2.268 çıktı token, 33 saniye). Sonucu Claude (sohbet) altyazıyla karşılaştırdı. **Tek video, tek çalıştırma; sistemli ölçüm değildir.**
  - **Düzelenler:** Selamlama, duyuru ve vedalaşma gitti; "Bu bölümde ... ele alınmaktadır" kalıbı yok; "Kısaca" konuyu gerçekten söylüyor; iki tepkime, gece gündüz sürme, hidrojen sülfür ve amonyak özete girdi.
  - **Sorunlar:** (1) Bilgi yanlışı: kemosentez yapan bakterilerle beslenen karides, yengeç, midye ve deniz yıldızı, kemosentetik canlı diye yazılmış; `summary-v2`'de doğruydu. (2) Üç alıntıdan ikisi yarım; "kemosentezde oksijen açığa" olumsuzluğu dışarıda bıraktığı için anlamı ters çeviriyor. (3) 25 dakika yalnızca üç bölüm, her biri 7 dakikadan uzun. (4) Nitrit, demir, kükürt, oksidasyonun tanımı, "inorganik maddeler enerji vermez" kuralının istisnası ve 21:09-24:44 arasındaki sorular yok. (5) "Akılda kalsın" maddeleri açıklamanın tekrarı.
- **Tanı (çalıştırma kaydından):**
  - Taslak yalnızca 4 bölüm önerdi; kod bölüm birleştirmedi. İlki (0:32-2:04) yalnızca duyuru olduğu için doğru biçimde çıkarıldı. Kapanış (1484) doğru ayrıldı.
  - Nitrit, demir ve kükürt bilgi listesinde vardı, yazarken kayboldu. Oksidasyonun tanımı, istisna ve sondaki sorular listeye hiç girmedi, çıkarırken kayboldu.
  - Karides bilgisi listede doğruydu ama iki maddeye bölünmüştü ve ikincisi "Bu canlılar arasında" diye başlıyordu; yanlış yazarken oluştu.
  - Yarım alıntılarda model tam ama altyazıyla birebir aynı olmayan cümleler verdi ("çıkmaz", altyazıda "çıkmıyormuş"); kod uymayan son sözcükleri kırpıp kalanı gösterdi.
- **Ne yapıldı (üretim, istem `summary-v4`; eski istem dosyaları duruyor):**
  - **Pencereler (kod):** Transkript yaklaşık 3 dakikalık pencerelere ayrılır; her blok tam bir pencerededir. Önceki pencerenin son bloğu yalnızca bağlam olarak verilir.
  - **Bilgi çıkarma (pencere başına 1 çağrı):** Her bilgi tek başına anlaşılan bir cümle ve altyazıdan alıntısı. Alıntı kodla aranır; bulunamayan bilgi düşmez, işaretlenir.
  - **Düzenleme (1 çağrı):** Model yalnızca numaralı bilgileri görür, 4-10 bölüme ayırır, başlıkları ve "Kısaca"yı yazar. Hiçbir yere konmayan bilgiyi kod, zamanı en yakın bölüme ekler. Uydurma numaralar yok sayılır.
  - **Yazma ve denetim (bölüm başına 2 çağrı):** Açıklama yalnızca bölümün bilgilerinden yazılır. Sonra cümleler altyazıyla karşılaştırılır; "çelişiyor" ya da "altyazıda yok" denen cümle çıkarılır. İki cümleden az kalırsa bilgi listesi gösterilir. **Bu denetim de bir model değerlendirmesidir, kesin sayılmaz.**
  - **Alıntı:** Yalnızca en az 6 sözcüklü, soru olmayan ve altyazıda cümle sonu noktalamasıyla biten alıntı gösterilir; yoksa alıntı gösterilmez. Noktalamasız altyazıda cümle sonu kodla bilinemez, bu durum işaretlenir.
  - Pencere ve bölüm çağrıları aynı anda en çok 4 tane yapılır. Çalıştırma kaydı sürümü 13; her çağrıda pencere ya da bölüm numarası var.
- **Görevde yazmayan üç karar:** Yazma çağrısı başarısız olan bölümde de bilgi listesi gösterilir. Bilgi çıkarılamayan pencerenin zaman aralığı özetin sonunda bir satırla söylenir. Açıklamada aynen geçen "Akılda kalsın" maddesini kod atar.
- **Ne yapıldı (saklama ve ekran):** Şema değişmedi; yeni alanlar özetin JSON'ında. v2 ve v3 özetleri açılmaya devam ediyor. Bekleme cümlesi yenilendi, zaman aşımı 5 dakikadan 10 dakikaya çıktı.
- **Nasıl doğrulandı:**
  - `pytest` geçti (950 test, sahte modelle), `npm test` (14), `npm run typecheck` ve `npm run build` geçti. Koşut çağrıların token sayılarının karışmadığı, dört çağrı gerçekten aynı anda sürerken test edildi.
  - Pilot videonun gerçek altyazısında (model çağrısı olmadan) 50 blok 8 pencereye ayrıldı, her blok tam bir pencerede. `summary-v3`'ün iki yarım alıntısı yeni ölçütle eleniyor.
  - Görünmez (headless) Chrome'da geçici veritabanı ve elle yazılmış özetle bilgi listesine düşen bölüm, eksik aralık satırı, bekleme cümlesi ve v2 özeti denendi.
- **Tahmini kullanım (aynı 25 dakikalık video, 80-120 bilgi, 8-10 bölüm):** 25-29 çağrı, 52-60 bin girdi ve 12-18 bin çıktı token; liste fiyatıyla yaklaşık 0,015-0,02 USD; 1-1,5 dakika. Bilgi sayısı ve çıktı uzunluğu varsayımdır.
- **Bilinen sınırlar:**
  - `summary-v4` gerçek modelle çalıştırılmadı; yukarıdaki sorunları giderdiği gösterilmedi. Özet kalitesi ölçülmedi.
  - Kod, çıkarılan bilginin bir bölüme girdiğini denetler; modelin altyazıdaki her bilgiyi çıkardığını ya da yazarken hiçbirini atlamadığını denetlemez. Modelin "tekrar" saydığı bilgi de yanlışlıkla birleştirilmiş olabilir (kayıtta `merged_facts`).
  - "Kısaca" metni, kavram tanımları ve bilgi listesinin kendisi denetlenmez. Bilgi yanlış çıkarıldıysa, madde listesine düşen bölümde yanlış bilgi görünebilir.
  - Alıntının yalnızca sonu denetlenir; cümlenin başından sözcük eksik olabilir.
  - Çok uzun videolarda bölüm sayısı 10'da kaldığı için bölüm başına bilgi artar.

## 2026-12-28: `summary-v4` denemesi, sonuç: kabul edilmedi
- **Ne yapıldı:** `summary-v4` gerçek modelle bir kez çalıştırıldı (pilot biyoloji videosu, 72 saniye, 10 bölüm; 29 çağrı, 60.230 girdi ve 14.728 çıktı token, liste fiyatıyla yaklaşık 0,018 USD). Denemeyi Claude (sohbet) kullanıcının Chrome'unda yaptı ve metni altyazıyla karşılaştırdı. **Tek video, tek çalıştırma; sistemli ölçüm değildir.**
- **Düzelenler:** Alıntıların sonu kesilmiyor, ama cümlenin ortasından başlayan alıntı var (ör. 3:07). Oksidasyon ve 21:09 sonrası özete girdi.
- **Sorunlar:**
  - Yanlış bilgi: "Güneş ışığı olmayan yerlerde besin üretimi yoktur."
  - Anlamsız cümle: "Keçi ve inek gibi canlılar, sağlam temellerle yolumuza örnek olarak verilebilir."
  - Bölümler arasında çok tekrar var.
  - Nitrit, demir ve kükürt eksik.
  - Cümle denetimi bu hataları yakalamadı.
- **Çalıştırma kaydında görülenler:**
  - Denetim bütün bölümlerde çalıştı ve yalnızca iki cümle çıkardı. Biri altyazıya uygundu (karides, yengeç, midye ve deniz yıldızının kemosentez yapan bakterilerle beslendiği); ötekinin gerekçesi de cümlenin doğru olduğunu söylüyor.
  - Nitrit, demir ve kükürt bilgi olarak çıkarılmıştı; düzenleme adımında model bu bilgiyi yanlışlıkla başka bir bilginin tekrarı saydı ve bilgi düştü.
  - Model 119 bilginin 58 tanesini hiçbir bölüme koymadı; bunları kod zamana göre yerleştirdi.
  - Anlamsız cümlenin kaynağı videonun başındaki tanıtım kesiti; altyazıda da bozuk geçiyor.
- **Sonuç:** `summary-v4` kabul edilmedi, özet deneysel durumda. Sıradaki adım özet için ayrı bir model denemek (yapılmadı).

## 2026-12-28: Özet için ayrı model ve tek çağrılı akış, `summary-v5` (Görev 46)
- **Neden:** `summary-v4` kabul edilmedi; kaydı her ara adımın yeni hata eklediğini gösterdi (düzenleme nitriti düşürdü, denetim doğru cümleyi sildi, yazma aynı bilgileri tekrarladı). Ayrıca OpenAI `gpt-4o-mini`'yi 14 Ocak 2027'de kapatıyor (https://developers.openai.com/api/docs/deprecations); özetin bu tarihten sonra da çalışması için yeni bir model gerekiyor.
- **Karar (kullanıcı):** Yalnızca özet için ayrı model denenecek. Soru üretimi, konu çıkarma, destek kontrolü ve ana deney `gpt-4o-mini`'de kalıyor.
- **Ne yapıldı (model):** Yeni ayarlar `SUMMARY_MODEL` (varsayılan `gpt-6-luna`) ve `SUMMARY_REASONING_EFFORT` (varsayılan `medium`). Yeni modellerin istek kuralları farklı: çıktı sınırı `max_completion_tokens` ile verilir ve akıl yürütme tokenlarını da kapsar (32.000), `temperature` yalnızca `none` düzeyinde gönderilir. `gpt-4o-mini` isteğinin gövdesi değişmedi; değişiklikten önceki baytlar testte sabit. Kayda akıl yürütme düzeyi ve token sayısı eklendi (sürüm 14).
- **Ne yapıldı (akış):** Transkriptin tamamı bir kez verilir, özet tek yanıtta yazılır. Pencere, bilgi numarası, düzenleme ve cümle denetimi adımları kaldırıldı. İstem, videonun başındaki tanıtım kesitlerini, bölümler arası tekrarı ve kısaltılmış listeleri açıkça yasaklar.
- **Ne yapıldı (alıntı):** Alıntının yalnızca sonu değil başı da cümle sınırında olmalı; altyazıya birebir uymayan (kırpılan) alıntı gösterilmez. Aynı cümle birden çok yerde geçiyorsa bölümün içindeki geçiş seçilir.
- **Ne yapıldı (karşılaştırma betiği):** `backend/tools/ozet_karsilastir.py` aynı istemi birden çok video ve modelle çalıştırıp her biri için okunaklı bir dosya yazar. Varsayılan kuru çalıştırmadır.
- **Nasıl doğrulandı:**
  - `pytest` geçti (938 test, sahte modelle; v4'ün testleri kaldırıldı), `npm test` (14), `npm run typecheck` ve `npm run build` geçti.
  - İki pilot videonun (biyoloji, tarih) kuru çalıştırması yapıldı; transkriptlerin ikisi de önbellekte. `gpt-6-luna` ve `gpt-6.2-sol` ile 4 çağrı, üst sınır toplam 0,73 USD (`gpt-6-luna` video başına en çok 0,018, `gpt-6.2-sol` 0,35 USD).
- **Bilinen sınırlar:**
  - **Yeni modeller ve `summary-v5` gerçek çağrıyla denenmedi.** İstek kuralları OpenAI belgesinden alındı; belge iki model için `temperature` ve JSON biçimi ayrıntısını tek tek yazmıyor.
  - Açıklama, maddeler ve tanımların doğruluğunu denetleyen bir adım yok. Özet kalitesi ölçülmedi.
  - Fiyatlar betikte 28 Aralık 2026 tarihiyle sabittir; fiyat değişirse elle güncellenir.

## 2026-12-28: Özet modeli kararı ve alıntı düzeltmesi, `summary-v5.1` (Görev 47)
- **Karşılaştırma:** `backend/tools/ozet_karsilastir.py` gerçek çağrıyla bir kez çalıştırıldı (istem `summary-v5`, iki pilot video, iki model). Dört özeti altyazılarla Claude (sohbet) karşılaştırdı.

| | `gpt-6-luna:medium` | `gpt-6.2-sol:medium` |
|---|---|---|
| Biyoloji: süre, ücret | 41,6 sn, 0,0042 USD | 29,5 sn, 0,0429 USD |
| Tarih: süre, ücret | 43,3 sn, 0,0046 USD | 50,0 sn, 0,0664 USD |
| Bulunan bilgi yanlışı | 1 (tarih): "Haçlılar, yardım istedikleri Bizans'a saldırıp..."; yardımı isteyen Bizans'tı | bulunmadı |
| Altyazıda olmayan ek | "VII. Louis" (altyazıda yalnızca "Fransa Kralı 7.") | "Bizans'ın yanında savaşan" Gürcü ve Ermeni kuvvetleri (altyazı yalnızca yenildiklerini söylüyor) |
| Önemli eksik | Malazgirt'in tarafları ve sonucu; biyolojide yengeç ve midyenin kemosentetik bakterilerle beslendiği | bulunmadı |
| Alıntı gösterilen bölüm | biyoloji 6/6, tarih 5/9 | biyoloji 3/6, tarih 6/11 |

- **Ortak gözlem:** `summary-v2`-`v4`'te eksik kalan nitrit, demir, kükürt ve oksidasyon tanımı iki modelde de var; metinler akıcı, tanıtım kesiti özete girmemiş.
- **Karşılaştırmanın sınırları:** Model başına video başına tek çalıştırma; sistemli ölçüm değil. Karşılaştırmayı tek değerlendirici olarak bir yapay zekâ yaptı, model adları gizli değildi. "Bulunmadı" yanlış ya da eksik olmadığını kanıtlamaz.
- **Karar (kullanıcı onayıyla):** Özet için `gpt-6.2-sol`, `medium`. Özet video başına bir kez üretildiği için ücret farkı kabul edildi. `gpt-6-luna` `SUMMARY_MODEL` ile seçilebilir.
- **Ne yapıldı (alıntı):** `gpt-6.2-sol` 17 bölümün 7'sinde hiç aday vermedi. Yeni istem `summary-v5.1` her bölüm için 2-3 aday ister; boş liste yalnızca bilgiyi söyleyen tam cümle yoksa verilir, kişi ya da unvan tanıtan cümle ilk aday olmaz. İstemin geri kalanı `summary-v5` ile aynı; eski dosyalar duruyor. En az sözcük sayısı 6'dan 5'e indi ("İstanbul'da bir Latin krallığı kuruyorlar" tam cümle olduğu hâlde elenmişti). Öteki alıntı denetimleri aynı.
- **Ne yapıldı (güvenlik):** `.env.example`'da gerçek anahtar olmadığını denetleyen test eklendi; hata iletisi dosyanın içeriğini göstermez.
- **Nasıl doğrulandı:** `pytest` (951 test, sahte modelle), `npm test` (14) ve `npm run typecheck` geçti.
- **Bilinen sınırlar:** `summary-v5.1` gerçek çağrıyla denenmedi; alıntı sayısını artırdığı gösterilmedi. Özetin doğruluğunu denetleyen bir adım yok.

## 2026-12-28: Paylaşım modu, 2-3 kişilik geçici deneme (Görev 48)
- **Neden:** Prototip birkaç tanıdığa açılıp yorum alınacak. Uygulamada giriş yoktu; adresi bilen herkes OpenAI ücreti doğurabilirdi. Ayrıca uzun süren istekleri tünel kesebilir. Kalıcı yayın değildir; kullanım [paylasim.md](paylasim.md).
- **Ne yapıldı (erişim):** `SHARE_MODE` açıkken `/health`, davet kodu girişi ve alıştırma okuma dışındaki her istek erişim çerezi ister. Kod adresin `#` sonrasında durur; çerezde kod değil, ondan türetilen imza vardır (7 gün). Kod değişince eski çerezler geçersizdir. Kod boş ya da kısaysa sunucu başlamaz.
- **Ne yapıldı (arka plan işleri):** `POST /api/jobs` işi sıraya koyup hemen döner, arayüz 2,5 saniyede bir sorar. Tek işçi, işler sırayla. Sayfa yenilenince süren iş yeniden bulunur. Arayüz paylaşım kapalıyken de bu yolu kullanır. Var olan `POST /api/videos` ve `POST /api/sets` duruyor.
- **Ne yapıldı (sınırlar, yalnızca paylaşım modunda):** Günde 10 yeni özet, 10 yeni soru seti, en çok 60 dakikalık video, en çok 5 bekleyen iş. Destek kontrolü ve yeniden özet çıkarma kapalı. Sayılar yeni `daily_usage` tablosunda (şema sürümü 4; var olan veriler değişmez).
- **Ne yapıldı (dışarıya açık yollar):** Backend 127.0.0.1'de kalır; Next.js yalnızca altı yolu aktarır, backend aynı listeyi ayrıca denetler. Hata metinlerinden yerel yol ve iç ayrıntı çıkarıldı.
- **Ne yapıldı (betik):** `paylas.ps1` ayrı veritabanıyla backend'i, arayüzü ve tüneli başlatır, davet bağlantısını yazar, Ctrl+C'de yalnızca kendi süreçlerini kapatır. `-Yerel` tünelsiz, `-AyniKod` önceki kodla.
- **Görevde yazmayan kararlar:** Paylaşım modunda `POST /api/videos`, `POST /api/videos/{id}/summary` ve `POST /api/sets` 403 verir; yoksa günlük sınır atlanabilirdi. Soru isteğinde yalnızca arayüzün gönderdiği seçenekler kabul edilir. Çalıştırma kayıtları deneylerinkine karışmasın diye `backend/data/paylasim-runs/` altına yazılır.
- **Nasıl doğrulandı:**
  - `pytest` (990 test, sahte modelle), `npm test` (20), `npm run typecheck` ve `npm run build` geçti.
  - `paylas.ps1 -Yerel` ve sahte bir `cloudflared` ile tünelli yol, sahte OpenAI sunucusuyla çalıştırıldı. Görünmez (headless) Chrome'da davet, yanlış kod, özet, sayfa yenileme, iki soru üretim biçimi, onay, çerezsiz alıştırma, uzun video ve "yarıda kaldı" iletisi denendi; gerçek YouTube oynatıcısı güvenlik başlıklarıyla açıldı. Kapalı yolların 404 verdiği `curl` ile görüldü.
  - Dolu port, eksik `cloudflared`, süreçlerden birinin durması ve Ctrl+C denendi; geride süreç kalmadı.
  - Denemede bulunan hata: Türkçe Windows'ta büyük-küçük harf duyarsız eşleştirme "I" harfini tanımadığı için `-AyniKod` geçerli kodu reddediyordu; düzeltildi.
- **Bilinen sınırlar:**
  - **Gerçek tünel, gerçek model ve başka bir cihaz ya da telefon denenmedi.** Betik penceresini çarpıdan kapatmak denenmedi.
  - İşler bellektedir; sunucu yeniden başlarsa süren iş kaybolur.
  - Bağlantıyı bilen herkes aynı yetkiyle girer; kim ne yaptı kaydı yoktur. Sınırlar iş sayısını sınırlar, tutarı değil.

## 2026-12-28: Next.js güvenlik güncellemesi (Görev 49)
- **Neden:** Kurulu `next@16.3.8` için `npm audit` kritik uyarı verdi. Bizi ilgilendireni, görsel iyileştirme adresinde (`/_next/image`) kimlik doğrulamasız uzaktan kod çalıştırma (GHSA-2464-fhr4-w9xw); bu adres `next start` ile davet kodu olmadan erişilebilirdi. Paylaşım gerçek tünelle açılmadan önce bulundu.
- **Ne yapıldı:** `next` 16.5.3'e yükseltildi; `package.json`'da başka paket değişmedi. Görsel iyileştirme paylaşımdan bağımsız kapatıldı. `paylas.ps1` artık derlemeden önce paketleri denetliyor: yüksek ya da kritik açık varsa durur; denetim yapılamadıysa bunu yazıp durur, yalnızca bu durum `-DenetimsizDevam` ile geçilir.
- **Nasıl doğrulandı:**
  - `npm audit --omit=dev` 0 uyarı; `npm test` (20), `npm run typecheck`, `npm run build` ve `pytest` (990 test) geçti.
  - Betiğin üç durumu denendi: ağ hatası (durdu; seçenekle devam etti), eski paket dosyasıyla kritik uyarı (seçenekle de durdu), temiz.
  - `paylas.ps1 -Yerel` sahte modelle: `/_next/image` 404, çerezsiz `/api/videos` 401, davet bağlantısı çalıştı. Dört ekran görünmez (headless) Chrome'da 1440 ve 390 pikselde açıldı, YouTube oynatıcısı yüklendi.
- **Bilinen sınırlar:** Denetim yalnızca bilinen açıkları ve arayüz paketlerini kapsar; Python paketleri denetlenmez. Gerçek tünel hâlâ denenmedi.

## 2026-12-28: Paylaşım betiği Tailscale Funnel'a geçti (Görev 50)
- **Cloudflare denemesinin sonucu:** `paylas.ps1` gerçekten çalıştırıldı. Geçici tünel açıldı, ama adres kullanıcının Chrome'unda `ERR_CERT_AUTHORITY_INVALID` verdi ve telefondan da girilemedi. Büyük olasılıkla ağ düzeyinde engel; kesin nedeni araştırılmadı. Tailscale Funnel boş denemede geçerli sertifikayla yanıt verdi.
- **Ne yapıldı:** `-Tunel tailscale|cloudflare` (varsayılan `tailscale`; Cloudflare yolu değişmedi). Derlemeden önce Tailscale'in kurulu, bağlı ve girişli olduğu denetlenir; var olan bir serve / funnel ayarı varsa dokunulmaz, betik durur. Funnel ön planda ve yalnızca 127.0.0.1:3000 için açılır. Kapanışta gerçekten kapandığı denetlenir; kalan ayar varsa yalnızca o kapatılır, kapatılamazsa kırmızı uyarı ve elle kapatma komutu yazılır. Uygulamanın korumaları değişmedi.
- **Yolda bulunan:** `tailscale funnel status` düz metin olarak, ön planda açık bir Funnel varken "No serve config" yazdı; aynı anda `--json` Funnel'ı gösteriyordu. Betik bu yüzden JSON okur. Açık Funnel 3000 portuna bakarken `-Yerel` deneme de internete açılacağı için betik bu durumda da durur (görevde yoktu, eklendi).
- **Nasıl doğrulandı:**
  - `pytest` (996 test), `npm test` (20) ve `npm run typecheck` geçti.
  - Sahte `tailscale` komutuyla: kurulu değil, servis yanıt vermiyor, giriş yok, bağlı değil, çevrimdışı, var olan ayar (web ve TCP), Funnel kapalı (açma bağlantısı yazıldı), başarı, arayüzün çökmesi, kapanışta ayarın kalması, kapatılamaması ve denetlenememesi. Her denemeden sonra portlar boştu ve süreç kalmadı. Cloudflare yolu sahte `cloudflared` ile yeniden çalıştırıldı.
  - İkinci başlatmada adres aynıyken eski kod ve eski çerez 401 aldı. `X-Forwarded-Proto: https` ile çerez `Secure`; bu başlık taklit edildiğinde erişim değişmedi. Tailscale'in başlığı kendisinin yazdığı 1.106.6 kaynak kodunda görüldü.
  - `-Yerel` sahte modelle: dört ekran 1440 ve 390 pikselde açıldı, oynatıcı yüklendi.
  - Bu denemeler betiğin, portu (3100) ve veri klasörü değiştirilmiş kopyasıyla yapıldı; çünkü kullanıcının boş Funnel denemesi açıktı ve 3000'e bakıyordu. Asıl betik gerçek Tailscale'de yalnızca bu ayarı görüp durmasına kadar çalıştırıldı.
- **Bilinen sınırlar:** Betik gerçek Funnel ile açılıp kapatılmadı; telefondan erişim denenmedi. Pencere çarpıdan kapatılırsa kapanış denetimi çalışmaz.

## 2026-12-29: Ana deney üretimine hazırlık (Görev 51)
- **Neden:** OpenAI `gpt-4o-mini` modelini 14 Ocak 2027'de kapatıyor. Danışman 144 sorunun 8–12 Ocak'ta üretilmesini 29 Aralık'ta onayladı. Üretim bir kez yapılabileceği için kaydı eksiksiz olmalı. Bu görevde gerçek üretim yapılmadı, etiket atılmadı.
- **Ne yapıldı (model sürümü):** Her model çağrısının kaydına yanıtın bildirdiği `response_model` ve `system_fingerprint` yazılıyor; kesilen, boş ve yapısı bozuk yanıtlarda da, yanıt gelmediyse null. Kayıt sürümü 15. OpenAI'a giden istek ve API yanıtları değişmedi.
- **Ne yapıldı (denetimler):** `--calistir`, kod `ana-deney-uretim` etiketindekiyle aynı değilse, commit'lenmemiş ya da izlenmeyen üretim kodu varsa, paylaşım modu açıksa ya da API anahtarı boşsa başlamıyor. Etiketten sonraki belge commit'leri engel değil.
- **Ne yapıldı (kayıt):** Kuru çalıştırma çıktısı commit, etiket, istem ve transkript özetleri, ayarlar, paket sürümleri ve her denetimin sonucunu tek başına gösteriyor. Etiket, paket sürümleri, transkript özeti ve görülen model sürümleri sonuç dosyasına; transkript özeti dışındakiler üretim zamanlarıyla birlikte `uretim-ozeti.md`'ye yazılıyor.
- **Ne yapıldı (beklenmeyen model):** Yanıtı `gpt-4o-mini` dışında bir model verirse yanıt saklanıyor, üretim sonraki istekten önce duruyor.
- **Yolda bulunan (körleme):** Üretim konsolu soru metni gösterebiliyordu: tekrar olarak atılan sorunun uyarısı sorunun metnini taşıyordu, istek doğrulama ve beklenmeyen hata metinleri de içerik taşıyabilirdi. Betik artık bunları metinsiz yazıyor; ayrıntı sonuç dosyasında ve çalıştırma kaydında duruyor.
- **Görevde yazmayan karar:** `--eksik` ile sürdürmede önbellekteki transkript ilk çalıştırmadakinden farklıysa üretim durur; yoksa iki koşul farklı metinle üretilebilirdi.
- **Nasıl doğrulandı:**
  - `pytest` geçti (1032 test). Etiket denetimleri geçici, gerçek bir git deposunda sınandı.
  - Uçtan uca: deponun geçici kopyasında, etiketten sonra bir belge commit'i varken, sahte ağ katmanı, sahte gömme ve sahte transkriptlerle 12 video üretildi (156 çağrı). Tekrar eden soru konsola metinsiz yazıldı. Kopyada koda bir satır eklenince betik istek atmadan durdu.
  - Kuru çalıştırma gerçek önbellekle yapıldı: 12 transkript önbellekte. 13 denetimin 3'ü geçmedi (etiket yok, etiketle karşılaştırılamadı, bu görevin değişiklikleri commit'lenmemiş); bu aşamada beklenen sonuç.
- **Bilinen sınırlar:** Gerçek OpenAI yanıtıyla denenmedi. OpenAI `system_fingerprint` döndürmezse alan null kalır. Beklenmeyen modelden sonra `--eksik` ile sürdürme engellenmez, karar kullanıcınındır; saklanan yanıtın model sürümü sonuç dosyasında ve özette görünür.

## 2026-12-29: Değerlendirme yönergesi v2 donduruldu (Görev 52)
- **Neden:** Danışman 29 Aralık 2026 tarihli geri bildiriminde taslağın bu hâliyle dondurulabileceğini yazdı ve bunun üretimden önce yapılmasını istedi. Böylece yönergenin ana deney sorularına göre değişmediği gösterilebilir.
- **Ne yapıldı (yönerge):** Yalnızca sürüm satırı ve Bölüm 7'nin ilk paragrafı değişti. Kural eklenmedi, kural metni değişmedi. Dondurulan metin, 19 Aralık taslağının 20 Aralık'taki son hâlidir (`acc51f9`); danışmanın incelediği depo hâlinde (`02cf895`) yönerge bununla aynıydı.
- **Ne yapıldı (özetler):** `evaluation/guide_freeze.py` iki SHA-256 değerini tutuyor ve denetliyor: yönerge dosyası `4c968c99959f…`, Excel'deki "Yönerge" ve "Yazım maddeleri" sayfalarının hücre içeriği `902ea1c10e9f…` (tam değerler protokolde). Biri değişirse testler hata veriyor, değerlendirici dosyası üretilmiyor.
- **Görevde yazmayan kararlar:** Aynı denetim üçüncü puanlayıcının dosyasını üreten `subset.py`'ye de eklendi. Excel'e ve anahtara yazılan yönerge özeti artık satır sonları LF'ye çevrilerek hesaplanıyor; yoksa git dosyayı CRLF ile çıkarınca protokoldeki değerden farklı görünürdü. Bugünkü dosyada değer aynıdır.
- **Kitap okuması yapılmadı:** "s. 67–68" atfı dondurma tarihinde proje öğrencisi tarafından kitaptan doğrulanmamıştır; Claude ikincil kaynaklardan kontrol etmiştir. Okuma sonrasında sayfa numarası farklı çıkarsa yönerge metni değiştirilmez, düzeltme tarihli bir not olarak protokole eklenir. Kuralla çelişen bir şey bulunursa danışmana sorulur. Proje öğrencisi bölümü 20 Ocak 2027'den önce okumayı planlıyor.
- **Nasıl doğrulandı:** `pytest` geçti (1038 test). Değiştirilmiş yönerge kopyasıyla ve sayfayı üreten kod değiştirilerek dosya üretiminin durduğu, CRLF'li kopyada özetlerin aynı kaldığı sınandı.
- **Bilinen sınırlar:** Özet hücre içeriğini kapsar, yazı tipi ve sütun genişliği gibi görünüm ayarlarını kapsamaz. `--yonerge` ile verilen başka bir dosya denetlenmez.

## 2026-12-29: Üretim etiketi, etiketteki kuru çalıştırma ve paket taraması (Görev 53)
- **Etiketler:** Kullanıcı `yonerge-v2` ve `ana-deney-uretim` etiketlerini attı ve gönderdi. İkisi de `5594cad` commit'inde.
- **Kuru çalıştırma:** Kullanıcı `experiment/ana_deney.py` betiğini bu etikette, `--calistir` olmadan ve depo dışındaki bir çıktı klasörüyle çalıştırdı. 13 denetimin hepsi geçti; 12 videonun transkriptlerinin hepsi önbellekte. Tahmin: 36 API isteği, yaklaşık 156 model çağrısı, yaklaşık 0,14 USD. OpenAI isteği atılmadı, gerçek üretim yapılmadı.
- **Sonraki adım:** Gerçek üretimden hemen önce (8–12 Ocak 2027) kuru çalıştırma bir kez daha yapılacak.
- **Python paket taraması:** Claude (sohbet) 29 Aralık'ta temiz bir Linux ortamında `backend/requirements.txt` için `pip-audit` çalıştırdı. İki pakette bilinen açık bulundu: `chromadb` 1.5.9 (PYSEC-2026-311, 3813, 3814, 3815) ve dolaylı bağımlılık `orjson` 3.13.0 (PYSEC-2026-4403, 4404, 4405, 4406). İkisi için de listelenen düzeltilmiş sürüm yok. Danışman bu taramayı paylaşım modunun yeniden açılması için istedi.
- **Bilinen sınırlar:** Tarama, kullanıcının bilgisayarında kurulu paketleri değil, `requirements.txt`'in o gün çözdüğü sürümleri denetledi. Üretimden önce paket değiştirilmeyecek. Paylaşım modu yeniden açılmadan önce tarama tekrarlanacak ve bu açıkların uygulamayı etkileyip etkilemediği değerlendirilecek.

## 2026-12-29: Üretim tarihi 29 Aralık'a alındı (Görev 54)
144 soru 8–12 Ocak 2027 yerine 29 Aralık 2026'da üretilecek; hazırlıklar erken tamamlandı ve bir sorun çıkarsa `gpt-4o-mini` kapanmadan önce daha fazla zaman kalması isteniyor. Karar proje öğrencisinindir: danışman 8–12 Ocak tarihlerini belirlemişti, yeni tarih kendisine üretimden önce bildirilmedi ve onayı alınmadı. Model, istem, ayarlar, videolar, üretim kodu (`ana-deney-uretim` etiketi) ve yeniden üretim kuralı değişmedi; kayıt soru üretiminden önce protokole yazıldı.

## 2026-12-29: Ana deney soruları üretildi (Görev 55)
- **Ne yapıldı:** Kullanıcı üretimden hemen önce kuru çalıştırmayı yineledi (13 denetimin hepsi geçti), sonra `experiment/ana_deney.py --calistir` ile gerçek üretimi yaptı. Başlangıç 18.46, bitiş 19.04; tek çalıştırma, `--eksik` gerekmedi. HEAD commit `7d6fb80`, üretim etiketi `ana-deney-uretim` (`5594cad`).
- **Sonuç:** 144 konudan 140'ında soru üretildi: tam transkript 69 (3 boş yanıt), RAG 71 (1 geçersiz yanıt). Eksikler protokol gereği yeniden üretilmeyecek, analizde "üretilemeyen konu" sayılacak. Bu sayılar soru kalitesi hakkında bilgi vermez.
- **Model sürümü:** 156 çağrının hepsinde `gpt-4o-mini-2024-07-18`. İki farklı `system_fingerprint` döndü (144 ve 12 çağrı); hangi çağrılara ait oldukları puanlama bitene kadar kayıtlar açılmadığı için incelenmedi.
- **Saklama:** Sonuç dosyaları depo dışında. Özetleri `docs/bulgular/ana-deney/uretim-ozeti.md` dosyasında. Gizli bilgi uyarısı yok.
- **Körleme:** Sonuç dosyaları ve üretimin yazdığı `backend/runs` kayıtları puanlama bitene kadar açılmayacak.
- **Tarih:** Üretim, danışmanın belirlediği 8–12 Ocak 2027'den önce yapıldı; kayıt protokolün "Değişiklikler" bölümünde.
