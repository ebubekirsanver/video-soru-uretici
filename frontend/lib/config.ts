// Paylaşım modu (docs/paylasim.md): next.config.ts derlemede sabitler.
export const SHARE_MODE = process.env.NEXT_PUBLIC_SHARE_MODE === "true";

// Backend adresi. NEXT_PUBLIC_ ile başlayan değişkenler derleme anında koda gömülür,
// bu yüzden değiştirince geliştirme sunucusunu yeniden başlatmak gerekir.
// Paylaşım modunda istekler aynı adrese gider; Next.js onları backend'e aktarır.
export const API_URL = SHARE_MODE ? "" : (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/+$/, "");
