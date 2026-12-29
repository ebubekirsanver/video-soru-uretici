# Paylaşım modu (2-3 kişilik geçici deneme)

**Ana deney üretimi bitene ve uretim-ozeti.md depoya girene kadar bu betik çalıştırılmaz.**

Uygulamayı kendi bilgisayarınızdan birkaç tanıdığınıza açar. Bilgisayar kapanınca, uykuya geçince ya da betik durunca deneme de kapanır. **Kalıcı yayın değildir.**

## Başlatma

1. Bir kez: `winget install --id Tailscale.Tailscale`, giriş yapın, sonra yeni bir PowerShell penceresi açın. Funnel hesabınızda açık değilse betik açma bağlantısını yazar.
2. `npm run dev` ve `uvicorn` açıksa kapatın (3000 ve 8000 portları boş olmalı; betik onları kendisi kapatmaz).
3. Depo kökünde:

```powershell
powershell -ExecutionPolicy Bypass -File .\paylas.ps1
```

Betik önce paketleri denetler (aşağıda), sonra başlatır. Yaklaşık bir dakika sonra davet bağlantısı yazılır. Yalnızca güvendiğiniz kişilere gönderin.

| Seçenek | Ne yapar |
|---|---|
| (yok) | Tailscale Funnel ile açar, yeni davet kodu üretir; eski bağlantı ve eski çerezler geçersiz olur |
| `-AyniKod` | Önceki kodu kullanır. Tailscale adresi sabit olduğu için eski davet bağlantısı yine çalışır |
| `-Tunel cloudflare` | Tailscale yerine Cloudflare geçici tüneli; adres her seferinde değişir |
| `-Yerel` | Tünel açmaz; bağlantı yalnızca bu bilgisayarda çalışır (deneme için). Üretim yine ücretlidir |
| `-DenetimsizDevam` | Paket denetimi yapılamadıysa (ör. npm sunucusuna ulaşılamıyorsa) yine de başlatır. Bulunan bir açığı geçmez |

## Tünel

| | Tailscale Funnel (varsayılan) | Cloudflare geçici tüneli |
|---|---|---|
| Adres | Sabit: `https://<cihaz adı>.<ağ adı>.ts.net` | Her seferinde rastgele |
| Hesap | Gerekir (yalnızca size; ziyaretçiye gerekmez) | Gerekmez |
| Durum | Boş denemede geçerli sertifikayla yanıt verdi (2026-12-28) | 2026-12-28'de tünel açıldı, ama adres Chrome'da `ERR_CERT_AUTHORITY_INVALID` verdi ve telefondan da açılmadı. Büyük olasılıkla ağ düzeyinde engel; kesin nedeni araştırılmadı |

- **Tarayıcı sertifika uyarısı verirse devam etmeyin.** Bağlantının arasına başka biri girmiş olabilir; "yine de ilerle" demek davet kodunu ona verebilir. Bunu davet ettiğiniz kişilere de söyleyin.
- **Tailscale adresinde bilgisayarınızın adı görünür.** Adres sertifika kayıtlarında herkese açıktır; bağlantıyı bilmeyenler de adresi bulabilir. İçeriyi koruyan davet kodudur. Ad, Tailscale yönetim sayfasından değiştirilebilir.
- Betik başlarken Tailscale'de açık bir serve ya da funnel ayarı bulursa ona dokunmaz, ne olduğunu yazıp durur. Elle açtığınız bir `tailscale funnel` denemesi varsa önce o pencerede Ctrl+C yapın.

## Paylaşmadan önce paket denetimi

- Betik her başlatmada `frontend` klasöründe `npm audit --omit=dev --audit-level=high` çalıştırır. Yüksek ya da kritik açık varsa paylaşımı başlatmaz.
- Açık çıkarsa önce `npm audit fix` deneyin (`--force` kullanmayın). Yetmezse uyarıda yazan düzeltilmiş sürüme geçin; sonra `npm test`, `npm run typecheck` ve `npm run build` çalıştırın.
- **Neden eklendi:** Next.js 16.3.8'de, görsel iyileştirme adresinde (`/_next/image`) kimlik doğrulamasız uzaktan kod çalıştırma açığı bulundu ([GHSA-2464-fhr4-w9xw](https://github.com/advisories/GHSA-2464-fhr4-w9xw)). Bu adres `next start` ile açılır ve davet kodu istemez. 28 Aralık 2026'da 16.5.3 sürümüne geçildi; görsel iyileştirme de kapatıldı, adres 404 verir.
- Denetim yalnızca bilinen açıkları ve yalnızca arayüz paketlerini kapsar; Python paketleri denetlenmez.

## Durdurma

Betiğin penceresinde **Ctrl+C**. Betik yalnızca kendi başlattığı süreçleri kapatır. Pencereyi çarpıdan kapatmak yerine Ctrl+C kullanın; kapanış denetimi yalnızca o zaman yapılır.

Tailscale kullanıldıysa betik Funnel'ın kapandığını denetler ve yazar. Kapatamazsa kırmızı yazıyla bildirir. Kendiniz denetlemek için:

```powershell
tailscale funnel status --json
```

Çıktı `{}` ya da `null` ise açık bir şey yoktur. `--json` olmadan bakmayın: ön planda çalışan Funnel açıkken de "No serve config" yazabiliyor. Adresiniz hâlâ görünüyorsa: `tailscale funnel --https=443 off`, o da yetmezse `tailscale funnel reset` (bütün paylaşım ayarlarını siler).

## Ziyaretçi ne yapabilir

Özet çıkarır, soru üretir, onaylar, alıştırma çözer. Herkes aynı videoları ve setleri görür ve kararları değiştirebilir; kişiye özel hesap yoktur. Alıştırma bağlantısı (`/alistirma/...`) davet olmadan da açılır.

## Sınırlar

| Sınır | Değer | Ayar |
|---|---|---|
| Günlük yeni özet (herkes için toplam) | 10 | `SHARE_DAILY_SUMMARIES` |
| Günlük yeni soru seti (herkes için toplam) | 10 | `SHARE_DAILY_SETS` |
| Video süresi | 60 dakika | `SHARE_MAX_MINUTES` |
| Sırada bekleyen iş | 5 | (sabit) |

- Gün Türkiye saatine göre değişir. Kayıtlı özeti açmak haktan düşmez. Model çağrısı başladıktan sonra başarısız olan iş haktan düşer, çünkü ücreti doğmuş olabilir.
- Süre, altyazının bittiği andır; videonun gerçek süresi biraz daha uzun olabilir.
- Alıntı destek kontrolü ve "Özeti yeniden çıkar" kapalıdır. Ana deney videoları burada da reddedilir.
- Değer değiştirmek için betikten önce aynı pencerede: `$env:SHARE_DAILY_SETS = '5'`.

## Veriler nerede

Hepsi `backend/data/` altında ve git dışında: `paylasim.db` (videolar, setler, kararlar, günlük sayılar), `paylasim-runs/` (çalıştırma kayıtları), `paylasim-gunluk/` (sunucu günlükleri), `paylasim-kodu.txt` (davet kodu). Kendi `uygulama.db` dosyanız kullanılmaz. Altyazı önbelleği (`backend/transcripts/`) ve arama dizini (`backend/chroma/`) ortaktır. Denemeyi sıfırlamak için betik kapalıyken `paylasim.db` dosyasını silin; günlük sayılar da sıfırlanır.

## Bilinen riskler

- **Davet bağlantısı anahtardır.** Eline geçiren herkes girer. Şüphelenirseniz Ctrl+C yapıp yeni kodla başlatın.
- **Harcama:** Sınırlar iş sayısını sınırlar, tutarı değil. OpenAI hesabında ayrıca aylık harcama sınırı koyun.
- **Sunucu yeniden başlarsa** süren ve bekleyen işler kaybolur; ekran "İş yarıda kaldı, yeniden deneyin" der. Sekme kapatılıp yeniden açıldıysa bu yazı çıkmayabilir.
- **İşler sırayla yapılır.** İki kişi aynı anda üretirse ikincisi bekler. İlk soru üretimi, gömme modeli yüklendiği için daha uzun sürer.
- **Trafik başka bir şirketin ağından geçer.** Funnel'da şifre sizin bilgisayarınızda çözülür; Cloudflare geçici tünelinde Cloudflare'de çözülür ve sürekliliği garanti edilmez.
- **YouTube engeli:** Altyazılar sizin internet bağlantınızdan çekilir; çok sayıda yeni video YouTube'un sizi geçici olarak engellemesine yol açabilir.
- Doğru cevaplar alıştırma yanıtının içindedir; sınav için kullanılmaz.

## Dışarıya açık olanlar

Tünel yalnızca Next.js'i (3000) görür; backend 127.0.0.1:8000'dedir. Next.js yalnızca `/api/access`, `/api/jobs`, `/api/videos`, `/api/sets`, `/api/practice` ve `/health` yollarını aktarır; backend aynı listeyi ayrıca denetler (`backend/app/share.py`). `/docs`, `/openapi.json`, `/api/transcript`, `/api/questions`, `/api/summary` ve `/api/topics` dışarıdan 404 verir.

`/health`, `/api/access` ve alıştırma okuma dışındaki her istek erişim çerezi ister (7 gün, HttpOnly). Çerezde kod değil, ondan türetilen imza durur.
