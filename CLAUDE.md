# Video Soru Üretici — Claude için proje bağlamı

Bu bir üniversite bitirme projesidir. Geliştirici öğrencidir ve ilerlemeyi danışman hocasına aşama aşama göstermesi gerekir. Kullanıcıyla **Türkçe** konuş.

## Proje nedir
YouTube ders videosu bağlantısından zaman damgalı transkript çıkaran, transkriptten özet ve **kaynağı gösterilebilir, doğrulanabilir** sorular üreten bir web uygulaması. Sorular resmî sınav için değil, alıştırma ve hızlı tanı içindir. Her soru videonun ilgili anına bağlanır ve öğretmen onayından geçer.

## Araştırma soruları ve deney tasarımı
- **AS1:** Türkçe ders videolarında RAG ile seçilen bağlam, transkriptin tamamını vermeye göre üretilen soruların kalitesini (kabul edilebilir soru oranı, kaynağa dayalılık) artırıyor mu?
  - Başarı ölçütü: RAG koşulunda kabul edilebilir (0–1 yazım hatası) soru oranı en az %70 ve tam transkript koşulundan yüksek.
- **AS2:** Bloom yönlendirmeli istem, soruların hedeflenen Bloom düzeyine uyumunu ne ölçüde sağlıyor?
  - Başarı ölçütü: uyum en az %60, değerlendiriciler arası Cohen's kappa en az 0,60.
- **AS3:** Öğrenciler sistemi ve soruları kullanılabilirlik, açıklık ve yararlılık açısından nasıl değerlendiriyor?
  - Başarı ölçütü: ortalama SUS en az 68; açıklık ve yararlılık ortalaması 5 üzerinden en az 3,5.
- **Deney:** 6 alandan ikişer, 12 video × 2 koşul (RAG / tam transkript) × Bloom'un 6 düzeyinden birer soru = 144 soru. İki koşulda aynı model (GPT-4o-mini) ve aynı istem.
- **Değerlendirme:** iki kör değerlendirici, Cohen's kappa; 10 öğrenciyle SUS. Ayrıntı: `docs/yol-haritasi.md` (Plan güncellemesi, 2026-10-31).

## Önce oku
- `docs/02-teknik-mimari.png`: veri akışı (video → transkript → sabit boyutlu bölütleme → dizin → konu ve Bloom düzeyine göre soru üretimi → otomatik denetim → öğretmen onayı), AS1 karşılaştırma koşulu ve sunum, uygulama, değerlendirme katmanları
- `docs/01-literatur-degerlendirmesi.docx`: her tasarım kararının literatür gerekçesi
- `docs/yol-haritasi.md`: aşamalar
- `docs/ilerleme-gunlugu.md`: biten aşamaların kaydı

## Teknoloji kararları (değiştirme, önce sor)
- Backend: Python, FastAPI. Kod `backend/app` altında, testler `backend/tests` altında.
- Transkript: `youtube-transcript-api`, altyazı yoksa Whisper large-v3 yedeği (Aşama 3).
- LLM: OpenAI GPT-4o-mini. Yalnızca ayrıntılı özetin modeli ayrıdır (`SUMMARY_MODEL`, varsayılan `gpt-6.2-sol`; `SUMMARY_REASONING_EFFORT`, varsayılan `medium`). API anahtarı `.env` içinde, koda ve commit'e asla yazılmaz.
- Vektör DB: ChromaDB, gömme modeli BGE-M3. Kuyruk ve önbellek: Celery + Redis.
- Frontend: React / Next.js (Aşama 12).
- Video dili Türkçe ağırlıklıdır. Soruları ve istemleri Türkçe üret.

## Çalışma kuralları
1. **Aşama aşama ilerle.** Aynı anda yalnızca tek bir aşamaya çalış. Aşamayı yol haritasından al, kapsamın dışına çıkma.
2. **Her iş bitince:** testleri çalıştır (`cd backend && pytest`), `docs/ilerleme-gunlugu.md` dosyasına kaydı ekle (ne yapıldı, nasıl doğrulandı, bilinen sınırlar), sonra değişen dosyaları ve her değişikliğin ne işe yaradığını kullanıcıya sade Türkçeyle anlat.
3. **Commit ve push yapma.** Commit'i kullanıcı değişiklikleri inceledikten sonra kendi mesajıyla atar. Commit mesajı önerme.
   - Eski commit'ler yeniden yazılmaz: rebase, amend ya da force push yapılmaz. Eski önekli mesajlar olduğu gibi kalır.
4. **Test yaz.** Dış servis çağrılarını (YouTube, OpenAI) testlerde sahte nesnelerle taklit et.
5. **Gizli bilgi:** `.env`, API anahtarı ve kişisel veri commit'lenmez.
   - Çalıştırma kayıtları (`backend/runs/`) `docs/bulgular`'a kopyalanmadan önce gizli bilgi için taranır (API anahtarı, yetki başlığı, parola/token, `.env`, e-posta, yerel dosya yolu).
   - Kopyalamadan önce istek bağlantılarındaki YouTube paylaşım kodu (`si=...`) temizlenir.
   - Daha önce commit'lenmiş eski dosyalara dokunulmaz; geçmiş yeniden yazılmaz.
   - Anahtar ve değerlendirici dosyaları puanlama bitene kadar depoya girmez (depo herkese açık, körleme bozulur); analizden sonra anonimleştirilmiş etiketler ve anahtar yayımlanır.
6. **Literatürle uyumlu kal:** her teknolojiyi bir sorunu çözdüğü ve etkisi ölçülebildiği için ekle. Ana karşılaştırma RAG / tam transkripttir (AS1); ikisi de kodda seçilebilir olmalı. Sabit / anlamsal bölütleme, ham / temiz transkript, gömme modeli ve yeniden sıralama ikincil deneylerdir: kodda seçilebilir kalabilirler, ama varsayılan sabit boyutlu bölütleme ve temiz transkripttir. İkincil deneyler ana deneylerden önce yapılmaz.
7. **Anlaşılır ol:** kullanıcı öğrencidir. Yaptığın değişikliği kısa ve sade Türkçeyle açıkla, kod yorumlarını Türkçe yaz.
8. **Kendi başlatmadığın süreçleri asla kapatma** (uvicorn, `npm run dev` vb.). Port doluysa oradaki süreci durdurma: kullanıcıya söyle ya da başka bir port kullan. Yalnızca kendi başlattığın süreci, komut satırını kontrol ederek kapat.
9. **Ana deney istemi (questions-v3, topics-v1, bloom_levels.json) ve ayarları donduruldu; git etiketi istem-v3-ana-deney. Bu dosyalar değiştirilmez.** `backend/tests/test_ana_deney_dondurma.py` bunu denetler.
10. **20 Ocak 2027'ye kadar yeni özellik eklenmez.** Ana deney üretimi 29 Aralık 2026'da `ana-deney-uretim` etiketindeki kodla (`5594cad`) yapıldı (danışman 8–12 Ocak 2027'yi belirlemişti; `gpt-4o-mini` 14 Ocak'ta kapanıyor). Üretim yinelenmez, etiket taşınmaz.
11. **Üretim çıktıları kapalıdır (körleme):** üretimin çıktı klasörü (`ana-deney-cikti`), yedeği ve `backend/runs` puanlama bitene kadar açılmaz, listelenmez, içinde arama yapılmaz, özetlenmez (Claude Code dahil). Yalnızca soru metni içermeyen `uretim-ozeti.md` okunabilir.
12. **Değerlendirme yönergesi v2 donduruldu (2026-12-29, git etiketi `yonerge-v2`, `5594cad`) ve değiştirilmez:** `docs/degerlendirme-yonergesi-v2.md` ile ondan üretilen "Yönerge" ve "Yazım maddeleri" sayfaları. `evaluation/guide_freeze.py` özetleri denetler; fark varsa testler hata verir, değerlendirici dosyası üretilmez. Beklenen özetler değiştirilerek sorun geçilmez.

## Sık kullanılan komutlar
```
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload     # http://localhost:8000/docs
pytest

cd frontend
npm install
npm run dev                       # http://localhost:3000 (backend ayrıca çalışmalı)
npm run typecheck
npm test                          # lib/*.test.mjs, Node'un kendi test aracı
```

## Şu anki durum
**Backend (Aşama 0, 1, 2, 5, 6 tamamlandı):** iskelet, FastAPI, `POST /api/transcript`, LLM soyut katmanı (`services/llm.py`), ham/temiz transkript seçimi, `POST /api/summary` ve RAG'siz taban çizgisi olarak `POST /api/questions` (istem `questions-v1`; yapı denetimi, alıntı doğrulaması `services/quotes.py`, tekrar ayıklama, sabit tohumlu seçenek karıştırma; seçeneklerin tamamı aynı birimle sayı ya da yılsa karıştırılmaz, küçükten büyüğe sıralanır). Aşama 3 (Whisper yedeği, WER) ve Aşama 4 (bölümleme) ertelendi; ~30 sn'lik bloklama (`services/chunking.py`) Aşama 4'te yeniden kullanılacak. Özet konu zamanlarında blok etiketi kontrolü var (`start_verified`: modelin verdiği değer isteme verilen blok etiketlerinden biri mi; değer değiştirilmez); konunun videoda gerçekten o anda başladığı doğrulanmıyor. Testler: `pytest` → 1038 test.

**Aşama 7a (RAG altyapısı): kısmen.** Sabit boyutlu parçalar (`services/chunking.py`, `fixed-150-30`), BGE-M3 gömme katmanı (`services/embeddings.py`), ChromaDB dizini ve erişim (`services/retrieval.py`); soru üretimine 7b'de bağlandı.

**Aşama 7b (RAG soru üretimine bağlandı): kısmen.** `POST /api/questions` isteğinde `context_mode` (`full` / `rag`) verilirse konu başına bir soru `questions-v2` ile üretilir (Aşama 8'den beri `questions-v3`; `services/topic_questions.py`); iki koşulda aynı istem, tek fark bağlam. Verilmezse eski `questions-v1` davranışı. Kayıt sürümü 6 (`topic_generation`). İki koşulun ilk işlerlik denemesi yapıldı (docs/bulgular/asama-7b-kosul-denemesi-1.md); kalite ölçülmedi.

**questions-v4 (2026-11-04):** Pilot 1 bulgularına göre açıldı; `/api/questions` isteğinde `prompt_version` ile seçilir (yalnızca `context_mode` ile), varsayılan `questions-v3`, kayıt sürümü 10 (`per_topic[].skip_reason`, `per_topic[].truncated`). Konu tabanlı soru üretiminde yanıt `QUESTION_MAX_TOKENS` (1000) ile sınırlı; kesilen konu `invalid`. Pilot 1 eki ve Pilot 2 altı videoyla tamamlandı (2026-11-04, `docs/bulgular/pilot-2/`). Ana deney istemi `questions-v3` olarak donduruldu (git etiketi `istem-v3-ana-deney`, c0c68cd); `questions-v4` kullanılmayacak.

**Hafta-3 (2026-11-10):** Video seçim kuralı `docs/video-secim-kurali.md`; seçim betiği `docs/bulgular/video-secimi/secim.py` 17 Kasım 2026'da çalıştırıldı, sonuç `secim.json` depoda. Ana deney istemi ve ayarları `test_ana_deney_dondurma.py` ile korunuyor. Değerlendirme paketinde "Tanıma hatası kaynaklı mı" işareti, video bilgi dosyası (altyazı türü, iki dilli) ve bunlara göre duyarlılık / alt grup analizleri var.

**Değerlendirme paketi (2026-11-05):** `backend/evaluation/` kör değerlendirme dosyalarını hazırlar, uyumu ve AS1/AS2 analizini hesaplar (kullanım: `backend/evaluation/README.md`). Gerçek etiketle çalıştırılmadı. Üçüncü puanlayıcı alt kümesi (36 soru; puanlayıcı 2026-12-02'den beri bölümden Gürkan Kolaylı, alan farkı sınırlılık olarak raporlanır) için seçim kuralı docs/alt-kume-secim-kurali.md, betikler evaluation/subset.py ve evaluation/validity.py (bootstrap güven aralığı ve Gwet AC1 ile); gerçek anahtarla çalıştırılmadı. Anahtar, değerlendirici ve alan öğretmeni dosyaları depo içine yazılamaz. Yönerge docs/degerlendirme-yonergesi-v2.md (29 Aralık 2026'da donduruldu, kural 12; üçüncü puanlayıcı okuması 18–19 Aralık 2026'da yapıldı; olumsuz kök kuralındaki "s. 67–68" atfını proje öğrencisi kitaptan henüz doğrulamadı, 20 Ocak 2027'den önce okuyacak: farklı çıkarsa yönerge değil protokol notu değişir, çelişki varsa danışmana sorulur; Excel'in Yönerge sayfasına, Bölüm 4 tablosu "Yazım maddeleri" sayfasına yazılır; deneme v1 ile üretildi); 'anahtar yanlış' (A) kuralı 2026-11-25'te puanlamadan önce eklendi, AS1'de kuralsız sonuç ek olarak verilir. Deneme raporu: evaluation/trial_report.py (en çok ayrışılan ölçüt, madde bazında ayrışma, puanlama süresi). Deneme etiketlemesi 1–2 Aralık 2026'da yapıldı; rapor docs/bulgular/degerlendirme-denemesi-2/deneme-raporu.md.

**Ana deney üretimi:** protokol docs/ana-deney-protokolu.md, betik experiment/ana_deney.py (kuru çalıştırma varsayılan; --calistir ile gerçek üretim). **Üretim 29 Aralık 2026'da bir kez, `ana-deney-uretim` etiketindeki kodla (`5594cad`) yapıldı:** 144 konudan 140'ında soru üretildi (tam transkript 69, RAG 71); eksikler yeniden üretilmez, analizde "üretilemeyen konu" sayılır. 156 çağrının hepsinde `gpt-4o-mini-2024-07-18`. Soru kalitesi henüz ölçülmedi; puanlama Bahar döneminde. Özet: `docs/bulgular/ana-deney/uretim-ozeti.md`. `--calistir` için istem ve ayar özetleri, etiket (kod aynı, commit'lenmemiş ya da izlenmeyen dosya yok; sonradan atılan belge commit'i engel değil), paylaşım modunun kapalı ve anahtarın dolu olması denetlenir. Her çağrının `response_model` ve `system_fingerprint` değeri kaydedilir (kayıt sürümü 15); model `gpt-4o-mini` ile başlamıyorsa yanıt saklanır ve üretim durur. Konsola soru, konu ya da alıntı metni yazılmaz; betiğe yeni `print` eklenirse bu korunur (`console_error`, `ConsoleLog`).

**Konu çıkarma (topics-v1):** `POST /api/topics` videodan birbirinden farklı, videonun farklı bölümlerini kapsayan konular çıkarır (`services/topics.py`, varsayılan 6); `context_mode` verilip `topics` verilmezse `/api/questions` konuları buradan alır. Konu metni "Başlık: açıklama"; kayıt sürümü 7. Gerçek videoda denenmedi.

**Aşama 8 (Bloom yönlendirmeli istem): kısmen.** `context_mode` verilmiş isteklerde istem `questions-v3`: her konuya bir hedef Bloom düzeyi eşlenir ve isteme yalnızca o düzeyin tanımı ile örnek sorusu konur (`services/bloom.py`, `app/prompts/bloom_levels.json` = `docs/bloom-istem-protokolu.md`). Eşleme istekte `bloom_levels` ile ya da 6 konuda video_id tohumuyla; 6 dışı konuda `bloom_levels` zorunlu. Modelin `reasoning` metni yalnızca kayıtta. Gerçek videoda denenmedi, düzey uyumu ölçülmedi.

**Transkript önbelleği:** Başarıyla çekilen transkript `backend/transcripts/` altında saklanır (`services/transcript_cache.py`, git dışında; ayar `TRANSCRIPT_CACHE`); aynı video ve dil listesi için YouTube'a gidilmez. YouTube engeli (`IpBlocked` / `RequestBlocked`) 503 ve ayrı mesaj verir; kayıtta `metrics.transcript_source` ve hata türü `youtube_blocked`, kayıt sürümü 8.

**Aşama 14 (izleme ve günlükleme): kısmen, kayıt tarafı tamam.** Özet ve soru istekleri `backend/runs/` altına kaydediliyor (`services/runs.py`, git dışında; `services/metrics.py`). Kayıtta aşama bazlı süre (`metrics.stages`), her model çağrısının süresi, model adı ve token sayıları (`metrics.llm_calls`), atılan soru sayıları (`metrics.dropped`) var; hatalı istekler `-error` kaydı olarak yazılıyor (`error`: status_code, kind, detail, stage; gizli bilgi ve `si=` temizlenir). `record_version` 4. API yanıtı değişmedi. Gerçek çalıştırmada elle doğrulandı (2026-10-20, `docs/bulgular/asama-14-gercek-calistirma-1.md`; tek çalıştırma). Yok: maliyet hesabı (fiyat kullanıcıdan gelecek, kayda yazılmıyor), kayıtları görme/özetleme aracı; günlük (logging) yapılandırması bakılmadı.

**Aşama 12 (web arayüzü): yeni görünüm (2026-12-28, Görev 41).** Dört ekran `docs/tasarim/`'a göre: `/` (bağlantı formu, video listesi), `/video/[videoId]` (özet, konular, soru üretimi), `/onay`, `/alistirma/[token]`. Ortak parçalar `frontend/components/` (üst menü, YouTube oynatıcısı, `ui.module.css`), renk değişkenleri `app/globals.css`; tasarım yalnızca açık temadır. Taban çizgisi arayüzden kalktı, `/api/questions`'ta duruyor. **Aşağıdaki 12a-12f maddeleri geçmiş kaydıdır; o bileşenler (`summary-result`, `question-card`, `questions-section`, `health-status`) silindi.** Tarayıcı doğrulamasının ayrıntısı `docs/yol-haritasi.md`'de.
- 12a: `frontend/` altında Next.js (App Router, TypeScript) iskeleti, ana sayfada `/health` sağlık göstergesi; backend'de yalnızca `http://localhost:3000` kaynağına izin veren CORS. Tarayıcıda gözle doğrulandı.
- 12b: ana sayfada YouTube bağlantısı formu ve `POST /api/summary` çağrısı. İstek kodu `frontend/lib/api.ts`, tarayıcıdaki bağlantı denetimi `frontend/lib/youtube.ts` (backend'deki `extract_video_id` ile aynı kurallar).
- 12c: başarılı özet yanıtı okunaklı bir sonuç kartında (`frontend/app/summary-result.tsx`); konu başlıkları dakika:saniye zamanlarıyla, başlık videoyu o saniyeden açar; blok etiketi olmayan zamanın yanında "(doğrulanamadı)" işareti, kartın altında koddaki durumla uyumlu not. Zaman/bağlantı yardımcıları `frontend/lib/format.ts`. Tarayıcıda gözle doğrulandı (zaman bağlantısının doğru saniyeyi açtığı denenmedi); konu zamanları çalıştırmadan çalıştırmaya değişiyor.
- 12d: özet kartının altında ayrı "Soruları üret" düğmesi `POST /api/questions` çağırır (`frontend/app/questions-section.tsx`). Her soru bir kart (`frontend/app/question-card.tsx`): seçenek seçilmeden doğru cevap görünmez; seçilince doğru/yanlış, açıklama, kaynak alıntısı, "alıntı transkriptte bulundu/bulunamadı" ve videoyu o saniyeden açan kaynak süresi çıkar. Kaynağı doğrulanamayan sorular gizlenmez, ayrı görünür. Tarayıcıda kısmen doğrulandı.
- 12e: "Soruları üret" yanında varsayılan kapalı onay kutusu; işaretliyse istek `check_support: true` ile gider. Kartta model değerlendirmesi yalnızca şık seçildikten sonra, alıntının altında, renk + simge + metinle gösterilir; "kontrol edilmedi" ve "kontrol edilemedi" ayrı mesajlar. Kontrol kapalıyken görünüm 12d ile aynı. Tarayıcıda kısmen doğrulandı.
- 12f (2026-11-17): "Soruları üret" yanında üretim biçimi seçimi: Konu + Bloom, RAG (varsayılan; `context_mode: "rag"`, `count: 6`), Konu + Bloom, tam transkript (`context_mode: "full"`, `count: 6`) ve taban çizgisi (12d isteği). `prompt_version` gönderilmez (backend varsayılanı `questions-v3`). Kartta "Bloom: <düzey>" etiketi (hedef düzey) ve konunun başlık kısmı; sonuçta koşul · istem sürümü, "6 konudan N'i için soru üretildi" ve soru üretilmeyen konu notu. Bu istekte zaman aşımı 300 sn. Taban çizgisi görünümü değişmedi. `npm run typecheck` geçti; gerçek istekle ve tarayıcıda denenmedi.

**Aşama 13 (öğretmen onayı ve öğrenci alıştırması): kısmen (2026-12-28).** Kayıtlar SQLite'ta (`services/store.py`, ayar `APP_DB`, varsayılan `backend/data/uygulama.db`, git dışında). Şema sürümü 4 (`daily_usage`: paylaşım modunun günlük sayıları); geçişler `_MIGRATIONS` içinde sırayla ve tek işlemde. Şema değişecekse var olan sürüm değiştirilmez, yenisi eklenir. `decisions` tablosuna yalnızca satır eklenir; geri alma da yeni satırdır.
- **Uç noktalar:** `/api/videos` (`routers_videos.py`; özet bir kez üretilip saklanır, başlık YouTube oEmbed'den), `POST /api/videos/{video_id}/summary` (eski biçimli özeti olan videoya ayrıntılı özet), `/api/sets` ve kararlar (`routers_sets.py`), `POST /api/sets/{id}/practice` ve `GET /api/practice/{kod}` (`routers_practice.py`).
- **`/api/sets` ve `/api/videos` neden `/api/questions` ve `/api/summary`'den ayrı:** ana deney betiği `/api/questions`'ı kullanır; eski uç noktalar saklamaz ve davranışları değişmez. Böylece deney soruları onay ekranına düşmez, körleme bozulmaz. Aynı nedenle yeni uç noktalar seçilen ve yedek deney videolarını 409 ile reddeder (`routers_common.py`, liste `secim.json`'dan).
- **Alıştırma yanıtına set kimliği, karar ya da sayı alanı eklenmez:** set kimliğini bilen onay ekranını açabilir. Öğrencinin cevabı ve puanı sunucuya gitmez. Doğru cevap yanıtın içindedir (not verilmeyen alıştırma, kabul edildi).
- Oynatıcının üstüne içerik konmaz; alıştırmada oynatıcı cevaptan önce hiç yüklenmez.
- **Oynatma kuralı (Görev 42):** kullanıcı bir zamana bastıysa video o andan oynar (`playFrom`); yalnızca soru değiştiyse oynamaz (`hold`). Kod `components/youtube-player.ts`.
- Kullanıcının Chrome'unda gerçek veriyle denendi (2026-12-28). Gerçek üretim iki koşulda da çalıştı; RAG tek çalıştırma (`questions-v3`, 6 konudan 6 soru, 5 alıntı doğrulandı). Soru kalitesi ölçülmedi.
- Yok: soru metnini düzenleme, kalıcı giriş sistemi. Uygulama yerelde: paylaşım modu dışında öğrenci bağlantısı yalnızca aynı bilgisayarda açılır; SUS için kalıcı çözüm gerekir.

**Paylaşım modu ve arka plan işleri (2026-12-28, Görev 48): geçici deneme için, kalıcı yayın değil. Ana deney üretimi bitene ve `uretim-ozeti.md` depoya girene kadar `paylas.ps1` çalıştırılmaz.** Kullanım ve riskler `docs/paylasim.md`, başlatma `paylas.ps1` (ASCII, PowerShell 5.1; Türkçe Windows'ta harf duyarsız `-match` "I" harfini kaçırır, `-cmatch` kullan).
- **İşler:** Arayüz özet ve soru üretimini her durumda `POST /api/jobs` ile başlatır, `GET /api/jobs/{id}` ile izler (`routers_jobs.py`, `services/jobs.py`: bellekte, tek işçi; `frontend/components/use-job.ts`). İş, var olan `create_video` / `create_detailed_summary` / `create_set` işlevlerini çağırır. Sunucu yeniden başlarsa işler kaybolur.
- **Paylaşım (`SHARE_MODE`, varsayılan kapalı; `app/share.py`):** davet kodu, imzalı çerez, izinli yol listesi, günlük sınırlar. Dışarıya açılacak yeni bir yol hem `share.py`'ye hem `frontend/next.config.ts`'ye eklenir (test eşitliği denetler). Bu modda doğrudan üretim uç noktaları 403 verir ki sınırlar atlanmasın.
- **Tünel (Görev 50):** varsayılan Tailscale Funnel (ön planda, `--bg` yok; kapanışta denetlenir), `-Tunel cloudflare` seçilebilir (gerçek denemede sertifika hatası verdi). Tailscale durumu yalnızca `--json` ile okunur: düz metin ön plandaki Funnel'ı göstermez. Betiğin Tailscale yolu sahte `tailscale` komutuyla denendi, gerçek Funnel ile denenmedi.
- `-Yerel` ile bile 3000 portu dışarıya açık olabilir: denemeden önce `tailscale funnel status --json` ile bak.

**Ayrıntılı özet (2026-12-28, Görev 43-47, istem `summary-v5.1`): iki pilot videoda denendi, sistemli ölçülmedi.** `services/detailed_summary.py`; transkriptin tamamı bir kez verilir, model bütün özeti tek yanıtta yazar. Kod yalnızca biçimi denetler: başlangıç etiketi ve sıra, alıntının altyazıda başı ve sonu kesilmemiş tam cümle olarak geçmesi (kırpılmış alıntı gösterilmez; noktalamasız altyazıda `quote_boundary: "unknown"`), terimin altyazıda geçmesi. Açıklama, maddeler ve tanımların doğruluğu denetlenmez.
- **Model ayrı:** `/api/videos` uç noktaları `get_summary_llm` kullanır; soru, konu, destek kontrolü ve ana deney `get_llm` (GPT-4o-mini) ile kalır. `reasoning_effort` verilmeyen isteğin gövdesi bayt bayt sabittir (`tests/test_llm.py`), değiştirme. Akıl yürüten modelde `max_completion_tokens` gider (akıl yürütme tokenları dâhil), `temperature` yalnızca `none` iken gönderilir.
- **Karşılaştırma betiği:** `backend/tools/ozet_karsilastir.py`; varsayılan kuru çalıştırma, `--calistir` ücretli. Transkript yalnızca önbellekten, çıktı depo dışına; ana deney ve yedek videolar reddedilir.
- **Saklama:** Kayıtlı özet `POST /api/videos/{video_id}/summary` gövdesinde `regenerate: true` ile yeniden üretilir; eskisi ancak başarıyla değişir. `summary_v2_*`, `v3_*`, `v4_*` ve `summary_v5_system/user` istemleri kullanılmıyor ama silinmez; o sürümlerin özetleri açılır (`facts`, `checked`, `gaps` yalnızca v4 kayıtları içindir; şemaya eklenen alanın varsayılanı olmalı). Çalıştırma kaydı sürümü 14.
- `/api/summary` ve `summary_*.txt` eski biçimdir, değişmedi; soru üretimi özetten etkilenmez (`topics-v1`).
- **Durum:** `summary-v2`, `v3` ve `v4` GPT-4o-mini ile birer kez denendi (tek video, sistemli ölçüm değil); `v4` kabul edilmedi. `summary-v5` iki pilot videoda `gpt-6-luna` ve `gpt-6.2-sol` ile birer kez denendi; kullanıcı `gpt-6.2-sol:medium`'u seçti (tablo: günlük, Görev 47). `gpt-6-luna` ayarla seçilebilir. `summary-v5.1` yalnızca alıntı isteğini değiştirir (bölüm başına 2-3 aday, en az 5 sözcük) ve gerçek çağrıyla denenmedi.

**Aşama 9 (otomatik doğrulama): kısmen.** Alıntı-cevap destek kontrolü ve kodla kontrol edilen soru yazım kuralları yapıldı. Destek kontrolü: `services/support_check.py`, istem `support-v1`. `check_support: true` iken alıntısı transkriptte bulunan her soru için ayrı bir model çağrısıyla alıntının doğru cevabı destekleyip desteklemediği sorulur (`destekliyor` / `kısmen` / `desteklemiyor`; kodun verdiği `kontrol edilmedi` / `kontrol edilemedi`). Varsayılan kapalı. **Bu bir model değerlendirmesidir, kesin doğru değildir.**
- Üç deneme yapıldı (`docs/bulgular/asama-9-destek-kontrolu-1/2/3.md`); elle etiketler her seferinde model çağrısından önce commit'lendi, model tek çalıştırmayla etiketledi. Birleşik: sayıma giren 31 soruda 21 eşleşme. İsabet iddiası yok: tek etiketleyen, sorular bağımsız değil, tek çalıştırma.
- Soru yazım kuralları (2026-10-20, `services/writing_check.py`, `writing-rules-v1`, `docs/soru-yazim-hatalari.md`): Moore vd. (2023) 19 maddelik listesinin 11 maddesi (3, 4, 6, 9, 10, 11, 12, 14, 16, 17, 19) kodla kontrol ediliyor. Kurallar yalnızca işaretler; soru atılmaz, API yanıtı değişmez. Sonuç kayıtta `writing_check` alanında, `record_version` 5. Kurallar mevcut sorular üzerinde çalıştırılmadı, isabet ölçülmedi. 1, 2, 5, 8, 13, 18 model gerektiriyor; 7 ve 15 için Türkçede güvenilir kural bulunamadı.
- Anlamca benzer sorular (2026-10-31, `services/similarity.py`, `similarity-v1`): questions-v2 yolunda soru çiftleri BGE-M3 ile karşılaştırılıp eşiği geçenler yalnızca kayıtta işaretlenir (soru atılmaz). Eşik 0,80 (16 çiftlik ölçümle seçildi; pilot videolarda yeniden bakılacak; `docs/bulgular/asama-9-benzer-sorular-1.md`).
- Sadakat (faithfulness) ve Bloom kontrolleri yapılmadı.
- Sonraki adım: bir sonraki denemeden önce elle etiketleme ölçütü ikili olarak (doğrudan destekliyor / değil) önceden belirlenecek.
- **Maliyet notu:** `check_support: true` iken soru üretimine ek olarak doğrulanmış soru sayısı kadar OpenAI çağrısı yapılır (5 soru → en çok 5 ek çağrı). Çağrılar sırayla yapılır, yanıt süresi de buna göre uzar.

**Genelleme denemesi 1 yapıldı** (2026-10-17, `docs/bulgular/genelleme-denemesi-1.md`): 4 yeni video (matematik, edebiyat, python, ingilizce), 20 soru, 18'inin alıntısı transkriptte bulundu. İngilizce transkriptte "used to" 0, "yüz" 25 kez geçiyor; Python transkriptinde "guido One rossum", "mat plot lip" gibi yazımlar var. Soru kalitesi ve özet doğruluğu ölçülmedi.

**Yapılmayanlar:** Aşama 10, 11 ve 15; Aşama 3 ertelendi; Aşama 4, 7, 8, 9, 13 ve 14'ün eksik kısımları (yukarıda); konunun videoda gerçekten o anda başladığı doğrulanmıyor. Sıradaki işler iş-zaman planında (`docs/yol-haritasi.md`, Plan güncellemesi); kullanıcı seçer.

Windows notu: `python` komutu PATH'te değil; sanal ortam `backend\.venv` (`py -3.12 -m venv .venv` ile kuruldu), komutlar `.\.venv\Scripts\python.exe -m pytest` biçiminde çalıştırılır.

Plan 31 Ekim 2026'da Hafta-1 geri bildirimine göre güncellendi; ayrıntı docs/yol-haritasi.md'de.
