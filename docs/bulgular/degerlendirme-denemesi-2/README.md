# Değerlendirme denemesi 2

Deneme etiketlemesi için üretilen değerlendirici dosyaları. Pilot 2'nin `questions-v3` sonuçlarından (6 video × 2 koşul) "anahtar yanlış" (A) kuralıyla ve değerlendirme yönergesinin metniyle yeniden üretildi (2026-11-25).

Dosyalar ve yönerge 30 Kasım 2026'da, açılış görüşmesiyle birlikte WhatsApp üzerinden değerlendiricilere ayrı ayrı iletildi; teslim en geç 10 Aralık 2026; anlaşmazlıkların tartışması yazılı olarak yapılıyor: en öğretici 24 anlaşmazlık, iki değerlendiricinin gerekçelerini ve ortak kararlarını yazacağı bir listeyle 3 Aralık 2026'da kendilerine iletildi (teslim 16 Aralık 2026); ortak kararı değerlendiriciler verir, proje öğrencisi puan vermez. Değerlendiriciler puanlamayı 1–2 Aralık 2026'da tamamlayıp dosyalarını teslim etti.

**Not:** Bir değerlendiricinin S005 sorusunda 'anahtar yanlış' (A) işaretiyle çelişen cevaplanabilirlik puanı (2), değerlendiricinin talimatıyla proje öğrencisi tarafından yönergeye uygun olarak 1'e düzeltildi; başka hiçbir hücre değiştirilmedi.

- Soru: 69. Üretilemeyen konu: 3. Eksik çift: 0. 6 video × 2 koşul × 6 konu = 72 konunun 3'ünde soru üretilemedi.
- Tohum: 20261125.
- İstem sürümü: questions-v3.
- Yönerge: `docs/degerlendirme-yonergesi-v1.md`, SHA-256 `5dad86252b148682840cbfce7e93240655c07c266ac39df0f571c4bb3c8eff74`. Bu değer değerlendirici dosyalarının "Yönerge" sayfasının başında (ilk 12 karakter) ve anahtarda (`guide`) yazılıdır.
- Video bilgisi: `docs/bulgular/degerlendirme-denemesi-1/video-bilgisi.json` (altısı otomatik altyazı, İngilizce iki dilli).

Kullanılan komut (`backend` klasöründen):

```
python -m evaluation.export --girdi "../docs/bulgular/pilot-2/pilot-2-*.json" --video-bilgisi ../docs/bulgular/degerlendirme-denemesi-1/video-bilgisi.json --tohum 20261125 --istem-surumu questions-v3 --cikti <depo-dışı-klasör>/degerlendirme-denemesi-2 --anahtar-cikti <depo-dışı-klasör>/degerlendirme-denemesi-2/anahtar
```

Transkriptler yerel önbellekten okundu; YouTube'a istek atılmadı.

Çıktılar: `degerlendirici-A.xlsx`, `degerlendirici-B.xlsx` (içerik ve sıra aynı) ve `anahtar/anahtar.json`. **Değerlendirici dosyaları ve anahtar depoya girmez:** anahtar koşul bilgisi taşır, değerlendirici dosyaları tam transkript içerir. Dosyalar depo dışındaki bir klasördedir; export depo içine yazmayı reddeder. Kullanım adımları: [backend/evaluation/README.md](../../../backend/evaluation/README.md).

## Deneme raporu

[deneme-raporu.md](deneme-raporu.md): tartışmadan önceki etiketlerle `evaluation/trial_report.py` çıktısı (ölçüt bazında uyum, kappa ve AC1, en çok ayrışılan ölçüt, yazım maddeleri bazında ayrışma, kabul edilebilirlik, puanlama süresi). Soru metni, soru kimliği, koşul ve hedef Bloom düzeyi içermez; depoya kopyalanmadan önce gizli bilgi için tarandı. Soru kimliği ve metni içeren ek dosya (`deneme-raporu-ek.xlsx`) depo dışında kalır.
