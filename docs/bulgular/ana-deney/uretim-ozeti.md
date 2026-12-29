# Ana deney üretim özeti

Protokol: `docs/ana-deney-protokolu.md`. Commit: 7d6fb8067bc5aa8f456e057bbcfdb74439b8cfa0.

Sonuç dosyaları koşul bilgisi taşıdığı için puanlama bitene kadar depo dışındadır; bu özet değerleri dosyaların sonradan değişmediğini gösterir.

## Üretim ortamı

- Etiket: `ana-deney-uretim` (5594cadaf6d163310364ca07e2cf7ae29fe11f4f)
- Başlangıç: 2026-12-29T18:46:59+03:00
- Bitiş: 2026-12-29T19:04:36+03:00
- Sürümler: Python 3.12.5, openai 3.29.0, chromadb 1.5.9, sentence-transformers 6.2.0, torch 2.15.0, fastapi 0.143.0

## Yanıt veren model sürümleri

Bütün denemelerdeki model çağrıları (konu çıkarma dahil).

| response.model | system_fingerprint | Çağrı |
|---|---|---|
| gpt-4o-mini-2024-07-18 | fp_955e30f4c2 | 144 |
| gpt-4o-mini-2024-07-18 | fp_ad4bef9ef0 | 12 |

## Dosyalar

| Dosya | SHA-256 |
|---|---|
| biyoloji-MgsF9_Yi6es.json | `6c7b14bfee86f1bf106c83a6017d01fad8e90f667c518b36a3ccf2653c6706ce` |
| biyoloji-CGlI9jkyAoA.json | `97dbae0dd8b8f0604484b5c9ce0a06afbc95f117920974b3a131bb985fca2496` |
| tarih-rqE7llEveW0.json | `0cc9715cb95d142bc1f7044882f4d13a04fe03764d5bdb8c1173f0f7b8f0b973` |
| tarih-e9lyioMl2IU.json | `175b2684111e4d13ad6f1fee5877e5ab5e5cddd3025cf805fd5bb1e652d76045` |
| matematik-8yYTTcz4ABc.json | `e3074e98b5d10b7fefc296340773e12a340450c6a3790249415380acd11f1b10` |
| matematik-dTscAi0OV44.json | `90287d60d7aa48718e8361c774cbece442e37be9573032ceba48b8eb5eee64e9` |
| ingilizce-etx0hkEDDTM.json | `9b1da1bf704f82cbf13e96a06c4eef110301a98e7903aef5a48238dc3b55a486` |
| ingilizce-ZexYZLdpWSE.json | `3adad6a51588595a108fad0b8703b900b6bbbdd25c74714efc64164656a8cf45` |
| edebiyat-oa5cnDZmbKg.json | `8a61cbd3ee3f697c2fb436442551e516b571d3b2f67127fcae1b958c85aad930` |
| edebiyat-SsGhAZVczbE.json | `063c0379e6b67496c44ff7cc601153188e8e3e8b92e7533cf88f34ae8ceaa769` |
| python-EzHgbO1Cee4.json | `c94dbdef514d908b55a3ad91865f7916b8945b91c1c62bb74cd3ae7d99556f79` |
| python-DHL4n9myl4Y.json | `a1513c4703f52dfe3aea8d850c9751a975e921538a85d1478a4169dd2e9e760c` |

## Video-koşul sonuçları

| Alan | Video | Koşul | ok | empty | invalid | duplicate | Dönen soru |
|---|---|---|---|---|---|---|---|
| biyoloji | MgsF9_Yi6es | full | 6 | 0 | 0 | 0 | 6 |
| biyoloji | MgsF9_Yi6es | rag | 6 | 0 | 0 | 0 | 6 |
| biyoloji | CGlI9jkyAoA | full | 6 | 0 | 0 | 0 | 6 |
| biyoloji | CGlI9jkyAoA | rag | 6 | 0 | 0 | 0 | 6 |
| tarih | rqE7llEveW0 | full | 5 | 1 | 0 | 0 | 5 |
| tarih | rqE7llEveW0 | rag | 6 | 0 | 0 | 0 | 6 |
| tarih | e9lyioMl2IU | full | 6 | 0 | 0 | 0 | 6 |
| tarih | e9lyioMl2IU | rag | 6 | 0 | 0 | 0 | 6 |
| matematik | 8yYTTcz4ABc | full | 5 | 1 | 0 | 0 | 5 |
| matematik | 8yYTTcz4ABc | rag | 5 | 0 | 1 | 0 | 5 |
| matematik | dTscAi0OV44 | full | 6 | 0 | 0 | 0 | 6 |
| matematik | dTscAi0OV44 | rag | 6 | 0 | 0 | 0 | 6 |
| ingilizce | etx0hkEDDTM | full | 5 | 1 | 0 | 0 | 5 |
| ingilizce | etx0hkEDDTM | rag | 6 | 0 | 0 | 0 | 6 |
| ingilizce | ZexYZLdpWSE | full | 6 | 0 | 0 | 0 | 6 |
| ingilizce | ZexYZLdpWSE | rag | 6 | 0 | 0 | 0 | 6 |
| edebiyat | oa5cnDZmbKg | full | 6 | 0 | 0 | 0 | 6 |
| edebiyat | oa5cnDZmbKg | rag | 6 | 0 | 0 | 0 | 6 |
| edebiyat | SsGhAZVczbE | full | 6 | 0 | 0 | 0 | 6 |
| edebiyat | SsGhAZVczbE | rag | 6 | 0 | 0 | 0 | 6 |
| python | EzHgbO1Cee4 | full | 6 | 0 | 0 | 0 | 6 |
| python | EzHgbO1Cee4 | rag | 6 | 0 | 0 | 0 | 6 |
| python | DHL4n9myl4Y | full | 6 | 0 | 0 | 0 | 6 |
| python | DHL4n9myl4Y | rag | 6 | 0 | 0 | 0 | 6 |

Toplam soru: 140. Toplam token (bütün denemeler dahil): 810778.

## Gizli bilgi uyarıları (gizli_bilgi_uyarilari)

Üretimi durdurmayan desen eşleşmeleri; eşleşen metin yazılmaz. Dosyalar depoya kopyalanmadan önce ayrıca taranır.

Yok.
